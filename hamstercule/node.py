"""A node: one person's agent taking part in a shared run.

A node lives in a clone of the project (with its data and builds) and keeps its own files in .ham-node/. It talks
to the hub over HTTP when it was given a hub URL, and over the git bus otherwise; either way its work reaches the
hub as pushed commits.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import drive, engine, render
from .hub import IDENT, PROTO, git, rev, task_paths
from .ws import HamError, Workspace, fingerprint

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
        self.poll = poll
        self.cfg = json.loads((self.dir / "node.json").read_text())

    def save(self):
        tmp = self.dir / "node.json.tmp"
        tmp.write_text(json.dumps(self.cfg, indent=1))
        os.replace(tmp, self.dir / "node.json")
        os.chmod(self.dir / "node.json", 0o600)

    # ---- reading the hub's state ------------------------------------------
    def sync(self):
        git(self.proj, "fetch", "-q", "--no-tags", self.cfg["remote"], "+refs/heads/ham/state:refs/ham/state",
            "+refs/heads/ham/champion:refs/ham/champion", "+refs/heads/ham/draft/*:refs/ham/draft/*", check=False)
        if rev(self.proj, "refs/ham/state") is None:
            raise HamError(f"no shared run on remote {self.cfg['remote']!r} (ham/state is missing): "
                           "has the hub run `ham hub init`, and can you fetch from the remote?")

    def state_json(self, rel, default=None):
        out = git(self.proj, "show", f"refs/ham/state:.hamstercule/{rel}", check=False)
        try:
            return json.loads(out)
        except ValueError:
            return default

    def materialise(self, dest, clean=False) -> Workspace:
        """Unpack the hub's published workspace into dest/.hamstercule and open it."""
        dest = Path(dest)
        if clean:
            shutil.rmtree(dest / ".hamstercule", ignore_errors=True)
        dest.mkdir(parents=True, exist_ok=True)
        tar = git(self.proj, "archive", "refs/ham/state", ".hamstercule", binary=True)
        subprocess.run(["tar", "-x", "-C", str(dest)], input=tar, check=True)
        return Workspace(dest)

    # ---- talking to the hub ------------------------------------------------
    def send(self, kind, body, wait=180) -> dict | None:
        """Deliver one envelope and return the hub's reply (None if it has not answered within `wait`)."""
        self.cfg["seq"] += 1
        env = {"proto": PROTO, "node": self.cfg["name"], "seq": self.cfg["seq"], "type": kind, "body": body}
        self.cfg["outbox"].append(env)
        self.save()
        return self.flush(env["seq"], wait)

    def flush(self, seq, wait=180):
        reply = None
        if self.cfg.get("hub"):
            for env in list(self.cfg["outbox"]):
                r = self.http("POST", "/v1/envelope", env)
                self.cfg["outbox"].remove(env)
                if env["seq"] == seq:
                    reply = r
            self.save()
            return reply
        posted = self.post()
        deadline, pause = time.time() + wait, self.poll or 1.0
        while True:
            if self.pump:
                self.pump()
            self.sync()
            box = self.state_json(f"outbox/{self.cfg['name']}.json", {"acked": 0, "replies": {}})
            self.cfg["outbox"] = [e for e in self.cfg["outbox"] if e["seq"] > box["acked"]]
            self.save()
            if box["acked"] >= seq:
                return box["replies"].get(str(seq), {"ok": True})
            if self.pump or time.time() > deadline:
                return None
            time.sleep(pause)
            pause = self.poll or min(pause * 1.5, 15)   # quick at first, then gentle on the remote
            if time.time() - posted > 45:               # unanswered for long: say it again (a repeat is harmless)
                posted = self.post()

    def post(self) -> float:
        """Put the outbox in this node's git mailbox: one commit, force-pushed, holding every unanswered envelope."""
        idx = self.dir / "index"
        envg = {"GIT_INDEX_FILE": str(idx), **IDENT}
        idx.unlink(missing_ok=True)
        blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=self.proj, capture_output=True,
                              input=json.dumps(self.cfg["outbox"]).encode(), check=True).stdout.decode().strip()
        git(self.proj, "update-index", "--add", "--cacheinfo", f"100644,{blob},mailbox.json", env=envg)
        commit = git(self.proj, "commit-tree", git(self.proj, "write-tree", env=envg), "-m", f"mailbox {time.time()}",
                     env=envg)
        git(self.proj, "push", "-q", "--force", self.push_remote(), f"{commit}:refs/heads/ham/node/{self.cfg['name']}")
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
            if not rel.startswith(".hamstercule/") and f.is_file():
                hashes[rel] = fingerprint(f)["sha"]
        reply = self.send("register", {"hashes": hashes, "transport": "http" if self.cfg.get("hub") else "git",
                                       "agent": os.environ.get("HAM_AGENT", "claude-code")})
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
        keep asking until there is a task, the run stops, or the time is up."""
        deadline = time.time() + wait
        while True:
            got = self.ask(n)
            left = deadline - time.time()
            if got["tasks"] or left <= 0 or got.get("status") not in ("running", None) or got.get("unqualified"):
                return got
            self.idle(left)

    def idle(self, seconds):
        """Wait for news from the hub: over HTTP a long-poll returns the moment anything changes."""
        if not self.cfg.get("hub"):
            return time.sleep(min(seconds, self.poll or 20))
        try:
            now = self.http("GET", "/v1/tasks?wait=0")
            if not now.get("open") and now.get("status") == "running":
                self.http("GET", f"/v1/tasks?since={now['version']}&wait={min(seconds, 25):.0f}")
        except HamError:
            time.sleep(min(seconds, 20))    # the hub is restarting or out of reach: try again shortly

    def ask(self, n=1) -> dict:
        reply = self.send("want", {"n": n})
        if reply is None:
            return {"tasks": [], "reason": "the hub has not answered yet (git bus); try again shortly"}
        if not reply.get("ok"):
            raise HamError(reply.get("error", "the hub refused"))
        self.sync()
        self.materialise(self.dir / "state", clean=True)
        out = []
        for lease in reply.get("leases", []):
            held = (self.cfg["leases"].get(lease["task"]) or {}).get("lease") == lease["lease"]
            self.cfg["leases"][lease["task"]] = lease
            out.append(self.prepare(lease, held))
        gone = [t for t in self.cfg["leases"] if t not in {l["task"] for l in reply.get("leases", [])}]
        for t in gone:
            self.drop(t)
        self.save()
        return {"tasks": out, "reason": reply.get("reason", ""), "status": reply.get("status"),
                "unqualified": reply.get("qualified") is False}

    def prepare(self, lease, held=False) -> dict:
        """The worktree and prompt of a lease. A lease this node already holds is left exactly as it is: an agent
        may be at work in it."""
        tid = lease["task"]
        wt = self.dir / "wt" / tid
        if rev(self.proj, lease["base"] or "none") is None:
            raise HamError(f"base commit {lease['base']} of {tid} is not on the remote yet; run `ham work next` again")
        if held and (wt / ".hamstercule" / "state.json").exists():
            ws = Workspace(wt)
        else:
            ws0 = Workspace(self.dir / "state")
            self.worktree(wt, lease["base"], ws0.cfg["round"]["link"])
            ws = self.materialise(wt)
        st = ws.state()
        task = next((t for t in engine.tasks_for(ws, st) if t.id == tid), None)
        if task is None:
            raise HamError(f"{tid} is not in the hub's current phase any more; release it with `ham work release {tid}`")
        path = ws.p("prompts", f"{tid}.md")
        if not held or not path.exists():
            for p in task.outputs.values():
                p.parent.mkdir(parents=True, exist_ok=True)
            if task.ctx.get("slot"):    # git carries no empty directories, so make the ones the prompts name
                ws.abs(task.ctx["slot"]["work"]).mkdir(parents=True, exist_ok=True)
                (ws.abs(task.ctx["slot"]["dir"]) / "evidence").mkdir(parents=True, exist_ok=True)
            ws.write_text(path, render.prompt(ws, st, task, (st["tasks"].get(tid) or {}).get("errors", [])))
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
        st = ws.state()
        task = next((t for t in engine.tasks_for(ws, st) if t.id == tid), None)
        if task is None:
            raise HamError(f"{tid} is no longer a current task; release it")
        problems = task.check(ws, st, task)
        if problems:        # the next agent to read the prompt file sees what was wrong
            ws.write_text(ws.p("prompts", f"{tid}.md"), render.prompt(ws, st, task, problems))
            return {"ok": False, "error": "output is not valid yet", "problems": problems}
        files, prefixes, code = task_paths(ws, task)
        idx = self.dir / f"index.{tid}"
        env = {"GIT_INDEX_FILE": str(idx), **IDENT}
        idx.unlink(missing_ok=True)
        git(wt, "read-tree", lease["base"], env=env)
        if code:
            git(wt, "add", "-A", "--", ".", ":(exclude).hamstercule",
                *[f":(exclude){x}" for x in ws.cfg["round"]["link"]], env=env)
        keep = [p for p in files if (wt / p).exists()] + [p.rstrip("/") for p in prefixes if (wt / p).exists()]
        slot = task.ctx.get("slot") or {}
        scratch = [f":(exclude){slot['work']}"] if task.role == "prover" else []    # bulky scratch stays here
        if keep:
            git(wt, "add", "-f", "-A", "--", *keep, *scratch, env=env)
        if scratch:         # ...except the candidate itself, wherever in the slot the prover left it
            art = ((ws.read_json(task.outputs["claim"]) or {}).get("candidate") or {}).get("artifact")
            if art and str(art).startswith(slot["dir"] + "/") and (wt / art).exists():
                git(wt, "add", "-f", "-A", "--", str(art), env=env)
        tree = git(wt, "write-tree", env=env)
        idx.unlink(missing_ok=True)
        commit = git(wt, "commit-tree", tree, "-p", lease["base"], "-m", f"{tid} by {self.cfg['name']}", env=env)
        ref = f"refs/heads/ham/sub/{self.cfg['name']}/{tid}.{lease['attempt']}"
        git(wt, "push", "-q", "--force", self.push_remote(), f"{commit}:{ref}")
        reply = self.send("submit", {"task": tid, "lease": lease["lease"], "sha": commit, "attempt": lease["attempt"]})
        if reply is None:
            return {"ok": True, "pending": True, "sha": commit}
        if reply.get("ok") or "not leased" in reply.get("error", ""):
            self.drop(tid)
            self.save()
        return {**reply, "sha": commit}

    def release(self, tid):
        lease = self.cfg["leases"].get(tid)
        if lease:
            self.send("release", {"task": tid, "lease": lease["lease"]})
        self.drop(tid)
        self.save()

    def drop(self, tid):
        self.cfg["leases"].pop(tid, None)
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
            for attempt in (1, 2):
                (agent or self.headless)(t)
                res = self.submit(t["id"])      # on invalid output it appends the problems to the prompt file
                if res.get("ok") or not res.get("problems") or attempt == 2:
                    break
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
