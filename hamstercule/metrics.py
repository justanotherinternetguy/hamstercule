"""What a run can say about itself: how often leases lapse, work comes back, reviewers disagree, and checks of
one's own work had to be accepted. Computed from the files a run already keeps; nothing is collected elsewhere.

These are the numbers to watch before trusting a setup with more agents: no published study covers verified
collaboration between agents of different owners, so a run has to measure itself.
"""
from __future__ import annotations

import bisect
import json
import math
import random
import statistics
from collections import Counter

from . import board, stream
from .engine import family, superseded
from .hub import MEASURE_KINDS, measure

NOT_MEASURED = [
    "catch rate on planted errors: plant a known-wrong change or entry and see whether review rejects it",
    "the same work by one agent on the same budget: the baseline every multi-agent number should be read against",
    'what the rounds add over plain sampling: run the same problem with round.control = "independent" (provers '
    'share nothing) and "random" (each sees three earlier accepted results drawn at random), and compare the '
    "champions at the same number of agent calls",
]


def rate(part, whole):
    return round(part / whole, 3) if whole else None


def sent_back_why(e) -> str:
    """Why the hub sent a task back, in four words: conflict, check, already_present or other."""
    why = " ".join(map(str, e.get("why") or []))
    return "conflict" if "conflicts in" in why else "check" if "the check" in why else \
        "already_present" if "already there" in why else "other"


def spread(xs) -> dict:
    """Median and p90 (nearest rank) of the values there are, and how many: a missing value is skipped, never 0."""
    xs = sorted(xs)
    return {"median": statistics.median(xs) if xs else None,
            "p90": xs[math.ceil(0.9 * len(xs)) - 1] if xs else None, "n": len(xs)}


def task_kind(ws, tid) -> str:
    """do, research, review, triage, prove, ...: a board task's kind from its descriptor, any other from its id."""
    item, _, part = str(tid).partition(".")
    part = part.split(".")[0]
    if part == "do":
        return (board.descriptor(ws, item) or {}).get("kind") or "do"
    return part or "other"


def agents(ws, ev) -> dict:
    """What each agent process run did, as its node measured it (stream.Activity's `measure`): the snapshot of each
    run with the highest seq, from `agent_measure` events (the final one, which wins a tie) and the `measure` inside
    `agent_activity`; what became of the work it was part of; and totals per program. `agent_activity` from nodes
    too old to measure is only counted, since it cannot be put down to a program."""
    best, first, last, legacy = {}, {}, {}, {}
    for i, e in enumerate(ev):
        if e["event"] == "agent_measure":
            m, final = measure(e), 1
        elif e["event"] == "agent_activity" and "measure" in e:
            m, final = measure(e["measure"]), 0
        else:
            if e["event"] == "agent_activity":
                c = e.get("calls")
                legacy[str(e.get("task"))] = legacy.get(str(e.get("task")), 0) + \
                    (c if isinstance(c, int) and not isinstance(c, bool) and c > 0 else 0)
            continue
        if not m:
            continue
        first.setdefault(m["run"], i)
        last[m["run"]] = i
        if m["run"] not in best or (m["seq"], final) >= best[m["run"]][0]:
            best[m["run"]] = ((m["seq"], final), {"task": e.get("task"), "node": e.get("node"), **m})
    # where each task's work went, in the order of the log (`t` is whole seconds, so it ties)
    handed, verdicts = {}, {}
    for i, e in enumerate(ev):
        if e["event"] in ("submitted", "lease_released", "lease_expired"):
            handed.setdefault((e.get("task"), e.get("node")), []).append(i)
        elif e["event"] in ("task_completed", "task_sent_back"):
            verdicts.setdefault(e.get("task"), []).append(i)
    opened, scored = {}, {}
    for i, e in enumerate(ev):
        if e["event"] in ("task_open", "leased"):
            opened.setdefault(e.get("task"), []).append((i, e.get("arms")))
        elif e["event"] == "seed_scored" and isinstance(e.get("off"), bool):
            scored[e.get("task")] = e["off"]
    after = lambda idx, i: idx[bisect.bisect_right(idx, i)] if idx and idx[-1] > i else None
    runs = []
    for run, (_, r) in sorted(best.items(), key=lambda kv: last[kv[0]]):
        r = {k: r[k] for k in ("v", "task", "node", "program", "run", "ended", "elapsed_ms", "calls", "child", "failed",
                               "kinds", "contains", "first_edit_attempt_ms", "first_edit_ms", "before_edit")}
        r["v"] = r["v"] if isinstance(r["v"], int) and not isinstance(r["v"], bool) else 0
        r["kind"], r["seq"] = task_kind(ws, r["task"]), best[run][1]["seq"]
        if r["kind"] == "do":
            r["arms"] = arms_of(opened, scored, r["task"], first[run])
        r["outcome"] = "not_handed_in"
        j = after(handed.get((r["task"], r["node"])), last[run])
        if j is not None and ev[j]["event"] == "submitted":
            item = str(r["task"]).split(".")[0]        # a board task's verdict names the item, not the lease
            k = after(sorted(set(verdicts.get(item, [])) | set(verdicts.get(r["task"], []))), j)
            if k is None:
                r["outcome"] = "pending"
            elif ev[k]["event"] == "task_completed":
                r["outcome"] = "landed"
            else:
                r["outcome"], r["reason"] = "sent_back", sent_back_why(ev[k])
        runs.append(r)

    def totals(group):
        out = {}
        for prog in sorted({r["program"] for r in group}):
            out[prog] = {f"v{v}": tally([r for r in group if r["program"] == prog and r["v"] == v])
                         for v in sorted({r["v"] for r in group if r["program"] == prog})}
            out[prog]["versions"] = {k: t["runs"] for k, t in out[prog].items()}
        return out

    def tally(mine):
        done = [r for r in mine if r["ended"]]
        landed = sum(r["outcome"] == "landed" for r in mine)
        back = [r for r in mine if r["outcome"] == "sent_back"]
        before = [r["before_edit"] for r in done if r["before_edit"]]
        kinds = {k: sum(r["kinds"][k] for r in mine) for k in MEASURE_KINDS}
        calls = sum(r["calls"] for r in mine)
        return {"runs": len(mine), "ended": len(done),
                "with_edit": sum(r["first_edit_ms"] is not None for r in mine),
                "no_edit": sum(r["first_edit_ms"] is None for r in done),
                "landed": landed, "sent_back": len(back), "settled": landed + len(back),
                "rework_rate": rate(len(back), landed + len(back)),
                "sent_back_why": dict(Counter(r["reason"] for r in back)),
                "pending": sum(r["outcome"] == "pending" for r in mine),
                "not_handed_in": sum(r["outcome"] == "not_handed_in" for r in mine),
                **{k: spread(r[k] for r in done if r[k] is not None)
                   for k in ("elapsed_ms", "first_edit_ms", "calls")},
                "before_edit": {**{k: spread(b[k] for b in before)["median"]
                                   for k in ("calls", "read", "search")}, "n": len(before)},
                "kinds": kinds, "calls_total": calls, "unknown_share": rate(kinds["unknown"], calls)}

    ab, pooled = {}, {}
    ended_do = [r for r in runs if r["kind"] == "do" and r["ended"]]
    for v in sorted({r["v"] for r in ended_do}):
        mine = [r for r in ended_do if r["v"] == v]
        for prog in sorted({r["program"] for r in mine}):
            ab.setdefault(prog, {})[f"v{v}"] = ab_block([r for r in mine if r["program"] == prog])
        pooled[f"v{v}"] = {"label": "exploratory", **ab_block(mine, p_values=True)}
    return {"runs": runs, "by_program": totals([r for r in runs if r["kind"] == "do"]),
            "by_program_other_kinds": totals([r for r in runs if r["kind"] != "do"]),
            "ab": ab, "ab_pooled": pooled,
            "legacy": {"tasks": len(legacy), "calls": sum(legacy.values())}}


ARMS = ("seed", "map")
CELLS = tuple(f"seed_{s}/map_{m}" for s in ("on", "off") for m in ("on", "off"))
MIN_SIDE = 5            # runs on each side of a factor before its main effect is given
SHUFFLES = 2000


def arms_of(opened, scored, task, upto) -> dict:
    """Which A/B arm a `do` run was in, for the seed and the code map: from the `arms` of the latest `task_open` or
    `leased` event of its task at or before the run started (`opened`: task -> [(index, arms)]), else (seed only)
    from its item's `seed_scored.off` (`scored`: item -> off), else unknown. Never from the task number: the
    switches can change between loops, and parity would confound the two arms."""
    item = str(task).split(".")[0]
    out = {a: "unknown" for a in ARMS}
    seen = sorted(opened.get(task, []) + (opened.get(item, []) if item != task else []))
    k = bisect.bisect_right([i for i, _ in seen], upto)
    if k and isinstance(seen[k - 1][1], dict):
        for a in ARMS:
            if isinstance(seen[k - 1][1].get(a), bool):
                out[a] = "on" if seen[k - 1][1][a] else "off"
    if out["seed"] == "unknown" and item in scored:
        out["seed"] = "off" if scored[item] else "on"
    return out


def side(rs) -> dict:
    med = lambda xs: statistics.median(xs) if xs else None
    return {"n": len(rs), "first_edit_ms": med([r["first_edit_ms"] for r in rs if r["first_edit_ms"] is not None]),
            "elapsed_ms": med([r["elapsed_ms"] for r in rs if r["elapsed_ms"] is not None]),
            "before_edit_read": med([r["before_edit"]["read"] for r in rs if r["before_edit"]])}


def permutation_p(on, off) -> float | None:
    """Two-sided permutation p-value of the difference in medians, seeded so that it is the same every time."""
    if not on or not off:
        return None
    obs = abs(statistics.median(on) - statistics.median(off))
    xs, rng, hits = list(on) + list(off), random.Random(0), 0
    for _ in range(SHUFFLES):
        rng.shuffle(xs)
        hits += abs(statistics.median(xs[:len(on)]) - statistics.median(xs[len(on):])) >= obs - 1e-9
    return round((hits + 1) / (SHUFFLES + 1), 4)


def ab_block(rs, p_values=False) -> dict:
    """The seed x code-map 2x2 over ended `do` runs: the four cells (and those whose arm is unknown), and each
    factor's main effect pooled over the other, given only when each side has MIN_SIDE runs."""
    cells = {}
    for key in CELLS + ("unknown",):
        mine = [r for r in rs if key == ("unknown" if "unknown" in r["arms"].values()
                                         else f"seed_{r['arms']['seed']}/map_{r['arms']['map']}")]
        landed = sum(r["outcome"] == "landed" for r in mine)
        back = sum(r["outcome"] == "sent_back" for r in mine)
        before = [r["before_edit"]["read"] for r in mine if r["before_edit"]]
        cells[key] = {"n": len(mine), "first_edit_ms": spread(r["first_edit_ms"] for r in mine
                                                               if r["first_edit_ms"] is not None),
                      "before_edit_read": statistics.median(before) if before else None,
                      "elapsed_ms": spread(r["elapsed_ms"] for r in mine if r["elapsed_ms"] is not None),
                      "landed": landed, "sent_back": back, "rework_rate": rate(back, landed + back)}
    effects = {}
    for a in ARMS:
        on = [r for r in rs if r["arms"][a] == "on"]
        off = [r for r in rs if r["arms"][a] == "off"]
        e = {"on": side(on), "off": side(off), "delta": None}
        if len(on) >= MIN_SIDE and len(off) >= MIN_SIDE:
            e["delta"] = {k: None if e["on"][k] is None or e["off"][k] is None else e["on"][k] - e["off"][k]
                          for k in ("first_edit_ms", "elapsed_ms", "before_edit_read")}
            if p_values:
                e["p_first_edit"] = permutation_p([r["first_edit_ms"] for r in on if r["first_edit_ms"] is not None],
                                                  [r["first_edit_ms"] for r in off if r["first_edit_ms"] is not None])
        else:
            e["why"] = "n too small"
            if p_values:
                e["p_first_edit"] = None
        effects[a] = e
    return {"cells": cells, "effects": effects}


BASELINE_REWORK = (0.14, 0.16)  # share of settled board tasks sent back in loop 1, before any intervention
DRIFT_POINTS = 5                # an unknown-share gap past this many percentage points is drift
COMPARED = ("first_edit_ms", "before_edit_read", "calls", "unknown_share")


def _int(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def baseline_line(r) -> bool:
    """A line of `python3 -m hamstercule.stream replay` worth reading: a log's counts, not an error line."""
    return (isinstance(r, dict) and isinstance(r.get("program"), str) and _int(r.get("classifier"))
            and _int(r.get("calls")) and r["calls"] >= 0 and isinstance(r.get("kinds"), dict))


def baseline(ws, by_program=None) -> dict | None:
    """The frozen 'before': replay output of archived logs (`stream replay PROGRAM LOG... >
    .hamstercule/measure/baseline.jsonl`), summed up per program, and each live version of a program compared with
    it (after minus before) when both come from the same classifier. None when there is no such file.
    A job on the cluster gets only its task's own files/ folder of the workspace (K039): one that needs the
    baseline must copy it into .hamstercule/board/<id>/files/ and point a workspace there."""
    path = ws.p("measure", "baseline.jsonl")
    if not path.is_file():
        return None
    raw = ws.read_jsonl(path)
    rows = [r for r in raw if baseline_line(r)]
    skipped = sum(1 for line in path.read_text(errors="replace").splitlines() if line.strip()) - len(rows)
    med = lambda xs: statistics.median(xs) if xs else None
    programs = {}
    for prog in sorted({r["program"] for r in rows}):
        mine = [r for r in rows if r["program"] == prog]
        # One classifier per program: the newest the file holds. Versions are never pooled.
        cls = max(r["classifier"] for r in mine)
        other = sum(r["classifier"] != cls for r in mine)
        mine = [r for r in mine if r["classifier"] == cls]
        digests = Counter(r.get("rules_digest") for r in mine if isinstance(r.get("rules_digest"), str))
        fe = [r.get("first_edit_ms") for r in mine]
        programs[prog] = {
            "classifier": cls, "rules_digest": digests.most_common(1)[0][0] if digests else None,
            "rules_digests": len(digests), "logs": len(mine), "other_classifier_logs": other,
            "first_edit_ms": med([x for x in fe if _num(x)]),
            "before_edit_read": med([r["before_edit"]["read"] for r in mine if isinstance(r.get("before_edit"), dict)
                                     and _num(r["before_edit"].get("read"))]),
            "calls": med([r["calls"] for r in mine]),
            "unknown_share": med([r["kinds"].get("unknown", 0) / r["calls"] for r in mine
                                  if r["calls"] and _num(r["kinds"].get("unknown", 0))]),
            "no_first_edit": sum(not _num(x) for x in fe),
            "root_sources": Counter(r.get("root_source") if isinstance(r.get("root_source"), str) else "missing"
                                    for r in mine)}
    return {"path": ws.rel(path), "lines": len(rows), "skipped": skipped,
            "programs": programs, "before_after": before_after(programs, by_program or {})}


def live_versions(p) -> dict:
    """A program's live tallies by version: `by_program[prog]` as split by classifier version ({"v2": tally, ...,
    "versions": ...}), or a plain tally, whose version is then unknown ("v?")."""
    if not isinstance(p, dict):
        return {}
    split = {k: t for k, t in p.items() if k[:1] == "v" and k[1:].isdigit() and isinstance(t, dict)}
    return split or ({"v?": p} if "runs" in p else {})


def live_medians(t) -> dict:
    med = lambda x: x.get("median") if isinstance(x, dict) else x if _num(x) else None
    be = t.get("before_edit")
    return {"first_edit_ms": med(t.get("first_edit_ms")), "calls": med(t.get("calls")),
            "before_edit_read": be.get("read") if isinstance(be, dict) else None,
            "unknown_share": t.get("unknown_share") if _num(t.get("unknown_share")) else None}


def before_after(programs, by_program) -> dict:
    """For each live program and version: after minus before of the four medians, only when the baseline's
    classifier is the runs' version. Rework has no 'before' in a replay: the live rate is given beside loop 1's
    board rate (BASELINE_REWORK)."""
    out = {}
    for prog, p in sorted(by_program.items()):
        for v, t in live_versions(p).items():
            b = programs.get(prog)
            if b is None:
                out.setdefault(prog, {})[v] = {"compared": False, "why": f"no baseline logs of {prog}"}
                continue
            if v != f"v{b['classifier']}":
                out.setdefault(prog, {})[v] = {"compared": False,
                                               "why": f"baseline is v{b['classifier']}, runs are {v}"}
                continue
            after = live_medians(t)
            before = {k: b[k] for k in COMPARED}
            out.setdefault(prog, {})[v] = {
                "compared": True, "before": before, "after": after,
                "delta": {k: None if after[k] is None or before[k] is None else round(after[k] - before[k], 3)
                          for k in COMPARED},
                "n_before": b["logs"], "n_after": t.get("ended", t.get("runs")),
                "rework_rate": t.get("rework_rate"), "baseline_rework": BASELINE_REWORK}
    return out


def compute(ws) -> dict:
    ev = [e for e in ws.read_jsonl(ws.p("events.jsonl")) if isinstance(e, dict) and isinstance(e.get("event"), str)]
    n = Counter(e["event"] for e in ev)
    team = (ws.team() or {}).get("members", {})
    owner = lambda node: str((team.get(node) or {}).get("owner") or node or "unknown")
    expired = [e for e in ev if e["event"] == "lease_expired"]
    out = {"leases": {"granted": n["leased"], "expired": len(expired),
                      "of_which_silent_node": sum(1 for e in expired if e.get("lapsed")),
                      "of_which_stalled": sum(1 for e in expired if e.get("stalled")),
                      "expiry_rate": rate(len(expired), n["leased"])}}

    # ---- board
    back = [e for e in ev if e["event"] == "task_sent_back"]
    why = Counter(sent_back_why(e) for e in back)
    st = board.load(ws)
    # A change everything of which was on ham/main already lands as itself: completed, with ham/main as it was.
    duplicate = sum(1 for x in st["items"].values() if x["state"] == "completed" and x.get("landed")
                    and x["landed"] == x.get("main_at"))
    attempts = n["task_completed"] + len(back)
    out["board"] = {"posted": n["task_posted"], "completed": n["task_completed"],
                    "waiting_for_a_person": sum(1 for x in st["items"].values() if x["state"] in ("proposed", "input-required")),
                    "sent_back_by_the_hub": dict(why), "rework_rate": rate(len(back), attempts),
                    "duplicate_work": duplicate}
    # Whether telling agents about each other helped: notes sent, and how often work still came back conflicting.
    out["board"]["agents_told"] = {"of_a_change_landed_on_their_files": n["task_nearby"],
                                   "of_another_agent_changing_their_files": n["task_overlap"],
                                   "of_two_waiting_changes_that_conflict": n["task_clash"],
                                   "changes_outside_their_declared_scope": n["task_outside_scope"]}
    # How each difficulty fared: whether easy tasks land first time and hard ones are worth what they get.
    by_level = {}
    for item_id, x in st["items"].items():
        d = board.descriptor(ws, item_id) or {}
        if d.get("kind") not in board.POSTABLE:
            continue
        c = by_level.setdefault(d.get("difficulty") or "unlabelled", Counter())
        c["tasks"] += 1
        c["completed"] += x["state"] == "completed"
        c["attempts"] += x.get("attempt", 0)
        c["attempts_of_completed"] += x.get("attempt", 0) if x["state"] == "completed" else 0
        c["hot"] += bool(x.get("hot"))
    # attempts per completed task: of the tasks that completed, not every attempt at every task
    out["board"]["by_difficulty"] = {k: {**{f: v for f, v in c.items() if f != "attempts_of_completed"},
                                         "attempts_per_completed": rate(c["attempts_of_completed"], c["completed"])}
                                     for k, c in sorted(by_level.items())}
    # Whether letting agents say a check is wrong pays: how often an agent flagged its check instead of getting
    # round it.
    out["board"]["checks_flagged_as_wrong"] = n["task_flagged"]
    out["board"]["proposals"] = {"replaced_by_a_later_one": n["task_superseded"],
                                 "not_added_as_duplicates": n["task_duplicate"],
                                 "deferred": sum(1 for e in ev if e["event"] == "task_deferred" and e.get("until"))}
    scouts = [x.get("trigger") for i, x in st["items"].items() if (board.descriptor(ws, i) or {}).get("kind") == "scout"]
    out["board"]["scouts"] = {"after_completed_work": scouts.count("work"), "on_the_timer": scouts.count("timer")}
    # How much of what each owner's agents proposed was worth doing, and the quota that earns them.
    acc = board.acceptance(ws, st, owner)          # once: it reads every task on the board
    quotas = {o: board.quota(ws, st, owner, o, acc) for o in acc}
    out["proposers"] = {o: {**c, "quota": {"per_day": quotas[o][0], "open_at_once": quotas[o][1]}}
                        for o, c in sorted(acc.items())}

    # ---- rounds
    rec = ws.record()
    failed = set((ws.read_json(ws.p("state.json")) or {}).get("failed") or [])
    split = drafts = 0
    for slot in sorted(ws.p("rounds").glob("R*/P*")) if ws.p("rounds").exists() else []:
        # Disagreement needs two verdicts to disagree: a draft with one verifier, or with one whose verdict never
        # passed validation, cannot show it, and counting it would only make the rate look lower.
        verdicts = []
        for f in slot.glob("verdict.solo*.json"):
            n_ = f.name[len("verdict.solo"):-len(".json")]
            if f"{slot.parent.name}.verify.{slot.name}{'.v' + n_ if n_ else ''}" in failed:
                continue
            try:
                v = json.loads(f.read_text())
            except (ValueError, OSError):
                continue
            if isinstance(v, dict) and v.get("verdict") in ("accept", "reject"):
                verdicts.append(v["verdict"])
        if len(verdicts) > 1:
            drafts += 1
            split += len(set(verdicts)) > 1
    # How wide the rounds went, and whether starting away from the champion ever paid.
    apart = lambda e: e.get("mode") in ("explore", "combine")
    wins = [e for e in rec if e.get("champion")]
    labelled = [e for e in rec if e.get("approach")]
    per_round = {r: len({family(e) for e in labelled if e["round"] == r}) for r in sorted({e["round"] for e in labelled})}
    out["rounds"] = {"attempts": len(rec), "accepted": sum(1 for e in rec if e.get("status") == "accepted"),
                     "champions": len(wins),
                     "drafts_verified": drafts, "drafts_where_verifiers_disagreed": split,
                     "verifier_disagreement_rate": rate(split, drafts),
                     "method_families": len({family(e) for e in labelled}),
                     "method_families_per_round": per_round,
                     "attempts_repeating_an_earlier_approach": sum(1 for e in rec if e.get("near")),
                     "repeat_rate": rate(sum(1 for e in rec if e.get("near")), len(labelled)),
                     "started_away_from_the_champion": sum(1 for e in rec if apart(e)),
                     "champions_that_started_away": sum(1 for e in wins if apart(e)),
                     "share_of_champions_that_started_away": rate(sum(1 for e in wins if apart(e)), len(wins))}

    # ---- ledger
    led = ws.ledger()
    gone = superseded(led)
    out["ledger"] = {"entries": len(led), "superseded": len(gone),
                     "by_how_known": dict(Counter(e.get("claim_type") or "unlabelled" for e in led if e["id"] not in gone)),
                     "verified_as_a_self_check": sum(1 for e in led if (e.get("verifier") or {}).get("self_check")),
                     "self_check_share": rate(sum(1 for e in led if (e.get("verifier") or {}).get("self_check")),
                                              sum(1 for e in led if e.get("verifier")))}

    # ---- who did what
    who = {}
    for x in st["items"].values():
        if x.get("by") and x["state"] == "completed":
            who.setdefault(owner(x["by"]), Counter())["tasks_landed"] += 1
        for r in x.get("reviews", []):
            who.setdefault(owner(r.get("by")), Counter())["reviews"] += 1
    for e in rec:
        if e.get("node"):
            who.setdefault(owner(e["node"]), Counter())["drafts"] += 1
            who[owner(e["node"])]["drafts_accepted"] += e.get("status") == "accepted"
    for e in ev:
        if e["event"] == "message" and e.get("node"):
            who.setdefault(owner(e["node"]), Counter())["messages"] += 1
        elif e["event"] == "submitted" and e.get("node"):       # everything they did, of whatever kind
            who.setdefault(owner(e["node"]), Counter())["tasks_handed_in"] += 1
    out["owners"] = {o: dict(c) for o, c in sorted(who.items())}
    out["agents"] = agents(ws, ev)
    out["agents"]["baseline"] = baseline(ws, out["agents"]["by_program"])
    out["not_measured"] = NOT_MEASURED
    return out


def text(m) -> str:
    pct = lambda x: "n/a" if x is None else f"{100 * x:.0f}%"
    b, r, led, le = m["board"], m["rounds"], m["ledger"], m["leases"]
    told = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in b["agents_told"].items())
    lines = [
        f"Leases: {le['granted']} granted, {le['expired']} ran out ({pct(le['expiry_rate'])}), "
        f"{le['of_which_silent_node']} of those because the node went silent, {le['of_which_stalled']} because the "
        "agent's work stopped changing.",
        f"Board: {b['posted']} posted, {b['completed']} completed, {b['waiting_for_a_person']} waiting for a person. "
        f"Rework rate {pct(b['rework_rate'])}: the hub sent back {sum(b['sent_back_by_the_hub'].values())} "
        f"({', '.join(f'{k} {v}' for k, v in b['sent_back_by_the_hub'].items()) or 'none'}). "
        f"Duplicate work: {b['duplicate_work']}.",
        f"Agents told: {told}.",
        f"{b['checks_flagged_as_wrong']} check(s) flagged as wrong by the agent doing the task.",
        f"Proposals: {b['proposals']['replaced_by_a_later_one']} replaced by a later one, "
        f"{b['proposals']['not_added_as_duplicates']} not added as duplicates; {b['proposals']['deferred']} deferral(s). "
        f"Scouts: {b['scouts']['after_completed_work']} after completed work, {b['scouts']['on_the_timer']} on the timer.",
        f"Rounds: {r['attempts']} attempts, {r['accepted']} accepted, {r['champions']} became champion. Verifiers "
        f"disagreed on {r['drafts_where_verifiers_disagreed']} of {r['drafts_verified']} drafts "
        f"({pct(r['verifier_disagreement_rate'])}).",
        f"Spread: {r['method_families']} method families in all"
        + (f" ({', '.join(f'round {k}: {v}' for k, v in r['method_families_per_round'].items())})" if r["method_families_per_round"] else "")
        + f"; {r['attempts_repeating_an_earlier_approach']} attempt(s) repeated an earlier approach ({pct(r['repeat_rate'])}). "
        f"{r['started_away_from_the_champion']} attempt(s) started away from the champion; "
        f"{r['champions_that_started_away']} of {r['champions']} champions came that way "
        f"({pct(r['share_of_champions_that_started_away'])}).",
        f"Ledger: {led['entries']} entries ({', '.join(f'{k} {v}' for k, v in led['by_how_known'].items()) or 'none'}), "
        f"{led['superseded']} superseded, {led['verified_as_a_self_check']} verified as a self-check "
        f"({pct(led['self_check_share'])}).",
    ]
    if b["by_difficulty"]:
        lines.append("By difficulty:")
    for k, c in b["by_difficulty"].items():
        lines.append(f"  {k}: {c['tasks']} task(s), {c['completed']} completed, {c['hot']} hot; attempts per "
                     f"completed task {c['attempts_per_completed'] if c['attempts_per_completed'] is not None else 'n/a'}")
    for o, c in m["owners"].items():
        lines.append(f"  {o}: " + ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in c.items()))
    if m["proposers"]:
        lines.append("Proposals by owner (accepted: taken, landed and not reverted; the quota scales with the share "
                     "accepted once enough are settled):")
    for o, c in m["proposers"].items():
        lines.append(f"  {o}: {c['made']} proposed, {c['settled']} settled, {c['claimed']} taken, {c['landed']} landed, "
                     f"{c['reverted']} reverted, {c['accepted']} accepted ({pct(c['rate'])}); quota "
                     f"{c['quota']['per_day']} a day, {c['quota']['open_at_once']} open at once")
    lines += agent_lines(m.get("agents"))
    lines.append("Not measured here:")
    lines += [f"  - {x}" for x in m["not_measured"]]
    return "\n".join(lines)


def agent_lines(a) -> list:
    """The 'Agents' block of `text`: a line per program, the latest runs, and what older nodes said."""
    if not a:
        return []
    num = lambda x: "n/a" if x is None else f"{x:.0f}" if float(x).is_integer() else f"{x:.1f}"
    sec = lambda ms: "n/a" if ms is None else f"{ms / 1000:.0f}"
    pct = lambda x: "n/a" if x is None else f"{100 * x:.0f}%"

    def line(prog, p):
        fe, be = p["first_edit_ms"], p["before_edit"]
        return (f"  {prog}: {p['runs']} runs ({p['ended']} ended), first edit median {sec(fe['median'])}s "
                f"p90 {sec(fe['p90'])}s (n={fe['n']}), elapsed median {sec(p['elapsed_ms']['median'])}s "
                f"p90 {sec(p['elapsed_ms']['p90'])}s, calls median {num(p['calls']['median'])}; "
                f"before first edit median {num(be['read'])} reads, {num(be['search'])} searches "
                f"(n={be['n']}); unknown {pct(p['unknown_share'])}; sent back {p['sent_back']} of {p['settled']} "
                f"settled ({pct(p['rework_rate'])})")

    def per_version(by):
        return [(f"{prog} {v}", p) for prog, vs in by.items() for v, p in vs.items() if v != "versions"]

    def effect(name, e, p=None):
        if e["delta"] is None:
            return f"    {name}: {e['why']} (on n={e['on']['n']}, off n={e['off']['n']})"
        d, o, f = e["delta"], e["on"], e["off"]
        return (f"    {name}: first edit median on {sec(o['first_edit_ms'])}s vs off {sec(f['first_edit_ms'])}s "
                f"(delta {sec(d['first_edit_ms'])}s{'' if p is None else f', exploratory p={p}'}), elapsed on "
                f"{sec(o['elapsed_ms'])}s vs off {sec(f['elapsed_ms'])}s (delta {sec(d['elapsed_ms'])}s), reads "
                f"before edit on {num(o['before_edit_read'])} vs off {num(f['before_edit_read'])} "
                f"(delta {num(d['before_edit_read'])}) (on n={o['n']}, off n={f['n']})")

    def block(name, b, pooled=False):
        out = [f"  {name} A/B cells (ended do runs): " + ", ".join(f"{k} {c['n']}" for k, c in b["cells"].items())]
        return out + [effect(f, b["effects"][f], b["effects"][f].get("p_first_edit") if pooled else None)
                      for f in ARMS]

    lines = ["Agents (per run, measured on the node):"]
    if not a["runs"]:
        lines.append("  no measured runs yet")
    lines += [line(name, p) for name, p in per_version(a["by_program"])]
    if a["by_program_other_kinds"]:
        lines.append("  Other kinds of task (research, review, ...):")
        lines += ["  " + line(name, p) for name, p in per_version(a["by_program_other_kinds"])]
    for prog, vs in a.get("ab", {}).items():
        for v, b in vs.items():
            lines += block(f"{prog} {v}", b)
    for v, b in a.get("ab_pooled", {}).items():
        lines += block(f"all programs {v} ({b['label']})", b, pooled=True)
    if a["runs"]:
        lines.append("  task | program | first edit s | elapsed s | calls | R/S/E/X/O/U/M | outcome")
    for r in a["runs"][-20:][::-1]:
        split = "/".join(str(r["kinds"][k]) for k in MEASURE_KINDS)
        lines.append(f"  {r['task']} | {r['program']} | {sec(r['first_edit_ms'])} | {sec(r['elapsed_ms'])}"
                     f"{'' if r['ended'] else '+'} | {r['calls']} | {split} | {r['outcome']}"
                     f"{' (' + r['reason'] + ')' if r.get('reason') else ''}")
    lg = a["legacy"]
    lines.append(f"  Without measures (older nodes, not put down to a program): {lg['tasks']} task(s), "
                 f"{lg['calls']} call(s).")
    return lines + baseline_lines(a)


def baseline_lines(a) -> list:
    """Live runs against the frozen replay baseline, then the checks that the instrument itself has not moved:
    (a) runs by version, (b) unknown share against the baseline, (c) the classifier's rules digest, (d) baseline
    roots guessed from paths or missing."""
    b = a.get("baseline")
    if not b:
        return ["  Baseline: no baseline (.hamstercule/measure/baseline.jsonl: `python3 -m hamstercule.stream "
                "replay PROGRAM LOG... > FILE`)"]
    num = lambda x: "n/a" if x is None else f"{x:.0f}" if float(x).is_integer() else f"{x:.1f}"
    sec = lambda ms: "n/a" if ms is None else f"{ms / 1000:.0f}"
    pct = lambda x: "n/a" if x is None else f"{100 * x:.0f}%"
    sign = lambda x, f: "n/a" if x is None else ("+" if x > 0 else "") + f(x)
    pts = lambda x: sign(None if x is None else round(100 * x, 1), num) + " points"
    lines = [f"  Baseline ({b['path']}: {b['lines']} log(s), {b['skipped']} bad line(s) skipped), after - before:"]
    for prog, vs in b["before_after"].items():
        for v, c in vs.items():
            if not c["compared"]:
                lines.append(f"    {prog} {v}: not compared ({c['why']})")
                continue
            d, be, af = c["delta"], c["before"], c["after"]
            lo, hi = c["baseline_rework"]
            lines.append(
                f"    {prog} {v} ({c['n_before']} logs before, {c['n_after']} ended runs after): first edit median "
                f"{sign(d['first_edit_ms'], sec)}s ({sec(af['first_edit_ms'])}s vs {sec(be['first_edit_ms'])}s), "
                f"reads before edit {sign(d['before_edit_read'], num)} ({num(af['before_edit_read'])} vs "
                f"{num(be['before_edit_read'])}), calls {sign(d['calls'], num)} ({num(af['calls'])} vs "
                f"{num(be['calls'])}), unknown share {pts(d['unknown_share'])} ({pct(af['unknown_share'])} vs "
                f"{pct(be['unknown_share'])}); sent back {pct(c['rework_rate'])} (loop 1 board {pct(lo)} to "
                f"{pct(hi)})")
    lines.append("  Drift checks:")
    running = getattr(stream, "RULES_DIGEST", None)
    classifier = getattr(stream, "CLASSIFIER", None)
    for prog in sorted(set(a.get("by_program") or {}) | set(b["programs"])):
        vs = live_versions((a.get("by_program") or {}).get(prog))
        base = b["programs"].get(prog)
        lines.append(f"    {prog} runs by version: "
                     + (", ".join(f"{v} {t.get('runs', 0)}" for v, t in vs.items()) or "none"))
        if base is None:
            lines.append(f"    {prog}: no baseline logs")
            continue
        for v, t in vs.items():
            live = live_medians(t)["unknown_share"]
            if live is None or base["unknown_share"] is None:
                lines.append(f"    {prog} {v} unknown share: n/a")
                continue
            gap = live - base["unknown_share"]
            lines.append(f"    {prog} {v} unknown share {pct(live)} vs baseline v{base['classifier']} "
                         f"{pct(base['unknown_share'])}: gap {pts(gap)}"
                         + (" DRIFT" if abs(gap) * 100 > DRIFT_POINTS + 1e-9 else ""))
        if base["classifier"] != classifier:
            lines.append(f"    {prog} rules digest: not compared (baseline v{base['classifier']}, running "
                         f"v{classifier})")
        elif running is None or base["rules_digest"] is None:
            lines.append(f"    {prog} rules digest: unknown (baseline {base['rules_digest']}, running {running})")
        else:
            lines.append(f"    {prog} rules digest: baseline {base['rules_digest']}, running {running}"
                         + (" MISMATCH: the classifier's rules changed since the replay" if base["rules_digest"]
                            != running else " (same)")
                         + (f"; the baseline holds {base['rules_digests']} digests" if base["rules_digests"] > 1
                            else ""))
        guessed = {k: n for k, n in base["root_sources"].items() if k not in ("arg", "init")}
        lines.append(f"    {prog} roots guessed from paths or none: {sum(guessed.values())} of {base['logs']} "
                     "baseline logs" + (f" ({', '.join(f'{k} {n}' for k, n in sorted(guessed.items()))})"
                                        if guessed else ""))
    return lines
