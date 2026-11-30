"""What a run can say about itself: how often leases lapse, work comes back, reviewers disagree, and checks of
one's own work had to be accepted. Computed from the files a run already keeps; nothing is collected elsewhere.

These are the numbers to watch before trusting a setup with more agents: no published study covers verified
collaboration between agents of different owners, so a run has to measure itself.
"""
from __future__ import annotations

import json
from collections import Counter

from . import board
from .engine import family, superseded

NOT_MEASURED = [
    "catch rate on planted errors: plant a known-wrong change or entry and see whether review rejects it",
    "the same work by one agent on the same budget: the baseline every multi-agent number should be read against",
    'what the rounds add over plain sampling: run the same problem with round.control = "independent" (provers '
    'share nothing) and "random" (each sees three earlier accepted results drawn at random), and compare the '
    "champions at the same number of agent calls",
]


def rate(part, whole):
    return round(part / whole, 3) if whole else None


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
    why = Counter("conflict" if "conflicts in" in " ".join(e.get("why", [])) else
                  "check" if "the check" in " ".join(e.get("why", [])) else
                  "already_present" if "already there" in " ".join(e.get("why", [])) else "other" for e in back)
    reviews = [e for e in ev if e["event"] == "task_reviewed"]
    rejected = sum(1 for e in reviews if e.get("verdict") != "accept")
    st = board.load(ws)
    # A change everything of which was on ham/main already lands as itself: completed, with ham/main as it was.
    duplicate = sum(1 for x in st["items"].values() if x["state"] == "completed" and x.get("landed")
                    and x["landed"] == x.get("main_at"))
    self_reviews = sum(1 for x in st["items"].values() for r in x.get("reviews", []) if r.get("self_check"))
    attempts = n["task_completed"] + len(back) + rejected
    out["board"] = {"posted": n["task_posted"], "completed": n["task_completed"],
                    "waiting_for_a_person": sum(1 for x in st["items"].values() if x["state"] in ("proposed", "input-required")),
                    "sent_back_by_the_hub": dict(why), "rejected_by_review": rejected,
                    "rework_rate": rate(len(back) + rejected, attempts),
                    "reviews": len(reviews), "review_reject_rate": rate(rejected, len(reviews)),
                    "reviews_that_were_self_checks": self_reviews,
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
    # Whether giving a failed change to somebody else, and letting agents say a check is wrong, pay: how often
    # a retry went to another owner, and how often an agent flagged its check instead of getting round it.
    retries = [e for e in ev if e["event"] == "leased" and e.get("after_failure")]
    out["board"]["retries_after_a_failure"] = {"leased": len(retries),
                                               "to_another_owner": sum(1 for e in retries if e.get("another_owner"))}
    out["board"]["checks_flagged_as_wrong"] = n["task_flagged"]
    out["board"]["proposals"] = {"replaced_by_a_later_one": n["task_superseded"],
                                 "not_added_as_duplicates": n["task_duplicate"],
                                 "deferred": sum(1 for e in ev if e["event"] == "task_deferred" and e.get("until"))}
    scouts = [x.get("trigger") for i, x in st["items"].items() if (board.descriptor(ws, i) or {}).get("kind") == "scout"]
    out["board"]["scouts"] = {"after_completed_work": scouts.count("work"), "on_the_timer": scouts.count("timer")}
    # How much of what each owner's agents proposed was worth doing, and the quota that earns them.
    acc, cfg = board.acceptance(ws, st, owner), ws.cfg["board"]    # once: it reads every task on the board
    scale = lambda n, f: max(1, round(n * f)) if n else 0           # as board.quota does, with acc read once
    out["proposers"] = {o: {**c, "quota": {"per_day": scale(int(cfg["proposals_per_day"]), c.get("factor", 1.0)),
                                           "open_at_once": scale(int(cfg["max_open"]), c.get("factor", 1.0))}}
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
        f"({', '.join(f'{k} {v}' for k, v in b['sent_back_by_the_hub'].items()) or 'none'}), reviewers rejected "
        f"{b['rejected_by_review']} of {b['reviews']} ({pct(b['review_reject_rate'])}). "
        f"{b['reviews_that_were_self_checks']} review(s) were self-checks. Duplicate work: {b['duplicate_work']}.",
        f"Agents told: {told}.",
        f"After a failure: {b['retries_after_a_failure']['leased']} retries handed out, "
        f"{b['retries_after_a_failure']['to_another_owner']} to another owner's agent. "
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
    lines.append("Not measured here:")
    lines += [f"  - {x}" for x in m["not_measured"]]
    return "\n".join(lines)
