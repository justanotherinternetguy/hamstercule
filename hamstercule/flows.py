"""Workflows: what issues tasks into the hub's one lease table.

The hub knows tasks, leases, submissions and refs. It does not know what a round or a prover is. A workflow
supplies that: which tasks exist now, how the run advances, where a task's worktree starts, what a submission must
satisfy beyond its path allow-list, and how a node renders and lays out a task. What the hub needs per task to
lease it and to accept its result (capability, whose work it judges, what it may write, how long it should take)
is copied into the task's record when the task is issued, so the hub only ever reads records.
"""
from __future__ import annotations

import json

from . import board, engine, render
from .gitio import CHAMPION, git, rev, strip_workspace


class Rounds:
    """Prove-verify rounds: the state machine in engine.py."""
    name = "rounds"

    # ---- state -------------------------------------------------------------
    def state(self, ws) -> dict:
        return ws.state()

    def running(self, st) -> bool:
        return st["status"] == "running"

    def status(self, st) -> str:
        return st["status"]

    def label(self, st) -> str:
        return f"round {st['round']} {st['phase']} ({st['status']})"

    def step(self, ws, now):
        engine.step(ws, settle=False, now=now, gates=False)     # never the evaluator: that is work()

    def task(self, ws, st, tid):
        return next((t for t in engine.tasks_for(ws, st) if t.id == tid), None)

    def fail(self, ws, st, tid, problems):
        st["tasks"][tid]["state"] = "failed"
        st["failed"].append(tid)
        ws.event("task_failed", task=tid, problems=problems)

    def left_off(self, ws, st, tid, rec, note, now):
        rec["left_off"] = note                      # shown in the status; a round's prompts do not carry it

    def unclaimed(self, ws, st, stale, hours):
        """Nobody has taken these for too long. A round stops for a human; it never fails work nobody saw."""
        engine.halt(ws, st, f"no node has claimed {', '.join(stale[:5])} for {hours} hours; "
                            "`ham resume` once nodes are back")

    # ---- hub side ----------------------------------------------------------
    def base(self, hub, st, tid, rec):
        """The commit a task's worktree starts from, decided when the lease is granted."""
        if rec["role"] == "verifier" and rec.get("judges"):     # a verifier starts from the draft it checks
            sub = (st["tasks"].get(rec["judges"][0]) or {}).get("sub")
            if sub:
                return sub
        return rev(hub.root, CHAMPION)

    def vet(self, ws, task, read) -> list:
        """Rules for a submission beyond its paths. `read(path)` returns a submitted file's bytes, or None."""
        if task.role != "prover":
            return []
        try:
            claim = json.loads(read(ws.rel(task.outputs["claim"])) or b"{}")
            art = (claim.get("candidate") or {}).get("artifact")
        except (ValueError, AttributeError):
            art = None
        if art and not str(art).startswith(task.ctx["slot"]["dir"] + "/"):
            return [f"candidate.artifact must be under {task.ctx['slot']['dir']}/ in a shared run, "
                    "so that the hub can score exactly what was submitted"]
        return []

    def accepted(self, hub, task, sha):
        if task.role == "prover":       # published so that a verifier on another machine can start from it
            git(hub.root, "update-ref", f"refs/heads/ham/draft/{task.id[:4]}-{task.ctx['slot']['slot']}", sha)

    def work(self, hub, now) -> bool:
        """Score the candidates of a finished prove phase. Minutes, sometimes: never in a request."""
        if not hub.ws.state().get("gates_due"):
            return False
        engine.step(hub.ws, settle=False, now=now)
        return True

    def publish(self, hub, st, index):
        """Move ham/champion when the champion changed."""
        champ = st.get("champion") or {}
        if champ.get("commit") and champ["commit"] != st.get("champion_code"):
            new = strip_workspace(hub.root, champ["commit"], rev(hub.root, CHAMPION),
                                  f"champion {champ['source']} ({champ['score']})", index)
            git(hub.root, "update-ref", CHAMPION, new)
            st["champion_code"] = champ["commit"]
        closed = st["round"] if st["status"] == "done" else st["round"] - 1
        if closed > st.get("drafts_pruned", 0):     # once per closed round: a draft nobody accepted is not evidence
            kept = {f"{engine.rid(e['round'])}-{e['slot']}" for e in hub.ws.record() if e["status"] == "accepted"}
            for ref in git(hub.root, "for-each-ref", "--format=%(refname)", "refs/heads/ham/draft/").split():
                name = ref.rsplit("/", 1)[1]
                if name not in kept and int(name[1:].split("-")[0]) <= closed:
                    git(hub.root, "update-ref", "-d", ref, check=False)
            st["drafts_pruned"] = closed

    # ---- node side ---------------------------------------------------------
    def prompt(self, ws, st, task, errors) -> str:
        return render.prompt(ws, st, task, errors)

    def lay_out(self, ws, task):
        """Directories the prompt names. Git carries no empty directories, so a fresh worktree lacks them."""
        for p in task.outputs.values():
            p.parent.mkdir(parents=True, exist_ok=True)
        if task.ctx.get("slot"):
            ws.abs(task.ctx["slot"]["work"]).mkdir(parents=True, exist_ok=True)
            (ws.abs(task.ctx["slot"]["dir"]) / "evidence").mkdir(parents=True, exist_ok=True)

    def scratch(self, ws, task) -> tuple[list, str | None]:
        """Paths under the task's prefixes that are not sent, and one file that is sent even from there."""
        if task.role != "prover":
            return [], None
        slot = task.ctx["slot"]
        art = ((ws.read_json(task.outputs["claim"]) or {}).get("candidate") or {}).get("artifact")
        keep = str(art) if art and str(art).startswith(slot["dir"] + "/") else None
        return [slot["work"]], keep


class Board:
    """The task board: the item state machine in board.py."""
    name = "board"

    def state(self, ws) -> dict:
        return board.load(ws)

    def running(self, st) -> bool:
        return not st.get("blocked")

    def status(self, st) -> str:
        return "blocked" if st.get("blocked") else "running"

    def label(self, st) -> str:
        live = sum(1 for x in st["items"].values() if x["state"] in board.LIVE)
        return f"board {live} live of {len(st['items'])}"

    def step(self, ws, now):
        with ws.lock():
            st = board.load(ws)
            board.step(ws, st, now)
            board.save(ws, st)

    def work(self, hub, now) -> bool:
        return board.work(hub, now)

    def task(self, ws, st, tid):
        return board.task(ws, st, tid)

    def fail(self, ws, st, tid, problems):
        st["tasks"][tid]["state"] = "failed"        # step() then marks the item failed, with the reason
        ws.event("task_failed", task=tid, problems=problems)

    def left_off(self, ws, st, tid, rec, note, now):
        """The last progress note of a holder that went silent goes on the task's thread for the next one."""
        board.messages.append(ws, rec["item"], rec.get("last_node") or "hub", "progress", note, now)

    def unclaimed(self, ws, st, stale, hours):
        pass                                        # a board task waits for as long as it takes

    def base(self, hub, st, tid, rec):
        item = st["items"][rec["item"]]
        if rec["role"] == "board_reviewer" and item.get("cand"):
            return item["cand"]                     # the change as it would land, merged and checked
        return rev(hub.root, board.MAIN)

    def vet(self, ws, task, read) -> list:
        return []

    def accepted(self, hub, task, sha):
        pass

    def publish(self, hub, st, index):
        pass                                        # ham/main and ham/try/* are moved by work()

    def prompt(self, ws, st, task, errors) -> str:
        return board.prompt(ws, st, task, errors)

    def lay_out(self, ws, task):
        for p in task.outputs.values():
            p.parent.mkdir(parents=True, exist_ok=True)

    def scratch(self, ws, task) -> tuple[list, str | None]:
        return [], None


REGISTRY = {"rounds": Rounds(), "board": Board()}


def get(name=None):
    return REGISTRY[name or "rounds"]


def of(ws) -> list:
    """The workflows of a workspace. They share one lease table; each has its own state besides."""
    return [REGISTRY["rounds"], REGISTRY["board"]]


def for_record(rec):
    """Which workflow issued a task: a board task belongs to an item, a round's task does not."""
    return REGISTRY["board" if "item" in rec else "rounds"]
