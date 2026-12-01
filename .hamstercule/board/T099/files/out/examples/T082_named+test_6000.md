## Code to start from

Cut from ham/main at fcfe193a by word match, not checked; line numbers are where the code was then.

`hamstercule/selfupdate.py` `Follow` :400-499 (signature)
```python
class Follow:
    """Notice ham/main moving, fetch it into HERE and try it, and say when there is a commit to restart onto.
# methods: __init__ :404, off :414, served :427, poll :440, status :474, bundle_path :481, bundle :497
```

`hamstercule/httpd.py` `make_handler.Handler.do_GET` :814-909 (signature)
```python
        def do_GET(self):
```

`hamstercule/selfupdate.py` `Follow.bundle_path` :481-495
```python
    def bundle_path(self) -> Path:
        """The file of the commit this hub runs, as a git bundle, made once (an HTTP handler can stream it)."""
        if not self.offer:
            raise HamError("this hub gives no code to executors")
        f = Path(self.hub.ws.p("local", f"code-{self.offer[:12]}.bundle"))
        with self.bundling:
            if f.exists():
                return f
            f.parent.mkdir(parents=True, exist_ok=True)
            for old in f.parent.glob("code-*.bundle"):
                old.unlink(missing_ok=True)
            tmp = f.with_name(f.name + ".tmp")
            git(self.d, "bundle", "create", str(tmp), "HEAD", timeout=300)
            os.replace(tmp, f)
        return f
```

`hamstercule/hub.py` `Hub.on_register` :1058-1067
```python
    def on_register(self, turn, node, body, now):
        frozen = self.ws.read_json(self.ws.p("frozen.json"), {})
        want = {p: f.get("sha") for p, f in frozen.items() if not p.startswith(WS + "/")}
        got = body.get("hashes") or {}
        wrong = sorted(p for p, sha in want.items() if got.get(p) != sha)
        member = turn.team["members"][node]
        member.update(qualified=not wrong, agent=body.get("agent"), family=body.get("family"),
                      hardware=hardware(body.get("hardware")))
        return {"ok": True, "qualified": not wrong, "mismatched": wrong[:20], "roles": member["roles"],
                "uuid": member.get("uuid"), "owner": member.get("owner"), "verified": member.get("verified", False)}
```

`hamstercule/hub.py` `Hub.on_want` :1069-1148 (signature)
```python
    def on_want(self, turn, node, body, now):
```

`hamstercule/hub.py` `Hub.on_beat` :1353-1391
```python
    def on_beat(self, turn, node, body, now):
        """A holder says it is still at work, optionally with a line on where it is, the files its agent has
        changed so far and a digest of that work (`progress`), whose last change `expire` goes by. A beat without
        a digest, from a node older than that, leaves the lease to the clock alone. Unpublished, so a beat costs
        no commit, unless it finds two agents changing one file or carries a summary of what the agent did since
        the last one (`activity`), which goes on the event log, at most `drive.activity_events` times a lease. The
        final measure of an agent run (`activity.measure` with `ended`) goes on it as `agent_measure` whatever the
        cap, once for each run id of the lease."""
        rec = turn.tasks.get(body.get("task"))
        if not rec or rec["state"] != "leased" or rec["node"] != node or rec["lease"] != body.get("lease"):
            return {"ok": False, "error": "no such lease any more"}
        if isinstance(body.get("load"), (int, float)) and not isinstance(body["load"], bool):
            turn.team["members"][node]["load"] = round(float(body["load"]), 2)
        live = self.live()
        old = live.get(body["task"]) if (live.get(body["task"]) or {}).get("lease") == rec["lease"] else {}
        until = min(rec["until"], now + self.cfg("beat_minutes") * 60)
        files = body.get("files") if isinstance(body.get("files"), list) else old.get("files", [])
        digest = body.get("progress")
        digest = digest[:128] if isinstance(digest, str) and digest else old.get("progress")
        live[body["task"]] = {"lease": rec["lease"], "until": until, "t": now, "node": node,
                              "note": str(body.get("note") or old.get("note") or "")[:500],
                              "files": board.norm_scope([f for f in files if isinstance(f, str)][:200], cap=200),
                              "told": old.get("told", {}), "activity": old.get("activity", 0),
                              "measured": old.get("measured", [])}
        if digest:
            same = digest == old.get("progress") and old.get("changed_at")
            live[body["task"]].update(progress=digest, changed_at=old["changed_at"] if same else now)
        act = activity(body.get("activity"))
        if act and live[body["task"]]["activity"] < self.ws.cfg["drive"]["activity_events"]:
            live[body["task"]]["activity"] += 1
            self.ws.event("agent_activity", task=body["task"], node=node, **act)
        m = (act or {}).get("measure")
        if m and m["ended"] and m["run"] not in live[body["task"]]["measured"]:    # a run's final count, once, uncapped
            live[body["task"]]["measured"] = (live[body["task"]]["measured"] + [m["run"]])[-10:]
            self.ws.event("agent_measure", task=body["task"], node=node, **m)
        if rec.get("role") == "worker" and rec.get("item"):
            self.overlap(turn, body["task"], rec, live, now)
        self.ws.write_json(self.ws.p("local", "live.json"), live)
        return {"ok": True, "until": until, "every": min(60, self.cfg("beat_minutes") * 20)}   # the status page is live
```

`hamstercule/httpd.py` `make_handler` :541-1028 (signature)
```python
def make_handler(hub):
```
