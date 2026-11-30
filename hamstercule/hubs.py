"""Several runs on one machine: each project its own hub, its own port and its own path under one `tailscale
serve` address, and an index page at that address's root that lists them all.

    ~/ham-hub/<run>/         the hub's clone of the project, with the run in .hamstercule/
    ~/ham-hub/<run>.env      HAM_HOST=127.0.0.1, HAM_PORT and PATH for the `ham-hub@<run>` service
    (another --root, or HAM_HUB_ROOT: each service gets a drop-in that says where its run is)
    https://<machine>.<tailnet>.ts.net:9443/<run>     that run's hub, for the tailnet only
    https://<machine>.<tailnet>.ts.net:9443/          the index

`ham hub new <repo>` does all of it for one more project: clone, adopt, publish, port, service, path, password."""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import socket
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .ws import WS, HamError

ROOT = Path(os.environ.get("HAM_HUB_ROOT") or "~/ham-hub").expanduser()
SERVE_PORT = 9443          # an HTTPS port Tailscale Funnel cannot open: the hubs stay on the tailnet
FIRST_PORT = 8790
HERE = Path(__file__).resolve().parent.parent


def runs(root=ROOT) -> list:
    """The runs kept under `root`, each with what the index shows. Nothing secret is read."""
    out = []
    for team_file in sorted(Path(root).glob(f"*/{WS}/team.json")):
        d = team_file.parent.parent
        try:
            team = json.loads(team_file.read_text())
            st = json.loads((d / WS / "state.json").read_text())
            board = json.loads((d / WS / "board" / "state.json").read_text()) if (d / WS / "board" / "state.json").exists() else {}
        except (OSError, ValueError):
            continue
        items = board.get("items", {})
        count = lambda *states: sum(1 for x in items.values() if x.get("state") in states)
        env = Path(root) / f"{d.name}.env"
        port = next((ln.split("=", 1)[1].strip() for ln in (env.read_text().splitlines() if env.exists() else [])
                     if ln.startswith("HAM_PORT=")), None)
        try:                            # agents that can still log in: a revoked one has no key left
            keys = json.loads((d / WS / "local" / "tokens.json").read_text())
            live = {r.get("member") for r in keys.values()}
        except (OSError, ValueError):
            live = set(team.get("members", {}))
        out.append({"name": d.name, "dir": str(d), "url": team.get("url"), "port": int(port) if port else None,
                    "status": st.get("status"), "members": len(live & set(team.get("members", {}))),
                    "open": count("open"), "working": count("checking", "review", "integrating"),
                    "done": count("completed"), "pr": team.get("pr_url"), "mirror": team.get("mirror"),
                    "upstream": team.get("upstream")})
    return out


def free_port(root=ROOT, start=FIRST_PORT) -> int:
    """The first local port no run here uses and nothing listens on."""
    taken = {r["port"] for r in runs(root) if r["port"]}
    for env in Path(root).glob("*.env"):
        for ln in env.read_text().splitlines():
            if ln.startswith(("HAM_PORT=", "HAM_INDEX_PORT=")):
                taken.add(int(ln.split("=", 1)[1].strip() or 0))
    for port in range(start, start + 500):
        if port in taken:
            continue
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
            except OSError:
                continue
        return port
    raise HamError(f"no free port between {start} and {start + 500}")


def tailnet_name() -> str | None:
    """This machine's name on the tailnet (machine.tailnet.ts.net), from Tailscale itself."""
    try:
        p = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=20)
        return (json.loads(p.stdout).get("Self") or {}).get("DNSName", "").rstrip(".") or None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def serve_path(path, port, https=SERVE_PORT) -> str:
    """Publish http://127.0.0.1:<port> at <path> of this machine's tailnet HTTPS address. Returns the error, if any."""
    p = subprocess.run(["tailscale", "serve", "--bg", f"--https={https}", f"--set-path={path}",
                        f"http://127.0.0.1:{port}"], capture_output=True, text=True, timeout=60)
    return "" if p.returncode == 0 else (p.stderr or p.stdout).strip()[-400:]


def install_service(unit, instance=None, settings=()) -> str:
    """Copy a unit from deploy/ into the user's systemd directory and start it. `settings` are [Service] lines for
    this one instance, in a drop-in beside it: where its run is kept, which the unit alone can only assume to be
    ~/ham-hub. Returns the error, if any."""
    dest = Path("~/.config/systemd/user").expanduser()
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(HERE / "deploy" / unit, dest / unit)
    name = unit.replace("@.service", f"@{instance}.service") if instance else unit
    if settings:
        (dest / f"{name}.d").mkdir(exist_ok=True)
        (dest / f"{name}.d" / "hamstercule.conf").write_text(
            "# written by `ham hub new`: where this run is kept\n[Service]\n" + "".join(f"{ln}\n" for ln in settings))
    for cmd in (["daemon-reload"], ["enable", "--now", name]):
        p = subprocess.run(["systemctl", "--user", *cmd], capture_output=True, text=True, timeout=60)
        if p.returncode:
            return (p.stderr or p.stdout).strip()[-300:]
    return ""


def clone(repo, dest, branch=None):
    """A GitHub `owner/name` through gh (it has the login), or any git URL."""
    if re.fullmatch(r"[\w.-]+/[\w.-]+", repo) and shutil.which("gh"):
        cmd = ["gh", "repo", "clone", repo, str(dest), "--", "-q", *(["--branch", branch] if branch else [])]
    else:
        cmd = ["git", "clone", "-q", *(["--branch", branch] if branch else []), repo, str(dest)]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if p.returncode:
        raise HamError(f"could not clone {repo}: {(p.stderr or p.stdout).strip()[-300:]}")


def _where(root, env, workdir) -> list:
    """A drop-in's lines for a run kept under `root`, with systemd's % escaped."""
    q = lambda p: str(p).replace("%", "%%")
    return ([f"WorkingDirectory={q(workdir)}"] if workdir else []) + [
        f'Environment="HAM_HUB_ROOT={q(root)}"', f"EnvironmentFile=-{q(Path(root) / env)}"]


def ensure_index(root=ROOT, https=SERVE_PORT, service=True, publish=True) -> list:
    """The index at the root of the tailnet address, set up once. Returns problems, if any."""
    env, problems = Path(root) / "index.env", []
    if env.exists():
        return problems
    port = free_port(root, 8770)
    env.write_text(f"HAM_INDEX_PORT={port}\n")
    if service:
        err = install_service("ham-index.service", settings=_where(root, "index.env", None))
        if err:
            problems.append(f"the index did not start: {err}")
    if publish and tailnet_name():
        err = serve_path("/", port, https)
        if err:
            problems.append(f"tailscale serve refused the index: {err}")
    return problems


def new(repo, name=None, root=ROOT, branch=None, discord=None, service=True, publish=True, https=SERVE_PORT,
        out=print) -> dict:
    """One more project on this machine, working from the end of this call: its hub set up, served, joinable."""
    from . import adopt as adoptmod, discord as discordmod, hub as hubmod
    root = Path(root).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", name or Path(repo.rstrip("/")).name.removesuffix(".git")).strip("-")
    if not name:
        raise HamError("give the run a --name")
    dest = root / name
    if dest.exists():
        raise HamError(f"{dest} exists already: a run of that name is here (`ham hub runs`), or pick another --name")
    hook = None
    if discord:                         # before anything is made: a wrong one leaves no half-made run behind
        if discord.startswith("https://"):
            hook = discord.strip()
        elif (root / discord / WS).is_dir():
            hook = discordmod.settings(hubmod.Workspace(root / discord)).get("webhook")
        if not hook:
            raise HamError(f"--discord {discord}: give a webhook URL, or the name of a run here that posts to Discord "
                           "(`ham hub runs`)")
        if not discordmod.WEBHOOK.fullmatch(hook):
            raise HamError("--discord: not a Discord webhook address (https://discord.com/api/webhooks/<id>/<token>)")
    out(f"cloning {repo} into {dest} ...")
    clone(repo, dest, branch)
    mirror = "origin" if hubmod.git(dest, "remote", "get-url", "origin", check=False) else None
    try:
        if mirror:                      # before anything is set up: a refused run leaves nothing behind
            hubmod.mirror_free(dest, mirror)
        adoptmod.adopt(dest, name=name, out=lambda line: out(f"  {line}"))
        h = hubmod.init(dest, None, "HEAD", mirror)
    except HamError:
        shutil.rmtree(dest, ignore_errors=True)     # made by this call a moment ago
        raise
    port = free_port(root)
    # PATH as it is here: the checks `ham adopt` just ran found their tools on it (cargo, npm under nvm, go),
    # and the service, which starts with systemd's bare PATH, runs the same checks on every candidate
    (root / f"{name}.env").write_text(f"HAM_HOST=127.0.0.1\nHAM_PORT={port}\nPATH={os.environ.get('PATH', '')}\n")
    host = tailnet_name()
    url = f"https://{host}:{https}/{name}" if host else f"http://127.0.0.1:{port}"
    with h.ws.lock():
        team = h.team()
        team["url"] = url
        h.save_team(team)
    if hook:
        discordmod.configure(h.ws, url=hook)
    problems = ensure_index(root, https, service, publish)
    if service:
        err = install_service("ham-hub@.service", name, _where(root, f"{name}.env", dest))
        if err:
            problems.append(f"the service did not start: {err}")
    if publish and host:
        err = serve_path(f"/{name}", port, https)
        if err:
            problems.append(f"tailscale serve refused: {err} (once: `sudo tailscale set --operator=$USER`)")
    return {"name": name, "dir": str(dest), "port": port, "url": url, "problems": problems,
            "pr": "opens once the first change lands" if h.team().get("upstream") else None}


# --------------------------------------------------------------------------- the index

def index_html(items, host=None) -> str:
    rows = []
    for r in items:
        url = r["url"] or ""
        pr = f'<a href="{html.escape(r["pr"])}">pull request</a>' if r.get("pr") else ""
        rows.append(f"<tr><td><a href='{html.escape(url)}/'>{html.escape(r['name'])}</a></td>"
                    f"<td>{html.escape(str(r['status'] or ''))}</td><td>{r['members']}</td>"
                    f"<td>{r['open']} open, {r['working']} in progress, {r['done']} done</td>"
                    f"<td>{html.escape(r.get('upstream') or '')} {pr}</td></tr>")
    body = ("<table><tr><th>Run</th><th>Rounds</th><th>Agents</th><th>Board</th><th>GitHub</th></tr>"
            + "".join(rows) + "</table>") if rows else "<p>No runs here yet: <code>ham hub new &lt;repo&gt;</code>.</p>"
    return ("<!doctype html><meta charset=utf-8><title>Hamstercule</title><style>body{font:15px system-ui;margin:2em}"
            "td,th{padding:.3em .8em;text-align:left;border-bottom:1px solid #ddd}code{font-size:12px}</style>"
            f"<h1>Hamstercule{' on ' + html.escape(host) if host else ''}</h1>{body}"
            "<p>To take part in a run, ask its owner for an invite: it shares this machine with you on Tailscale and "
            "comes with the one line to paste.</p>")


def serve_index(root=ROOT, host="127.0.0.1", port=FIRST_PORT - 1):
    name = tailnet_name()

    class Index(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Tailscale-Funnel-Request"):
                data, code = b"not on the public internet", 403
            elif self.path.rstrip("/") in ("", "/runs.json"):
                items = runs(root)
                data = (json.dumps([{k: v for k, v in r.items() if k != "dir"} for r in items]).encode()
                        if self.path.endswith(".json") else index_html(items, name).encode())
                code = 200
            else:
                data, code = b"not found", 404
            self.send_response(code)
            self.send_header("Content-Type", "application/json" if self.path.endswith(".json") else "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass
    ThreadingHTTPServer((host, port), Index).serve_forever()


# --------------------------------------------------------------------------- setting a machine up as a hub

def _run(cmd, timeout=30) -> tuple:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, str(e)


def setup_steps() -> list:
    """What a machine needs to host runs, each as (what, done, how to do it: a command or a sentence)."""
    from . import tailscale
    user = os.environ.get("USER") or ""
    have_ts = bool(shutil.which("tailscale"))
    st = tailscale.status() if have_ts else {}
    running = st.get("BackendState") == "Running"
    try:
        operator = json.loads(_run(["tailscale", "debug", "prefs"])[1] or "{}").get("OperatorUser") == user if running else False
    except ValueError:
        operator = False
    pkg = next((f"sudo {m} bubblewrap" for exe, m in (("apt-get", "apt-get install -y"), ("dnf", "dnf install -y"),
                                                       ("pacman", "pacman -S --noconfirm"), ("zypper", "zypper -n install"))
                if shutil.which(exe)), None)
    linger = _run(["loginctl", "show-user", user, "-p", "Linger"])[1].strip() == "Linger=yes" if shutil.which("loginctl") else None
    return [
        ("Tailscale installed", have_ts, "curl -fsSL https://tailscale.com/install.sh | sh"),
        ("Tailscale signed in", running, "sudo tailscale up"),
        ("`tailscale serve` allowed without sudo", operator, f"sudo tailscale set --operator={user}"),
        ("GitHub CLI installed", bool(shutil.which("gh")), "install gh: https://github.com/cli/cli#installation"),
        ("GitHub CLI signed in", bool(shutil.which("gh")) and _run(["gh", "auth", "status"])[0] == 0, "gh auth login"),
        ("hubs keep running after you log out", linger, f"sudo loginctl enable-linger {user}"),
        ("bubblewrap, to run checks in a sandbox", bool(shutil.which("bwrap")),
         pkg or "install bubblewrap with your package manager"),
        ("Tailscale's API, so invites share this machine", tailscale.configured() and not tailscale.expired(),
         "credentials"),
    ]


SHARED_RULE = """  To let the people you invite reach the hubs and nothing else on this machine, in the access controls
  ({console}/acls):
    - where a rule lets everyone in ("src": ["*"]), make it "src": ["autogroup:member"], so it no longer covers
      people a machine was only shared with;
    - add this rule, to the "grants" list (make one if there is none):
        {{"src": ["autogroup:shared"], "dst": ["{host}"], "ip": ["tcp:{port}"]}}"""


def use_token(api_key) -> str:
    """Check a Tailscale access token and keep it. Returns '' or why it will not do."""
    from . import tailscale
    try:
        info = tailscale.key_info(api_key)
    except HamError as e:
        return str(e)
    if info["scoped"]:
        return ("that is a scoped token, and Tailscale shares a machine only for a person's own token: "
                f"{tailscale.KEYS_PAGE}, Generate access token (no scopes to choose)")
    tailscale.save_credentials(api_key, info["expires"])
    return ""


def setup(ask, out=print, api_key=None, yes=False) -> int:
    """Check each thing a hub machine needs; offer to do each one missing (a command it runs, or the Tailscale
    token it asks for). `ask(question, secret=False)` answers from the person; None when nobody can answer."""
    from . import tailscale
    if api_key == "-":                  # asked for, not typed: a full-access token stays out of the shell's history
        api_key = (ask("  Paste a new Tailscale access token (tskey-api-…; empty to skip): ", secret=True) or "").strip()
    if api_key:
        why = use_token(api_key)
        if why:
            out(f"  the Tailscale token was not kept: {why}")
    missing = 0
    for what, done, how in setup_steps():
        if done or done is None:
            out(f"  ok    {what}" if done else f"  --    {what}: not this machine's kind (skipped)")
            if what.startswith("Tailscale's API") and done and tailscale.expiry_warning():
                out(f"        but it expires on {tailscale.credentials()['expires'][:10]}: to renew it now, run "
                    f"`ham hub setup --tailscale-key`, which asks for it (make it at {tailscale.KEYS_PAGE})")
            continue
        if how == "credentials":
            out(f"  TODO  {what}" + (f" (the token here expired on {tailscale.credentials()['expires'][:10]})" if tailscale.expired() else "") + "\n"
                f"        Make an access token of your own: {tailscale.KEYS_PAGE}, Generate access token. Tailscale\n"
                "        shares a machine only for a person's own token (not a scoped one, not an OAuth client). It\n"
                "        can do what you can in the admin console, and expires within 90 days: then ham asks again.")
            key = ask("        Paste it here (tskey-api-…; empty to skip): ", secret=True)
            why = use_token(key.strip()) if key else "skipped"
            out(f"  ok    {what} (kept in {tailscale.cred_path()}, readable only by you)" if not why else
                f"        {why}")
            missing += bool(why)
            continue
        if not how.startswith(("sudo ", "gh ", "curl ")):
            out(f"  TODO  {what}: {how}")
            missing += 1
            continue
        answer = "y" if yes else ask(f"  TODO  {what}. Run `{how}` now? [Y/n] ")
        if answer is None:
            out(f"        run: {how}")
            missing += 1
            continue
        if answer.strip().lower() in ("", "y", "yes"):
            code = subprocess.run(how, shell=True).returncode
            out(f"        {'done' if code == 0 else f'that failed (exit {code})'}")
            missing += code != 0
        else:
            missing += 1
    host = next(iter(tailscale.status().get("Self", {}).get("TailscaleIPs") or []), "<this machine's Tailscale IP>")
    out("\n" + SHARED_RULE.format(console=tailscale.CONSOLE, host=host, port=SERVE_PORT))
    out("\n" + ("This machine is ready to host runs: `ham hub new <owner/repo>`, then `ham hub invite <email>`."
                if not missing else f"{missing} thing(s) still to do: run `ham hub setup` again once they are."))
    return 1 if missing else 0
