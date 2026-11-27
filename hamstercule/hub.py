"""The hub: the single authority of a shared run.

One hub process owns the workspace. Nodes (people's agents) ask it for tasks, do the work in their own git
worktrees, and push commits. The hub leases tasks, validates what comes back against a per-task path allow-list,
copies the outputs into the workspace, runs the gate, and publishes the state. It never runs a model.

Refs on the shared remote, all under refs/heads/ham/ so branch rules can protect them:
  ham/state                 hub only: the workspace (.hamstercule/), one commit per change
  ham/champion              hub only: the champion's code, without workspace files
  ham/draft/<R>-<P>         hub only: the validated submission of a prover, for verifiers to start from
  ham/node/<name>           that node: its mailbox, a single commit of pending envelopes (git bus)
  ham/sub/<name>/<task>.<n> that node: a submission, commits on top of the lease's base
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import secrets
import subprocess
import threading
import time
from pathlib import Path

from . import engine
from .ws import HamError, Workspace

PROTO = 2    # 2: refs under ham/, workspace published as .hamstercule/
STATE, CHAMPION = "refs/heads/ham/state", "refs/heads/ham/champion"
UNPUBLISHED = ("local", "wt", "logs", "sub", ".lock")
MEMBER_ROLES = ("plan", "prove", "verify", "review")
ROLE_OF = {"planner": "plan", "prover": "prove", "verifier": "verify", "panel": "verify", "ledger_verifier": "verify",
           "reviewer": "review", "summarizer": "review", "auditor": "review", "advisor": "review",
           "comparator": "review", "writer": "review", "final_auditor": "review"}
IDENT = {"GIT_AUTHOR_NAME": "ham", "GIT_AUTHOR_EMAIL": "ham@localhost",
         "GIT_COMMITTER_NAME": "ham", "GIT_COMMITTER_EMAIL": "ham@localhost"}


def git(cwd, *args, check=True, env=None, binary=False):
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, env={**os.environ, **(env or {})})
    if check and p.returncode:
        raise HamError(f"git {' '.join(args[:3])} failed: {p.stderr.decode(errors='replace').strip()[-400:]}")
    return p.stdout if binary else p.stdout.decode(errors="replace").strip()


def rev(cwd, name):
    return git(cwd, "rev-parse", "-q", "--verify", f"{name}^{{commit}}", check=False) or None


def strip_workspace(cwd, sha, parent, message, index) -> str:
    """A commit with sha's tree minus .hamstercule/: code and workspace state never share a commit."""
    env = {"GIT_INDEX_FILE": str(index), **IDENT}
    Path(index).unlink(missing_ok=True)
    git(cwd, "read-tree", sha, env=env)
    git(cwd, "rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", ".hamstercule", env=env)
    tree = git(cwd, "write-tree", env=env)
    if parent and git(cwd, "rev-parse", f"{parent}^{{tree}}") == tree:
        return parent
    return git(cwd, "commit-tree", tree, *(["-p", parent] if parent else []), "-m", message, env=env)


def task_paths(ws, t) -> tuple[set, list, bool]:
    """What a task may write: exact files, directory prefixes, and whether it may change code."""
    files = {ws.rel(p) for p in t.outputs.values()}
    prefixes, code = [], False
    R = ws.rel(engine.rdir(ws, int(t.id[1:4]))) if t.id.startswith("R") else None
    slot = (t.ctx.get("slot") or {}).get("dir")
    if t.role == "prover":
        prefixes, code = [slot + "/"], True
    elif t.role == "verifier":
        prefixes = [f"{slot}/verify.{t.id}/"]
    elif t.role == "panel":
        prefixes = [f"{R}/panel/"]
    elif t.role == "ledger_verifier":
        prefixes = [f"{R}/audit/scratch.{t.id}/"]
    return files, prefixes, code


class Hub:
    def __init__(self, root):
        self.ws = Workspace(root)
        self.root = self.ws.root
        self.version = 0
        self.changed = threading.Condition()
        self.clock = lambda: int(time.time())   # the only clock that decides lease expiry; tests replace it
        self.pushed, self.push_error = None, ""
        if self.ws.team() is None:
            raise HamError("this workspace has no team: run `ham hub init` first")
        if self.ws.legacy:
            raise HamError("this shared run was started before the rename to .hamstercule/ and ham/ refs: finish it "
                           "with the release that started it, or start a new shared run")

    # ---- roster and secrets ------------------------------------------------
    def team(self) -> dict:
        return self.ws.team()

    def save_team(self, team):
        self.ws.write_json(self.ws.p("team.json"), team)

    def cfg(self, key):
        return self.ws.cfg["team"][key]

    def invite(self, name, roles, maintainer=False, remote=None) -> str:
        if not name.replace("-", "").isalnum():
            raise HamError("a node name is letters, digits and dashes")
        bad = [r for r in roles if r not in MEMBER_ROLES]
        if bad:
            raise HamError(f"unknown role(s) {', '.join(bad)}; roles are {', '.join(MEMBER_ROLES)}")
        with self.ws.lock():
            team = self.team()
            team["members"][name] = {**team["members"].get(name, {}), "roles": sorted(roles),
                                     "maintainer": maintainer, "remote": remote,
                                     "qualified": team["members"].get(name, {}).get("qualified", False)}
            self.save_team(team)
            token = secrets.token_urlsafe(24)
            tokens = self.ws.read_json(self.ws.p("local", "tokens.json"), {})
            tokens = {h: n for h, n in tokens.items() if n != name}
            tokens[hashlib.sha256(token.encode()).hexdigest()] = name
            self.ws.write_json(self.ws.p("local", "tokens.json"), tokens)
            os.chmod(self.ws.p("local", "tokens.json"), 0o600)
        return token

    def node_for_token(self, token):
        tokens = self.ws.read_json(self.ws.p("local", "tokens.json"), {})
        return tokens.get(hashlib.sha256((token or "").encode()).hexdigest())

    # ---- policy ------------------------------------------------------------
    def authors(self, st, tid, t=None) -> set:
        """Nodes whose own work this task would be judging."""
        tasks = st["tasks"]
        parts = tid.split(".")
        if parts[1] == "verify":
            return {tasks.get(f"{parts[0]}.prove.{parts[2]}", {}).get("node")} - {None}
        if parts[1] == "lverify":
            out = {tasks.get(f"{parts[0]}.audit", {}).get("node")}
            for e in engine.audit_entries(self.ws, st["round"])[int(parts[2][1:]) - 1: int(parts[2][1:])]:
                for src in e.get("sources", []):
                    slot = str(src).split("/")[-1].split(":")[0]
                    out.add(tasks.get(f"{parts[0]}.prove.{slot}", {}).get("node"))
            return out - {None}
        return set()   # the panel verifier reads every draft, so it is exempt by design

    def eligible(self, st, team, node, tid, rec, now) -> bool:
        m = team["members"].get(node) or {}
        role = ROLE_OF.get(rec["role"])
        if not m.get("qualified") or role not in m.get("roles", []):
            return False
        authors = self.authors(st, tid)
        if node not in authors:
            return True
        # This node would be judging its own work. If nobody on the roster is independent of it, waiting helps
        # no one: a fresh context is the only independence available. Otherwise give the others time to turn up.
        others = [n for n, x in team["members"].items()
                  if n not in authors and x.get("qualified") and role in x.get("roles", [])]
        return not others or now - rec.get("opened", now) > self.cfg("solo_fallback_minutes") * 60

    def ttl(self, role) -> int:
        lim = self.ws.cfg["limits"]
        minutes = {"prover": lim["prover_minutes"], "verifier": lim["verifier_minutes"],
                   "panel": lim["verifier_minutes"], "ledger_verifier": lim["verifier_minutes"]}.get(role, 0)
        return int(max(self.cfg("lease_floor_minutes"), minutes * self.cfg("lease_slack")) * 60)

    def base_for(self, st, tid):
        parts = tid.split(".")
        if parts[1] == "verify":
            return st["tasks"].get(f"{parts[0]}.prove.{parts[2]}", {}).get("sub") or rev(self.root, CHAMPION)
        return rev(self.root, CHAMPION)

    def expire(self, st, now):
        for tid, rec in st["tasks"].items():
            if rec["state"] == "leased" and rec["until"] < now:
                rec.update(state="open", last_node=rec["node"], node=None, expiries=rec["expiries"] + 1)
                self.ws.event("lease_expired", task=tid, node=rec["last_node"])
                if rec["expiries"] > self.cfg("max_expiries"):
                    rec["state"] = "failed"
                    st["failed"].append(tid)
                    self.ws.event("task_failed", task=tid, problems=["leased and abandoned too many times"])
        stale = [t for t, r in st["tasks"].items() if r["state"] == "open"
                 and now - r.get("opened", now) > self.cfg("unclaimed_halt_hours") * 3600]
        if stale and st["status"] == "running":
            engine.halt(self.ws, st, f"no node has claimed {', '.join(stale[:5])} for "
                                     f"{self.cfg('unclaimed_halt_hours')} hours; `ham resume` once nodes are back")

    # ---- envelopes ---------------------------------------------------------
    def apply(self, st, team, env, now) -> dict:
        """Apply one envelope from a node. Idempotent: a sequence number is applied once."""
        node, seq = env.get("node"), int(env.get("seq") or 0)
        m = team["members"].get(node)
        if m is None:
            return {"ok": False, "error": "unknown node: ask a maintainer to run `ham hub invite`"}
        if env.get("proto") != PROTO:
            return {"ok": False, "error": f"protocol {env.get('proto')} is not {PROTO}: update hamstercule"}
        box = self.ws.read_json(self.ws.p("outbox", f"{node}.json"), {"acked": 0, "replies": {}})
        if seq and seq <= box["acked"]:
            return box["replies"].get(str(seq), {"ok": True, "duplicate": True})
        m["last_seen"] = now
        handler = getattr(self, "on_" + str(env.get("type")), None)
        reply = handler(st, team, node, env.get("body") or {}, now) if handler else \
            {"ok": False, "error": f"unknown envelope type {env.get('type')!r}"}
        if seq:
            box["acked"] = seq
            box["replies"][str(seq)] = reply
            box["replies"] = dict(list(box["replies"].items())[-30:])
            self.ws.write_json(self.ws.p("outbox", f"{node}.json"), box)
        return reply

    def on_register(self, st, team, node, body, now):
        frozen = self.ws.read_json(self.ws.p("frozen.json"), {})
        want = {p: f.get("sha") for p, f in frozen.items() if not p.startswith(".hamstercule/")}
        got = body.get("hashes") or {}
        wrong = sorted(p for p, sha in want.items() if got.get(p) != sha)
        team["members"][node].update(qualified=not wrong, transport=body.get("transport"), agent=body.get("agent"),
                                     registered=now)
        return {"ok": True, "qualified": not wrong, "mismatched": wrong[:20],
                "roles": team["members"][node]["roles"]}

    def on_want(self, st, team, node, body, now):
        mine = lambda: [t for t, r in st["tasks"].items() if r["state"] == "leased" and r["node"] == node]
        want = max(1, min(int(body.get("n") or 1), 8))
        if st["status"] == "running":
            for tid, rec in sorted(st["tasks"].items(), key=lambda kv: (kv[1].get("opened", 0), kv[0])):
                if len(mine()) >= want:
                    break
                if rec["state"] == "open" and self.eligible(st, team, node, tid, rec, now):
                    rec.update(state="leased", node=node, lease=secrets.token_hex(4), until=now + self.ttl(rec["role"]),
                               base=self.base_for(st, tid))
                    self.ws.event("leased", task=tid, node=node)
        leases = [{"task": t, **{k: st["tasks"][t][k] for k in ("lease", "until", "base", "role", "attempt")}}
                  for t in mine()]
        reason = ""
        if not leases:
            m = team["members"][node]
            reason = ("this node is not qualified: run `ham join` again" if not m.get("qualified") else
                      f"the run is {st['status']}" if st["status"] != "running" else
                      "no open task matches this node's roles right now")
        return {"ok": True, "leases": leases, "reason": reason, "status": st["status"],
                "qualified": bool(team["members"][node].get("qualified"))}

    def on_release(self, st, team, node, body, now):
        rec = st["tasks"].get(body.get("task"))
        if rec and rec["state"] == "leased" and rec["node"] == node and rec["lease"] == body.get("lease"):
            rec.update(state="open", last_node=node, node=None, opened=now)
            return {"ok": True}
        return {"ok": False, "error": "no such lease"}

    def on_submit(self, st, team, node, body, now):
        tid, sha = body.get("task"), body.get("sha")
        rec = st["tasks"].get(tid)
        if not rec or rec.get("lease") != body.get("lease") or rec["state"] not in ("leased", "open") \
                or (rec["node"] or rec.get("last_node")) != node:
            return {"ok": False, "error": f"{tid} is not leased to {node} under that lease any more; discard the work"}
        if rev(self.root, sha or "none") is None:
            self.fetch_from(team, node)
            if rev(self.root, sha or "none") is None:
                return {"ok": False, "error": f"commit {sha} is not on the remote: push it, then submit again"}
        task = next((t for t in engine.tasks_for(self.ws, st) if t.id == tid), None)
        if task is None:
            return {"ok": False, "error": f"{tid} is no longer a task of the current phase"}
        errors = self.ingest(task, rec["base"], sha)
        if errors:
            return {"ok": False, "error": "the submission was refused", "problems": errors[:20]}
        rec.update(state="submitted", node=node, sub=sha, until=0)
        if task.role == "prover":
            git(self.root, "update-ref", f"refs/heads/ham/draft/{tid[:4]}-{task.ctx['slot']['slot']}", sha)
        self.ws.event("submitted", task=tid, node=node, sha=sha)
        return {"ok": True}

    def on_idea(self, st, team, node, body, now):
        if not (body.get("title") and body.get("claim")):
            return {"ok": False, "error": "an idea needs a title and a claim"}
        ideas = self.ws.read_jsonl(self.ws.p("ideas.jsonl"))
        iid = engine.next_id("I", [i["id"] for i in ideas])
        self.ws.append_jsonl(self.ws.p("ideas.jsonl"), {
            "id": iid, "node": node, "kind": body.get("kind") or "direction", "title": body["title"],
            "claim": body["claim"], "why": body.get("why", ""), "evidence": body.get("evidence", ""), "t": now})
        return {"ok": True, "id": iid}

    def on_ping(self, st, team, node, body, now):
        return {"ok": True, "status": st["status"], "round": st["round"], "phase": st["phase"]}

    # ---- submissions -------------------------------------------------------
    def ingest(self, task, base, sha) -> list:
        """Check a submission's diff against the task's allow-list, then copy its outputs into the workspace."""
        if not base or subprocess.run(["git", "merge-base", "--is-ancestor", base, sha], cwd=self.root,
                                      capture_output=True).returncode:
            return ["the submission is not built on the lease's base commit"]
        files, prefixes, code = task_paths(self.ws, task)
        protected = self.ws.cfg["eval"]["protected"]
        cap = self.cfg("max_file_mb") * 1024 * 1024
        errors, take = [], []
        raw = git(self.root, "diff-tree", "-r", "--no-renames", "-z", base, sha)
        fields = raw.split("\0")
        for meta, path in zip(fields[0::2], fields[1::2]):
            _, mode, _, blob, status = meta.lstrip(":").split()
            inside = path.startswith(".hamstercule/")
            if mode in ("120000", "160000"):
                errors.append(f"{path}: symlinks and submodules are not accepted")
            elif inside and not (path in files or any(path.startswith(p) for p in prefixes)):
                errors.append(f"{path}: outside what {task.id} may write")
            elif inside and status == "D":
                errors.append(f"{path}: a task may not delete workspace files")
            elif not inside and not code:
                errors.append(f"{path}: only a prover may change code")
            elif not inside and any(fnmatch.fnmatch(path, g) for g in protected):
                errors.append(f"{path}: protected file")
            elif status != "D" and int(git(self.root, "cat-file", "-s", blob)) > cap:
                errors.append(f"{path}: larger than team.max_file_mb ({self.cfg('max_file_mb')} MB); keep it in "
                              "your work/ directory and give the command that regenerates it instead")
            elif inside:
                take.append((path, blob))
        if task.role == "prover" and not errors:
            claim = next((b for p, b in take if p == self.ws.rel(task.outputs["claim"])), None)
            try:
                art = (json.loads(git(self.root, "cat-file", "blob", claim)).get("candidate") or {}).get("artifact")
            except (ValueError, HamError, AttributeError):
                art = None
            if art and not str(art).startswith(task.ctx["slot"]["dir"] + "/"):
                errors.append(f"candidate.artifact must be under {task.ctx['slot']['dir']}/ in a shared run, "
                              "so that the hub can score exactly what was submitted")
        if errors:
            return errors
        for path, blob in take:
            dst = self.root / path
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_name(dst.name + ".tmp")
            tmp.write_bytes(git(self.root, "cat-file", "blob", blob, binary=True))
            os.replace(tmp, dst)
        return []

    # ---- git plumbing ------------------------------------------------------
    def remotes(self, team) -> set:
        return {team.get("remote") or "origin"} | {m["remote"] for m in team["members"].values() if m.get("remote")}

    def fetch_from(self, team, node=None):
        """Bring in mailboxes and submissions. Patterns, not exact refs: a ref that does not exist yet (an HTTP
        node has no mailbox) must not fail the whole fetch."""
        shared = team.get("remote") or "origin"
        names = [node] if node else list(team["members"])
        forks = [n for n in names if team["members"][n].get("remote")]
        if len(forks) < len(names):
            git(self.root, "fetch", "-q", "--no-tags", shared, "+refs/heads/ham/node/*:refs/ham/mail/*",
                "+refs/heads/ham/sub/*:refs/ham/in/*", check=False)
        for name in forks:      # a fork speaks only for its owner
            remote = team["members"][name]["remote"]
            git(self.root, "fetch", "-q", "--no-tags", remote,
                f"+refs/heads/ham/sub/{name}/*:refs/ham/in/{name}/*", check=False)
            git(self.root, "fetch", "-q", "--no-tags", remote,
                f"+refs/heads/ham/node/{name}:refs/ham/mail/{name}", check=False)

    def mailbox(self, team) -> tuple[list, dict]:
        """Envelopes waiting in the nodes' git mailboxes, and the marks to save once they have been applied.
        The ref name, not the content, says who sent them."""
        self.fetch_from(team)
        seen = self.ws.read_json(self.ws.p("local", "mail_seen.json"), {})
        envs = []
        for line in git(self.root, "for-each-ref", "--format=%(refname) %(objectname)", "refs/ham/mail/").splitlines():
            ref, sha = line.split()
            node = ref.rsplit("/", 1)[-1]
            if seen.get(node) == sha or node not in team["members"]:
                continue
            try:
                box = json.loads(git(self.root, "show", f"{sha}:mailbox.json"))
            except (ValueError, HamError):
                continue
            envs += [{**e, "node": node} for e in box if isinstance(e, dict)]
            seen[node] = sha
        return sorted(envs, key=lambda e: int(e.get("seq") or 0)), seen

    def publish(self, st, push=True):
        """Commit the workspace to ham/state, move ham/champion if the champion changed, push both."""
        index = self.ws.p("local", "index")
        index.parent.mkdir(parents=True, exist_ok=True)
        champ = st.get("champion") or {}
        head = rev(self.root, CHAMPION)
        if champ.get("commit") and champ["commit"] != st.get("champion_code"):
            new = strip_workspace(self.root, champ["commit"], head, f"champion {champ['source']} ({champ['score']})", index)
            git(self.root, "update-ref", CHAMPION, new)
            st["champion_code"] = champ["commit"]
            self.ws.save_state(st)
        env = {"GIT_INDEX_FILE": str(index), **IDENT}
        index.unlink(missing_ok=True)
        git(self.root, "add", "-f", "-A", "--", ".hamstercule",
            *[f":(exclude).hamstercule/{x}" for x in UNPUBLISHED], ":(exclude)*.tmp", env=env)
        tree, parent = git(self.root, "write-tree", env=env), rev(self.root, STATE)
        if not parent or git(self.root, "rev-parse", f"{parent}^{{tree}}") != tree:
            commit = git(self.root, "commit-tree", tree, *(["-p", parent] if parent else []), "-m",
                         f"round {st['round']} {st['phase']} ({st['status']})", env=env)
            git(self.root, "update-ref", STATE, commit)
        if push:
            self.push()
        return rev(self.root, STATE)

    def push(self):
        """Send the hub's refs to the shared remote, if they moved. A failure is recorded, not raised: the run
        goes on locally and the next cycle tries again, but nodes see nothing new until it succeeds."""
        refs = git(self.root, "for-each-ref", "--format=%(refname) %(objectname)", STATE, CHAMPION,
                   "refs/heads/ham/draft/")
        if refs == self.pushed:
            return
        try:
            git(self.root, "push", "-q", "--force", self.team().get("remote") or "origin",
                "refs/heads/ham/state:refs/heads/ham/state", "refs/heads/ham/champion:refs/heads/ham/champion",
                "refs/heads/ham/draft/*:refs/heads/ham/draft/*")
            self.pushed, error = refs, ""
        except HamError as e:
            error = str(e)
        if error != self.push_error:
            self.ws.event("push_failed" if error else "push_recovered", error=error)
        self.push_error = error

    # ---- the cycle ---------------------------------------------------------
    def handle(self, envelopes=(), now=None, push=True) -> list:
        """Apply envelopes, advance the run, grant leases, publish. The one entry point for both transports."""
        now = self.clock() if now is None else now
        envelopes = list(envelopes)
        replies = {}
        with self.ws.lock():
            st, team = self.ws.state(), self.team()
            st.setdefault("tasks", {})
            self.expire(st, now)
            for i, env in enumerate(envelopes):
                if env.get("type") != "want":
                    replies[i] = self.apply(st, team, env, now)
            self.ws.save_state(st)
            self.save_team(team)
        if st["status"] == "running":
            engine.step(self.ws, settle=False, now=now)   # takes the lock itself; gates run outside it
        with self.ws.lock():
            st, team = self.ws.state(), self.team()
            for i, env in enumerate(envelopes):
                if env.get("type") == "want":
                    replies[i] = self.apply(st, team, env, now)
            self.ws.save_state(st)
            self.save_team(team)
            self.publish(st, push)
        with self.changed:
            self.version += 1
            self.changed.notify_all()
        return [replies[i] for i in range(len(envelopes))]

    def cycle(self, now=None, push=True) -> dict:
        """One pass of the git bus: read the nodes' mailboxes, then handle."""
        with self.ws.lock():
            envs, seen = self.mailbox(self.team())
        self.handle(envs, now, push)
        # Only now is the mail marked as read: if anything above failed, the next cycle reads it again, and
        # sequence numbers make a second delivery harmless. Delivery is at least once, never zero times.
        self.ws.write_json(self.ws.p("local", "mail_seen.json"), seen)
        st = self.ws.state()
        waiting = [{"id": t, "role": r["role"], "state": r["state"], "node": r.get("node")}
                   for t, r in sorted(st.get("tasks", {}).items()) if r["state"] in ("open", "leased")]
        return engine.view(self.ws, st, waiting=waiting)


def init(root, remote="origin", base="HEAD") -> Hub:
    """Turn a set-up workspace into a shared run: roster, champion code branch, first published state."""
    ws = Workspace(root)
    if ws.legacy:
        raise HamError("this workspace uses the old .cogentic/ layout: run `ham migrate` before sharing it")
    if ws.team() is not None:
        raise HamError("this workspace already has a team")
    if not ws.p("frozen.json").exists():
        raise HamError("set the run up first: `ham doctor`, `ham freeze`, `ham baseline`")
    sha = rev(ws.root, base)
    if sha is None:
        raise HamError(f"{base} is not a commit; commit the project before sharing it")
    with ws.lock():
        ws.write_json(ws.p("team.json"), {"proto": PROTO, "remote": remote, "members": {}})
        ws.p("local").mkdir(exist_ok=True)
        if rev(ws.root, CHAMPION) is None:
            git(ws.root, "update-ref", CHAMPION,
                strip_workspace(ws.root, sha, None, "code at the start of the shared run", ws.p("local", "index")))
        hub = Hub(root)
        st = ws.state()
        st.setdefault("tasks", {})
        ws.save_state(st)
        hub.publish(st)
    ws.event("team_init", remote=remote, base=sha)
    return hub
