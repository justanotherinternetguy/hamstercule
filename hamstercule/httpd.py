"""The hub's HTTP front door: envelopes from nodes, MCP for agents without a clone, and a status page.

Standard library only. It binds to localhost by default; put it behind a private network (a tailnet, a VPN, a
reverse proxy with TLS) rather than on the open internet. Every API call needs a member's bearer token.
"""
from __future__ import annotations

import html
import json
import os
import shutil
import subprocess
import tempfile
import threading
import math
import re
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import board, engine, library, mcp, render
from .hub import CODE, Turn
from .ws import HamError


INSTALL_SH = "https://raw.githubusercontent.com/justanotherinternetguy/hamstercule/main/install.sh"
JOIN_SH = """#!/bin/sh
# Join the Hamstercule run served at {url}: installs (or updates) Hamstercule with its install.sh, which keeps it in
# ~/hamstercule and links `ham` into ~/.local/bin, then runs `ham join`, which logs in (with your invite code, the
# run's password, or neither once you are in), gets the project from the hub and sets up your agent program.
#   curl -fsS {url}/join.sh | sh -s -- --invite <code>
# HAM_INSTALL_URL fetches install.sh from elsewhere (a mirror, or a file:// path); HAM_HOME and HAM_BIN_DIR are its own.
set -e
from="${{HAM_INSTALL_URL:-{install}}}"
installer=$(curl -fsSL "$from") || {{ echo "could not fetch Hamstercule's install.sh from $from" >&2; exit 1; }}
printf '%s\\n' "$installer" | sh -s -- --quiet     # downloaded whole first: a cut-off download never runs
exec "${{HAM_HOME:-$HOME/hamstercule}}/bin/ham" join {url} "$@"
"""

MAX_BODY = 1_000_000
MAX_PUSH = 2 * 1024 ** 3        # one push of commits to the hub's repository


def status_json(hub) -> dict:
    ws = hub.ws
    st, team, seen = ws.state(), hub.team(), hub.seen()
    now = hub.clock()
    credit = {}
    for e in ws.record():
        if e.get("node"):
            c = credit.setdefault(e["node"], {"drafts": 0, "accepted": 0, "champions": 0})
            c["drafts"] += 1
            c["accepted"] += e["status"] == "accepted"
            c["champions"] += bool(e.get("champion"))
    return {"name": ws.cfg["problem"]["name"], "status": st["status"], "round": st["round"], "phase": st["phase"],
            "budget": engine.budget(ws, st), "calls": st["calls"], "champion": st.get("champion"),
            "baseline": st.get("baseline"),
            "note": " ".join(x for x in (st.get("halt_reason", ""), hub.push_error and
                                         f"The hub cannot push to the shared remote: {hub.push_error}",
                                         getattr(hub, "mirror_error", "") and
                                         f"The hub is not publishing to GitHub: {hub.mirror_error}") if x),
            "tasks": [{"id": t, "role": r["role"], "state": r["state"], "node": r.get("node"),
                       "minutes_left": max(0, (r["until"] - now) // 60) if r["state"] == "leased" else None}
                      for t, r in sorted(st.get("tasks", {}).items()) if "item" not in r],
            "members": {n: {"roles": m["roles"], "owner": m.get("owner") or n, "qualified": m.get("qualified", False),
                            "agent": m.get("agent"), "family": m.get("family"),
                            "last_seen_minutes": (now - seen[n]) // 60 if seen.get(n) else None,
                            **credit.get(n, {})}
                        for n, m in team["members"].items()},
            "board": board.rows(ws, board.load(ws)),
            "directions": list(ws.directions().values()), "ledger": len(ws.ledger()),
            "library": [{**e, "from": library.author(e), "trust": library.trust(e)}
                        for e in library.entries(ws) if e["status"] == "open"][-20:],
            "attempts": [{k: e.get(k) for k in ("round", "slot", "direction", "status", "gate_score", "node", "champion")}
                         for e in ws.record()[-30:]]}


def status_html(hub) -> str:
    s = status_json(hub)
    esc = lambda x: html.escape(str(x if x is not None else ""))
    rows = lambda items, cols: "".join(
        "<tr>" + "".join(f"<td>{esc(i.get(c))}</td>" for c in cols) + "</tr>" for i in items)
    head = lambda cols: "<tr>" + "".join(f"<th>{esc(c)}</th>" for c in cols) + "</tr>"
    champ = s["champion"] or {}
    members = [{"name": n, **m, "roles": ", ".join(m["roles"])} for n, m in s["members"].items()]
    parts = [
        "<!doctype html><meta charset=utf-8><meta http-equiv=refresh content=20>",
        f"<title>{esc(s['name'])}: round {s['round']}</title>",
        "<style>body{font:14px/1.45 system-ui,sans-serif;max-width:1000px;margin:2em auto;padding:0 1em}"
        "table{border-collapse:collapse;margin:.5em 0 1.5em;width:100%}td,th{border-bottom:1px solid #8884;"
        "padding:.25em .6em;text-align:left;vertical-align:top}h2{font-size:1.05em;margin-top:1.6em}</style>",
        f"<h1>{esc(s['name'])}</h1>",
        f"<p><b>{esc(s['status'])}</b>, round {s['round']} of {s['budget']['rounds']}, phase {esc(s['phase'])}, "
        f"{s['calls']} of {s['budget']['calls']} agent calls. {esc(s['note'])}</p>",
        f"<p>Champion: <b>{esc(champ.get('score'))}</b> from {esc(champ.get('source'))}"
        f"{' by ' + esc(champ.get('node')) if champ.get('node') else ''}; baseline {esc(s['baseline'])}. "
        f"Ledger: {s['ledger']} verified entries.</p>",
        "<h2>Board</h2><table>", head(["task", "kind", "state", "title", "held by", "done by", "attempt", "notes"]),
        rows(s["board"], ["id", "kind", "state", "title", "holder", "by", "attempt", "flags"]), "</table>",
        "<h2>Round tasks in this phase</h2><table>", head(["task", "role", "state", "node", "minutes left"]),
        rows(s["tasks"], ["id", "role", "state", "node", "minutes_left"]), "</table>",
        "<h2>Members</h2><table>",
        head(["node", "owner", "roles", "qualified", "agent", "model family", "last seen (min)", "drafts", "accepted",
              "champions"]),
        rows(members, ["name", "owner", "roles", "qualified", "agent", "family", "last_seen_minutes", "drafts",
                       "accepted", "champions"]),
        "</table><h2>Directions</h2><table>", head(["id", "status", "title", "claim", "source"]),
        rows(s["directions"], ["id", "status", "title", "claim", "source"]), "</table>",
        "<h2>Recent attempts</h2><table>", head(["round", "slot", "direction", "status", "gate score", "node"]),
        rows(reversed(s["attempts"]), ["round", "slot", "direction", "status", "gate_score", "node"]), "</table>",
        "<h2>Library</h2><table>", head(["id", "from", "trust", "kind", "title", "summary"]),
        rows(reversed(s["library"]), ["id", "from", "trust", "kind", "title", "summary"]), "</table>",
    ]
    return "".join(parts)


TOKEN_SHAPE = re.compile(r"[A-Za-z0-9_.~-]{1,256}")


def number(q, key, default, cast=int, lo=None, hi=None):
    """A query value as a finite number, clamped to [lo, hi]; a bad one is the caller's error, not a hung thread
    (`wait=nan` never reaches a deadline) or a dropped connection."""
    raw = q.get(key, [None])[0]
    try:
        v = cast(raw) if raw not in (None, "") else default
    except (TypeError, ValueError):
        raise HamError(f"{key}={raw!r} is not a number") from None
    if isinstance(v, float) and not math.isfinite(v):
        raise HamError(f"{key}={raw!r} is not a number")
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def make_handler(hub):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 120           # a silent or idle connection gives its thread back; long polls wait at most 55 s

        def log_message(self, *a):
            pass

        def reply(self, code, body, ctype="application/json"):
            data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
            self.send_response(code)
            if code >= 400:                 # a refused request may have left body unread: never parse it as the
                self.close_connection = True    # next request on this connection
                self.send_header("Connection", "close")
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def caller_login(self) -> str:
            """Who Tailscale says is calling: set by `tailscale serve`, which strips any copy a client sends. Only
            believed when the hub listens on the loopback address, where nothing else can reach it."""
            return self.headers.get("Tailscale-User-Login", "").strip() if hub.trust_identity else ""

        def from_internet(self) -> bool:
            """A request Tailscale Funnel brought in from the public internet: never served. Serve marks them."""
            return bool(self.headers.get("Tailscale-Funnel-Request"))

        def node(self):
            """The member this request speaks for, or None after answering 401."""
            if self.from_internet():
                self.reply(403, {"error": "this hub is not served on the public internet"})
                return None
            auth = self.headers.get("Authorization", "")
            member, why = hub.token_member(auth[7:] if auth.startswith("Bearer ") else "")
            login = self.caller_login()
            if member and login and hub.login_of(member) not in (None, login):     # a key carried to another
                member, why = None, (f"this agent's key belongs to {hub.login_of(member)}, and the caller is "  # person
                                     f"{login}: each person logs their own agents in")
            if member is None:
                data = json.dumps({"error": why}).encode()
                self.send_response(401)
                self.send_header("WWW-Authenticate", "Bearer")
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            return member

        def api(self):
            """The API path, whatever prefix a reverse proxy mounted the hub under; None for the status page."""
            path = urlparse(self.path).path
            for mark in ("/v1/", "/mcp", "/git/"):
                i = path.find(mark)
                if i >= 0:
                    return path[i:]
            return None

        def page(self, url):
            """The status page: for members, unless the run's config makes it public. A browser signs in once by
            opening the page with ?token=…; the token then lives in a cookie, not in the address."""
            given = parse_qs(url.query).get("token", [""])[0]
            cookie = dict(p.strip().split("=", 1) for p in self.headers.get("Cookie", "").split(";") if "=" in p)
            auth = self.headers.get("Authorization", "")
            token = given or (auth[7:] if auth.startswith("Bearer ") else "") or cookie.get("ham_token", "")
            if (not hub.cfg("public_status") and hub.token_member(token)[0] is None
                    and not (not self.from_internet() and hub.admits(self.caller_login())[0])):
                return self.reply(401, "<!doctype html><title>Hamstercule</title><p>This page is for members of "
                                       "the run. Open it once as <code>…/?token=YOUR_TOKEN</code>.</p>",
                                  "text/html; charset=utf-8")
            if given and TOKEN_SHAPE.fullmatch(given) and hub.token_member(given)[0] is not None:
                self.send_response(303)
                self.send_header("Set-Cookie", f"ham_token={given}; HttpOnly; SameSite=Strict; Path=/")
                self.send_header("Location", url.path or "/")
                self.send_header("Content-Length", "0")
                return self.end_headers()
            return self.reply(200, status_html(hub), "text/html; charset=utf-8")

        def body_file(self, limit):
            """The request body in a temporary file: by length, or in chunks, as git sends a large push."""
            out = tempfile.TemporaryFile()
            n = 0
            if "chunked" in self.headers.get("Transfer-Encoding", "").lower():
                while True:
                    size = int(self.rfile.readline().split(b";")[0].strip() or b"0", 16)
                    if size == 0:
                        while self.rfile.readline().strip():
                            pass
                        break
                    n += size
                    if n > limit:
                        raise HamError(f"a push is at most {limit // 1024 ** 2} MB")
                    while size > 0:                 # in pieces: a chunk may claim to be gigabytes
                        piece = self.rfile.read(min(size, 1 << 16))
                        if not piece:
                            raise HamError("the push ended in the middle of a chunk")
                        out.write(piece)
                        size -= len(piece)
                    self.rfile.readline()
            else:
                left = int(self.headers.get("Content-Length") or 0)
                if left > limit:
                    raise HamError(f"a push is at most {limit // 1024 ** 2} MB")
                while left > 0:
                    chunk = self.rfile.read(min(left, 1 << 16))
                    if not chunk:
                        break
                    out.write(chunk)
                    left -= len(chunk)
                    n += len(chunk)
            out.seek(0)
            return out, n

        def git(self, node):
            """The run's repository, to members over the same address and key as everything else: clone and fetch
            it, and push to it, where its guard lets each agent write only its own submissions."""
            path = (self.api() or "")[len("/git"):]
            if not path.startswith(f"/{CODE}/") or ".." in path:
                return self.reply(404, {"error": "not found"})
            root = hub.ws.p("local", "git")
            if not (root / CODE / "HEAD").exists():
                return self.reply(404, {"error": "this hub does not serve its code: clone it from the project's remote"})
            body, n = self.body_file(MAX_PUSH) if self.command == "POST" else (None, 0)
            env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "GIT_PROJECT_ROOT": str(root),
                   "GIT_HTTP_EXPORT_ALL": "1", "PATH_INFO": path, "QUERY_STRING": urlparse(self.path).query,
                   "REQUEST_METHOD": self.command, "CONTENT_TYPE": self.headers.get("Content-Type", ""),
                   "CONTENT_LENGTH": str(n), "REMOTE_USER": node, "REMOTE_ADDR": self.client_address[0],
                   "GIT_PROTOCOL": self.headers.get("Git-Protocol", ""), "HOME": str(root),
                   "HTTP_CONTENT_ENCODING": self.headers.get("Content-Encoding", "")}
            p = subprocess.Popen(["git", "http-backend"], stdin=body or subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, env=env)
            try:
                status, headers = 200, []
                while True:                                 # the CGI's headers, then its body, streamed through
                    line = p.stdout.readline()
                    if not line or line in (b"\r\n", b"\n"):
                        break
                    k, _, v = line.decode("latin-1").rstrip("\r\n").partition(":")
                    if k.lower() == "status":
                        status = int(v.strip().split()[0])
                    else:
                        headers.append((k, v.strip()))
                self.send_response(status)
                for k, v in headers:
                    self.send_header(k, v)
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                shutil.copyfileobj(p.stdout, self.wfile, 1 << 16)
            finally:
                p.stdout.close()
                p.wait(timeout=600)
                if body:
                    body.close()

        def cross_site(self) -> bool:
            """A browser page from somewhere else calling in. Agents send no Origin; pages always do."""
            origin = self.headers.get("Origin")
            return bool(origin) and urlparse(origin).netloc != self.headers.get("Host")

        def do_GET(self):
            url, api = urlparse(self.path), self.api()
            try:
                if url.path.endswith("/join.sh"):           # no secret in it: the password is the joiner's to give
                    base = (hub.team() or {}).get("url") or f"http://{self.headers.get('Host', '')}"
                    return self.reply(200, JOIN_SH.format(url=base.rstrip("/"), install=INSTALL_SH), "text/x-shellscript; charset=utf-8")
                if api is None:
                    return self.page(url)
                if api.startswith("/mcp"):
                    self.send_response(405)             # this server answers POST only: no stream to listen to
                    self.send_header("Allow", "POST")
                    self.send_header("Content-Length", "0")
                    return self.end_headers()
                node = self.node()
                if node is None:
                    return
                if api.startswith("/git/"):
                    return self.git(node)
                if api == "/v1/published":       # long-poll: returns once generation `gen` can be fetched
                    q = parse_qs(url.query)
                    want, wait = number(q, "gen", 0), number(q, "wait", 25.0, float, 0, 55)
                    with hub.published:
                        if hub.published_gen < want:
                            hub.published.wait_for(lambda: hub.published_gen >= want, timeout=wait)
                        return self.reply(200, {"published": hub.published_gen})
                if api == "/v1/status":
                    return self.reply(200, status_json(hub))
                if api == "/v1/events":          # the stream: returns the moment something concerns the caller
                    q = parse_qs(url.query)
                    since, wait = number(q, "since", -1), number(q, "wait", 25.0, float, 0, 55)
                    kinds = set(q["kinds"][0].split(",")) if q.get("kinds") else None
                    deadline, scanned = time.time() + wait, since
                    while True:                         # each wake looks only at what was added since the last one:
                        out = hub.stream(node, scanned, kinds, q.get("all", ["0"])[0] == "1")   # nothing before
                        left = deadline - time.time()                                         # it concerned the caller
                        if out["events"] or since < 0 or left <= 0:
                            return self.reply(200, out)
                        scanned = out["next"]
                        with hub.changed:               # woken by the hub; the short wait hears other processes too
                            hub.changed.wait(min(1.0, left))
                if api == "/v1/recall":
                    q = parse_qs(url.query)
                    return self.reply(200, {"found": library.recall(
                        hub.ws, q.get("q", [""])[0], q.get("kind", [None])[0], q.get("where", [None])[0],
                        number(q, "n", 10, int, 1, 50))})
                if api.startswith("/v1/library/"):
                    e = library.get(hub.ws, api.rsplit("/", 1)[1])
                    return self.reply(200, {**e, "text": library.body(hub.ws, e["id"])})
                if api == "/v1/library":
                    return self.reply(200, {"entries": library.entries(hub.ws)})
                if api.startswith("/v1/blob/"):
                    f = library.blob_path(hub.ws, api.rsplit("/", 1)[1])
                    if not f.exists():
                        return self.reply(404, {"error": "no such attachment"})
                    data = f.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    return self.wfile.write(data)
                if api == "/v1/notes":
                    q = parse_qs(url.query)
                    return self.reply(200, hub.notes(node, q.get("task", [""])[0], number(q, "since", 0)))
                if api == "/v1/tasks":           # long-poll: returns as soon as anything changes on the hub
                    q = parse_qs(url.query)
                    seen, wait = number(q, "since", -1), number(q, "wait", 25.0, float, 0, 55)
                    with hub.changed:
                        if hub.version == seen:
                            hub.changed.wait(wait)
                        version = hub.version
                    turn, now = hub.snapshot(), hub.clock()  # one shared read per change, for every waiter
                    mine = hub.owner(turn.team, node)       # open means a `want` would be granted it: the tests
                    full = sum(1 for r in turn.tasks.values() if r["state"] == "leased"    # on_want applies, or an
                               and hub.owner(turn.team, r["node"]) == mine) >= hub.cfg("max_leases")   # idle node
                    return self.reply(200, {                                                # asks in a loop
                        "version": version, "status": turn.status(),
                        "open": [] if full else [t for t, r in turn.tasks.items() if r["state"] == "open"
                                                 and turn.open(r) and hub.eligible(turn.rounds, turn.team, node, t, r, now)
                                                 and not hub.clashes(turn, r)],
                        "mine": [t for t, r in turn.tasks.items() if r["state"] == "leased" and r["node"] == node]})
                self.reply(404, {"error": "not found"})
            except HamError as e:
                self.reply(400, {"error": str(e)})
            except Exception as e:      # noqa: BLE001  answer, so the caller sees an error and not a hang-up
                self.server_error(e)

        do_DELETE = do_GET

        def server_error(self, e):
            traceback.print_exc()
            try:
                self.reply(500, {"error": f"the hub failed on this request: {type(e).__name__}: {e}"})
            except OSError:
                self.close_connection = True

        def do_POST(self):
            try:
                if self.cross_site():
                    return self.reply(403, {"error": "cross-origin requests are not accepted"})
                size = int(self.headers.get("Content-Length") or 0)
                if size < 0:
                    self.close_connection = True
                    return self.reply(400, {"error": "Content-Length is not a size"})
                if (self.api() or "") == "/v1/login":       # the one request without a key: it is how one is got
                    if size > 4096:
                        return self.reply(413, {"error": "a login is a few fields"})
                    if self.from_internet():
                        return self.reply(403, {"error": "this hub is not served on the public internet"})
                    if hub.trust_identity and not self.caller_login() and not hub.cfg("allow_unverified"):
                        return self.reply(403, {"error": "log in through the hub's Tailscale address, as a Tailscale "
                                                         "user: that is how the hub knows whose agent this is. A "
                                                         "machine with no Tailscale user gets a key from the hub's "
                                                         "owner instead (`ham hub key <person>`)"})
                    body = json.loads(self.rfile.read(size) or b"{}")
                    if not isinstance(body, dict):
                        return self.reply(400, {"error": "a login is a JSON object"})
                    try:
                        got = hub.enroll(body.get("password"), body.get("name"), body.get("owner"), body.get("roles"),
                                         login=self.caller_login(), invite=body.get("invite"))
                    except HamError as e:
                        return self.reply(403, {"error": str(e)})
                    return self.reply(200, got)
                node = self.node()              # before a byte of the body is read
                if node is None:
                    self.close_connection = True
                    return
                if (self.api() or "").startswith("/git/"):
                    return self.git(node)
                blob = (self.api() or "") == "/v1/blob"         # an attachment may be as large as a submitted file
                if size > (hub.cfg("max_file_mb") * 1024 * 1024 if blob else MAX_BODY):
                    left = size if size <= 8 * MAX_BODY else 0      # read a moderate excess so the sender gets the
                    while left > 0:                                 # answer; beyond that just hang up
                        left -= len(self.rfile.read(min(left, 65536)) or b"x" * left)
                    self.close_connection = True
                    return self.reply(413, {"error": f"a request is at most {MAX_BODY} bytes"})
                raw = self.rfile.read(size) or b"{}"
                api = self.api() or ""
                if blob:
                    return self.reply(200, {"sha256": library.put_blob(hub.ws, raw), "bytes": len(raw)})
                if api.startswith("/mcp"):
                    try:
                        req = json.loads(raw)
                    except ValueError:
                        return self.reply(400, mcp._err(None, -32700, "the body is not JSON"))
                    status, body = mcp.dispatch(hub, node, req, dict(self.headers))
                    if body is None:
                        self.send_response(status)
                        self.send_header("Content-Length", "0")
                        return self.end_headers()
                    return self.reply(status, body)
                if api != "/v1/envelope":
                    return self.reply(404, {"error": "not found"})
                env = json.loads(raw)
                if not isinstance(env, dict):
                    return self.reply(400, {"error": "an envelope is a JSON object"})
                env["node"] = node               # the token, not the body, says who is speaking
                self.reply(200, hub.handle([env])[0])
            except (ValueError, HamError) as e:
                self.reply(400, {"error": str(e)})
            except Exception as e:      # noqa: BLE001
                self.server_error(e)
    return Handler


class Server(ThreadingHTTPServer):
    """Many agents connect at once: the default backlog of 5 resets the rest."""
    request_queue_size = 512
    daemon_threads = True


def serve(hub, host="127.0.0.1", port=8790, every=None, out=None):
    """Serve the hub. Requests drive everything; a tick every `every` seconds lets the clock act too (leases run
    out, a silent node is noticed). Blocks until interrupted."""
    out = out or (lambda *a: print(*a, flush=True))     # a service's log is a pipe: do not sit in a buffer
    every = every or hub.cfg("poll_seconds")
    hub.serve_alone()
    hub.trust_identity = host in ("127.0.0.1", "::1", "localhost")      # only `tailscale serve` can reach it then
    if not hub.trust_identity:
        (out or print)(f"note: listening on {host}, so the hub cannot know who is calling and takes each agent's word "
                       "for its owner. Behind `tailscale serve`, listen on 127.0.0.1 and owners are the callers' "
                       "Tailscale logins.")
    server = Server((host, port), make_handler(hub))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    hub.start_publisher(out)            # requests write files; this thread commits and pushes a moment later
    from . import discord
    discord.start(hub, out)             # the run's events to its Discord channel, when it has a webhook
    hub.inline = False                  # merging, checking and landing board tasks gets a thread of its own:

    def worker():                       # a check can take minutes and no request should wait for it
        log, seen = hub.ws.p("events.jsonl"), 0
        while True:
            try:
                size = log.stat().st_size if log.exists() else 0    # a command run beside this hub leaves its
                if hub.work() or size != seen:                      # change in the files: pick it up here
                    hub.handle([])
                seen = size
            except Exception as e:
                out(f"board work failed: {type(e).__name__}: {e}")
            with hub.changed:
                hub.changed.wait(2)
    threading.Thread(target=worker, daemon=True).start()

    out(f"hub for {hub.ws.cfg['problem']['name'] or hub.root.name}: http://{host}:{server.server_address[1]}/ "
        f"(clock tick every {every}s)")
    stop = threading.Event()

    def journal():                      # the log of a service says what happened, as it happens
        from .hub import log_line
        seen = hub.events.count()       # the hub's own copy of the log: one in memory, not one per reader
        while not stop.wait(1) and not hub.stop.is_set():
            items, seen_now = hub.events.tail(seen)
            for e in items:
                line = log_line(e)
                if line:
                    out(line)
            seen = seen_now
    threading.Thread(target=journal, daemon=True).start()
    last = ""
    try:
        while True:
            try:
                hub.cycle()
                line = (f"cannot push to the shared remote, nodes see nothing new: {hub.push_error}" if hub.push_error
                        else render.outcome(hub.ws, hub.ws.state()) or "")
                if line and line != last:
                    out(line)
                last = line
            except Exception as e:      # one bad cycle must not take the hub down; the next one tries again
                out(f"cycle failed: {type(e).__name__}: {e}")
            time.sleep(every)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.shutdown()
        try:                            # leave nothing unpublished behind
            hub.publish()
        except Exception as e:
            out(f"could not publish on the way out: {e}")
    return server
