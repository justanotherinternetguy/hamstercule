"""A node: one person's agent taking part in a shared run.

A node lives in a clone of the project (with its data and builds) and keeps its own files in .ham-node/. It talks
to the hub over HTTP when it was given a hub URL, and over the git bus otherwise; either way its work reaches the
hub as pushed commits.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import board, drive, flows, messages
from .gitio import IDENT, NET, git, rev
from .hub import PROTO
from .ws import WS, HamError, Workspace, fingerprint

DIR = ".ham-node"


def find_node(start=None) -> Path:
    here = Path(start or os.getcwd()).resolve()
    for d in [here, *here.parents]:
        if (d / DIR / "node.json").exists():
            return d
    raise HamError(f"this is not a joined project (no {DIR}/node.json here or above); run `ham join` first")


class Node:
    def __init__(self, proj, pump=None, poll=None):
        self.proj = Path(proj).resolve()
        self.dir = self.proj / DIR
        self.pump = pump            # tests: a callable that runs a hub cycle in place of waiting
        self.beat_every = 300       # seconds between heartbeats of `ham work run`
        self.poll = poll
        self.cfg = json.loads((self.dir / "node.json").read_text())

    def save(self):
        tmp = self.dir / "node.json.tmp"
        tmp.write_text(json.dumps(self.cfg, indent=1))
        os.replace(tmp, self.dir / "node.json")
        os.chmod(self.dir / "node.json", 0o600)

    @contextlib.contextmanager
    def edit(self):
        """Change node.json under a lock, starting from what is on disk now. Several `ham` processes share this
        file (a dispatcher asking for work while another submits), and a sequence number must never be used
        twice: the hub would answer the second envelope with the first one's reply."""
        with open(self.dir / ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.cfg = json.loads((self.dir / "node.json").read_text())
            yield self.cfg
            self.save()

    # ---- reading the hub's state ------------------------------------------
    def sync(self):
        git(self.proj, "fetch", "-q", "--no-tags", self.cfg["remote"], "+refs/heads/ham/state:refs/ham/state",
            "+refs/heads/ham/champion:refs/ham/champion", "+refs/heads/ham/draft/*:refs/ham/draft/*",
            "+refs/heads/ham/main*:refs/ham/main*", "+refs/heads/ham/try/*:refs/ham/try/*", check=False, timeout=NET)
        if rev(self.proj, "refs/ham/state") is None:
            raise HamError(f"no shared run on remote {self.cfg['remote']!r} (ham/state is missing): "
                           "has the hub run `ham hub init`, and can you fetch from the remote?")

    def state_json(self, rel, default=None):
        out = git(self.proj, "show", f"refs/ham/state:{WS}/{rel}", check=False)
        try:
            return json.loads(out)
        except ValueError:
            return default

    def materialise(self, dest, clean=False) -> Workspace:
        """Unpack the hub's published workspace into dest/.hamstercule and open it."""
        dest = Path(dest)
        if clean:
            shutil.rmtree(dest / WS, ignore_errors=True)
        dest.mkdir(parents=True, exist_ok=True)
        tar = git(self.proj, "archive", "refs/ham/state", WS, binary=True)
        subprocess.run(["tar", "-x", "-C", str(dest)], input=tar, check=True)
        return Workspace(dest)

    # ---- talking to the hub ------------------------------------------------
    def send(self, kind, body, wait=180) -> dict | None:
        """Deliver one envelope and return the hub's reply (None if it has not answered within `wait`)."""
        with self.edit() as cfg:
            cfg["seq"] += 1
            env = {"proto": PROTO, "node": cfg["name"], "seq": cfg["seq"], "type": kind, "body": body}
            cfg["outbox"].append(env)
        return self.flush(env["seq"], wait)

    def flush(self, seq, wait=180):
        reply = None
        if self.cfg.get("hub"):
            for env in list(self.cfg["outbox"]):
                r = self.http("POST", "/v1/envelope", env)
                with self.edit() as cfg:
                    cfg["outbox"] = [e for e in cfg["outbox"] if e["seq"] != env["seq"]]
                if env["seq"] == seq:
                    reply = r
            return reply
        posted = self.mail()
        deadline, pause = time.time() + wait, self.poll or 1.0
        while True:
            if self.pump:
                self.pump()
            self.sync()
            box = self.state_json(f"outbox/{self.cfg['name']}.json", {"acked": 0, "replies": {}})
            with self.edit() as cfg:
                cfg["outbox"] = [e for e in cfg["outbox"] if e["seq"] > box["acked"]]
            if box["acked"] >= seq:
                return box["replies"].get(str(seq), {"ok": True})
            if self.pump or time.time() > deadline:
                return None
            time.sleep(pause)
            pause = self.poll or min(pause * 1.5, 15)   # quick at first, then gentle on the remote
            if time.time() - posted > 45:               # unanswered for long: say it again (a repeat is harmless)
                posted = self.mail()

    def mail(self) -> float:
        """Put the outbox in this node's git mailbox: one commit, force-pushed, holding every unanswered envelope."""
        idx = self.dir / "index"
        envg = {"GIT_INDEX_FILE": str(idx), **IDENT}
        idx.unlink(missing_ok=True)
        with self.edit() as cfg:
            outbox = json.dumps(cfg["outbox"]).encode()
        blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=self.proj, capture_output=True,
                              input=outbox, check=True).stdout.decode().strip()
        git(self.proj, "update-index", "--add", "--cacheinfo", f"100644,{blob},mailbox.json", env=envg)
        commit = git(self.proj, "commit-tree", git(self.proj, "write-tree", env=envg), "-m", f"mailbox {time.time()}",
                     env=envg)
        git(self.proj, "push", "-q", "--force", self.push_remote(), f"{commit}:refs/heads/ham/node/{self.cfg['name']}",
            timeout=NET)
        return time.time()

    def http(self, method, path, body=None, timeout=60):
        req = urllib.request.Request(self.cfg["hub"].rstrip("/") + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": f"Bearer {self.cfg.get('token', '')}",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            with e:
                raise HamError(f"hub answered {e.code}: {e.read().decode(errors='replace')[:300]}")
        except (urllib.error.URLError, OSError) as e:
            raise HamError(f"cannot reach the hub at {self.cfg['hub']}: {e}. To use the git bus instead, "
                           "run `ham join` again without --hub")

    def push_remote(self):
        return self.cfg.get("push") or self.cfg["remote"]

    # ---- joining -----------------------------------------------------------
    def register(self) -> dict:
        self.sync()
        ws = self.materialise(self.dir / "state", clean=True)
        setup = ws.cfg["team"]["setup_cmd"]
        if setup:
            p = subprocess.run(setup, shell=True, cwd=self.proj)
            if p.returncode:
                raise HamError(f"the project's setup command failed ({setup!r}); fix that, then run `ham join` again")
        frozen = ws.read_json(ws.p("frozen.json"), {})
        hashes = {}
        for rel in frozen:
            f = self.proj / rel
            if not rel.startswith(WS + "/") and f.is_file():
                hashes[rel] = fingerprint(f)["sha"]
        reply = self.send("register", {"hashes": hashes, "transport": "http" if self.cfg.get("hub") else "git",
                                       "agent": os.environ.get("HAM_AGENT", "claude-code")})
        if reply and reply.get("acked"):
            with self.edit() as cfg:        # a fresh clone of a known node: carry on after its last number
                cfg["seq"] = max(cfg["seq"], reply["acked"])
        if reply and reply.get("ok") and reply.get("qualified"):
            champ = (ws.state().get("champion") or {})
            art = champ.get("stored") or champ.get("artifact")
            if art and ws.abs(art).exists() and champ.get("score") is not None:
                mine = self.score_here(ws, art)
                reply["rescore"] = {"hub": champ["score"], "here": mine, "match": mine == champ["score"]}
        return reply

    def score_here(self, ws, artifact):
        """Score the champion with this node's evaluator and data, to catch an environment that differs."""
        from . import gate
        wt = self.dir / "wt" / "_qualify"
        self.worktree(wt, rev(self.proj, "refs/ham/champion"), ws.cfg["round"]["link"])
        try:
            local = self.materialise(wt)
            return gate.run_eval(local, artifact).get("score")
        finally:
            git(self.proj, "worktree", "remove", "--force", str(wt), check=False)

    def worktree(self, wt, base, links):
        if not Path(wt).exists():
            git(self.proj, "worktree", "add", "-q", "--detach", str(wt), base)
            for link in links:
                src, dst = self.proj / link, Path(wt) / link
                if src.exists() and not dst.exists() and not dst.is_symlink():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    os.symlink(src, dst)

    # ---- working -----------------------------------------------------------
    def next(self, n=1, wait=0) -> dict:
        """Ask for work; prepare a worktree and a locally rendered prompt for every lease held. With wait (seconds),
        ask once, then wait until the hub says something is open for this node before asking again."""
        deadline = time.time() + wait
        while True:
            got = self.ask(n)
            if got["tasks"] or got.get("status") not in ("running", None) or got.get("unqualified"):
                return got
            while True:
                left = deadline - time.time()
                if left <= 0:
                    return got
                if self.idle(left):
                    break

    def idle(self, seconds) -> bool:
        """Wait for news from the hub. True when asking again is worth it: something is open for this node, the
        run stopped, or the hub cannot say. Over HTTP a long-poll returns the moment something visible changes."""
        if not self.cfg.get("hub"):
            time.sleep(min(seconds, self.poll or 20))
            return True
        try:
            now = self.http("GET", "/v1/tasks?wait=0")
            if not now.get("open") and now.get("status") == "running":
                now = self.http("GET", f"/v1/tasks?since={now['version']}&wait={min(seconds, 25):.0f}")
            return bool(now.get("open")) or now.get("status") != "running"
        except HamError:
            time.sleep(min(seconds, 20))    # the hub is restarting or out of reach: try again shortly
            return True

    def ask(self, n=1) -> dict:
        reply = self.send("want", {"n": n})
        if reply is None:
            return {"tasks": [], "reason": "the hub has not answered yet (git bus); try again shortly"}
        if not reply.get("ok"):
            raise HamError(reply.get("error", "the hub refused"))
        leases = {l["task"]: l for l in reply.get("leases", [])}
        with self.edit() as cfg:
            before, cfg["leases"] = cfg["leases"], leases
        for t in before:
            if t not in leases:
                self.unlink(t)
        held = {t: (before.get(t) or {}).get("lease") == l["lease"] for t, l in leases.items()}
        if not all(held.values()):          # only a new lease needs the hub's state brought here
            self.sync()
            self.materialise(self.dir / "state", clean=True)
        out = [self.prepare(l, held[t]) for t, l in leases.items()]
        return {"tasks": out, "reason": reply.get("reason", ""), "status": reply.get("status"),
                "unqualified": reply.get("qualified") is False}

    def prepare(self, lease, held=False) -> dict:
        """The worktree and prompt of a lease. A lease this node already holds is left exactly as it is: an agent
        may be at work in it."""
        tid = lease["task"]
        wt = self.dir / "wt" / tid
        if rev(self.proj, lease["base"] or "none") is None:
            raise HamError(f"base commit {lease['base']} of {tid} is not on the remote yet; run `ham work next` again")
        flow = flows.get(lease.get("flow"))
        if held and (wt / WS / "state.json").exists():
            ws = Workspace(wt)
        else:
            ws0 = Workspace(self.dir / "state")
            self.worktree(wt, lease["base"], ws0.cfg["round"]["link"])
            ws = self.materialise(wt)
        st = flow.load(ws)
        task = flow.task(ws, st, tid)
        if task is None:
            raise HamError(f"{tid} is not a current task on the hub any more; release it with `ham work release {tid}`")
        path = ws.p("prompts", f"{tid}.md")
        if not held or not path.exists():
            flow.lay_out(ws, task)
            ws.write_text(path, flow.prompt(ws, st, task, (st["tasks"].get(tid) or {}).get("errors", [])))
        hint = ws.cfg["models"].get(task.role) or ws.cfg["models"].get("default") or {}
        return {"id": tid, "role": task.role, "attempt": lease["attempt"], "worktree": str(wt), "prompt_file": str(path),
                "prompt": f"Read {path} and follow it exactly.", "model": hint.get("model"), "effort": hint.get("effort"),
                "until": lease["until"]}

    def submit(self, tid) -> dict:
        """Validate locally, commit exactly what the task may write, push it, and tell the hub."""
        lease = self.cfg["leases"].get(tid)
        if not lease:
            raise HamError(f"this node holds no lease on {tid}")
        wt = self.dir / "wt" / tid
        ws = Workspace(wt)
        flow = flows.get(lease.get("flow"))
        st = flow.load(ws)
        task, rec = flow.task(ws, st, tid), st["tasks"].get(tid)
        if task is None or rec is None:
            raise HamError(f"{tid} is no longer a current task; release it")
        problems = task.check(ws, st, task)
        if problems:        # the next agent to read the prompt file sees what was wrong
            ws.write_text(ws.p("prompts", f"{tid}.md"), flow.prompt(ws, st, task, problems))
            return {"ok": False, "error": "output is not valid yet", "problems": problems}
        idx = self.dir / f"index.{tid}"
        env = {"GIT_INDEX_FILE": str(idx), **IDENT}
        idx.unlink(missing_ok=True)
        git(wt, "read-tree", lease["base"], env=env)
        if rec.get("code"):
            git(wt, "add", "-A", "--", ".", f":(exclude){WS}",
                *[f":(exclude){x}" for x in ws.cfg["round"]["link"]], env=env)
        keep = [p for p in rec.get("files", []) if (wt / p).exists()] \
            + [p.rstrip("/") for p in rec.get("prefixes", []) if (wt / p).exists()]
        scratch, also = flow.scratch(ws, task)      # bulky scratch stays here, except the candidate itself
        if keep:
            git(wt, "add", "-f", "-A", "--", *keep, *[f":(exclude){x}" for x in scratch], env=env)
        if also and (wt / also).exists():
            git(wt, "add", "-f", "-A", "--", also, env=env)
        tree = git(wt, "write-tree", env=env)
        idx.unlink(missing_ok=True)
        commit = git(wt, "commit-tree", tree, "-p", lease["base"], "-m", f"{tid} by {self.cfg['name']}", env=env)
        ref = f"refs/heads/ham/sub/{self.cfg['name']}/{tid}.{lease['attempt']}"
        git(wt, "push", "-q", "--force", self.push_remote(), f"{commit}:{ref}", timeout=NET)
        reply = self.send("submit", {"task": tid, "flow": lease.get("flow"), "lease": lease["lease"], "sha": commit,
                                     "attempt": lease["attempt"]})
        if reply is None:
            return {"ok": True, "pending": True, "sha": commit}
        if reply.get("ok") or "not leased" in reply.get("error", ""):
            self.drop(tid)
        return {**reply, "sha": commit}

    def release(self, tid):
        lease = self.cfg["leases"].get(tid)
        if lease:
            self.send("release", {"task": tid, "flow": lease.get("flow"), "lease": lease["lease"]})
        self.drop(tid)

    def drop(self, tid):
        with self.edit() as cfg:
            cfg["leases"].pop(tid, None)
        self.unlink(tid)

    def unlink(self, tid):
        git(self.proj, "worktree", "remove", "--force", str(self.dir / "wt" / tid), check=False)

    def run(self, agent=None, max_tasks=0, out=print, wait=0) -> int:
        """Unattended loop: take a task, run it with an agent, submit. Stops when the hub has had nothing for this
        node for `wait` seconds, or the run is over."""
        done = 0
        while not max_tasks or done < max_tasks:
            got = self.next(1, wait)
            if not got["tasks"]:
                out(f"nothing to do: {got['reason']}")
                break
            t = got["tasks"][0]
            out(f"{t['id']} ({t['role']}) in {t['worktree']}")
            stop = threading.Event()

            def beater():           # this process outlives its agent, so it can vouch for the machine
                while not stop.wait(self.beat_every):
                    try:
                        self.beat(t["id"])
                    except HamError:
                        pass
            if agent is None:
                self.beat(t["id"])
                threading.Thread(target=beater, daemon=True).start()
            try:
                for attempt in (1, 2):
                    (agent or self.headless)(t)
                    res = self.submit(t["id"])      # on invalid output it appends the problems to the prompt file
                    if res.get("ok") or not res.get("problems") or attempt == 2:
                        break
            finally:
                stop.set()
            if not res.get("ok"):
                out(f"  could not submit: {res.get('error')} {res.get('problems', '')}")
                self.release(t["id"])
            else:
                out("  submitted" + (" (waiting for the hub to pick it up)" if res.get("pending") else ""))
            done += 1
        return done

    def headless(self, t):
        ws = Workspace(t["worktree"])
        print("  " + drive.run_task(ws, t))

    def beat(self, tid=None, note=None, wait=20) -> dict:
        """Tell the hub this node is still at work on what it holds. The note is one line on where the work
        stands: given here, or the first lines of `.hamstercule/progress.md` in the task's worktree."""
        out = {}
        for t, lease in list(self.cfg["leases"].items()):
            if tid and t != tid:
                continue
            said = note
            if said is None:
                f = self.dir / "wt" / t / WS / "progress.md"
                said = " ".join(f.read_text().split())[:300] if f.exists() else ""
            out[t] = self.send("beat", {"task": t, "flow": lease.get("flow"), "lease": lease["lease"], "note": said}, wait)
        return out

    def watch(self, every=None, idle=600, passes=0, out=print) -> int:
        """Keep beating for every lease this node holds, until it has held none for `idle` seconds. Meant to run
        beside a dispatcher that is busy waiting for its agents: it is what lets the hub notice a dead machine in
        minutes instead of at the lease's ceiling."""
        n, empty_since = 0, None
        while not passes or n < passes:
            self.cfg = json.loads((self.dir / "node.json").read_text())      # other processes take and drop leases
            n += 1
            if self.cfg["leases"]:
                empty_since = None
                replies = self.beat()
                gone = [t for t, r in replies.items() if r is not None and not r.get("ok")]
                every = every or next((r["every"] for r in replies.values() if r and r.get("every")), 300)
                out(f"beat for {', '.join(replies)}" + (f"; no longer held: {', '.join(gone)}" if gone else ""))
            else:
                empty_since = empty_since or time.time()
                if time.time() - empty_since >= idle:
                    break
            if passes and n >= passes:
                break
            time.sleep(min(every or 300, 60) if not self.cfg["leases"] else every or 300)
        return n

    def message(self, to, text) -> dict:
        """Leave a note on a board task, or for an owner, the maintainers or the team."""
        return self.send("message", {"to": to, "text": text})

    def inbox(self, peek=False) -> list:
        """What others have written since this node last looked, in the threads that concern its owner."""
        self.sync()
        ws = self.materialise(self.dir / "state", clean=True)
        team = ws.team() or {"members": {}}
        owner = (team["members"].get(self.cfg["name"]) or {}).get("owner") or self.cfg["name"]
        kin = {n for n, m in team["members"].items() if (m.get("owner") or n) == owner} | {self.cfg["name"]}
        threads = messages.mine(ws, board.load(ws) if board.exists(ws) else None, team, self.cfg["name"])
        path = self.dir / "inbox.json"
        cursor = json.loads(path.read_text()) if path.exists() else {}
        new = messages.unread(ws, threads, cursor, skip=kin)
        if not peek:
            path.write_text(json.dumps({**cursor, **messages.seen(ws, threads)}))
        return new

    def question(self, tid, question) -> dict:
        """Hand a board task back with a question only a person can answer."""
        lease = self.cfg["leases"].get(tid)
        if not lease:
            raise HamError(f"this node holds no lease on {tid}")
        reply = self.send("ask", {"task": tid, "lease": lease["lease"], "question": question})
        if reply is None or reply.get("ok"):
            self.drop(tid)
        return reply

    def post(self, title, body="", kind="do", check=None, deps=()) -> dict:
        return self.send("post", {"title": title, "body": body, "kind": kind, "check": check, "deps": list(deps)})

    def idea(self, title, claim, why="", kind="direction", evidence="") -> dict:
        return self.send("idea", {"title": title, "claim": claim, "why": why, "kind": kind, "evidence": evidence})


def join(proj, name, remote="origin", hub="", token="", push="", pump=None) -> tuple[Node, dict]:
    proj = Path(proj).resolve()
    if rev(proj, "HEAD") is None and git(proj, "rev-parse", "--git-dir", check=False) == "":
        raise HamError(f"{proj} is not a git repository; clone the project first")
    d = proj / DIR
    d.mkdir(exist_ok=True)
    exclude = Path(git(proj, "rev-parse", "--git-common-dir"))
    exclude = (exclude if exclude.is_absolute() else proj / exclude) / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    if DIR not in (exclude.read_text() if exclude.exists() else ""):
        with open(exclude, "a") as f:
            f.write(f"\n{DIR}/\n")
    old = json.loads((d / "node.json").read_text()) if (d / "node.json").exists() else {}
    cfg = {"name": name, "remote": remote, "push": push, "hub": hub, "token": token,
           "seq": old.get("seq", 0), "outbox": [], "leases": old.get("leases", {})}
    (d / "node.json").write_text(json.dumps(cfg, indent=1))
    node = Node(proj, pump=pump)
    if hub:
        try:
            node.http("GET", "/v1/status", timeout=8)
        except HamError as e:
            node.cfg["hub"] = ""        # the hub is out of reach from here: fall back to the git bus
            node.cfg["hub_unreachable"] = str(e)
    node.save()
    return node, node.register()
