"""The round state machine.

`step()` is the whole control surface. It looks at the files the current phase's agents were asked to
write, re-issues the tasks whose output is missing or malformed, and once a phase is settled applies its
effects (gate, acceptance, record, ledger, standing instructions) and moves on. All state is on disk, so
a driver that crashes or loses its context resumes by calling `step()` again.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import re
import shutil
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import gate, render
from .ws import WS, HamError, Workspace

ROUND_PHASES = ["survey", "plan", "literature", "brief", "prove", "verify", "audit", "ledger_verify", "advise"]
FINAL_PHASES = ["rescore", "compare", "write", "final_audit"]
CONTROLS = ("", "independent", "random")    # round.control: the two plain baselines a run can be compared with
DRAFT_STATUSES = ("complete", "partial", "in_progress", "abandoned")
SEVERITIES = ("fatal", "major", "minor")
CLAIM_TYPES = ("checked", "reproduced", "interpretive", "vouched")  # how an entry is known, strongest first
STANDING_ROLES = ("prover", "verifier", "summarizer")
OPEN_STATUSES = ("open", "parked")


def rid(n: int) -> str:
    return f"R{n:03d}"


key = render.key    # how an attempt is named everywhere: R002/P1


@dataclass
class Task:
    id: str
    role: str
    outputs: dict  # name -> Path the agent must write
    check: object  # (ws, st, task) -> list of problems; empty means the output is acceptable
    ctx: dict = field(default_factory=dict)

    def problems(self, ws, st) -> list:
        """What is wrong with this task's output. An agent can write anything, and a checker that trips over it
        (a list where a string was expected) has found a problem with the output, not a reason to stop."""
        try:
            return self.check(ws, st, self)
        except Exception as e:
            return [f"the output has the wrong shape ({type(e).__name__}: {e}); follow the format in the instructions"]


# --------------------------------------------------------------------------- validation helpers

def _load(path):
    try:
        return json.loads(Path(path).read_text()), []
    except OSError:
        return None, [f"missing file: {path}"]
    except ValueError as e:
        return None, [f"{path} is not valid JSON: {e}"]


def _req(obj, key, typ, errs, where="", choices=None, nonempty=True):
    v = obj.get(key) if isinstance(obj, dict) else None
    names = "/".join(t.__name__ for t in typ) if isinstance(typ, tuple) else typ.__name__
    if not isinstance(v, typ) or isinstance(v, bool) and typ is not bool:
        errs.append(f"{where}{key}: expected {names}")
        return None
    if choices and v not in choices:
        errs.append(f"{where}{key}: must be one of {', '.join(choices)}")
        return None
    if nonempty and isinstance(v, (str, list)) and not v:
        errs.append(f"{where}{key}: must not be empty")
    return v


def _list(obj, key, errs, where=""):
    v = obj.get(key, [])
    if not isinstance(v, list):
        errs.append(f"{where}{key}: expected a list")
        return []
    return v


def _objections(obj, errs, where=""):
    out = []
    for i, o in enumerate(_list(obj, "objections", errs, where)):
        w = f"{where}objections[{i}]."
        if not isinstance(o, dict):
            errs.append(f"{w[:-1]}: expected an object")
            continue
        _req(o, "severity", str, errs, w, SEVERITIES)
        _req(o, "text", str, errs, w)
        out.append(o)
    return out


def _verdict_consistency(verdict, objections, errs, where=""):
    serious = [o for o in objections if o.get("severity") in ("fatal", "major")]
    if verdict == "accept" and serious:
        errs.append(f"{where}verdict accept contradicts a fatal/major objection; reject, or downgrade the objection")
    if verdict == "reject" and not serious:
        errs.append(f"{where}verdict reject needs at least one fatal or major objection saying why")


def check_md(path, min_chars=200):
    try:
        text = Path(path).read_text()
    except OSError:
        return [f"missing file: {path}"]
    return [] if len(text.strip()) >= min_chars else [f"{path} is too short to be a real document"]


def resolve(ws, path) -> Path:
    p = Path(path)
    return p if p.is_absolute() else ws.root / p


# --------------------------------------------------------------------------- per-role output checks

def check_report(ws, st, t):
    return check_md(t.outputs["report"])


def check_plan(ws, st, t):
    plan, errs = _load(t.outputs["plan"])
    if plan is None:
        return errs
    if not isinstance(plan, dict):
        return ["plan.json must be a JSON object"]
    dirs = ws.directions()
    _req(plan, "rationale", str, errs)
    new_ids = set()
    for i, d in enumerate(_list(plan, "directions", errs)):
        w = f"directions[{i}]."
        if not isinstance(d, dict):
            errs.append(f"{w[:-1]}: expected an object")
            continue
        did = _req(d, "id", str, errs, w)
        _req(d, "title", str, errs, w)
        _req(d, "claim", str, errs, w)
        _req(d, "source", str, errs, w)
        if did:
            if did in dirs or did in new_ids:
                errs.append(f"{w}id: {did} already exists; new directions need a fresh id")
            new_ids.add(did)
    for key, want in (("park", OPEN_STATUSES), ("reopen", ("parked",))):
        for i, x in enumerate(_list(plan, key, errs)):
            did = x.get("id") if isinstance(x, dict) else None
            if did not in dirs:
                errs.append(f"{key}[{i}].id: unknown direction {did!r}")
            elif dirs[did]["status"] not in want:
                errs.append(f"{key}[{i}].id: {did} is {dirs[did]['status']}; only the ledger can change that")
            if key == "park" and not (isinstance(x, dict) and isinstance(x.get("reason"), str) and x["reason"]):
                errs.append(f"park[{i}].reason: required")
    parked = {x.get("id") for x in plan.get("park", []) if isinstance(x, dict)} if isinstance(plan.get("park"), list) else set()
    reopened = {x.get("id") for x in plan.get("reopen", []) if isinstance(x, dict)} if isinstance(plan.get("reopen"), list) else set()
    slots = _req(plan, "slots", list, errs) or []
    cap = ws.cfg["round"]["provers"]
    if len(slots) > cap:
        errs.append(f"slots: at most {cap} provers per round (round.provers)")
    for i, s in enumerate(slots):
        w = f"slots[{i}]."
        if not isinstance(s, dict):
            errs.append(f"{w[:-1]}: expected an object")
            continue
        did = _req(s, "direction", str, errs, w)
        if not did:
            continue
        if did in new_ids:
            continue
        if did not in dirs:
            errs.append(f"{w}direction: unknown direction {did!r}")
        elif did in parked:
            errs.append(f"{w}direction: {did} is parked by this same plan")
        elif dirs[did]["status"] == "excluded":
            errs.append(f"{w}direction: {did} is excluded by ledger entry {dirs[did].get('excluded_by')}; do not revisit it")
        elif dirs[did]["status"] == "parked" and did not in reopened:
            errs.append(f"{w}direction: {did} is parked; list it under reopen to assign it")
    named = [s.get("direction") for s in slots if isinstance(s, dict)]
    if not ws.record() and len(set(named)) < len(named):
        errs.append("slots: nothing has been attempted yet, so every slot of this round takes a different direction; "
                    "open another direction or assign fewer slots")
    lit = _list(plan, "literature", errs)
    for i, q in enumerate(lit):
        if not (isinstance(q, dict) and isinstance(q.get("question"), str) and q["question"]):
            errs.append(f"literature[{i}].question: required")
    if len(lit) > 3:
        errs.append("literature: at most 3 requests per round")
    if st.get("lit_due") and not lit:
        errs.append(f"literature: the run has stalled for {st['stall']} round(s) without improving the champion; "
                    "this plan must dispatch at least one targeted literature request")
    return errs


def check_claim(ws, st, t):
    errs = check_md(t.outputs["draft"])
    c, e = _load(t.outputs["claim"])
    errs += e
    if c is None:
        return errs
    if not isinstance(c, dict):
        return errs + ["claim.json must be a JSON object"]
    status = _req(c, "status", str, errs, choices=DRAFT_STATUSES)
    _req(c, "method", str, errs)
    label = _req(c, "approach", str, errs)
    if label and (":" not in label or len(label) > 200):
        errs.append('approach: write it as "<method family>: <what this attempt changes>", in at most 200 characters')
    if len([x for x in _list(c, "considered", errs) if isinstance(x, str) and x.strip()]) < 3:
        errs.append("considered: list the approaches you weighed before choosing, each with rough odds: at least "
                    "three, the chosen one included")
    slot = t.ctx.get("slot") or {}
    mine = {slot.get("base"), *(slot.get("also") or [])}        # building on these is the assignment
    twin = nearest(label, [e for e in ws.record() if e["round"] < st["round"] and key(e) not in mine])
    if twin and not (isinstance(c.get("differs"), str) and c["differs"].strip()):
        errs.append(f"approach: {key(twin)} already tried nearly this ({twin['approach']!r}; it ended {twin['status']}). "
                    "Choose another approach, or keep this one and say in `differs` what this attempt changes and "
                    "why the result that ended the earlier one does not apply to it")
    _req(c, "summary", str, errs)
    ids = set()
    claims = _list(c, "claims", errs)
    for i, cl in enumerate(claims):
        w = f"claims[{i}]."
        if not isinstance(cl, dict):
            errs.append(f"{w[:-1]}: expected an object")
            continue
        cid = _req(cl, "id", str, errs, w)
        _req(cl, "statement", str, errs, w)
        _req(cl, "evidence", str, errs, w)
        if cid in ids:
            errs.append(f"{w}id: duplicate {cid}")
        ids.add(cid)
    cand = c.get("candidate")
    if cand is not None:
        if not isinstance(cand, dict):
            errs.append("candidate: expected an object or null")
        else:
            a = _req(cand, "artifact", str, errs, "candidate.")
            if a and Path(a).is_absolute():
                inside = not Path(ws.rel(a)).is_absolute()
                errs.append("candidate.artifact must be a path relative to the repository root"
                            + (f": write {ws.rel(a)!r}" if inside else ", inside the repository"))
            elif a and not resolve(ws, a).exists():
                errs.append(f"candidate.artifact does not exist: {a}")
            if ws.cfg["problem"]["mode"] != "satisfy":
                _req(cand, "claimed_score", (int, float), errs, "candidate.")
    if status == "complete" and not claims and cand is None:
        errs.append("a complete draft needs at least one claim or a candidate")
    if status in ("partial", "in_progress", "abandoned") and cand is not None:
        errs.append(f"status {status} with a candidate: only complete drafts are scored and verified, so this "
                    "candidate would be lost. If the candidate and the claims you list are established, set status "
                    "to complete and describe what remains open in the draft; otherwise set candidate to null")
    if status == "in_progress":
        _req(c, "resume", str, errs)
    for i, d in enumerate(_list(c, "proposed_directions", errs)):
        if not (isinstance(d, dict) and d.get("title") and d.get("claim")):
            errs.append(f"proposed_directions[{i}]: needs title and claim")
    return errs


def check_verdict(ws, st, t):
    v, errs = _load(t.outputs["verdict"])
    if v is None:
        return errs
    if not isinstance(v, dict):
        return ["the verdict must be a JSON object"]
    verdict = _req(v, "verdict", str, errs, choices=("accept", "reject"))
    _req(v, "summary", str, errs)
    if t.role == "verifier":
        reading = (_req(v, "reading", str, errs) or "").strip().lower()
        if reading and not reading.startswith(("yes", "partly", "no")):
            errs.append("reading: start with yes, partly or no (does the draft establish the direction's claim as "
                        "it was meant?), then say why in a sentence")
        if reading.startswith("no") and verdict == "accept":
            errs.append("verdict accept contradicts reading no: a draft that establishes something other than the "
                        "claim it was given is rejected, with what it does establish under `confirmed`")
    checks = _req(v, "checks", list, errs) or []
    for i, c in enumerate(checks):
        w = f"checks[{i}]."
        if not isinstance(c, dict):
            errs.append(f"{w[:-1]}: expected an object")
            continue
        _req(c, "what", str, errs, w)
        _req(c, "result", str, errs, w, ("pass", "fail", "not_checked"))
    objections = _objections(v, errs)
    for key in ("confirmed", "refuted"):
        for i, f in enumerate(_list(v, key, errs)):
            if not (isinstance(f, dict) and f.get("statement") and f.get("evidence")):
                errs.append(f"{key}[{i}]: needs statement and evidence")
    if verdict:
        _verdict_consistency(verdict, objections, errs)
    if verdict == "accept" and not any(isinstance(c, dict) and c.get("result") == "pass" for c in checks):
        errs.append("verdict accept needs at least one check you actually ran and passed")
    return errs


def check_panel(ws, st, t):
    v, errs = _load(t.outputs["panel"])
    if v is None:
        return errs
    if not isinstance(v, dict):
        return ["panel.json must be a JSON object"]
    _req(v, "summary", str, errs)
    _list(v, "shared_blind_spots", errs)
    seen = set()
    for i, d in enumerate(_req(v, "drafts", list, errs) or []):
        w = f"drafts[{i}]."
        if not isinstance(d, dict):
            errs.append(f"{w[:-1]}: expected an object")
            continue
        slot = _req(d, "slot", str, errs, w)
        verdict = _req(d, "verdict", str, errs, w, ("accept", "reject"))
        objections = _objections(d, errs, w)
        if verdict:
            _verdict_consistency(verdict, objections, errs, w)
        seen.add(slot)
    missing = [s for s in t.ctx["slots"] if s not in seen]
    if missing:
        errs.append(f"drafts: no verdict for {', '.join(missing)}; every complete draft needs one")
    return errs


def check_audit(ws, st, t):
    a, errs = _load(t.outputs["audit"])
    if a is None:
        return errs
    if not isinstance(a, dict):
        return ["audit.json must be a JSON object"]
    entries = _list(a, "entries", errs)
    if "entries" not in a:
        errs.append("entries: required (use an empty list when nothing qualifies)")
    cap = ws.cfg["round"]["max_ledger_entries"]
    if len(entries) > cap:
        errs.append(f"entries: at most {cap} per round; keep the most reusable ones")
    dirs = ws.directions()
    for i, e in enumerate(entries):
        w = f"entries[{i}]."
        if not isinstance(e, dict):
            errs.append(f"{w[:-1]}: expected an object")
            continue
        kind = _req(e, "kind", str, errs, w, ("result", "dead_end", "fact"))
        s = _req(e, "statement", str, errs, w)
        if s and len(s) < 40:
            errs.append(f"{w}statement: too short to be self-contained")
        _req(e, "conditions", str, errs, w)
        ev = _req(e, "evidence", list, errs, w) or []
        if any(not isinstance(x, str) for x in ev):
            errs.append(f"{w}evidence: expected a list of strings (paths or commands)")
        _req(e, "sources", list, errs, w)
        if "claim_type" in e and e["claim_type"] not in ("reproduced", "interpretive"):
            errs.append(f"{w}claim_type: reproduced (a verifier re-ran it and got it) or interpretive (it rests on "
                        "judgement); the harness itself marks what its evaluator checked")
        known = {x["id"] for x in ws.ledger()}
        for old in _list(e, "supersedes", errs, w):
            if old not in known:
                errs.append(f"{w}supersedes: no ledger entry {old!r}")
        for d in _list(e, "excludes", errs, w):
            if d not in dirs:
                errs.append(f"{w}excludes: unknown direction {d!r}")
            elif kind != "dead_end":
                errs.append(f"{w}excludes: only a dead_end entry can exclude a direction")
    return errs


def check_lverify(ws, st, t):
    v, errs = _load(t.outputs["verdict"])
    if v is None:
        return errs
    if not isinstance(v, dict):
        return ["the verdict must be a JSON object"]
    _req(v, "verdict", str, errs, choices=("confirm", "reject"))
    _req(v, "reason", str, errs)
    if "basis" in v and v["basis"] not in ("reran", "read"):
        errs.append("basis: reran (you re-executed the evidence and got the stated result) or read (you judged it "
                    "from the files)")
    return errs


def check_advisor(ws, st, t):
    a, errs = _load(t.outputs["advice"])
    if a is None:
        return errs
    if not isinstance(a, dict):
        return ["advisor.json must be a JSON object"]
    _list(a, "patterns", errs)
    _req(a, "allocation", str, errs, nonempty=False)
    standing = _req(a, "standing", dict, errs, nonempty=False) or {}
    if set(standing) - {"add", "retire"}:
        errs.append("standing: give `add` and `retire` only. An instruction in force keeps its wording, so a "
                    "complete new list per role is not accepted")
    live = {x["id"]: x for x in standing_items(ws) if not x.get("retired")}
    count = {role: sum(1 for x in live.values() if x["role"] == role) for role in STANDING_ROLES}
    for i, x in enumerate(_list(standing, "retire", errs, "standing.")):
        w = f"standing.retire[{i}]."
        if not isinstance(x, dict) or x.get("id") not in live:
            errs.append(f"{w}id: not an instruction in force; the log lists them with their ids")
            continue
        _req(x, "why", str, errs, w)
        count[live.pop(x["id"])["role"]] -= 1
    for i, x in enumerate(_list(standing, "add", errs, "standing.")):
        w = f"standing.add[{i}]."
        if not isinstance(x, dict):
            errs.append(f"{w[:-1]}: expected an object")
            continue
        role = _req(x, "role", str, errs, w, STANDING_ROLES)
        text = _req(x, "text", str, errs, w)
        if text and len(text) > 500:
            errs.append(f"{w}text: at most 500 characters")
        if not [e for e in _list(x, "evidence", errs, w) if isinstance(e, str) and e]:
            errs.append(f"{w}evidence: name the attempts or tasks in the log that call for it")
        if role:
            count[role] += 1
    for role, n in count.items():
        if n > 25:
            errs.append(f"standing: {role} would have {n} instructions; at most 25 are in force at once, so retire "
                        "the weakest first")
    return errs


def standing_items(ws) -> list:
    """Every standing instruction the run has had, in the order given, each with the round it was added in and,
    once retired, when and why. The wording of an instruction never changes after it is added."""
    return ws.read_json(ws.p("standing", "log.json"), [])


def check_compare(ws, st, t):
    c, errs = _load(t.outputs["comparison"])
    if c is None:
        return errs
    if not isinstance(c, dict):
        return ["comparison.json must be a JSON object"]
    _req(c, "reasoning", str, errs)
    sel = c.get("selected")
    if sel not in t.ctx["choices"]:
        errs.append(f"selected: must be one of {', '.join(map(str, t.ctx['choices'])) or 'null'}")
    return errs


def check_final_audit(ws, st, t):
    v, errs = _load(t.outputs["audit"])
    if v is None:
        return errs
    if not isinstance(v, dict):
        return ["the audit must be a JSON object"]
    verdict = _req(v, "verdict", str, errs, choices=("accept", "reject"))
    problems = _list(v, "errors", errs)
    if verdict == "reject" and not problems:
        errs.append("errors: a reject must list the errors found")
    if verdict == "accept" and problems:
        errs.append("errors: verdict accept contradicts a non-empty error list")
    return errs


# --------------------------------------------------------------------------- task derivation

def rdir(ws, r) -> Path:
    return ws.p("rounds", rid(r))


def slots(ws, r) -> list:
    return ws.read_json(rdir(ws, r) / "slots.json", [])


def read_claim(ws, st, r, slot):
    """The slot's claim, or None when the prover produced nothing usable."""
    if f"{rid(r)}.prove.{slot}" in st["failed"]:
        return None
    c = ws.read_json(rdir(ws, r) / slot / "claim.json")
    return c if isinstance(c, dict) and c.get("status") in DRAFT_STATUSES else None


def complete_slots(ws, st, r) -> list:
    return [s["slot"] for s in slots(ws, r) if (read_claim(ws, st, r, s["slot"]) or {}).get("status") == "complete"]


def solo_tasks(ws, r, slot) -> list:
    out = []
    lenses = ws.cfg["round"]["lenses"] or ["correctness"]
    for i in range(max(1, int(ws.cfg["round"]["solo_verifiers"]))):
        sfx = "" if i == 0 else f".v{i + 1}"
        out.append((f"{rid(r)}.verify.{slot}{sfx}", rdir(ws, r) / slot / f"verdict.solo{'' if i == 0 else i + 1}.json",
                    lenses[i % len(lenses)]))
    return out


def audit_entries(ws, r) -> list:
    a = ws.read_json(rdir(ws, r) / "audit.json", {})
    entries = a.get("entries", []) if isinstance(a, dict) else []
    return entries[: ws.cfg["round"]["max_ledger_entries"]] if isinstance(entries, list) else []


# --------------------------------------------------------------------------- the archive, and where a slot starts

def archive(ws) -> list:
    """Attempts a later prover may start from, best first: every candidate the gate scored that no checker found
    fatally wrong. A champion-only memory would drop all of these but one."""
    out = [e for e in ws.record() if e.get("gate_ok") and e.get("artifact")
           and not any(o.get("severity") == "fatal" for o in e["objections"])]
    return sorted(out, key=lambda e: e["gate_score"], reverse=ws.cfg["problem"]["mode"] != "min")


def words(label) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", str(label or "").lower()) if len(w) > 2}


def family(e) -> str:
    """The method family of an attempt: its approach label up to the colon."""
    return " ".join(re.findall(r"[a-z0-9]+", str(e.get("approach") or "").split(":")[0].lower()))


def nearest(label, attempts):
    """The attempt whose approach label says nearly the same as this one: at least half of the words the two
    labels use are shared. None when there is no such attempt."""
    mine, best, found = words(label), 0.5, None
    for e in attempts:
        theirs = words(e.get("approach"))
        if mine and theirs and len(mine & theirs) / len(mine | theirs) >= best:
            best, found = len(mine & theirs) / len(mine | theirs), e
    return found


def pick_start(ws, st, rng, taken):
    """Where an exploring slot starts: an archive entry other than the champion, drawn with a weight that favours
    a good score and few attempts already built on it. An entry that three attempts built on without one of
    them scoring better is no longer drawn. None when the archive has nothing else: the slot starts afresh."""
    mode, rec = ws.cfg["problem"]["mode"], ws.record()
    pool = []
    for e in archive(ws):
        kids = [c for c in rec if c.get("parent") == key(e)]
        stuck = len(kids) >= 3 and not any(gate.better(c.get("gate_score"), e["gate_score"], mode) for c in kids)
        if key(e) != (st.get("champion") or {}).get("source") and key(e) not in taken and not stuck:
            pool.append((e, len(kids)))
    if not pool:
        return None
    scores = sorted(e["gate_score"] for e, _ in pool)
    mid, spread, sign = scores[len(scores) // 2], (scores[-1] - scores[0]) or 1.0, -1 if mode == "min" else 1
    weights = [1 / (1 + math.exp(-4 * sign * (e["gate_score"] - mid) / spread)) / (1 + n) for e, n in pool]
    return key(rng.choices([e for e, _ in pool], weights)[0])


def explorers(ws, st, n) -> int:
    """How many of a round's n slots explore. One, as a rule; one more while the champion has stopped improving;
    none in the last third of the round budget, which is spent on the best results the run has."""
    k = ws.cfg["round"]["explore"]
    if n < 2 or not k or st["round"] > budget(ws, st)["rounds"] * 2 / 3:
        return 0
    return min(n - 1, k + (1 if st["stall"] else 0))


def starts(ws, st, n) -> list:
    """Where each of a round's n slots starts from and what it is for. This is decided here, in code, and not by
    an agent: nobody is asked which line of attack looks promising.

    The first slots refine the champion; every second one of them is also shown the best results of other
    method families. The last slots explore: each starts from an archive entry that is not the champion, or
    from nothing. In the last third of the budget nothing explores and the slots refine the three best
    verified results. A control round (round.control) gives every prover the same bare start."""
    rng = random.Random(f"{st.get('created')}/{st['round']}")
    arch, champ = archive(ws), (st.get("champion") or {}).get("source")
    accepted = [key(e) for e in arch if e["status"] == "accepted"]
    top = ([champ] if champ else []) + [k for k in accepted if k != champ]      # the champion, then the next best
    control = ws.cfg["round"]["control"]
    if control:
        return [{"mode": "control", "base": None, "also": sorted(rng.sample(accepted, min(3, len(accepted))))
                 if control == "random" else []} for _ in range(n)]
    late = st["round"] > budget(ws, st)["rounds"] * 2 / 3
    best = {}                                   # the best entry of each method family
    for e in arch:
        best.setdefault(family(e), key(e))
    k, taken, out = explorers(ws, st, n), set(), []
    for i in range(n):
        if i >= n - k:
            base = pick_start(ws, st, rng, taken)
            taken.add(base)
            out.append({"mode": "explore", "base": base, "also": []})
            continue
        base = top[i % min(3, len(top))] if late and top else champ
        also = [x for x in best.values() if x != base][:2] if i % 2 else []
        out.append({"mode": "refine", "base": base, "also": also})
    return out


def combination(ws):
    """The two results a stalled run is asked to combine: the best entries of two different method families."""
    best = {}
    for e in archive(ws):
        best.setdefault(family(e), e)
    pair = list(best.values())[:2]
    return pair if len(pair) == 2 else None


def finalists(ws, st) -> list:
    """The verified candidates the report may present: the champion and the best other accepted drafts that
    passed the gate and beat the baseline, three at most, each with the score of the fresh evaluation the
    run ends with (None until it has run). Best first by that score."""
    mode, base, champ = ws.cfg["problem"]["mode"], st.get("baseline"), (st.get("champion") or {}).get("source")
    acc = [e for e in archive(ws) if e["status"] == "accepted" and (base is None or gate.better(e["gate_score"], base, mode))]
    acc.sort(key=lambda e: key(e) != champ)     # stable: the champion first, then by score
    out = []
    for e in acc[:3]:
        g = ws.read_json(ws.p("final", f"rescore.{key(e).replace('/', '-')}.json"))
        if g is None or g.get("ok"):            # a candidate the last evaluation failed is not presented
            out.append({"id": key(e), "artifact": e["artifact"], "score": g["score"] if g else e["gate_score"],
                        "fresh": g is not None, "approach": e.get("approach", "")})
    return sorted(out, key=lambda f: f["score"], reverse=mode != "min")


def final_choices(ws, st) -> list:
    """What the comparator may select: the finalists that share the best score. The gate ranks; an agent only
    chooses between results the gate cannot tell apart."""
    top = finalists(ws, st)
    return [f["id"] for f in top if f["score"] == top[0]["score"]]


def task(ws, st, tid):
    """One of the current phase's tasks, by its id."""
    return next((t for t in tasks_for(ws, st) if t.id == tid), None)


def tasks_for(ws, st) -> list[Task]:
    r, ph = st["round"], st["phase"]
    R, rd = rid(r), rdir(ws, r)
    out = []
    if ph in ("survey", "literature"):
        want = (lambda k: k != "targeted") if ph == "survey" else (lambda k: k == "targeted")
        for e in ws.literature():
            if e["round"] == r and want(e["kind"]):
                tid = f"{R}.{'survey' if ph == 'survey' else 'lit'}.{e['id']}"
                out.append(Task(tid, "reviewer", {"report": ws.p("literature", e["file"])}, check_report, {"lit": e}))
    elif ph == "plan":
        out.append(Task(f"{R}.plan", "planner", {"plan": rd / "plan.json"}, check_plan,
                        {"digest": rd / "digest.md"}))
    elif ph == "brief" and not ws.cfg["round"]["control"]:
        for s in slots(ws, r):
            out.append(Task(f"{R}.brief.{s['slot']}", "summarizer", {"report": rd / s["slot"] / "briefing.md"},
                            check_report, {"slot": s}))
    elif ph == "prove":
        for s in slots(ws, r):
            d = rd / s["slot"]
            out.append(Task(f"{R}.prove.{s['slot']}", "prover", {"draft": d / "draft.md", "claim": d / "claim.json"},
                            check_claim, {"slot": s}))
        if ws.team():       # a shared run does not make a finished draft wait for the slowest prover: its solo
            by = {s["slot"]: s for s in slots(ws, r)}       # verification opens as soon as it has been scored
            for slot in complete_slots(ws, st, r):
                claim = read_claim(ws, st, r, slot) or {}
                scored = not isinstance(claim.get("candidate"), dict) or (rd / slot / "gate.json").exists()
                if task_field(st, f"{R}.prove.{slot}", "state") == "done" and scored:
                    for tid, path, lens in solo_tasks(ws, r, slot):
                        out.append(Task(tid, "verifier", {"verdict": path}, check_verdict,
                                        {"slot": by[slot], "lens": lens, "early": True}))
    elif ph == "verify":
        done = complete_slots(ws, st, r)
        by = {s["slot"]: s for s in slots(ws, r)}
        for slot in done:
            for tid, path, lens in solo_tasks(ws, r, slot):
                out.append(Task(tid, "verifier", {"verdict": path}, check_verdict, {"slot": by[slot], "lens": lens}))
        if done:
            out.append(Task(f"{R}.panel", "panel", {"panel": rd / "panel.json"}, check_panel, {"slots": done}))
    elif ph == "audit":
        if complete_slots(ws, st, r):
            out.append(Task(f"{R}.audit", "auditor", {"audit": rd / "audit.json"}, check_audit))
    elif ph == "ledger_verify":
        if f"{R}.audit" not in st["failed"]:
            for i, e in enumerate(audit_entries(ws, r), 1):
                out.append(Task(f"{R}.lverify.A{i}", "ledger_verifier", {"verdict": rd / "audit" / f"A{i}.json"},
                                check_lverify, {"entry": e, "n": i}))
    elif ph == "advise":
        out.append(Task(f"{R}.advise", "advisor", {"advice": rd / "advisor.json"}, check_advisor,
                        {"log": rd / "verification_log.md"}))
    elif ph == "compare":
        out.append(Task("F.compare", "comparator", {"comparison": ws.p("final", "comparison.json")}, check_compare,
                        {"choices": final_choices(ws, st) or [None], "finalists": finalists(ws, st)}))
    elif ph in ("write", "final_audit"):
        n = st["final_try"]
        sfx = "" if n == 1 else f".{n}"
        report = ws.p("final", f"report.v{n}.md")
        if ph == "write":
            out.append(Task(f"F.write{sfx}", "writer", {"report": report}, check_report, {"n": n}))
        else:
            out.append(Task(f"F.audit{sfx}", "final_auditor", {"audit": ws.p("final", f"audit.v{n}.json")},
                            check_final_audit, {"report": report, "n": n}))
    return out


# --------------------------------------------------------------------------- phase effects

def next_id(prefix, existing) -> str:
    """The next id after the highest one already on disk (L007 -> L008)."""
    nums = [int(x[len(prefix):]) for x in existing if x.startswith(prefix) and x[len(prefix):].isdigit()]
    return f"{prefix}{max(nums, default=0) + 1:03d}"


def ensure_survey(ws, st):
    """Round 1 opens with one literature reviewer per configured survey kind."""
    if st["round"] != 1 or st["phase"] != "survey" or ws.literature():
        return
    for kind in ws.cfg["budget"]["survey"]:
        add_literature(ws, st, kind, f"Initial {kind} survey of the problem", "")


def add_literature(ws, st, kind, question, why, direction=None):
    index = ws.literature()
    lid = next_id("L", [e["id"] for e in index])
    index.append({"id": lid, "round": st["round"], "kind": kind, "question": question, "why": why,
                  "direction": direction, "file": f"{lid}.md", "status": "requested"})
    ws.write_json(ws.p("literature", "index.json"), index)
    return lid


def exit_reviews(ws, st):
    index = ws.literature()
    for e in index:
        if e["round"] == st["round"] and e["status"] == "requested":
            ok = not check_md(ws.p("literature", e["file"]))
            e["status"] = "done" if ok else "failed"
    ws.write_json(ws.p("literature", "index.json"), index)


def exit_plan(ws, st):
    r, rd = st["round"], rdir(ws, st["round"])
    if f"{rid(r)}.plan" in st["failed"]:
        halt(ws, st, f"no valid plan for round {r}; write {rd / 'plan.json'} by hand (see the prompt in "
                     f"{ws.p('prompts', rid(r) + '.plan.md')}), then run `ham resume`")
        return None
    plan = ws.read_json(rd / "plan.json")
    dirs = ws.directions()
    for d in plan.get("directions", []):
        dirs[d["id"]] = {"id": d["id"], "title": d["title"], "claim": d["claim"], "kind": d.get("kind", ""),
                         "source": d["source"], "status": "open", "round": r}
        if str(d["source"]).startswith("library:"):     # a shared idea or problem a round now works on
            from . import library
            try:
                library.mark(ws, d["source"][8:], "adopted", direction=d["id"])
            except HamError:
                pass
    for x in plan.get("park", []):
        dirs[x["id"]].update(status="parked", parked_reason=x["reason"])
    for x in plan.get("reopen", []):
        dirs[x["id"]]["status"] = "open"
    ws.write_json(ws.p("directions.json"), dirs)
    for q in plan.get("literature", []):
        add_literature(ws, st, "targeted", q["question"], q.get("why", ""), q.get("direction"))
    if plan.get("literature"):
        st["lit_due"] = False
    asked = [{"direction": s["direction"], "note": s.get("note", "")} for s in plan["slots"]]
    begin = starts(ws, st, len(asked))
    pair = combination(ws) if st.pop("combine_due", False) else None
    if pair:                # a stalled run: one more slot, to combine the best of two different lines
        a, b = pair
        did = render.free_direction(dirs)
        dirs[did] = {"id": did, "title": f"Combine {key(a)} and {key(b)}", "kind": "combine", "source": "stall",
                     "claim": f"One result built from {key(a)} ({a.get('approach')}) and {key(b)} ({b.get('approach')}) "
                              "scores better than both.", "status": "open", "round": r}
        ws.write_json(ws.p("directions.json"), dirs)
        asked.append({"direction": did, "note": ""})
        begin.append({"mode": "combine", "base": key(a), "also": [key(b)]})
    out = []
    for i, (s, b) in enumerate(zip(asked, begin), 1):
        d = rd / f"P{i}"
        (d / "evidence").mkdir(parents=True, exist_ok=True)
        (d / "work").mkdir(parents=True, exist_ok=True)
        out.append({"slot": f"P{i}", **s, "dir": ws.rel(d), "work": ws.rel(d / "work"), **b})
    ws.write_json(rd / "slots.json", out)
    return None


def exit_brief(ws, st):
    """A prover whose summarizer failed still gets a briefing: a plain list of where to look."""
    r = st["round"]
    for s in slots(ws, r) if not ws.cfg["round"]["control"] else []:
        path = rdir(ws, r) / s["slot"] / "briefing.md"
        if check_md(path):
            ws.write_text(path, render.fallback_briefing(ws, st, s))
            ws.event("fallback_briefing", round=r, slot=s["slot"])
    return None


def pending_gates(ws, st, settled_only=False) -> list:
    """What the evaluator has not scored yet: [{path, artifact, source}]. Each result is written once and then
    read from its file. While drafts are written, those are the complete drafts with a candidate; with
    settled_only, only drafts whose prove task is finished for good, because a draft that may still be redone
    must not be scored: its score would outlive it. At the end of the run, the finalists, once more."""
    r, todo = st["round"], []
    if st["phase"] == "rescore":
        for f in finalists(ws, st):
            path = ws.p("final", f"rescore.{f['id'].replace('/', '-')}.json")
            if not path.exists():
                todo.append({"path": path, "artifact": f["artifact"], "source": f["id"], "final": True})
        return todo
    for s in slots(ws, r):
        if settled_only and task_field(st, f"{rid(r)}.prove.{s['slot']}", "state") != "done":
            continue
        claim = read_claim(ws, st, r, s["slot"])
        gpath = rdir(ws, r) / s["slot"] / "gate.json"
        if claim and claim["status"] == "complete" and isinstance(claim.get("candidate"), dict) and not gpath.exists():
            todo.append({"path": gpath, "artifact": claim["candidate"]["artifact"], "source": f"{rid(r)}/{s['slot']}"})
    return todo


def evaluate(ws, job, incumbent) -> dict:
    """Score one candidate with the frozen evaluator. A candidate that would replace the champion is scored
    eval.confirm times in all and its score is the mean: one lucky run of a noisy evaluator promotes nothing.
    The last evaluation of a run uses eval.final_cmd when there is one."""
    cfg, mode = ws.cfg["eval"], ws.cfg["problem"]["mode"]
    if job.get("final"):
        return gate.run_eval(ws, job["artifact"], cfg["final_cmd"] or None)
    res = gate.run_eval(ws, job["artifact"])
    if res["ok"] and cfg["confirm"] > 1 and mode != "satisfy" and gate.better(res["score"], incumbent, mode, cfg["min_delta"]):
        runs = [res] + [gate.run_eval(ws, job["artifact"]) for _ in range(cfg["confirm"] - 1)]
        bad = next((x for x in runs if not x["ok"]), None)
        if bad:
            return {**bad, "error": f"a repeat evaluation failed: {bad.get('error')}"}
        res.update(runs=[x["score"] for x in runs], score=statistics.fmean(x["score"] for x in runs))
    return res


def run_gates(ws, todo):
    """Score candidates with the frozen evaluator. Called without the workspace lock: this can take minutes."""
    incumbent = (ws.state().get("champion") or {}).get("score")
    with ThreadPoolExecutor(max_workers=min(4, len(todo))) as ex:
        for job, res in zip(todo, ex.map(lambda job: evaluate(ws, job, incumbent), todo)):
            ws.write_json(job["path"], res)
            ws.event("scored", source=job["source"], ok=bool(res.get("ok")), score=res.get("score"),
                     seconds=res.get("seconds"), **({"final": True} if job.get("final") else {}),
                     **({} if res.get("ok") else {"error": str(res.get("error", ""))[:300]}))


def exit_verify(ws, st):
    """Decide acceptance, update the champion, write the record."""
    r, rd, R = st["round"], rdir(ws, st["round"]), rid(st["round"])
    mode, min_delta = ws.cfg["problem"]["mode"], ws.cfg["eval"]["min_delta"]
    panel = ws.read_json(rd / "panel.json", {}) if f"{R}.panel" not in st["failed"] else None
    panel_by = {d.get("slot"): d for d in (panel or {}).get("drafts", []) if isinstance(d, dict)}
    entries, before = [], {key(e): e for e in ws.record()}
    for s in slots(ws, r):
        slot, d = s["slot"], rd / s["slot"]
        claim = read_claim(ws, st, r, slot)
        e = {"round": r, "slot": slot, "direction": s["direction"], "status": "no_draft", "method": "",
             "summary": "", "claimed_score": None, "gate_ok": None, "gate_score": None, "champion": False,
             "objections": [], "confirmed": 0, "draft": ws.rel(d / "draft.md"), "work": s["work"],
             "resume": "", "t": int(time.time()), "mode": s.get("mode", "refine"), "parent": s.get("base"),
             "also": s.get("also") or [], "approach": "", "near": None,
             "node": task_field(st, f"{R}.prove.{slot}", "node"), "commit": task_field(st, f"{R}.prove.{slot}", "sub")}
        entries.append(e)
        if not claim:
            continue
        cand = claim.get("candidate") if isinstance(claim.get("candidate"), dict) else None
        twin = nearest(claim.get("approach"), [x for k, x in before.items() if k not in (e["parent"], *e["also"])])
        e.update(status=claim["status"], method=claim.get("method", ""), summary=claim.get("summary", ""),
                 resume=claim.get("resume", ""), claimed_score=(cand or {}).get("claimed_score"),
                 artifact=(cand or {}).get("artifact"), approach=str(claim.get("approach") or ""),
                 near=key(twin) if twin else None)
        if claim["status"] != "complete":
            continue
        ok = True
        if cand:
            g = ws.read_json(d / "gate.json", {"ok": False, "error": "the gate did not run"})
            e.update(gate_ok=bool(g.get("ok")), gate_score=g.get("score"))
            if not g.get("ok"):
                ok = False
                e["objections"].append({"by": "gate", "severity": "fatal", "text": g.get("error", "gate failed")})
            beat = [before[k] for k in (e["parent"], *e["also"]) if k in before] if e["mode"] == "combine" else []
            if g.get("ok") and not all(gate.better(g["score"], x["gate_score"], mode) for x in beat):
                ok = False              # a combination earns its place only by beating what it was made from
                them = ", ".join(f"{key(x)} at {x['gate_score']}" for x in beat)
                e["objections"].append({"by": "gate", "severity": "major", "text": "a combination is kept only if it "
                                        f"scores better than both results it combines ({them}); this one scored {g['score']}"})
        for tid, path, _ in solo_tasks(ws, r, slot):
            v = ws.read_json(path) if tid not in st["failed"] else None
            by = tid.split(".", 2)[2]
            if not isinstance(v, dict):
                ok = False
                e["objections"].append({"by": by, "severity": "fatal",
                                        "text": "the verifier produced no valid verdict, so the draft is unverified"})
                continue
            ok &= v.get("verdict") == "accept"
            e["confirmed"] += len(v.get("confirmed", []))
            e["objections"] += [{"by": by, **o} for o in v.get("objections", [])]
        pv = panel_by.get(slot)
        if not pv:
            ok = False
            e["objections"].append({"by": "panel", "severity": "fatal",
                                    "text": "the panel verifier produced no verdict for this draft, so it is unverified"})
        else:
            ok &= pv.get("verdict") == "accept"
            e["objections"] += [{"by": "panel", **o} for o in pv.get("objections", [])]
        e["status"] = "accepted" if ok else "rejected"

    champ = st.get("champion")
    best = None
    for e in entries:
        if e["status"] == "accepted" and e["gate_ok"]:
            if best is None or gate.better(e["gate_score"], best["gate_score"], mode):
                best = e
    st["improved"] = False
    if best and gate.better(best["gate_score"], (champ or {}).get("score"), mode, min_delta):
        tag = f"{R}-{best['slot']}"
        stored = None
        if ws.cfg["eval"]["copy_champion"]:
            stored = gate.store_copy(ws, resolve(ws, best["artifact"]), tag)
        st["champion"] = {"score": best["gate_score"], "artifact": best["artifact"], "stored": ws.rel(stored),
                          "source": f"{R}/{best['slot']}", "round": r,
                          "commit": best.get("commit"), "node": best.get("node"),
                          "previous": (champ or {}).get("score")}
        best["champion"] = True
        st["improved"] = True
        if mode == "satisfy":
            st["solved"] = True
        ws.event("champion", **st["champion"])
    for e in entries:
        ws.append_jsonl(ws.p("record.jsonl"), e)
    ws.write_json(rd / "results.json", entries)
    ws.write_text(ws.p("record.md"), render.record_md(ws))
    return None


def exit_ledger_verify(ws, st):
    """Fragments that survived verification in isolation enter the ledger; dead ends exclude directions."""
    r, R, rd = st["round"], rid(st["round"]), rdir(ws, st["round"])
    have = {e.get("origin") for e in ws.ledger()}
    dirs = ws.directions()
    outcome = []
    if f"{R}.audit" not in st["failed"]:
        results = {e["slot"]: e for e in (ws.read_json(rd / "results.json") or [])}
        for i, entry in enumerate(audit_entries(ws, r), 1):
            origin, tid = f"{R}/A{i}", f"{R}.lverify.A{i}"
            v = ws.read_json(rd / "audit" / f"A{i}.json") if tid not in st["failed"] else None
            confirmed = isinstance(v, dict) and v.get("verdict") == "confirm"
            reason = v.get("reason", "") if isinstance(v, dict) else "no valid verdict"
            shown = task_field(st, tid, "wording")
            if confirmed and shown and shown != wording(entry):
                confirmed, reason = False, "the entry's wording changed after it was verified, so the verdict is void"
            outcome.append({"origin": origin, "confirmed": confirmed, "statement": entry["statement"], "reason": reason})
            if not confirmed or origin in have:
                continue
            slots_ = [str(src).split("/")[-1].split(":")[0] for src in entry.get("sources", [])]
            gated = entry["kind"] == "result" and any(
                (results.get(x) or {}).get("gate_ok") and (results.get(x) or {}).get("status") == "accepted" for x in slots_)
            claim_type = ("checked" if gated else
                          "reproduced" if entry.get("claim_type") == "reproduced" and v.get("basis") == "reran" else
                          "interpretive")
            eid = next_id("E", [e["id"] for e in ws.ledger()])
            made = [w for w in (who(ws, st, f"{R}.prove.{x}") for x in slots_) if w]
            # Everyone who checked it: its own verifier, and whoever accepted a draft it comes from. What counts
            # is how many of them answer to someone other than its producers.
            checks = [tid] + [t for x in slots_ if (results.get(x) or {}).get("status") == "accepted"
                              for t in [f"{R}.panel"] + [t for t, _, _ in solo_tasks(ws, r, x)]]
            others = [w for w in (who(ws, st, t) for t in checks)
                      if w and w["owner"] not in {m["owner"] for m in made}]
            new = {"id": eid, "kind": entry["kind"], "statement": entry["statement"],
                   "conditions": entry.get("conditions", ""), "evidence": entry.get("evidence", []),
                   "sources": entry.get("sources", []), "excludes": entry.get("excludes", []), "origin": origin,
                   "round": r, "verified_by": tid, "t": int(time.time()), "claim_type": claim_type,
                   "wording": wording(entry), "supersedes": entry.get("supersedes", []),
                   "produced_by": made, "verifier": who(ws, st, tid),
                   "independent": len({w["owner"] for w in others}),
                   "families": sorted({w["family"] for w in others if w.get("family")})}
            ws.append_jsonl(ws.p("ledger.jsonl"), new)
            ws.event("ledger_added", id=eid, what=new["kind"], how=claim_type, statement=new["statement"][:300])
            supersede(ws, dirs, new)
            for d in entry.get("excludes", []):
                if d in dirs and entry["kind"] == "dead_end":
                    dirs[d].update(status="excluded", excluded_by=eid)
    ws.write_json(ws.p("directions.json"), dirs)
    ws.write_json(rd / "ledger_outcome.json", outcome)
    ws.write_text(ws.p("ledger.md"), render.ledger_md(ws))
    ws.write_text(ws.p("record.md"), render.record_md(ws))
    return None


def exit_advise(ws, st):
    """Apply the advisor's standing instructions, close the round, decide whether the run continues."""
    r, R, rd = st["round"], rid(st["round"]), rdir(ws, st["round"])
    adv = ws.read_json(rd / "advisor.json") if f"{R}.advise" not in st["failed"] else None
    if isinstance(adv, dict):
        items, change = standing_items(ws), adv.get("standing") or {}
        for x in change.get("retire", []):
            next(i for i in items if i["id"] == x["id"]).update(retired={"round": r, "why": x["why"]})
        for x in change.get("add", []):
            items.append({"id": next_id("S", [i["id"] for i in items]), "role": x["role"], "text": x["text"].strip(),
                          "evidence": x["evidence"], "round": r})
        ws.write_json(ws.p("standing", "log.json"), items)
        for role in STANDING_ROLES:
            ws.write_text(ws.p("standing", f"{role}.md"), "".join(
                f"- [{i['id']}] {i['text']}\n" for i in items if i["role"] == role and not i.get("retired")))
        st["advice"] = adv.get("allocation", "")
    # A stall changes what the next round does, in steps: after one round without a better champion one more
    # slot explores (see explorers()); every stall_rounds-th such round the next plan must also ask the
    # literature a question, and gets one slot that combines the best results of two different lines.
    st["stall"] = 0 if st.get("improved") else st["stall"] + 1
    every = ws.cfg["budget"]["stall_rounds"]
    if st["stall"] and every and st["stall"] % every == 0:
        st["lit_due"] = st["combine_due"] = True
    ws.write_text(rd / "summary.md", render.round_summary(ws, st))
    ws.event("round_closed", round=r, improved=st.get("improved", False), stall=st["stall"])

    why = stop_reason(ws, st)
    if why:
        st["stop_reason"] = why
        return "rescore"
    forget(st)
    st["round"] += 1
    return "plan"


def forget(st):
    """A closed round's tasks are history: take them out of the lease table. The board's own tasks stay."""
    for tid in [t for t, rec in st["tasks"].items() if "item" not in rec]:
        del st["tasks"][tid]


def budget(ws, st) -> dict:
    """The live budget: config.toml plus whatever `ham extend` added."""
    b, x = ws.cfg["budget"], st.get("extra", {})
    return {"rounds": b["rounds"] + x.get("rounds", 0), "calls": b["calls"] + x.get("calls", 0)}


def stop_reason(ws, st):
    b, e = budget(ws, st), ws.cfg["eval"]
    champ = st.get("champion") or {}
    if st.get("stop"):
        return "stop requested"
    if st.get("solved"):
        return "a candidate cleared verification and the gate"
    if gate.reached(champ.get("score"), e.get("target"), ws.cfg["problem"]["mode"]):
        return f"target {e['target']} reached"
    if st["round"] >= b["rounds"]:
        return f"round budget ({b['rounds']}) used"
    if st["calls"] >= b["calls"]:
        return f"agent-call budget ({b['calls']}) used"
    return None


def exit_compare(ws, st):
    c = ws.read_json(ws.p("final", "comparison.json")) if "F.compare" not in st["failed"] else None
    choices = final_choices(ws, st)
    sel = c.get("selected") if isinstance(c, dict) else None
    st["selected"] = sel if sel in choices else (choices[0] if choices else None)
    adopt_selected(ws, st)
    return None


def adopt_selected(ws, st):
    """One result stands for the run: the one the last evaluation put first. When that is not the champion, it
    becomes the champion, so the report, the champion's artifact and the code later work starts from all name
    the same thing."""
    champ, sel = st.get("champion") or {}, st.get("selected")
    e = next((x for x in ws.record() if key(x) == sel), None)
    if e is None or champ.get("source") == sel:
        return
    scores, was = {f["id"]: f["score"] for f in finalists(ws, st)}, champ.get("source")
    why = "" if was not in scores else ", which scores the same" if scores[was] == scores[sel] else \
        ", which the run's last evaluation put behind it"
    stored = gate.store_copy(ws, resolve(ws, e["artifact"]), sel.replace("/", "-")) if ws.cfg["eval"]["copy_champion"] else None
    st["champion"] = {"score": e["gate_score"], "artifact": e["artifact"], "stored": ws.rel(stored),
                      "source": sel, "round": e["round"], "commit": e.get("commit"),
                      "node": e.get("node"), "previous": champ.get("score"),
                      "reason": f"selected for the report over {was}{why}"}
    ws.append_jsonl(ws.p("record.jsonl"), {**e, "champion": True})
    ws.write_text(ws.p("record.md"), render.record_md(ws))
    ws.event("champion", **st["champion"])


def exit_write(ws, st):
    return None


def exit_final_audit(ws, st):
    n = st["final_try"]
    sfx = "" if n == 1 else f".{n}"
    v = ws.read_json(ws.p("final", f"audit.v{n}.json")) if f"F.audit{sfx}" not in st["failed"] else None
    passed = isinstance(v, dict) and v.get("verdict") == "accept"
    report = ws.p("final", f"report.v{n}.md")
    if not passed and n < 2 and report.exists():
        st["final_try"] = n + 1
        return "write"
    if report.exists():
        shutil.copyfile(report, ws.p("final", "report.md"))
    st["report_audited"] = passed
    st["status"] = "done"
    forget(st)
    ws.event("done", reason=st.get("stop_reason"), audited=passed)
    return None


EXIT = {"survey": exit_reviews, "plan": exit_plan, "literature": exit_reviews, "brief": exit_brief,     # a phase
        "verify": exit_verify, "ledger_verify": exit_ledger_verify, "advise": exit_advise,     # not here just ends
        "compare": exit_compare, "write": exit_write, "final_audit": exit_final_audit}


# --------------------------------------------------------------------------- the control surface

def halt(ws, st, reason):
    st["status"], st["halt_reason"] = "halted", reason
    ws.event("halted", reason=reason)


def view(ws, st, tasks=(), note="", waiting=()):
    return {"done": st["status"] in ("done", "halted", "off"), "status": st["status"], "round": st["round"],
            "phase": st["phase"], "tasks": list(tasks), "note": note or st.get("halt_reason", ""),
            "champion": (st.get("champion") or {}).get("score"), "calls": st["calls"], "waiting": list(waiting)}


def task_field(st, tid, key):
    return (st.get("tasks", {}).get(tid) or {}).get(key)


CAP = {"planner": "plan", "prover": "prove", "verifier": "verify", "panel": "verify", "ledger_verifier": "verify"}


def policy(ws, st, t: Task) -> dict:
    """What a hub needs to lease this task and to accept its result, fixed when the task is issued: the
    capability it takes, the tasks whose authors it judges, what it may write, how long it should take."""
    R, rd = rid(st["round"]), ws.rel(rdir(ws, st["round"]))
    lim, slot = ws.cfg["limits"], t.ctx.get("slot") or {}
    prefixes, judges, authors, code, minutes = [], [], [], False, 0
    deny = []
    if t.role == "prover":      # its directory also holds what the hub and its verifiers write: not the prover's
        prefixes, code, minutes = [slot["dir"] + "/"], True, lim["prover_minutes"]
        deny = [f"{slot['dir']}/{x}" for x in ("gate.json", "briefing.md", "verdict", "verify.")]
    elif t.role == "verifier":
        prefixes, judges, minutes = [f"{slot['dir']}/verify.{t.id}/"], [f"{R}.prove.{slot['slot']}"], lim["verifier_minutes"]
    elif t.role == "panel":         # reads every draft: best done by someone who wrote none of them
        judges = [f"{R}.prove.{s}" for s in t.ctx.get("slots", [])]
        prefixes, minutes = [f"{rd}/panel/"], lim["verifier_minutes"]
    elif t.role == "ledger_verifier":
        sources = [str(src).split("/")[-1].split(":")[0] for src in (t.ctx.get("entry") or {}).get("sources", [])]
        judges = [f"{R}.audit"] + [f"{R}.prove.{s}" for s in sources]
        prefixes, minutes = [f"{rd}/audit/scratch.{t.id}/"], lim["verifier_minutes"]
    elif t.role == "comparator":    # chooses among results: best done by someone who produced none of them
        chosen = {f["id"] for f in t.ctx.get("finalists") or []}
        authors = sorted({e.get("node") for e in ws.record() if key(e) in chosen} - {None})
    elif t.role == "final_auditor":         # audits the report: not by whoever wrote it
        n = t.ctx.get("n", 1)
        judges = ["F.write" if n == 1 else f"F.write.{n}"]
    out = {"cap": CAP.get(t.role, "review"), "judges": judges, "files": sorted(ws.rel(p) for p in t.outputs.values()),
           "prefixes": prefixes, "code": code, "minutes": minutes}
    if authors:                             # their tasks are history by now: named, not looked up
        out["authors"] = authors
    if deny:
        out["deny"] = deny
    if t.role == "ledger_verifier":         # the verdict will be about this wording and no other
        out["wording"] = wording(t.ctx.get("entry") or {})
    return out


def wording(entry) -> str:
    """A fingerprint of exactly what a ledger entry asserts and under which conditions."""
    text = json.dumps([entry.get("kind"), entry.get("statement"), entry.get("conditions")], sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def who(ws, st, tid) -> dict | None:
    """Who did a task, for the record: node, owner, agent, and whether it was a check of their own work."""
    rec = (st.get("tasks") or {}).get(tid) or {}
    if not rec.get("node"):
        return None
    m = ((ws.team() or {}).get("members") or {}).get(rec["node"]) or {}
    return {"node": rec["node"], "owner": m.get("owner") or rec["node"], "agent": m.get("agent"),
            **({"family": m["family"]} if m.get("family") else {}),
            **({"self_check": True} if rec.get("self_check") else {})}


def supersede(ws, dirs, entry):
    """A new entry replaces older ones. Nothing is deleted: the old entries stay in the ledger, marked by what
    replaced them. A direction that only an overturned dead end excluded is open again."""
    for old in entry.get("supersedes", []):
        for d in dirs.values():
            if d.get("excluded_by") == old and d["id"] not in entry.get("excludes", []):
                d.update(status="open", reopened_by=entry["id"])
                d.pop("excluded_by", None)


def issue(ws, st, t: Task, errors, now=0):
    """Open a task (or reopen it after output that failed validation) and write its prompt and descriptor."""
    n = st["issued"].get(t.id, 0) + 1
    st["issued"][t.id] = n
    st["calls"] += 1
    old = st["tasks"].get(t.id) or {}
    st["tasks"][t.id] = {"state": "open", "attempt": n, "role": t.role, "node": None, "lease": None, "until": 0,
                         "expiries": old.get("expiries", 0), "base": None, "sub": None, "opened": now,
                         "errors": list(errors[:12]) if n > 1 else [], "last_node": old.get("node"),
                         **policy(ws, st, t)}
    ws.event("task_open", task=t.id, cap=st["tasks"][t.id]["cap"])
    if t.role == "planner":
        ws.write_text(t.ctx["digest"], render.digest(ws, st))
    elif t.role == "advisor":
        ws.write_text(t.ctx["log"], render.verification_log(ws, st))
    path = ws.p("prompts", f"{t.id}.md")
    ws.write_text(path, render.prompt(ws, st, t, errors if n > 1 else []))
    ws.write_json(ws.p("prompts", f"{t.id}.json"),
                  {"id": t.id, "role": t.role, "attempt": n, "outputs": {k: ws.rel(v) for k, v in t.outputs.items()},
                   "ctx": json.loads(json.dumps(t.ctx, default=str).replace(str(ws.root) + "/", ""))})
    hint = ws.cfg["models"].get(t.role) or ws.cfg["models"].get("default") or {}
    return {"id": t.id, "role": t.role, "attempt": n, "prompt_file": str(path),
            "prompt": f"Read {path} and follow it exactly.", "model": hint.get("model"), "effort": hint.get("effort")}


def step(ws: Workspace, now=None, gates=True) -> dict:
    """Advance the rounds as far as they go; return the tasks just issued.

    Tasks are leased to nodes and come back one by one, so a task is looked at only once it has been handed in,
    and the call is safe at any time. With gates=False it stops where candidates need scoring instead of running
    the evaluator itself, and leaves `gates_due` in the state for whoever does that work.
    """
    now = int(time.time()) if now is None else now
    for _ in range(64):
        with ws.lock():
            out = _step_locked(ws, now)
        if isinstance(out, dict):
            return out
        if not gates:
            return view(ws, ws.state(), note="candidates are waiting to be scored")
        run_gates(ws, out)   # outside the lock; the next pass finds gate.json and moves on
    raise HamError("step() did not settle; state.json is inconsistent")


def _step_locked(ws, now):
    st = ws.state()
    if st["status"] in ("done", "halted", "off"):
        return view(ws, st)
    if not ws.p("frozen.json").exists():
        raise HamError("the evaluator is not frozen yet: review config.toml and problem.md, then run `ham freeze`")
    retries = int(ws.cfg["round"]["retries"])
    limit = (ws.cfg["round"]["prove_deadline_minutes"] or 3 * ws.cfg["limits"]["prover_minutes"]) * 60
    for _ in range(64):
        bad = ws.tampered()
        if bad:
            halt(ws, st, "protected files changed since `ham freeze`: " + "; ".join(bad[:8]) +
                 ". If the change is yours, run `ham freeze` then `ham resume`; otherwise restore the files.")
            ws.save_state(st)
            return view(ws, st)
        ensure_survey(ws, st)
        st.setdefault("phase_since", now)
        pending, waiting, blocking = [], [], 0
        for t in tasks_for(ws, st):
            if t.id in st["failed"]:
                continue
            rec = st["tasks"].get(t.id)
            if rec is None:
                pending.append((t, ["not issued yet"]))
            elif rec["state"] in ("open", "leased"):
                if t.role == "prover" and now - st["phase_since"] > limit:
                    st["failed"].append(t.id)       # the round goes on with the drafts it has; this slot is
                    rec["state"] = "failed"         # recorded as having produced none
                    ws.event("task_failed", task=t.id, problems=["no draft within the round's time for drafts"])
                    continue
                waiting.append({"id": t.id, "role": t.role, "state": rec["state"], "node": rec["node"]})
                blocking += not t.ctx.get("early")  # a verification opened early does not hold the phase
            else:
                errs = t.problems(ws, st)
                if errs:
                    pending.append((t, errs))
                else:
                    rec["state"] = "done"
        issued = []
        for t, errs in pending:
            if st["issued"].get(t.id, 0) <= retries:
                issued.append(issue(ws, st, t, errs, now))
            else:
                st["failed"].append(t.id)
                st["tasks"].setdefault(t.id, {})["state"] = "failed"
                ws.event("task_failed", task=t.id, problems=errs[:5])
        if st["phase"] in ("prove", "rescore") and not issued:
            todo = pending_gates(ws, st, settled_only=bool(blocking))   # score finished drafts while others are
            st["gates_due"] = bool(todo)                                # still being written
            if todo:
                ws.save_state(st)
                return todo
        if issued or blocking:
            ws.save_state(st)
            return view(ws, st, issued, f"waiting on {len(waiting)} task(s)" if waiting else "", waiting)
        phase = st["phase"]
        nxt = EXIT[phase](ws, st) if phase in EXIT else None
        if st["status"] == "running":
            if nxt is None:
                order = ROUND_PHASES if phase in ROUND_PHASES else FINAL_PHASES
                nxt = order[order.index(phase) + 1]
            st["phase"], st["phase_since"] = nxt, now
            ws.event("phase", round=st["round"], phase=nxt)
        ws.save_state(st)
        if st["status"] != "running":
            return view(ws, st)
    raise HamError("step() did not settle; state.json is inconsistent")


# --------------------------------------------------------------------------- setup and human controls

def init(root, name, mode, eval_cmd) -> Workspace:
    root = Path(root).resolve()
    d = root / WS
    if (d / "config.toml").exists():
        raise HamError(f"{d} already exists")
    for sub in ("rounds", "literature", "standing", "prompts", "final"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    tpl = render.HERE / "templates"
    cfg = (tpl / "config.toml").read_text().replace("{{name}}", name).replace("{{mode}}", mode)
    (d / "config.toml").write_text(cfg.replace("{{eval_cmd}}", eval_cmd.replace("\\", "\\\\").replace('"', '\\"')))
    (d / "problem.md").write_text((tpl / "problem.md").read_text().replace("{{name}}", name))
    (d / ".gitignore").write_text("wt/\nlogs/\nlocal/\nsub/\nchampion/\nrounds/*/*/work/\n*.tmp\n.lock\n")
    for role in STANDING_ROLES:
        (d / "standing" / f"{role}.md").write_text("")
    ws = Workspace(root)
    ws.write_json(ws.p("directions.json"), {})
    ws.write_json(ws.p("literature", "index.json"), [])
    ws.write_text(ws.p("record.md"), render.record_md(ws))
    ws.write_text(ws.p("ledger.md"), render.ledger_md(ws))
    b = ws.cfg["budget"]
    ws.save_state({"version": 1, "status": "off" if mode == "none" else "running", "round": 1, "phase": "survey" if b["survey"] else "plan",
                   "calls": 0, "issued": {}, "failed": [], "stall": 0, "lit_due": False, "improved": False,
                   "champion": None, "solved": False, "stop": False, "final_try": 1, "advice": "",
                   "extra": {"rounds": 0, "calls": 0}, "tasks": {},
                   "created": int(time.time())})
    ws.event("init", name=name, mode=mode)
    return ws


def set_baseline(ws, artifact) -> dict:
    st = ws.state()
    res = gate.run_eval(ws, artifact)
    if not res["ok"]:
        raise HamError(f"baseline failed the gate: {res.get('error')}\n{res.get('stdout_tail', '')}{res.get('stderr_tail', '')}")
    champ = st.get("champion")
    if champ and not gate.better(res["score"], champ["score"], ws.cfg["problem"]["mode"]):
        raise HamError(f"baseline scores {res['score']}, which does not beat the current champion {champ['score']}")
    stored = gate.store_copy(ws, resolve(ws, artifact), "baseline") if ws.cfg["eval"]["copy_champion"] else None
    st["champion"] = {"score": res["score"], "artifact": ws.rel(artifact), "stored": ws.rel(stored),
                      "source": "baseline", "round": 0, "previous": (champ or {}).get("score")}
    st.setdefault("baseline", res["score"])
    ws.write_json(ws.p("baseline.json"), res)
    ws.save_state(st)
    ws.event("baseline", score=res["score"], artifact=str(artifact))
    return res


def ledger_add(ws, kind, statement, conditions, evidence, excludes=(), supersedes=()) -> str:
    """A human-vouched ledger entry: how facts known before the run (closed experiments, rules) get in, and how
    a person overturns an entry that turned out wrong (it stays in the ledger, marked as superseded)."""
    st = ws.state()
    dirs = ws.directions()
    for d in excludes:
        if d not in dirs:
            raise HamError(f"unknown direction {d}")
    known = {e["id"] for e in ws.ledger()}
    for old in supersedes:
        if old not in known:
            raise HamError(f"no ledger entry {old} to supersede")
    eid = next_id("E", list(known))
    entry = {"id": eid, "kind": kind, "statement": statement, "conditions": conditions, "evidence": list(evidence),
             "sources": ["human"], "excludes": list(excludes), "origin": f"human/{eid}", "round": st["round"],
             "verified_by": "human", "t": int(time.time()), "claim_type": "vouched", "supersedes": list(supersedes),
             "wording": wording({"kind": kind, "statement": statement, "conditions": conditions})}
    ws.append_jsonl(ws.p("ledger.jsonl"), entry)
    ws.event("ledger_added", id=eid, what=kind, how="vouched", statement=statement[:300])
    supersede(ws, dirs, entry)
    if kind == "dead_end":
        for d in excludes:
            dirs[d].update(status="excluded", excluded_by=eid)
    ws.write_json(ws.p("directions.json"), dirs)
    ws.save_state(st)
    ws.write_text(ws.p("ledger.md"), render.ledger_md(ws))
    return eid


def superseded(ledger) -> dict:
    """{old id: the id that replaced it}."""
    return {old: e["id"] for e in ledger for old in e.get("supersedes", [])}


def near(statement, ledger) -> list:
    """Ids of live entries that say nearly the same thing."""
    import difflib
    gone = superseded(ledger)
    return [e["id"] for e in ledger if e["id"] not in gone and
            difflib.SequenceMatcher(None, statement.lower(), e["statement"].lower()).ratio() > 0.85]


def direction_add(ws, title, claim, source="human") -> str:
    st = ws.state()
    dirs = ws.directions()
    did = render.free_direction(dirs)
    dirs[did] = {"id": did, "title": title, "claim": claim, "kind": "", "source": source,
                 "status": "open", "round": st["round"]}
    ws.write_json(ws.p("directions.json"), dirs)
    return did


def extend(ws, rounds=0, calls=0):
    """Add budget; a finished run goes back to planning the next round."""
    st = ws.state()
    st["extra"]["rounds"] += rounds
    st["extra"]["calls"] += calls
    if st["status"] == "done" or st["phase"] in FINAL_PHASES:
        if stop_reason(ws, {**st, "stop": False, "solved": False}):
            raise HamError("still over budget or at target after extending; add more rounds/calls")
        st.update(status="running", phase="plan", round=st["round"] + 1, stop=False, solved=False, final_try=1)
        archive = ws.p("final", f"upto-{rid(st['round'] - 1)}")
        if ws.p("final").exists() and not archive.exists():
            files = [f for f in ws.p("final").iterdir() if f.is_file()]
            archive.mkdir()
            for f in files:
                f.rename(archive / f.name)
        for k in [k for k in st["issued"] if k.startswith("F.")]:
            del st["issued"][k]
        st["failed"] = [k for k in st["failed"] if not k.startswith("F.")]
    ws.save_state(st)
    ws.event("extend", rounds=rounds, calls=calls)
    return st


def resume(ws):
    st = ws.state()
    if st["status"] != "halted":
        raise HamError(f"the run is {st['status']}, not halted")
    r = st["round"]
    tid = f"{rid(r)}.plan"
    if st["phase"] == "plan" and tid in st["failed"]:
        t = tasks_for(ws, st)[0]
        errs = t.problems(ws, st)
        if errs:
            raise HamError("plan.json is still not valid:\n  " + "\n  ".join(errs))
        st["failed"].remove(tid)
    st["status"] = "running"
    st.pop("halt_reason", None)
    for rec in st["tasks"].values():        # nodes are back, the person says: open tasks wait afresh
        if rec["state"] == "open":
            rec["opened"] = int(time.time())
    ws.save_state(st)
    ws.event("resumed")
    return st
