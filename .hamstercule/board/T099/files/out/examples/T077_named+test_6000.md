## Code to start from

Cut from ham/main at 45036398 by word match, not checked; line numbers are where the code was then.

`hamstercule/hub.py` `measure` :75-95
```python
def measure(m) -> dict | None:
    """The cumulative measurement of one agent process run (stream.Activity's `measure`), as the event log keeps it:
    each field of a known type and size, counts as plain ints within 0..10**9. Without a run id or a program it
    cannot be attributed, and is dropped."""
    if not isinstance(m, dict) or not isinstance(m.get("run"), str) or not RUN_ID.fullmatch(m["run"]) \
            or not isinstance(m.get("program"), str) or not m["program"]:
        return None
    num = lambda x: isinstance(x, int) and not isinstance(x, bool)
    count = lambda d, k: max(0, min(d[k], 10 ** 9)) if isinstance(d, dict) and num(d.get(k)) else 0
    maybe = lambda k: count(m, k) if num(m.get(k)) else None
    split = lambda k, keys: {x: count(m.get(k), x) for x in keys}
    before = m.get("before_edit")
    return {"v": m["v"] if num(m.get("v")) else 0, "run": m["run"], "seq": count(m, "seq"),
            "program": m["program"] if m["program"] in PROGRAMS else "other",
            "elapsed_ms": count(m, "elapsed_ms"), "ended": m.get("ended") is True,
            "status": str(m["status"])[:20] if isinstance(m.get("status"), str) else "",
            "calls": count(m, "calls"), "child": count(m, "child"), "failed": count(m, "failed"),
            "kinds": split("kinds", MEASURE_KINDS), "contains": split("contains", MEASURE_CONTAINS),
            "first_edit_attempt_ms": maybe("first_edit_attempt_ms"), "first_edit_ms": maybe("first_edit_ms"),
            "before_edit": {x: count(before, x) for x in ("calls", "read", "search", "run")}
            if isinstance(before, dict) else None}
```

`hamstercule/metrics.py` `agents.totals` :103-126
```python
    def totals(group):
        out = {}
        for prog in sorted({r["program"] for r in group}):
            mine = [r for r in group if r["program"] == prog]
            done = [r for r in mine if r["ended"]]
            landed = sum(r["outcome"] == "landed" for r in mine)
            back = [r for r in mine if r["outcome"] == "sent_back"]
            before = [r["before_edit"] for r in done if r["before_edit"]]
            kinds = {k: sum(r["kinds"][k] for r in mine) for k in MEASURE_KINDS}
            calls = sum(r["calls"] for r in mine)
            out[prog] = {"runs": len(mine), "ended": len(done),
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
        return out
```

`hamstercule/metrics.py` `agent_lines` :310-344 (signature)
```python
def agent_lines(a) -> list:
    """The 'Agents' block of `text`: a line per program, the latest runs, and what older nodes said."""
```

`hamstercule/board.py` `seed_scored` :1998-2014
```python
def seed_scored(hub, ws, item_id, seeded, commit):
    """How well the seed a landed task was given predicted the files it changed: the files that existed before it
    and that it changed, outside the workspace and job outputs. Logged only; a failure here never stops a landing."""
    if not seeded:
        return
    try:
        out = git(hub.root, "diff", "-z", "--name-status", "--no-renames", f"{commit}^1", commit, check=False)
        bits = [x for x in out.split("\0") if x]
        changed_ = [p for s, p in zip(bits[::2], bits[1::2])
                    if s != "A" and not p.startswith((WS + "/", "compute-out/"))]
        files = list(seeded.get("files") or [])
        hits = [p for p in changed_ if p in files]
        ws.event("seed_scored", task=item_id, files=files, changed=changed_[:20],
                 recall5=round(len(hits) / len(changed_), 3) if changed_ else None, hit=bool(hits),
                 off=bool(seeded.get("off")))
    except Exception:
        pass
```

`hamstercule/board.py` `task` :1126-1148 (signature)
```python
def task(ws, st, tid):
    """The leased task `T007.do` as the node and the checker see it, or None if it is not current."""
```

`hamstercule/metrics.py` `spread` :39-43
```python
def spread(xs) -> dict:
    """Median and p90 (nearest rank) of the values there are, and how many: a missing value is skipped, never 0."""
    xs = sorted(xs)
    return {"median": statistics.median(xs) if xs else None,
            "p90": xs[math.ceil(0.9 * len(xs)) - 1] if xs else None, "n": len(xs)}
```

`hamstercule/metrics.py` `agents` :55-130 (signature)
```python
def agents(ws, ev) -> dict:
    """What each agent process run did, as its node measured it (stream.Activity's `measure`): the snapshot of each
```

`hamstercule/metrics.py` `agent_lines.line` :318-325 (signature)
```python
    def line(prog, p):
```
