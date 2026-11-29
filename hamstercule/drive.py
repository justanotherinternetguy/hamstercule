"""Headless agents: one task, one agent process (Claude Code, Codex, Antigravity, Gemini CLI, OpenCode or a
command of the member's own), optionally inside a sandbox.

Every task is the same short prompt, "Read <file> and follow it exactly.", so an agent program needs only three
things to take part: a way to be given that prompt and run to the end without a person, a way to run commands
(the evaluator, `ham check`), and nothing else. What differs between programs is how to ask for that: the flags,
where each keeps its login, and what it reports when it is done. That is all this module knows about them."""
from __future__ import annotations

import json
import os
import re
import shlex
import signal
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from .ws import HamError


@dataclass(frozen=True)
class Harness:
    """One agent program. `args` are its flags outside the sandbox; inside it, `strip` (flags that take one
    value) go and `bypass` comes in: the sandbox is the limit, so the program asks nobody. `state` are the
    directories under the home directory where it keeps its login and records (writable in the sandbox), except
    `guarded`: what a later session of it outside the sandbox would load or run. `copies` are files under the
    home directory it rewrites as it runs, given a private copy for each agent."""
    name: str
    exe: str
    family: str                     # whose models it runs: a check by another family sees more
    args: tuple = ()
    bypass: tuple = ()
    strip: tuple = ()
    unset: tuple = ()               # `-c key=value` settings of its own sandbox, dropped inside ours
    runs: tuple = ()                # any of these in its flags lets it run commands unattended
    state: tuple = ()
    read: tuple = ()                # directories under the home directory it reads and must not change
    guarded: tuple = ()
    copies: tuple = ()
    efforts: dict = field(default_factory=dict)     # the task's effort -> the program's word for it; empty: none
    note: str = ""                  # said when its agents may not be able to run commands outside the sandbox


CLAUDE_EFFORTS = {e: e for e in ("low", "medium", "high", "xhigh", "max")}

HARNESSES = {h.name: h for h in (
    Harness("claude", "claude", "claude",
            args=("--permission-mode", "acceptEdits"), bypass=("--permission-mode", "bypassPermissions"),
            strip=("--permission-mode",),
            runs=("bypassPermissions", "--dangerously-skip-permissions", "--allowedTools", "--allowed-tools"),
            state=("$CLAUDE_CONFIG_DIR|~/.claude",),
            guarded=("settings.json", "settings.local.json", "CLAUDE.md", "hooks", "plugins", "skills", "agents",
                     "commands", "keybindings.json"),
            copies=("~/.claude.json",), efforts=CLAUDE_EFFORTS),
    # Codex runs commands in a sandbox of its own, so outside ours it can work unattended as shipped. Inside ours
    # its own cannot nest, and its flag for that case says what it is for: "environments that are externally
    # sandboxed". The mode is set with `-c sandbox_mode=…`, not `--sandbox`: in Codex 0.172 the flag made it ignore
    # `network_access`, and a task's agent must reach the hub (`ham approach`, `ham notes`).
    Harness("codex", "codex", "gpt",
            args=("-c", 'sandbox_mode="workspace-write"', "-c", "sandbox_workspace_write.network_access=true"),
            bypass=("--dangerously-bypass-approvals-and-sandbox",), strip=("--sandbox", "-s"), unset=("sandbox_",),
            runs=("workspace-write", 'sandbox_mode="workspace-write"', "danger-full-access",
                  'sandbox_mode="danger-full-access"', "--dangerously-bypass-approvals-and-sandbox",
                  "--full-auto", "--yolo"),
            state=("$CODEX_HOME|~/.codex",),
            guarded=("config.toml", "hooks.json", "AGENTS.md", "AGENTS.override.md", "rules", "skills", "prompts",
                     "plugins", "agents"),
            efforts={"low": "low", "medium": "medium", "high": "high", "xhigh": "xhigh", "max": "xhigh"}),
    # Antigravity's CLI replaced Gemini CLI in 2026. Headless, it runs in its own `auto` mode where the machine
    # supports it, which runs commands in its terminal sandbox and refuses, without asking, those it judges risky.
    Harness("agy", "agy", "gemini",
            bypass=("--dangerously-skip-permissions",), strip=("--mode",),
            runs=("--dangerously-skip-permissions",),
            state=("~/.gemini",),
            guarded=("config", "AGENTS.md", "GEMINI.md", "skills", "antigravity-cli/settings.json",
                     "antigravity-cli/skills", "antigravity-cli/keybindings.json", "settings.json", "extensions",
                     "commands"),
            efforts={"low": "low", "medium": "medium", "high": "high", "xhigh": "high", "max": "high"},
            note="agy decides for itself which commands it runs headless (its `auto` mode); it refuses the ones it "
                 "judges risky without asking, and a task may then be handed in incomplete. --sandbox removes that"),
    Harness("gemini", "gemini", "gemini",
            args=("--approval-mode", "auto_edit"), bypass=("--approval-mode", "yolo"), strip=("--approval-mode",),
            runs=("yolo", "--approval-mode=yolo", "--yolo", "-y"),
            state=("~/.gemini",),
            guarded=("settings.json", "GEMINI.md", "AGENTS.md", "commands", "extensions", "skills", "config",
                     "trustedFolders.json", "antigravity-cli/settings.json"),
            note="as shipped, Gemini CLI agents may edit files but run no command; use --sandbox"),
    # OpenCode talks to a background service unless told otherwise, and that service would run the agent's
    # commands outside the sandbox: so every agent gets a private one.
    Harness("opencode", "opencode", "opencode",
            args=("--standalone",), bypass=("--standalone", "--auto"),
            runs=("--auto",),
            state=("~/.local/share/opencode", "~/.local/state/opencode", "~/.cache/opencode"),
            read=("~/.config/opencode",),
            note="as shipped, OpenCode agents run with OpenCode's own permission settings; use --sandbox"),
)}

SCRIPTS = (".sh", ".bash", ".zsh", ".py", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl")


def harness(name=None, cmd=None) -> Harness:
    """The agent program named, or a command of the member's own: `cmd` with `{prompt}` where the prompt goes
    (and optionally `{model}`)."""
    if cmd:
        words = shlex.split(cmd) if isinstance(cmd, str) else list(cmd)
        if not any("{prompt}" in w for w in words):
            raise HamError("an agent command needs {prompt} where the task's prompt goes, e.g. "
                           "--agent-cmd 'aider --yes-always --message {prompt}'")
        return Harness(name or "custom", words[0], os.environ.get("HAM_FAMILY") or Path(words[0]).name,
                       args=tuple(words[1:]), runs=("{prompt}",),
                       note="a command of your own runs exactly as given: whether it can run commands unattended "
                            "is up to its flags")
    name = (name or "claude").lower()
    if name in ("claude-code", "claude_code"):
        name = "claude"
    if name in ("antigravity", "antigravity-cli"):
        name = "agy"
    if name not in HARNESSES:
        raise HamError(f"unknown agent program {name!r}: one of {', '.join(HARNESSES)}, or --agent-cmd '<command "
                       "with {prompt}>'")
    return HARNESSES[name]


def flags(ws, h: Harness) -> tuple[list, list]:
    """The program to start and its flags outside the sandbox. A run's config.toml may set them: `[drive]
    claude` and `args` for Claude Code, as before, and `[drive.<program>] exe` and `args` for the others."""
    cfg = ws.cfg["drive"]
    if h.name == "claude":
        exe, args = cfg.get("claude", h.exe), cfg.get("args", list(h.args))
    elif h.name not in HARNESSES:                # a command of the member's own: exactly as they gave it
        return [h.exe], list(h.args)
    else:
        mine = cfg.get(h.name) if isinstance(cfg.get(h.name), dict) else {}
        exe, args = mine.get("exe", h.exe), mine.get("args", list(h.args))
    base = exe if isinstance(exe, list) else shlex.split(exe)
    return base, list(args)


def can_run_commands(args, h: Harness | None = None) -> bool:
    """Do these flags let a headless agent run a command at all? For Claude Code: without an allow-list or a
    bypass, every shell command needs an approval nobody is there to give (unless the machine's own Claude Code
    settings allow it)."""
    h = h or HARNESSES["claude"]
    words = set(map(str, args))
    return bool(words & set(h.runs)) or any(r in w for r in h.runs if r.startswith("{") for w in words)


UNATTENDED = ("as [drive] args stand, a task's agent may edit files but is refused every command it tries to run "
              "(the evaluator, `ham check`), unless this machine's Claude Code settings allow them. Use "
              "`--sandbox` (agents may do anything, inside a sandbox that can write only to their task's worktree), or put "
              "an allow-list in [drive] args (config.toml has an example)")


def unattended_warning(ws, h: Harness) -> str | None:
    """What to tell a member whose agents, outside the sandbox, may be refused the commands their tasks need."""
    _, args = flags(ws, h)
    if can_run_commands(args, h):
        return None
    if h.name == "claude":
        return UNATTENDED
    return h.note or f"with these flags {h.name} agents may not be able to run commands unattended; use --sandbox"


def expand(spec) -> list:
    """`$VAR|~/path`: the directory the variable names, or else the path."""
    out = []
    for alt in spec.split("|"):
        if alt.startswith("$"):
            v = os.environ.get(alt[1:])
            if v:
                return [Path(v)]
            continue
        out.append(Path(os.path.expanduser(alt)))
    return out[:1]


def installed(exe) -> list:
    """What a sandboxed agent must be able to read to start a program installed under the home directory: the
    directory it is found in, the package it belongs to, and the interpreter a script of it starts with (an
    npm-installed CLI under nvm, a uv tool, a native install under ~/.local/share)."""
    home = Path.home()
    found = shutil.which(exe) if exe else None
    if not found:
        return []
    out = set()
    first, real = Path(found), Path(found).resolve()

    def keep(p):
        if p and home in Path(p).parents:
            out.add(Path(p))

    keep(first.parent)
    keep(real.parent)
    for d in real.parents:                      # the package or environment the program belongs to
        if home not in d.parents:
            break
        if (d / "package.json").exists() or (d / "pyvenv.cfg").exists() or (d / "Cargo.toml").exists():
            keep(d)
            cfg = d / "pyvenv.cfg"
            if cfg.exists():                    # a virtual environment's interpreter lives elsewhere
                for line in cfg.read_text().splitlines():
                    if line.split("=")[0].strip() == "home":
                        keep(Path(line.split("=", 1)[1].strip()).parent)
            if (d / "package.json").exists():
                break
    try:
        with real.open("rb") as f:
            head = f.readline(200).decode(errors="replace")
    except OSError:
        head = ""
    if head.startswith("#!"):                   # a script: the interpreter it names, wherever that is
        words = head[2:].split()
        interp = words[1] if words and Path(words[0]).name == "env" and len(words) > 1 else (words[0] if words else "")
        if interp:
            path = shutil.which(interp) or interp
            keep(Path(path).parent)
            keep(Path(path).resolve().parent.parent)
    return sorted(out)


def sandbox(cwd, read=(), write=(), pins=(), config=None, h: Harness | None = None) -> list:
    """The command prefix that runs an agent inside bubblewrap. The system is read-only, the home directory and
    /tmp are empty, the network is as it is. Readable besides: `read`. Writable: `cwd` (the task's worktree) and
    `write`. `pins` stay read-only inside what is writable. The agent program's own directories are writable,
    because it keeps its login and its transcripts there, except for the parts a later session would load or
    run (and any script in them); a file it rewrites as it runs is a private copy at `config`.
    What this does not keep in: whatever the agent can read (the clone, the node's token, its own login) can
    leave over the network, and it can still write transcripts and new files into its program's directory."""
    if not shutil.which("bwrap"):
        raise HamError("--sandbox needs bubblewrap (the `bwrap` command), which is not installed here")
    h = h or HARNESSES["claude"]
    home = Path.home()
    ro = lambda path: ["--ro-bind", str(path), str(path)] if Path(path).exists() else []
    rw = lambda path: ["--bind", str(path), str(path)] if Path(path).exists() else []
    out = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--tmpfs", str(home)]
    for path in read:
        out += ro(path)
    for spec in h.read:
        for path in expand(spec):
            out += ro(path)
    for spec in h.state:
        for state in expand(spec):
            out += rw(state)
            for name in h.guarded:
                out += ro(state / name)
            if state.is_dir():                  # a script there is something a hook of a later session may run
                for f in state.iterdir():
                    if f.is_file() and (f.suffix in SCRIPTS or os.access(f, os.X_OK)):
                        out += ro(f)
    if config and h.copies:
        top = Path(os.path.expanduser(h.copies[0]))
        if top.exists():
            shutil.copyfile(top, config)
            os.chmod(config, 0o600)
            out += ["--bind", str(config), str(top)]
    for path in [cwd, *write]:
        out += rw(path)
    for path in pins:
        out += ro(path)
    return [*out, "--die-with-parent", "--chdir", str(cwd)]


def command(h: Harness, base, args, prompt, model=None, effort=None, write=()) -> list:
    """The whole command line that runs one task headless."""
    if h.name == "claude":
        cmd = [*base, "-p", prompt, "--output-format", "json", *args]
        return cmd + (["--model", model] if model else []) + (["--effort", effort] if effort else [])
    if h.name == "codex":
        cmd = [*base, "exec", "--json", "--skip-git-repo-check", *args]
        for d in write:                         # its own sandbox: where else the task may write (the node's state)
            cmd += ["--add-dir", str(d)]
        cmd += (["-m", model] if model else []) + (["-c", f'model_reasoning_effort="{effort}"'] if effort else [])
        return [*cmd, "--", prompt]
    if h.name in ("agy", "gemini"):
        cmd = [*base, "-p", prompt, "--output-format", "json", *args]
        return cmd + (["--model", model] if model else []) + (["--effort", effort] if effort and h.name == "agy" else [])
    if h.name == "opencode":
        return [*base, "run", "--format", "json", *args] + (["--model", model] if model else []) + [prompt]
    # a command of the member's own: the words as given, with the prompt (and model) put in their places
    words = [w.replace("{prompt}", prompt).replace("{model}", model or "") for w in args]
    return [*base, *(w for w in words if w)]


def task_model(h: Harness, task) -> tuple[str | None, str | None]:
    """The model and effort a task asks for, in this program's terms. A run's [models] names Claude models
    (`model`); `<program>_model` names one for another program. A model meant for another program is not
    passed on: the program's own default is used instead."""
    hint_model = task.get(f"{h.name}_model") if h.name != "claude" else None
    model = hint_model or (task.get("model") if h.name == "claude" else None)
    effort = task.get("effort")
    effort = h.efforts.get(str(effort)) if effort and h.efforts else None
    return model, effort


def run_task(ws, task, logs=None, box=None, stop=None, h: Harness | None = None, write=()) -> str:
    """Run one task as a headless agent. Its log (what the agent said, turns, usage, refused calls) goes to
    `logs`, or to the workspace's own logs/. With `box` ({"read": [...], "write": [...]}) it runs inside the
    sandbox and with no permission prompts: the sandbox is the limit. `write` is where else, outside the
    sandbox, an agent program that confines itself may write. `stop` is an event: once it is set the agent is
    ended, because nobody is waiting for its work any more."""
    h = h or HARNESSES["claude"]
    base, args, copy = *flags(ws, h), None
    if box is not None:
        for flag in h.strip:
            while flag in args:
                i = args.index(flag)
                del args[i:i + 2]
        for i in reversed(range(len(args) - 1)):
            if args[i] == "-c" and any(str(args[i + 1]).startswith(u) for u in h.unset):
                del args[i:i + 2]
        seen = [p for exe in (base[0], "rsrc", "yt-dlp", "deno", "ham") for p in installed(exe)]
        # The node runs git in this worktree afterwards, outside the sandbox: what tells git where its
        # repository and hooks are must not be the agent's to rewrite.
        pins = [g for g in [ws.root / ".git", *ws.p("trees").glob("*/.git")] if g.exists()]
        if box.get("write") and h.copies:       # this agent's own copy of the config, gone when it is done
            copy = Path(box["write"][0]) / f"{h.name}.{task['id']}.{task['attempt']}.json"
        base = [*sandbox(ws.root, [*box.get("read", []), *seen], box.get("write", []), pins, copy, h), *base]
        args += [f for f in h.bypass if f not in args]
        write = ()
    model, effort = task_model(h, task)
    cmd = command(h, base, args, task["prompt"], model, effort, write)
    log = (Path(logs) if logs else ws.p("logs")) / f"{task['id']}.{task['attempt']}.json"
    log.parent.mkdir(parents=True, exist_ok=True)
    t0, limited = time.time(), None
    try:
        p = subprocess.Popen(cmd, cwd=ws.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             stdin=subprocess.DEVNULL,      # nothing to read: do not make the agent wait for it
                             start_new_session=True)        # its own group: ending it ends what it started
        while True:
            try:
                out, err = p.communicate(timeout=1)
                log.write_text(out or err)
                limited = usage_limit(out, err, p.returncode)
                note = ("ok" if p.returncode == 0 else f"exit {p.returncode}") + usage(out)
                break
            except subprocess.TimeoutExpired:
                late = time.time() - t0 > ws.cfg["drive"]["task_timeout"]
                if late or stop is not None and stop.is_set():
                    try:
                        os.killpg(p.pid, signal.SIGKILL)
                    except OSError:
                        pass
                    p.communicate()
                    note = "timed out" if late else "stopped: its task is no longer this node's"
                    break
    except OSError as e:
        note = f"could not start: {e}"
    finally:
        if copy:
            copy.unlink(missing_ok=True)
    if limited:
        note += f"; usage limit reached, {limited['say']}"
    line = f"{task['id']} {note} ({time.time() - t0:.0f}s)"
    return Done(line, limited)


class Done(str):
    """The one-line summary of a run, which also says whether the agent program hit its account's usage limit
    (`limited`: when to try again, and what to say)."""
    def __new__(cls, line, limited=None):
        s = super().__new__(cls, line)
        s.limited = limited
        return s


LIMIT = re.compile(r"usage limit|hit your (usage )?limit|out of (usage|credits)|quota (exceeded|exhausted)|"
                   r"RESOURCE_EXHAUSTED|rate[- ]limit(ed)? (reached|exceeded)|exceeded your current quota", re.I)


def usage_limit(out, err, code, now=None) -> dict | None:
    """Did the agent stop because its account ran out of usage? Only a run that failed is asked, so a task that
    is about rate limits is not mistaken for one. Returns when to try again: the reset time the program gave
    (Claude Code reports `usage limit reached|<unix time>`), or half an hour from now."""
    now = now or time.time()
    failed = code != 0
    try:
        d = json.loads(out)
        failed = failed or isinstance(d, dict) and (d.get("is_error") or d.get("status") in ("ERROR", "error"))
    except ValueError:
        pass
    if not failed:
        return None
    text = f"{out or ''}\n{err or ''}"
    if not LIMIT.search(text):
        return None
    m = re.search(r"limit[^|\n]{0,40}\|(\d{10})", text)
    until = int(m.group(1)) if m and int(m.group(1)) > now else int(now + 1800)
    return {"until": until, "say": "taking no task until " + time.strftime("%H:%M", time.localtime(until))}


def usage(stdout) -> str:
    """What the agent's own report says it used, for the one-line summary. Nothing when it reports none. One
    JSON object (Claude Code, Antigravity, Gemini CLI) or one event per line (Codex, OpenCode)."""
    try:
        d = json.loads(stdout)
        events = [d] if isinstance(d, dict) else []
    except (ValueError, TypeError):
        events = []
        for line in (stdout or "").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict):
                events.append(e)
    if not events:
        return ""
    d = events[0] if len(events) == 1 else {}
    parts = []
    if d.get("num_turns"):
        parts.append(f"{d['num_turns']} turns")
    if d.get("total_cost_usd"):
        parts.append(f"${d['total_cost_usd']:.2f}")
    tokens = 0
    if not d.get("total_cost_usd"):     # Antigravity's `usage`, Codex's `turn.completed`, OpenCode's step parts
        for e in events:
            part = e.get("part") if isinstance(e.get("part"), dict) else {}
            u = e.get("usage") if isinstance(e.get("usage"), dict) else part.get("tokens")
            if isinstance(u, dict):
                tokens += int(u.get("total_tokens") or 0) or sum(
                    int(u.get(k) or 0) for k in ("input_tokens", "output_tokens", "input", "output")
                    if isinstance(u.get(k), (int, float)))
    if tokens:
        parts.append(f"{tokens} tokens")
    refused = len(d.get("permission_denials") or [])
    if refused:
        parts.append(f"{refused} call(s) refused for lack of permission")
    return ", " + ", ".join(parts) if parts else ""
