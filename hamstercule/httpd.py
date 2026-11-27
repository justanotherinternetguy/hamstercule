"""The hub's HTTP front door: the same envelopes as the git bus, answered at once, plus a status page.

Standard library only. It binds to localhost by default; put it behind a private network (a tailnet, a VPN, a
reverse proxy with TLS) rather than on the open internet. Every API call needs a member's bearer token.
"""
from __future__ import annotations

import html
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import a2a, board, engine, mcp, render
from .hub import Turn
from .ws import HamError


MAX_BODY = 1_000_000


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
                                         f"The hub cannot push to the shared remote: {hub.push_error}") if x),
            "tasks": [{"id": t, "role": r["role"], "state": r["state"], "node": r.get("node"),
                       "minutes_left": max(0, (r["until"] - now) // 60) if r["state"] == "leased" else None}
                      for t, r in sorted(st.get("tasks", {}).items())],
            "members": {n: {"roles": m["roles"], "owner": m.get("owner") or n, "qualified": m.get("qualified", False),
                            "transport": m.get("transport"), "agent": m.get("agent"),
                            "last_seen_minutes": (now - seen[n]) // 60 if seen.get(n) else None,
                            **credit.get(n, {})}
                        for n, m in team["members"].items()},
            "board": board.rows(ws, board.load(ws)) if board.exists(ws) else [],
            "directions": list(ws.directions().values()), "ledger": len(ws.ledger()),
            "ideas": ws.read_jsonl(ws.p("ideas.jsonl"))[-20:],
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
        "<h2>Board</h2><table>", head(["task", "kind", "state", "title", "held by", "done by", "attempt"]),
        rows(s["board"], ["id", "kind", "state", "title", "holder", "by", "attempt"]), "</table>",
        "<h2>Round tasks in this phase</h2><table>", head(["task", "role", "state", "node", "minutes left"]),
        rows(s["tasks"], ["id", "role", "state", "node", "minutes_left"]), "</table>",
        "<h2>Members</h2><table>",
        head(["node", "owner", "roles", "qualified", "transport", "last seen (min)", "drafts", "accepted",
              "champions"]),
        rows(members, ["name", "owner", "roles", "qualified", "transport", "last_seen_minutes", "drafts", "accepted",
                       "champions"]),
        "</table><h2>Directions</h2><table>", head(["id", "status", "title", "claim", "source"]),
        rows(s["directions"], ["id", "status", "title", "claim", "source"]), "</table>",
        "<h2>Recent attempts</h2><table>", head(["round", "slot", "direction", "status", "gate score", "node"]),
        rows(reversed(s["attempts"]), ["round", "slot", "direction", "status", "gate_score", "node"]), "</table>",
        "<h2>Ideas</h2><table>", head(["id", "from", "kind", "title", "claim"]),
        rows(reversed(s["ideas"]), ["id", "node", "kind", "title", "claim"]), "</table>",
    ]
    return "".join(parts)


def make_handler(hub):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def reply(self, code, body, ctype="application/json"):
            data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def node(self):
            """The member this request speaks for, or None after answering 401."""
            auth = self.headers.get("Authorization", "")
            member, why = hub.token_member(auth[7:] if auth.startswith("Bearer ") else "")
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
            for mark in ("/v1/", "/mcp", "/.well-known/", "/a2a"):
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
            if not hub.cfg("public_status") and hub.token_member(token)[0] is None:
                return self.reply(401, "<!doctype html><title>Hamstercule</title><p>This page is for members of "
                                       "the run. Open it once as <code>…/?token=YOUR_TOKEN</code>.</p>",
                                  "text/html; charset=utf-8")
            if given:
                self.send_response(303)
                self.send_header("Set-Cookie", f"ham_token={given}; HttpOnly; SameSite=Strict; Path=/")
                self.send_header("Location", url.path or "/")
                self.send_header("Content-Length", "0")
                return self.end_headers()
            return self.reply(200, status_html(hub), "text/html; charset=utf-8")

        def base(self, mark) -> str:
            """This hub's address as the caller reached it, up to `mark` in the path: scheme, host and any prefix a
            reverse proxy mounted it under."""
            scheme = self.headers.get("X-Forwarded-Proto") or "http"
            host = self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or "localhost"
            path = urlparse(self.path).path
            return f"{scheme}://{host}{path[:path.find(mark)]}".rstrip("/")

        def cross_site(self) -> bool:
            """A browser page from somewhere else calling in. Agents send no Origin; pages always do."""
            origin = self.headers.get("Origin")
            return bool(origin) and urlparse(origin).netloc != self.headers.get("Host")

        def do_GET(self):
            url, api = urlparse(self.path), self.api()
            try:
                if api is None:
                    return self.page(url)
                if api.startswith("/.well-known/agent-card.json"):     # public by design: it says how to sign in
                    return self.reply(200, a2a.card(hub, self.base("/.well-known/")))
                if api.startswith("/mcp"):
                    self.send_response(405)             # this server answers POST only: no stream to listen to
                    self.send_header("Allow", "POST")
                    self.send_header("Content-Length", "0")
                    return self.end_headers()
                node = self.node()
                if node is None:
                    return
                if api.startswith("/a2a"):
                    q = {k: v[0] for k, v in parse_qs(url.query).items()}
                    version = self.headers.get("A2A-Version") or q.pop("A2A-Version", "")
                    return self.reply(*a2a.rest(hub, node, "GET", api[4:], q, None, version))
                if api == "/v1/status":
                    return self.reply(200, status_json(hub))
                if api == "/v1/tasks":           # long-poll: returns as soon as anything changes on the hub
                    q = parse_qs(url.query)
                    seen, wait = int(q.get("since", ["-1"])[0]), min(float(q.get("wait", ["25"])[0]), 55)
                    with hub.changed:
                        if hub.version == seen:
                            hub.changed.wait(wait)
                        version = hub.version
                    turn, now = Turn(hub), hub.clock()       # a read: nothing is saved
                    return self.reply(200, {
                        "version": version, "status": turn.status(),
                        "open": [t for f, st in turn.tables() if f.running(st) for t, r in st["tasks"].items()
                                 if r["state"] == "open" and hub.eligible(st, turn.team, node, t, r, now)],
                        "mine": [t for _, st in turn.tables() for t, r in st["tasks"].items()
                                 if r["state"] == "leased" and r["node"] == node]})
                self.reply(404, {"error": "not found"})
            except HamError as e:
                self.reply(500, {"error": str(e)})

        do_DELETE = do_GET

        def do_POST(self):
            try:
                if self.cross_site():
                    return self.reply(403, {"error": "cross-origin requests are not accepted"})
                size = int(self.headers.get("Content-Length") or 0)
                if size > MAX_BODY:
                    left = size if size <= 8 * MAX_BODY else 0      # read a moderate excess so the sender gets the
                    while left > 0:                                 # answer; beyond that just hang up
                        left -= len(self.rfile.read(min(left, 65536)) or b"x" * left)
                    self.close_connection = True
                    return self.reply(413, {"error": f"a request is at most {MAX_BODY} bytes"})
                raw = self.rfile.read(size) or b"{}"
                node = self.node()
                if node is None:
                    return
                api = self.api() or ""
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
                if api.startswith("/a2a"):
                    q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
                    version = self.headers.get("A2A-Version") or q.pop("A2A-Version", "")
                    try:
                        req = json.loads(raw)
                    except ValueError:
                        req = None
                    urlpath = urlparse(api).path
                    if urlpath.rstrip("/") == "/a2a":           # the JSON-RPC binding
                        return self.reply(*a2a.rpc(hub, node, req, version))
                    return self.reply(*a2a.rest(hub, node, "POST", urlpath[4:], q, req, version))
                if api != "/v1/envelope":
                    return self.reply(404, {"error": "not found"})
                env = json.loads(raw)
                env["node"] = node               # the token, not the body, says who is speaking
                self.reply(200, hub.handle([env], via="http")[0])
            except (ValueError, HamError) as e:
                self.reply(400, {"error": str(e)})
    return Handler


def serve(hub, host="127.0.0.1", port=8790, every=None, out=None):
    """Serve HTTP and, in the background, keep running git-bus cycles. Blocks until interrupted."""
    out = out or (lambda *a: print(*a, flush=True))     # a service's log is a pipe: do not sit in a buffer
    every = every or hub.cfg("poll_seconds")
    server = ThreadingHTTPServer((host, port), make_handler(hub))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    hub.inline = False                  # merging, checking and landing board tasks gets a thread of its own:

    def worker():                       # a check can take minutes and no request should wait for it
        while True:
            try:
                if hub.work():
                    hub.handle([])
            except Exception as e:
                out(f"board work failed: {type(e).__name__}: {e}")
            with hub.changed:
                hub.changed.wait(2)
    threading.Thread(target=worker, daemon=True).start()
    out(f"hub for {hub.ws.cfg['problem']['name'] or hub.root.name}: http://{host}:{server.server_address[1]}/ "
        f"(git bus polled every {every}s)")
    last = ""
    try:
        while True:
            try:
                v = hub.cycle()
                line = (f"cannot push to the shared remote, nodes see nothing new: {hub.push_error}" if hub.push_error
                        else render.status_text(hub.ws, hub.ws.state()).splitlines()[-1]
                        if v["status"] in ("done", "halted") else "")
                if line and line != last:
                    out(line)
                last = line
            except Exception as e:      # one bad cycle must not take the hub down; the next one tries again
                out(f"cycle failed: {type(e).__name__}: {e}")
            time.sleep(every)
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
    return server
