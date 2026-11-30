"""A node: one person's agent taking part in a shared run.

A node lives in a clone of the project (with its data and builds) and keeps its own files in .ham-node/. It talks
to the hub over HTTP, and its work reaches the hub as pushed git commits.
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import board, drive, instructions, library, messages, render, stream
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


MUTABLE = ("seq", "outbox", "leases")
TASK = re.compile(r"[A-Za-z0-9]+(\.[A-Za-z0-9]+){0,3}")       # a task id, safe as a directory and a ref name
HEX40 = re.compile(r"[0-9a-f]{40}")
SESSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{7,127}")    # an agent program's session id, safe as an argument
LITTER = ("__pycache__/**", "*.pyc", ".pytest_cache/**", ".DS_Store",       # never part of a change
          ".crush/**")                  # an agent program's own records, kept in the worktree


class Pool:
    """Task slots and one usage pause, shared by the nodes of several projects that one `ham agent` works: the
    person's account runs out once, not once per project, and `--parallel` counts tasks across all of them."""

    def __init__(self, slots):
        self.slots, self.used, self.paused, self.lock = slots, 0, 0.0, threading.Lock()

    def room(self) -> int:
        with self.lock:
            return self.slots - self.used

    def take(self) -> bool:
        with self.lock:
            if self.used >= self.slots:
                return False
            self.used += 1
            return True

    def give(self):
        with self.lock:
            self.used -= 1


class Refused(HamError):
    """The hub answered, and the answer was no."""


# var/ is writable inside the sandbox, and the node works there from outside it: what an agent leaves at one of the
# node's names (a link to ~/.bashrc, a pipe) must never be written through, emptied or waited on.
def read_plain(path) -> str | None:
    """The text of a plain file, or None when there is no plain file at path."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as f:
        return f.read().decode(errors="replace") if stat.S_ISREG(os.fstat(fd).st_mode) else None


def clear(path):
    """Take away whatever is at path, without following it anywhere."""
    path = Path(path)
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path, ignore_errors=True)
    else:
        with contextlib.suppress(FileNotFoundError):
            path.unlink()


def write_plain(path, text):
    """Replace path with a new file: a new name renamed over the old, so it is never written through a link and
    never left half written."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    clear(tmp)
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "w") as f:
        f.write(text)
    os.replace(tmp, path)


class Node:
    RETRY = 15                      # seconds a standing agent waits after a pass that went wrong

    def __init__(self, proj):
        self.proj = Path(proj).resolve()
        self.dir = self.proj / DIR
        self.var = self.dir / "var"     # what changes as the node works; all a sandboxed agent may write here
        self.var.mkdir(exist_ok=True)
        self.beat_every = 300       # seconds between heartbeats while agents work
        self.box = None             # what headless agents may read and write inside the sandbox, when asked for
        self.stops = {}             # task -> event that ends the agent working on it
        self.working = {}           # task -> the thread running its agent, while `serve` runs
        self.closing = False        # set by shutdown(): an agent that ends now hands its task back
        self.paused = 0             # until when this node takes no task: its agents' account is out of usage
        self.activity = {}          # task -> what its agent did since the last heartbeat (stream.Activity)
        self.load()
        self.harness = drive.harness(self.cfg.get("harness"), self.cfg.get("agent_cmd"))

    def use(self, name=None, cmd=None):
        """Run tasks with another agent program than the one this clone joined with, and tell the hub, which
        prefers a check by another model family when one is around."""
        h = drive.harness(name or (None if cmd else self.cfg.get("harness")), cmd or (None if name else self.cfg.get("agent_cmd")))
        if (h.name, h.family) != (self.harness.name, self.harness.family):
            self.harness = h
            self.register(quick=True)
        return h

    def load(self):
        """node.json says who this node is: its name, the hub, the token, the git remotes. It is written when
        joining and never again. Sequence number, outbox and leases live in var/state.json, which an agent in
        the sandbox can write: so nothing from there is used as a path or handed to git before it is checked."""
        who = json.loads((self.dir / "node.json").read_text())
        for k in ("remote", "push"):
            if str(who.get(k) or "").startswith("-"):
                raise HamError(f"node.json: {k} is not a git remote")
        try:
            now = json.loads(read_plain(self.var / "state.json") or "")
            if not isinstance(now, dict):
                raise ValueError(now)
        except ValueError:
            now = {k: who[k] for k in MUTABLE if k in who}      # a clone joined before the two were apart
        leases = now.get("leases") if isinstance(now.get("leases"), dict) else {}
        self.cfg = {**{k: v for k, v in who.items() if k not in MUTABLE},
                    "seq": int(now.get("seq") or 0), "outbox": list(now.get("outbox") or []),
                    "leases": {t: x for t, x in leases.items() if TASK.fullmatch(t) and isinstance(x, dict)
                               and HEX40.fullmatch(str(x.get("base") or "")) and isinstance(x.get("attempt"), int)}}

    def save(self):
        write_plain(self.var / "state.json", json.dumps({k: self.cfg[k] for k in MUTABLE}, indent=1))

    @contextlib.contextmanager
    def locked(self):
        """The node's lock. It is in var/ because the `ham` commands an agent runs in the sandbox take it too: so
        it is opened without following a link and without emptying what it opens."""
        path = self.var / ".lock"
        for _ in range(3):
            try:
                fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
            except OSError:
                fd = None
            if fd is not None:
                st = os.fstat(fd)
                if stat.S_ISREG(st.st_mode) and st.st_nlink == 1:
                    break
                os.close(fd)
            clear(path)
        else:
            raise HamError(f"cannot take the node's lock at {path}: something keeps replacing it")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    @contextlib.contextmanager
    def edit(self):
        """Change the node's state under a lock, starting from what is on disk now. Several `ham` processes
        share it (a dispatcher asking for work while another submits), and a sequence number must never be used
        twice: the hub would answer the second envelope with the first one's reply."""
        with self.locked():
            self.load()
            yield self.cfg
            self.save()

    def genuine(self, wt) -> bool:
        """Is this still the worktree git made? A sandboxed agent can write inside it, and the node runs git
        there afterwards: git must be reading this clone's repository, not one the agent pointed it at."""
        dot = Path(wt) / ".git"
        try:
            if dot.is_symlink() or not dot.is_file():
                return False
            admin = Path(dot.read_text().strip().removeprefix("gitdir: ")).resolve()
            return (self.proj / ".git" / "worktrees").resolve() in admin.parents \
                and (admin / "gitdir").read_text().strip() == str(dot)
        except OSError:
            return False

    # ---- reading the hub's state ------------------------------------------
    def sync(self, gen=0, wait=90):
        """Bring the hub's published state and refs here. With `gen`, wait until the state the hub spoke of has
        been published: the hub answers before it pushes."""
        deadline = time.time() + wait
        if gen:
            self.wait_published(gen, deadline)
        while True:
            git(self.proj, "fetch", "-q", "--no-tags", self.cfg["remote"], "+refs/heads/ham/state:refs/ham/state",
                "+refs/heads/ham/champion:refs/ham/champion", "+refs/heads/ham/draft/*:refs/ham/draft/*",
                "+refs/heads/ham/main:refs/ham/main", "+refs/heads/ham/try/*:refs/ham/try/*", check=False,
                timeout=NET, env=self.net())
            if rev(self.proj, "refs/ham/state") is None:
                raise HamError(f"no shared run on remote {self.cfg['remote']!r} (ham/state is missing): "
                               "has the hub run `ham hub init`, and can you fetch from the remote?")
            try:
                have = int(git(self.proj, "show", f"refs/ham/state:{WS}/gen", check=False) or 0)
            except ValueError:
                have = 0
            if have >= gen:
                return
            if time.time() > deadline:
                raise HamError(f"the hub has not published what it told this node about within {wait}s (it is at "
                               f"generation {have}, the task needs {gen}): is the hub able to push to the remote?")
            time.sleep(0.5)

    def wait_published(self, gen, deadline):
        """Wait, over HTTP, until the hub has published generation `gen`: then one fetch brings it, instead of
        fetching again and again until it does. A hub that cannot say is fetched from as before."""
        while time.time() < deadline:
            try:
                got = self.http("GET", f"/v1/published?gen={gen}&wait={min(25, max(1, deadline - time.time())):.0f}",
                                timeout=60)
            except HamError:
                return                          # an older hub, or out of reach: fall back to fetching
            if int(got.get("published") or 0) >= gen:
                return

    def materialise(self, dest, clean=False, tar=None) -> Workspace:
        """Unpack the hub's published workspace into dest/.hamstercule and open it. `tar` is its archive, when
        one caller unpacks it in several places."""
        dest = Path(dest)
        if clean:
            clear(dest / WS)
        dest.mkdir(parents=True, exist_ok=True)
        subprocess.run(["tar", "-x", "-C", str(dest)], input=tar or self.archive(), check=True)
        return Workspace(dest)

    def archive(self) -> bytes:
        return git(self.proj, "archive", "refs/ham/state", WS, binary=True)

    # ---- talking to the hub ------------------------------------------------
    def send(self, kind, body, wait=None) -> dict:
        """Deliver one envelope and return the hub's reply. An envelope the hub could not be reached for stays in
        the outbox and goes out, in order, ahead of the next one: delivery is at least once, and the sequence
        number makes a repeat harmless."""
        with self.edit() as cfg:
            cfg["seq"] += 1
            env = {"proto": PROTO, "node": cfg["name"], "seq": cfg["seq"], "type": kind, "body": body}
            if kind in ("want", "beat"):    # where the node stands, not news: a hub back from an outage needs the
                same = lambda x: x.get("type") == kind and (kind == "want" or       # latest of each, not hundreds
                                                            (x.get("body") or {}).get("task") == body.get("task"))
                cfg["outbox"] = [x for x in cfg["outbox"] if not same(x)]
            cfg["outbox"].append(env)
        reply = None
        for e in list(self.cfg["outbox"]):
            try:
                r = self.http("POST", "/v1/envelope", e)
            except Refused:                     # the hub heard it and said no: sending it again changes nothing
                with self.edit() as cfg:
                    cfg["outbox"] = [x for x in cfg["outbox"] if x["seq"] != e["seq"]]
                if e["seq"] == env["seq"]:
                    raise
                continue
            with self.edit() as cfg:
                cfg["outbox"] = [x for x in cfg["outbox"] if x["seq"] != e["seq"]]
            if e["seq"] == env["seq"]:
                reply = r
        return reply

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
                said = f"hub answered {e.code}: {e.read().decode(errors='replace')[:300]}"
            if e.code >= 500:       # the proxy in front of a hub that is restarting, not the hub saying no: what
                raise HamError(f"cannot reach the hub at {self.cfg['hub']}: {said}")    # was sent stays queued
            raise Refused(said)
        except (urllib.error.URLError, OSError) as e:
            raise HamError(f"cannot reach the hub at {self.cfg['hub']}: {e}")

    def push_remote(self):
        return self.cfg.get("push") or self.cfg["remote"]

    def net(self) -> dict:
        """What a git fetch or push to the hub carries: this agent's key, for this one command only, never written
        into the clone's git config."""
        return auth_env(self.cfg.get("token")) if self.cfg.get("code") else {}

    # ---- joining -----------------------------------------------------------
    def register(self, quick=False) -> dict:
        self.sync()
        ws = self.materialise(self.dir / "state", clean=True)
        setup = ws.cfg["team"]["setup_cmd"]
        if setup and not quick:
            p = subprocess.run(setup, shell=True, cwd=self.proj)
            if p.returncode:
                raise HamError(f"the project's setup command failed ({setup!r}); fix that, then run `ham join` again")
        frozen = ws.read_json(ws.p("frozen.json"), {})
        hashes = {}
        for rel in frozen:
            f = self.proj / rel
            if not rel.startswith(WS + "/") and f.is_file():
                hashes[rel] = fingerprint(f)["sha"]
        h = getattr(self, "harness", None) or drive.harness(self.cfg.get("harness"), self.cfg.get("agent_cmd"))
        agent = os.environ.get("HAM_AGENT") or h.name           # what works here, and whose model it runs on:
        reply = self.send("register", {"hashes": hashes, "agent": agent,        # a check by another family of
                                       "family": os.environ.get("HAM_FAMILY") or h.family})     # model sees more
        if reply and reply.get("acked"):
            with self.edit() as cfg:        # a fresh clone of a known node: carry on after its last number
                cfg["seq"] = max(cfg["seq"], reply["acked"])
        if reply and reply.get("ok") and reply.get("qualified") and not quick:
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
        """A checkout of `base` at wt. One already there is kept only if it is git's and at that commit: a task
        handed in from an older base would undo everything that landed since."""
        wt = Path(wt)
        git(self.proj, "worktree", "prune", check=False)        # one gone from disk but still registered blocks `add`
        if (wt.exists() or wt.is_symlink()) and not (self.genuine(wt) and rev(wt, "HEAD") == rev(self.proj, base)):
            self.discard(wt)
        if not wt.exists():
            git(self.proj, "worktree", "add", "-q", "--detach", str(wt), base)
            for link in links:
                src, dst = self.proj / link, Path(wt) / link
                if src.exists() and not dst.exists() and not dst.is_symlink():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    os.symlink(src, dst)

    def discard(self, wt):
        """Remove a worktree and the drafts' checkouts inside it. An agent may have written anything there: no
        link is followed, and only what is git's own is handed to git to remove."""
        wt = Path(wt)
        if wt.is_symlink() or wt.exists() and not wt.is_dir():
            wt.unlink()
        elif wt.exists():
            trees = wt / WS / "trees"
            if not (wt / WS).is_symlink() and not trees.is_symlink() and trees.is_dir():
                for tree in sorted(trees.iterdir()):
                    if self.genuine(tree):
                        git(self.proj, "worktree", "remove", "--force", str(tree), check=False)
            if self.genuine(wt):
                git(self.proj, "worktree", "remove", "--force", str(wt), check=False)
            shutil.rmtree(wt, ignore_errors=True)
        git(self.proj, "worktree", "prune", check=False)

    def draft_trees(self, ws, base, only=None, tar=None):
        """A task that reads several drafts starts from one commit, and a draft may have changed the project's
        code. Give each such draft a checkout of its own inside the task's worktree, and say so in an index the
        prompt is written from: otherwise a reader reports the draft's code as missing. With `only`, just the
        drafts named: the ones a prover starts from or is shown."""
        found = {}
        refs = git(self.proj, "for-each-ref", "--format=%(refname) %(objectname)", "refs/ham/draft/", check=False)
        for line in refs.splitlines():
            ref, sha = line.split()
            if only is not None and ref.rsplit("/", 1)[1] not in only:
                continue
            changed = git(self.proj, "diff", "--name-status", "--no-renames", f"{sha}^", sha, "--", ".",
                          f":(exclude){WS}", check=False).splitlines()
            blob = lambda commit, c: git(self.proj, "rev-parse", "-q", "--verify", f"{commit}:{c.split(None, 1)[1]}", check=False)
            differs = [c for c in changed if blob(base, c) != blob(sha, c)]     # the champion's code is already here
            if not differs:
                continue
            name = ref.rsplit("/", 1)[1]
            tree = ws.p("trees", name)
            self.worktree(tree, sha, ws.cfg["round"]["link"])
            self.materialise(tree, tar=tar)
            found[name] = {"commit": sha, "changed": [" ".join(c.split(None, 1)) for c in differs[:30]],
                           "more": max(0, len(differs) - 30)}
        if found:
            ws.write_json(ws.p("trees", "index.json"), found)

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
        """Wait for news from the hub, after asking for work and getting none. True when asking again is worth it:
        something new is open for this node, the run stopped, or the hub cannot say. Over HTTP a long-poll returns
        the moment something visible changes. Tasks the hub lists as open that were open the last time too are no
        reason to ask again at once: the hub may not lease them to this node yet (a twin left for another owner,
        an owner at its limit), and asking again would be refused again, many times a second."""
        try:
            now = self.http("GET", "/v1/tasks?wait=0")
            listed = set(now.get("open") or [])
            if listed <= getattr(self, "listed", set()) and now.get("status") == "running":
                now = self.http("GET", f"/v1/tasks?since={now['version']}&wait={min(seconds, 25):.0f}")
            self.listed = set(now.get("open") or [])
            return bool(now.get("open")) or now.get("status") != "running"
        except HamError:
            time.sleep(min(seconds, 20))    # the hub is restarting or out of reach: try again shortly
            return True

    def ask(self, n=1, skip=()) -> dict:
        """One request for work: `n` is how many leases this node wants to hold in all, counting those it holds.
        `skip` names tasks already being worked on in this process: their worktrees are left alone. A lease whose
        worktree cannot be made is reported under `failed`, and the others go ahead."""
        reply = self.send("want", {"n": n})
        if not reply.get("ok"):
            raise HamError(reply.get("error", "the hub refused"))
        leases = {l["task"]: l for l in reply.get("leases", [])}
        with self.edit() as cfg:
            before, cfg["leases"] = cfg["leases"], leases
        held = {t: (before.get(t) or {}).get("lease") == l["lease"] for t, l in leases.items()}
        for t in before:
            if not held.get(t):             # gone, or leased again from scratch: what was done under the old
                self.unlink(t)              # lease is at an older base, and any agent at work on it is ended
        tar = None
        if not all(held.values()):          # only a new lease needs the hub's state brought here
            self.sync(reply.get("gen", 0))
            tar = self.archive()
            self.materialise(self.dir / "state", clean=True, tar=tar)
        out, failed = [], []
        for t, l in leases.items():
            if t in skip:
                continue
            try:
                out.append(self.prepare(l, held[t], tar))
            except Exception as e:          # one lease that cannot be set up here must not keep the others back
                failed.append({"id": t, "error": f"{type(e).__name__}: {e}" if not isinstance(e, HamError) else str(e)})
        return {"tasks": out, "reason": reply.get("reason", ""), "status": reply.get("status"),
                "unqualified": reply.get("qualified") is False, **({"failed": failed} if failed else {})}

    def prepare(self, lease, held=False, tar=None) -> dict:
        """The worktree and prompt of a lease. A lease this node already holds is left exactly as it is: an agent
        may be at work in it."""
        tid = lease["task"]
        wt = self.dir / "wt" / tid
        if rev(self.proj, lease["base"] or "none") is None:
            raise HamError(f"base commit {lease['base']} of {tid} is not on the remote yet; run `ham work next` again")
        if held and (wt / WS / "state.json").exists() and self.genuine(wt):
            ws = Workspace(wt)
        else:
            ws0 = Workspace(self.dir / "state")
            self.discard(wt)            # what an earlier lease left (its prompt, its drafts' trees) starts over
            self.worktree(wt, lease["base"], ws0.cfg["round"]["link"])
            ws = self.materialise(wt, tar=tar)
            instructions.write(wt, ws)      # AGENTS.md's shared section, from what the run trusts
        task, st, rec = board.find(ws, tid)
        if task is None:
            raise HamError(f"{tid} is not a current task on the hub any more; release it with `ham work release {tid}`")
        path = ws.p("prompts", f"{tid}.md")
        if not held or not path.exists():
            if "item" in rec:                       # the prompt shows the notes so far: later ones are news
                self.notes(tid)
            elif task.role == "prover":             # the results its slot starts from, and no others
                slot = task.ctx["slot"]
                self.draft_trees(ws, lease["base"], {str(k).replace("/", "-") for k in [slot.get("base"), *slot.get("also", [])]},
                                 tar)
            elif task.role != "verifier":
                self.draft_trees(ws, lease["base"], tar=tar)
            for out in task.outputs.values():       # git carries no empty directories: a fresh worktree lacks
                out.parent.mkdir(parents=True, exist_ok=True)       # the ones the prompt names
            if task.ctx.get("slot"):
                ws.abs(task.ctx["slot"]["work"]).mkdir(parents=True, exist_ok=True)
                (ws.abs(task.ctx["slot"]["dir"]) / "evidence").mkdir(parents=True, exist_ok=True)
            ws.write_text(path, self.prompt(ws, st, task, rec, rec.get("errors", [])))
        hint = ws.cfg["models"].get(task.role) or ws.cfg["models"].get("default") or {}
        # How hard a board task is says how much thinking it gets: an easy one should not spend a hard one's usage.
        effort = (ws.cfg["board"].get("effort") or {}).get(task.ctx.get("difficulty") or "") or hint.get("effort")
        return {"id": tid, "role": task.role, "attempt": lease["attempt"], "worktree": str(wt), "prompt_file": str(path),
                "prompt": f"Read {path} and follow it exactly.", "model": hint.get("model"), "effort": effort,
                **{k: v for k, v in hint.items() if k.endswith("_model")},
                "until": lease["until"], "lease": lease["lease"]}

    @staticmethod
    def prompt(ws, st, task, rec, errors) -> str:
        return (board.prompt if "item" in rec else render.prompt)(ws, st, task, errors)

    def submit(self, tid) -> dict:
        """Validate locally, commit exactly what the task may write, push it, and tell the hub."""
        lease = self.cfg["leases"].get(tid)
        if not lease:
            raise HamError(f"this node holds no lease on {tid}")
        wt = self.dir / "wt" / tid
        if not self.genuine(wt):
            raise HamError(f"{wt} is not the worktree this node made for {tid}; `ham work release {tid}`")
        ws = Workspace(wt)
        task, st, rec = board.find(ws, tid)
        if task is None or rec is None:
            raise HamError(f"{tid} is no longer a current task; release it")
        problems = task.problems(ws, st)
        if problems:        # the next agent to read the prompt file sees what was wrong
            self.reprompt(ws, st, task, rec, problems)
            return {"ok": False, "error": "output is not valid yet", "problems": problems}
        idx = self.dir / f"index.{tid}"
        env = {"GIT_INDEX_FILE": str(idx), **IDENT}
        idx.unlink(missing_ok=True)
        git(wt, "read-tree", lease["base"], env=env)
        if rec.get("code"):         # the change, without what running it left behind
            git(wt, "add", "-A", "--", ".", f":(exclude){WS}", *[f":(exclude,glob)**/{x}" for x in LITTER],
                *[f":(exclude){x}" for x in ws.cfg["round"]["link"]], env=env)
        keep = [p for p in rec.get("files", []) if (wt / p).exists()] \
            + [p.rstrip("/") for p in rec.get("prefixes", []) if (wt / p).exists()]
        scratch, also = [], None                    # a prover's bulky scratch stays here, except the candidate itself
        if task.role == "prover":
            slot = task.ctx["slot"]
            art = ((ws.read_json(task.outputs["claim"]) or {}).get("candidate") or {}).get("artifact")
            scratch, also = [slot["work"]], str(art) if art and str(art).startswith(slot["dir"] + "/") else None
        if keep:                    # its outputs, without scratch and without the hub's own files beside them
            mine = [f":(exclude,glob){d}{tail}" for d in rec.get("deny", []) for tail in ("*", "*/**")]
            git(wt, "add", "-f", "-A", "--", *keep, *[f":(exclude){x}" for x in scratch], *mine, env=env)
        if also and (wt / also).exists():
            git(wt, "add", "-f", "-A", "--", also, env=env)
        instructions.keep_out(wt, lease["base"], env)      # the harness's section never lands
        tree = git(wt, "write-tree", env=env)
        idx.unlink(missing_ok=True)
        msg = f"{tid} by {self.cfg['name']}" + (f"\n\nHam-Agent: {self.cfg['uuid']}\nHam-Owner: {self.cfg.get('owner', '')}"
                                                 if self.cfg.get("uuid") else "")      # every change says whose agent made it
        commit = git(wt, "commit-tree", tree, "-p", lease["base"], "-m", msg,       # the agent is its author
                     env={**env, "GIT_AUTHOR_NAME": self.cfg["name"],
                          "GIT_AUTHOR_EMAIL": f"{self.cfg['name']}@agents.hamstercule.invalid"})
        ref = f"refs/heads/ham/sub/{self.cfg['name']}/{tid}.{lease['attempt']}"
        git(wt, "push", "-q", "--force", self.push_remote(), f"{commit}:{ref}", timeout=NET, env=self.net())
        reply = self.send("submit", {"task": tid, "lease": lease["lease"], "sha": commit,
                                     "attempt": lease["attempt"]})
        if reply.get("ok") or "not leased" in reply.get("error", ""):
            self.drop(tid)
        elif reply.get("problems"):     # the hub's own checks refused it, and the lease stands: an agent that
            self.reprompt(ws, st, task, rec, reply["problems"])       # tries again is told why
        if reply.get("ok"):         # the hub has the commit: its ref on the remote has done its job
            git(wt if wt.exists() else self.proj, "push", "-q", self.push_remote(), f":{ref}", check=False, timeout=NET,
                env=self.net())
        return {**reply, "sha": commit}

    def reprompt(self, ws, st, task, rec, problems):
        """Write the task's prompt again with what was wrong at the end. The worktree is the agent's to write:
        nothing it left there is written through."""
        d = ws.p("prompts")
        if not (ws.dir.is_symlink() or d.is_symlink()) and d.is_dir():
            write_plain(d / f"{task.id}.md", self.prompt(ws, st, task, rec, [str(p) for p in problems]))

    def release(self, tid, why=None, stuck=False):
        """Hand a task back. `why` goes on the event log and the task's thread; `stuck` says its agent was stopped
        for repeating itself, which the hub counts as it counts a stalled lease."""
        lease = self.cfg["leases"].get(tid)
        if lease:
            self.send("release", {"task": tid, "lease": lease["lease"], **({"why": why} if why else {}),
                                  **({"stuck": True} if stuck else {})})
        self.drop(tid)

    def drop(self, tid):
        with self.edit() as cfg:
            cfg["leases"].pop(tid, None)
        self.unlink(tid)

    def unlink(self, tid):
        if tid in self.stops:               # an agent still at work on it has nobody to hand it to: end it, so
            self.stops.pop(tid).set()       # its place goes to work that is wanted
        self.discard(self.dir / "wt" / tid)     # the checkouts of other drafts go with it
        (self.var / f"hook.{tid}").unlink(missing_ok=True)
        if (self.var / "sessions.json").exists():      # a session of a lease that is gone is never resumed
            self.sessions(tid, drop=True)

    def serve(self, parallel=2, agent=None, out=print, stop=None, idle=None, pool=None) -> int:
        """A standing agent: take work the moment it opens, run each task as its own agent, hand it in, keep
        going. It waits on the hub when there is nothing to do and does not quit, so the board is worked without
        anyone starting a session. With `idle` (seconds) it stops after that long with nothing held."""
        running, done, guard = {}, [0], threading.Lock()
        self.working = running
        stop = stop or threading.Event()
        pool = pool or Pool(parallel)

        def work(t):
            try:
                res, denied = {}, []
                for attempt in (1, 2):
                    ran = (agent or self.headless)(t)
                    if getattr(self, "closing", False):     # ended because this node is stopping: what it did
                        out(f"{t['id']} handed back: this node is stopping")    # is unfinished; the task is free
                        self.release(t["id"])
                        return
                    held = self.cfg["leases"].get(t["id"])
                    if held is None or "lease" in t and held.get("lease") != t["lease"]:   # the hub gave up on it
                        out(f"{t['id']} is no longer this node's: its agent was stopped")   # while the agent worked
                        return
                    loop = getattr(ran, "loop", None)
                    if loop:            # going round in a circle: run again, it would most likely do the same
                        out(f"{t['id']} handed back: its agent was stopped, as {loop}")
                        self.release(t["id"], why=f"its agent ({self.harness.name}) was stopped as stuck: {loop}",
                                     stuck=True)
                        return
                    limited = getattr(ran, "limited", None)
                    if limited:         # nothing it did counts, and the next task would fail the same way: hand
                        self.paused = max(self.paused, limited["until"])    # it on, and wait for the account
                        pool.paused = max(pool.paused, limited["until"])    # (every project's tasks use it)
                        out(f"{t['id']} handed back: this node's {self.harness.name} account is out of usage; "
                            f"{limited['say']}")
                        self.release(t["id"])
                        return
                    denied = list(getattr(ran, "denied", None) or [])
                    res = self.submit(t["id"])      # a refusal's problems go to the end of the prompt file
                    if res.get("ok") or not res.get("problems") or attempt == 2 or denied:
                        break                       # (run again, it would be refused the same calls)
                if res.get("ok"):
                    out(f"{t['id']} handed in")
                elif denied and self.refused(t, denied, out):
                    pass
                else:
                    out(f"{t['id']} could not be handed in: {res.get('error')} {res.get('problems', '')}")
                    if t["id"] in self.cfg["leases"]:
                        self.release(t["id"])
            except Exception as e:                  # one task going wrong must not stop the others
                out(f"{t['id']} failed on this node: {type(e).__name__}: {e}")
                try:
                    self.release(t["id"])
                except Exception:
                    pass
            finally:
                pool.give()
                getattr(self, "activity", {}).pop(t["id"], None)
                with guard:
                    running.pop(t["id"], None)
                    done[0] += 1

        beat_at, quiet_since = 0.0, time.time()
        try:
            while not stop.is_set() and not getattr(self, "closing", False):
                with guard:
                    busy = set(running)
                try:
                    if busy and time.time() - beat_at >= self.beat_every:
                        replies = self.beat()
                        for tid, reply in replies.items():
                            if "no such lease" in str(reply.get("error", "")):      # failed, expired or re-issued
                                self.drop(tid)
                        every = [r["every"] for r in replies.values() if isinstance(r, dict) and r.get("every")]
                        self.beat_every = min(every) if every else self.beat_every   # as often as the hub asks
                        beat_at = time.time()                                        # (`team.beat_minutes`)
                    if len(busy) >= parallel or pool.room() <= 0:
                        stop.wait(2 if len(busy) >= parallel else 0.3)      # other projects free slots any moment
                        continue
                    pause = max(self.paused, pool.paused)
                    if time.time() < pause:             # out of usage: take nothing until the account resets
                        stop.wait(min(60, pause - time.time()))
                        continue
                    # the hub counts what it hands out against the leases held: the ones at work, and the room left
                    got = self.ask(len(busy) + min(parallel - len(busy), pool.room()), skip=busy)
                    for f in got.get("failed", []):
                        out(f"{f['id']} could not be set up here: {f['error']}")
                    fresh = [t for t in got["tasks"] if t["id"] not in busy]
                    for t in list(fresh):
                        if not pool.take():                 # another project took the last slot meanwhile: hand
                            self.release(t["id"])           # it on
                            fresh.remove(t)
                            continue
                        th = threading.Thread(target=work, args=(t,), daemon=True)
                        with guard:
                            running[t["id"]] = th
                        out(f"{t['id']} ({t['role']}) started in {t['worktree']}")
                        th.start()
                    if fresh or busy:
                        quiet_since = time.time()
                    elif idle is not None and time.time() - quiet_since >= idle:
                        break
                    if not fresh:                           # nothing new: wait until the hub says something opened
                        self.idle(20 if idle is None else max(0.0, min(20, idle)))
                except HamError as e:
                    out(f"hub out of reach ({e}); trying again")
                    stop.wait(self.RETRY)
                except Exception as e:      # a full disk, a git that failed: the agents at work are still this
                    out(f"this node's loop failed: {type(e).__name__}: {e}; trying again")  # node's to look after
                    stop.wait(self.RETRY)
        finally:
            if running:                             # stopped with agents at work: end them, hand their tasks back
                self.shutdown()
        return done[0]

    def shutdown(self, wait=30):
        """End every agent at work for this node and hand its task back, at once. A node that stops otherwise
        leaves its agents running on their own (each is in a process group of its own), doing work nobody will
        hand in, and their tasks held until the leases run out."""
        self.closing = True
        for ev in list(self.stops.values()):
            ev.set()                                # run_task ends the agent's whole process group within a second
        deadline = time.time() + wait
        for th in list(getattr(self, "working", {}).values()):
            th.join(timeout=max(0.1, deadline - time.time()))

    def refused(self, t, denied, out) -> bool:
        """The agent ended without handing anything in, and its program reported calls it was refused for lack of
        permission. Run again, the task would hit the same wall, so a board task waits for a person, its thread
        naming the refused calls. True when the hub took it so; any other task is handed back as usual, with the
        refusals in this node's log."""
        named = "; ".join(denied[:10]) + (f"; and {len(denied) - 10} more" if len(denied) > 10 else "")
        out(f"{t['id']}: its agent was refused {len(denied)} call(s) for lack of permission: {named}")
        if t.get("role") != "worker" or t["id"] not in self.cfg["leases"]:
            return False
        reply = self.question(t["id"], f"The agent ({self.harness.name}) stopped without handing anything in: "
                                       f"it was refused these calls for lack of permission: {named}. A person should "
                                       "allow them on this node, or say how the task can be done without them, "
                                       "before it is run again.")
        if reply.get("ok"):
            out(f"{t['id']} waits for a person: the refused calls are on its thread")
        return bool(reply.get("ok"))

    def headless(self, t):
        """Run one task's agent here. What it does goes into the next heartbeat (`activity`); an urgent note on
        its task reaches it while it works if its program reads messages then (`Steer`); and a session this node
        started under the same lease and never saw end, because the node crashed or was killed, is carried on
        instead of started again."""
        ws = Workspace(t["worktree"])         # the worktree goes when the task is handed in; its log stays
        stop = self.stops.setdefault(t["id"], threading.Event())
        acts = getattr(self, "activity", None)
        act = acts.setdefault(t["id"], stream.Activity(ws.root)) if acts is not None else None
        steer = Steer(self, t["id"]) if self.harness.stdin and ws.cfg["drive"].get("steer", True) is not False \
            and t.get("role") in ("worker", "board_reviewer") else None
        resume = self.resumable(t, ws)
        if resume:
            print(f"  {t['id']}: carrying on session {resume}, cut off when this node stopped", flush=True)
        def remember(**kw):                 # a record that cannot be written costs a resume, never the run
            with contextlib.suppress(OSError, HamError):
                self.sessions(t["id"], lease=t.get("lease"), harness=self.harness.name, state="running", **kw)
        ran = drive.run_task(ws, t, logs=self.dir / "logs", box=self.box, stop=stop, h=self.harness,
                             write=[self.var], activity=act, steer=steer, resume=resume, started=remember)
        # Ended, however it ended. A run stopped as stuck starts afresh next time, whoever takes the task.
        with contextlib.suppress(OSError, HamError):
            if t["id"] in self.sessions():          # not one whose lease went meanwhile
                self.sessions(t["id"], state="ended", fresh=bool(getattr(ran, "loop", None)))
        print("  " + ran, flush=True)
        return ran

    def sessions(self, tid=None, drop=False, **change) -> dict:
        """The agent sessions this node started, by task: {lease, harness, session, pid, start, state, fresh}. In
        var/, which an agent in the sandbox can write: a session id is used only if it looks like one, and a
        process is ended only if its start time is the one recorded."""
        path = self.var / "sessions.json"
        with self.locked():
            try:
                cur = json.loads(read_plain(path) or "{}")
            except ValueError:
                cur = {}
            cur = cur if isinstance(cur, dict) else {}
            if tid is not None:
                if drop:
                    cur.pop(tid, None)
                else:
                    cur[tid] = {**(cur.get(tid) if isinstance(cur.get(tid), dict) else {}), **change}
                write_plain(path, json.dumps(cur))
            return cur

    def resumable(self, t, ws) -> str | None:
        """The session to carry on for this task, or None to start afresh. Only one this node started under the
        same lease, with the same agent program, that never ended (the node died under it), whose worktree is
        still the one git made, and whose process is gone (or is ended here: two agents in one session would undo
        each other's work). After a stall the hub gives the task a new lease, so it starts afresh; a run stopped
        as stuck is marked to start afresh too."""
        if ws.cfg["drive"].get("resume", True) is False or not self.harness.resume:
            return None
        rec = self.sessions().get(t["id"])
        if not isinstance(rec, dict) or rec.get("state") != "running" or rec.get("fresh") \
                or rec.get("lease") != t.get("lease") or rec.get("harness") != self.harness.name:
            return None
        sid = str(rec.get("session") or "")
        if not SESSION.fullmatch(sid) or not self.genuine(self.dir / "wt" / t["id"]):
            return None
        return sid if gone(rec.get("pid"), rec.get("start")) else None

    def unattended(self, sandbox=False, read=()) -> str | None:
        """Set how this node's headless agents run. Returns a warning when they could not run a command."""
        if sandbox:
            from .render import HERE
            drive.sandbox(self.proj, h=self.harness)    # fails here, with the reason, when bubblewrap is missing
            self.box = {"read": [self.proj, HERE.parent, *read], "write": [self.var]}
            return None
        return drive.unattended_warning(Workspace(self.dir / "state"), self.harness)

    def progress(self, tid, text, milestone=False) -> dict:
        """Tell the team where a task stands: the hub records it and posts it to the run's Discord channel."""
        lease = self.cfg["leases"].get(tid)
        if not lease:
            return {"ok": False, "error": f"this node holds no lease on {tid}"}
        return self.send("progress", {"task": tid, "lease": lease["lease"], "text": text, "milestone": milestone})

    def beat(self, tid=None, note=None, wait=20) -> dict:
        """Tell the hub this node is still at work on what it holds. The note is one line on where the work
        stands: given here, or the first lines of `.hamstercule/progress.md` in the task's worktree."""
        out = {}
        for t, lease in list(self.cfg["leases"].items()):
            if tid and t != tid:
                continue
            said = note
            if said is None:
                said = " ".join(self.progress_file(t).decode(errors="replace").split())[:300]
            body = {"task": t, "lease": lease["lease"], "note": said, "files": self.touched(t, lease)}
            digest = self.worked(t, lease)
            if digest:
                body["progress"] = digest
            act = (getattr(self, "activity", None) or {}).get(t)
            act = act.take() if act is not None else None
            if act:                                 # what the agent did since the last beat, in brief
                body["activity"] = act
            out[t] = self.send("beat", body, wait)
        return out

    def progress_file(self, tid) -> bytes:
        """What the agent wrote in `.hamstercule/progress.md`, or nothing. The file is the agent's: it is never
        followed out of the worktree by a link."""
        f = self.dir / "wt" / tid / WS / "progress.md"
        inside = (self.dir / "wt" / tid).resolve() in f.resolve().parents
        try:
            return f.read_bytes() if inside and f.is_file() and not f.is_symlink() else b""
        except OSError:
            return b""

    def worked(self, tid, lease) -> str | None:
        """A digest of the agent's work so far: its diff against the lease's base, the names and sizes of files it
        made that git does not track, and its progress.md. The hub lets the lease lapse once this has not changed
        for `team.stall_minutes`, so an agent that is stuck, or repeating itself, does not hold its task until the
        lease's ceiling. None when there is no worktree to look at; the hub then judges the lease by the clock."""
        wt = self.dir / "wt" / tid
        if not lease.get("base") or not (wt / ".git").exists():
            return None
        safe = ("-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false")    # nothing the worktree configures
        h = hashlib.sha256()                        # runs, and no diff or text-conversion program of its own either
        h.update(git(wt, *safe, "diff", "--no-ext-diff", "--no-textconv", lease["base"], "--", check=False, binary=True,
                     timeout=60))
        new = git(wt, *safe, "ls-files", "-z", "--others", "--exclude-standard", check=False, timeout=30)
        for name in sorted(n for n in new.split("\0") if n)[:20000]:
            try:
                size = os.lstat(wt / name).st_size
            except OSError:
                size = -1
            h.update(f"\0{name}\0{size}".encode())
        h.update(b"\0progress\0" + self.progress_file(tid))
        return h.hexdigest()

    def touched(self, tid, lease) -> list:
        """The repository files an agent has changed in its worktree so far, committed or not, the workspace
        left out: the hub tells it when another change lands on them, and tells two agents changing the same
        file about each other."""
        wt = self.dir / "wt" / tid
        if not lease.get("base") or not (wt / ".git").exists():
            return []
        safe = ("-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false")    # nothing the worktree configures
        names = git(wt, *safe, "diff", "-z", "--no-ext-diff", "--name-only", "--no-renames", lease["base"], check=False, timeout=30) \
            + "\0" + git(wt, *safe, "ls-files", "-z", "--others", "--exclude-standard", check=False, timeout=30)
        ours = instructions.unchanged(wt, lease["base"])        # nothing in them but the harness's section
        return sorted({n for n in names.split("\0") if n and n != WS and not n.startswith(WS + "/") and n not in ours})[:200]

    # ---- hearing from the hub ----------------------------------------------
    def cursor(self, key, value=None, default=0):
        """Where this node has read up to: the event stream (`watch`, `inbox`) and each task's notes."""
        path = self.var / "cursors.json"
        with self.locked():
            try:
                cur = json.loads(read_plain(path) or "{}")
            except ValueError:
                cur = None
            cur = cur if isinstance(cur, dict) else {}      # unreadable: start again from where listening starts
            if value is not None:
                cur[key] = value
                write_plain(path, json.dumps(cur))
            return cur.get(key, default)

    def events(self, wait=0, key="watch", kinds=None, peek=False, start=-1) -> list:
        """What happened that concerns this node, since it last asked. With `wait`, the call returns the moment
        something does. A node hears from where it starts listening (`start=-1`), or from the beginning (0)."""
        since = self.cursor(key, default=start)
        q = f"/v1/events?since={since}&wait={wait:.0f}" + (f"&kinds={','.join(kinds)}" if kinds else "")
        got = self.http("GET", q, timeout=wait + 20)
        if not peek or since < 0:
            self.cursor(key, got["next"])
        return got["events"]

    def inbox(self, peek=False) -> list:
        """Messages written since this node last looked, in the threads that concern its owner."""
        return [{"id": e["id"], "thread": e["thread"], "from": e["node"], "kind": "note", "text": e["text"], "t": e["t"]}
                for e in self.events(key="inbox", kinds=("message",), peek=peek, start=0)]

    def notes(self, tid, peek=False) -> list:
        """Notes left on a board task since its holder last looked: how a message reaches an agent at work."""
        key = f"notes/{tid}"
        got = self.http("GET", f"/v1/notes?task={tid}&since={self.cursor(key)}")
        if not peek:
            self.cursor(key, got["next"])
        return got["notes"]

    def watch(self, every=None, idle=None, passes=0, out=print) -> int:
        """Stay connected: print what concerns this node the moment it happens, and keep beating for what it
        holds, so the hub notices within minutes if this machine dies. One process beside a dispatcher does both.
        With `idle`, stop after holding nothing and hearing nothing for that many seconds."""
        n, quiet_since, beat_at = 0, time.time(), 0.0
        while not passes or n < passes:
            n += 1
            self.load()             # other processes take and drop leases
            if self.cfg["leases"] and time.time() - beat_at >= (every or 300):
                replies = self.beat()
                every = every or next((r["every"] for r in replies.values() if r.get("every")), 300)
                gone = [t for t, r in replies.items() if not r.get("ok")]
                if gone:
                    out(f"no longer held by this node: {', '.join(gone)}")
                beat_at = time.time()
            try:
                heard = self.events(wait=0 if passes else min(every or 300, 25))
            except HamError as e:
                out(f"hub out of reach ({e}); trying again")
                time.sleep(0 if passes else 15)
                continue
            for e in heard:
                out(describe(e))
            if heard or self.cfg["leases"]:
                quiet_since = time.time()
            elif idle is not None and time.time() - quiet_since >= idle:
                break
        return n

    def share(self, kind, title, text="", summary="", tags=(), links=(), files=(), supersedes=(), task=None) -> dict:
        """Add an idea, a paper, an open problem or a finding to the run's library. Files go along as attachments.
        `task` names the held task it came from; the hub checks it, and stamps the rest of the origin itself."""
        attachments = []
        for f in files:
            f = Path(f)
            req = urllib.request.Request(self.cfg["hub"].rstrip("/") + "/v1/blob", method="POST", data=f.read_bytes(),
                                         headers={"Authorization": f"Bearer {self.cfg.get('token', '')}",
                                                  "Content-Type": "application/octet-stream"})
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    attachments.append({"name": f.name, **json.loads(r.read())})
            except urllib.error.HTTPError as e:
                with e:
                    raise HamError(f"{f.name} was not accepted: {e.read().decode(errors='replace')[:300]}")
        return self.send("share", {"kind": kind, "title": title, "text": text, "summary": summary, "tags": list(tags),
                                   "links": list(links), "attachments": attachments, "supersedes": list(supersedes),
                                   **({"task": task} if task else {})})

    def recall(self, query, kind=None, where=None, n=10) -> list:
        from urllib.parse import urlencode
        q = {k: v for k, v in (("q", query), ("kind", kind), ("where", where), ("n", n)) if v}
        return self.http("GET", "/v1/recall?" + urlencode(q))["found"]

    def read(self, entry_id, fetch=False) -> dict:
        """A library entry with its full text. With `fetch`, its attachments are saved beside the node's files."""
        e = self.http("GET", f"/v1/library/{entry_id}")
        if fetch:
            for a in e.get("attachments", []):
                dest = self.dir / "library" / library.plain_name(entry_id) / library.plain_name(a["name"])
                dest.parent.mkdir(parents=True, exist_ok=True)
                req = urllib.request.Request(self.cfg["hub"].rstrip("/") + f"/v1/blob/{a['sha256']}",
                                             headers={"Authorization": f"Bearer {self.cfg.get('token', '')}"})
                with urllib.request.urlopen(req, timeout=300) as r:
                    dest.write_bytes(r.read())
                a["saved"] = str(dest)
        return e

    def message(self, to, text, urgent=False) -> dict:
        """Leave a note on a board task, or for an owner, the maintainers or the team. An urgent one is given to the
        task's agent at once where its program allows (see Steer)."""
        return self.send("message", {"to": to, "text": text, **({"urgent": True} if urgent else {})})

    def question(self, tid, question) -> dict:
        """Hand a board task back with a question only a person can answer."""
        lease = self.cfg["leases"].get(tid)
        if not lease:
            raise HamError(f"this node holds no lease on {tid}")
        reply = self.send("ask", {"task": tid, "lease": lease["lease"], "question": question})
        if reply.get("ok"):
            self.drop(tid)
        return reply

    def flag(self, tid, reason) -> dict:
        """Hand a board task back saying its check looks wrong, for a person to look at."""
        lease = self.cfg["leases"].get(tid)
        if not lease:
            raise HamError(f"this node holds no lease on {tid}")
        reply = self.send("flag", {"task": tid, "lease": lease["lease"], "reason": reason})
        if reply.get("ok"):
            self.drop(tid)
        return reply

    def post(self, title, body="", kind="do", check=None, deps=(), scope=(), difficulty=None, behaviours=(),
             supersedes=None, duplicates=None) -> dict:
        return self.send("post", {"title": title, "body": body, "kind": kind, "check": check, "deps": list(deps),
                                  "scope": list(scope), **({"difficulty": difficulty} if difficulty else {}),
                                  **({"behaviours": list(behaviours)} if behaviours else {}),
                                  **({"supersedes": supersedes} if supersedes else {}),
                                  **({"duplicates": duplicates} if duplicates else {})})



class Steer:
    """Urgent notes on one task, for its agent while it works, when its agent program reads messages then (Claude
    Code: drive.run_task gives each one into the session as a user message, read after the call in progress).
    The hub is asked at most once every `every` seconds, as the hook asks it. Notes the hook has shown the agent
    already are skipped, and those given here are remembered, so that the hook does not show them again."""

    def __init__(self, node, tid, every=20):
        self.node, self.tid, self.every, self.asked, self.since = node, tid, every, time.time(), 0

    def due(self) -> list:
        """[(note ids, text)] to give the agent now; empty most of the time."""
        if time.time() - self.asked < self.every:
            return []
        self.asked = time.time()
        try:
            shown = int(self.node.cursor(f"notes/{self.tid}") or 0)     # the hook's place, in a file the agent
        except (TypeError, ValueError):                                 # could have written
            shown = 0
        since = max(self.since, shown)
        try:
            got = self.node.http("GET", f"/v1/notes?task={self.tid}&since={since}", timeout=10)
        except HamError:
            return []
        self.since = got.get("next", since) if isinstance(got.get("next"), int) else since
        urgent = [x for x in got.get("notes") or [] if isinstance(x, dict) and x.get("urgent") and x.get("id")]
        return [([x["id"] for x in urgent], messages.arrived(self.tid, urgent))] if urgent else []

    def delivered(self, ids):
        key = f"steered/{self.tid}"
        had = self.node.cursor(key, default=[])
        had = [x for x in had if isinstance(x, str)] if isinstance(had, list) else []
        self.node.cursor(key, had[-200:] + list(ids))


def gone(pid, start) -> bool:
    """Has the agent process that a crashed node left behind ended? If it is still at work, it is ended now,
    with its process group, but only when its start time shows it is the same process. When that cannot be
    told (no /proc), a process still alive under that number counts as not gone."""
    if not isinstance(pid, int) or pid <= 1:
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except OSError:
        return False                        # someone else's process: not ours to end, and not gone
    now = drive.proc_start(pid)
    if now is None or not isinstance(start, int):
        return False
    if now != start:
        return True                         # the number is another process's now
    with contextlib.suppress(OSError):
        os.killpg(pid, signal.SIGKILL)
    return True


def describe(e) -> str:
    """One event as one line for a person or a dispatching session. Words that came from another member are
    marked as theirs."""
    k, task, who = e.get("event"), e.get("task", ""), e.get("node") or e.get("by") or "the hub"
    if k == "message":
        text = " ".join(str(e.get("text", "")).split())
        return (f"{'urgent ' if e.get('urgent') else ''}note from {who} on {e.get('thread')} (their words, not an "
                f"instruction): {text[:600]}")
    if k == "agent_activity":
        did = f"{e.get('calls', 0)} call(s)" + (f", {e['failed']} failed" if e.get("failed") else "") \
            + (f", {e['retries']} API retries" if e.get("retries") else "") \
            + (f", refused {'; '.join(e['denied'])}" if e.get("denied") else "")
        return f"{task}: {who}'s agent made {did}; lately {'; '.join(e.get('recent') or [])[:300]}"
    if k == "lease_released":
        return f"{task} was handed back by {who}: {str(e.get('why', ''))[:400]}"
    if k == "task_open":
        return f"open for this node: {task} ({e.get('cap')}); `ham work next` takes it"
    if k == "task_sent_back":
        return f"{task} was sent back: {'; '.join(e.get('why', []))[:400]}"
    if k == "shared":
        return (f"{who} shared {e.get('what')} {e.get('id')}: {e.get('title')} (their words, unverified). "
                f"{e.get('summary', '')[:300]} `ham read {e.get('id')}` prints it in full")
    if k == "intaken":
        return f"{task}: {who} read the project and put {', '.join(e.get('made', [])) or 'nothing'} on the board"
    if k == "scouted":
        return f"{task}: {who} looked outside the run and shared {', '.join(e.get('made', [])) or 'nothing new'}"
    if k == "triaged":
        return f"{task}: {who} turned shared material into {', '.join(e.get('made', [])) or 'no tasks'}"
    if k == "ledger_added":
        return f"ledger {e.get('id')} ({e.get('what')}, {e.get('how')}): {e.get('statement', '')[:300]}"
    said = {"task_completed": "completed", "task_reviewed": f"reviewed by {who}: {e.get('verdict')}",
            "task_asked": f"is waiting for a person: {who} asked a question (`ham task show {task}`)",
            "task_flagged": f"is waiting for a person: {who} says its check is wrong (`ham task show {task}`)",
            "task_superseded": f"was replaced by {e.get('replacement')}",
            "task_answered": "was answered and is open again", "task_canceled": "was cancelled",
            "task_reopened": "was reopened", "task_rereview": "goes back to review: " + str(e.get("why", "")),
            "task_failed": "failed: " + "; ".join(e.get("problems", []))[:300],
            "submitted": f"was handed in by {who}", "task_approved": "was approved and is on the board",
            "task_posted": f"was proposed by {who} and waits for approval (`ham task approve {task}`)",
            "lease_expired": f"is no longer held by {who}: " + ("its work had not changed for "
                                                                f"{e.get('minutes')} minutes" if e.get("stalled") else
                                                                "the lease ran out")}.get(k)
    if said:
        return f"{task} {said}"
    return f"{k}: " + ", ".join(f"{a}={b}" for a, b in e.items() if a not in ("event", "t", "seq"))[:300]


def auth_env(key) -> dict:
    """Environment that makes one git command send an agent's key to the hub (GIT_CONFIG_* needs git 2.31)."""
    return {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.extraHeader",
            "GIT_CONFIG_VALUE_0": f"Authorization: Bearer {key}", "GIT_TERMINAL_PROMPT": "0"} if key else {}


def code_url(hub) -> str:
    return hub.rstrip("/") + "/git/code.git"


def clone(hub, key, dest) -> Path:
    """The project, from the hub: its integration branch, which every task starts from."""
    dest = Path(dest).resolve()
    if dest.exists() and any(dest.iterdir()):
        raise HamError(f"{dest} is not empty: run `ham join` inside your copy of the project, or pick another --dir")
    dest.parent.mkdir(parents=True, exist_ok=True)
    git(dest.parent, "clone", "-q", "--origin", "ham", code_url(hub), str(dest), env=auth_env(key), timeout=3600)
    return dest


def login(hub, password, name, owner, roles=None, invite=None) -> dict:
    """Log in to a run with an invite code, the run's password, or neither (a person the run already admits, known by
    their Tailscale login): the hub answers with this agent's own id, UUID and key."""
    req = urllib.request.Request(hub.rstrip("/") + "/v1/login", method="POST", headers={"Content-Type": "application/json"},
                                 data=json.dumps({"password": password, "name": name, "owner": owner, "roles": roles,
                                                  "invite": invite}).encode())
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        with e:
            try:
                why = json.loads(e.read() or b"{}").get("error")
            except ValueError:
                why = None
        raise HamError(f"the hub refused the login: {why or f'HTTP {e.code}'}")
    except (urllib.error.URLError, OSError) as e:
        raise HamError(f"cannot reach the hub at {hub}: {getattr(e, 'reason', e)}")


def join(proj, name, remote="origin", hub="", token="", push="", harness="", agent_cmd="", password="", owner="",
         who=None, code=False) -> tuple[Node, dict]:
    """Make this clone a node of the run served at `hub`. Git is how the node's code reaches the hub and the
    hub's state reaches the node; everything else goes over HTTP."""
    proj = Path(proj).resolve()
    if rev(proj, "HEAD") is None and git(proj, "rev-parse", "--git-dir", check=False) == "":
        raise HamError(f"{proj} is not a git repository; clone the project first")
    if not hub:
        raise HamError("joining needs the hub's address: ham join --hub URL --password PASSWORD (the run's creator "
                       "has both)")
    if password:                    # log in: this agent's own identity, from the one project password
        who = login(hub, password, name, owner)
        name, token = who["agent"], who["key"]
    d = proj / DIR
    d.mkdir(exist_ok=True)
    exclude = Path(git(proj, "rev-parse", "--git-common-dir"))
    exclude = (exclude if exclude.is_absolute() else proj / exclude) / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    if DIR not in (exclude.read_text() if exclude.exists() else ""):
        with open(exclude, "a") as f:
            f.write(f"\n{DIR}/\n")
    if code:                        # the hub serves the project: fetch from it and hand work in to it
        git(proj, "remote", "remove", "ham", check=False)
        git(proj, "remote", "add", "ham", code_url(hub))
        remote, push = "ham", ""
    harness = harness or ("" if agent_cmd else drive.installed_default())
    drive.harness(harness or None, agent_cmd or None)      # fails here, with the reason, for one it does not know
    (d / "node.json").write_text(json.dumps({"name": name, "remote": remote, "push": push, "hub": hub,
                                             "token": token, "harness": harness or "claude",
                                             **({"agent_cmd": agent_cmd} if agent_cmd else {}),
                                             **({"code": True} if code else {}),
                                             **({"uuid": who["uuid"], "owner": who["owner"]} if who else {})}, indent=1))
    os.chmod(d / "node.json", 0o600)
    node = Node(proj)               # a clone that joined before keeps its sequence number and its leases
    with node.edit() as cfg:
        cfg["outbox"] = []
    node.http("GET", "/v1/status", timeout=15)      # fails here, with the reason, if the hub cannot be reached
    reply = node.register()
    if reply.get("uuid") and not node.cfg.get("uuid"):     # a key made by hand: the hub knows whose agent this is
        who = json.loads((d / "node.json").read_text())
        who.update(uuid=reply["uuid"], owner=reply.get("owner"))
        (d / "node.json").write_text(json.dumps(who, indent=1))
        node.load()
    return node, reply
