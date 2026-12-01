## Code to start from

Cut from ham/main at 45036398 by word match, not checked; line numbers are where the code was then.

- `hamstercule/board.py` (2325 lines): Duplicate :52-57, Duplicate.__init__ :55-57, find :62-73, load :76-80, save :83-84, descriptor :90-101, digest :104-110, similar :113-116, norm_scope :121-131, covers :134-141, overlaps :144-147, busy_scopes :150-154, changed :157-160, within :163-165, alone :168-171, norm_behaviours :174-183, owner_of_poster :186-191, current :194-200, taken :203-208, replaceable :211-235, waits_for :238-251, replace :254-263, post :266-333, proposals_full :336-339, shape :342-369, proposer :372-375, within_quota :378-393, quota :396-404, reverted :410-421, acceptance :424-454, approve :457-474, ask :477-484, flag :487-496, defer :499-516, answer :519-530, cancel :533-551, reopen :554-570, check_triage :575-609, proposal :612-626, links :629-637, proposed :640-644, apply_triage :647-681, refused :684-686, triage_due :689-708, intake_due :711-713, check_intake :716-777, strings :780-783, apply_intake :786-835, steering :838-874, give_up :882-897, check_steer :900-940, apply_steer :943-965, split :968-986, scouting :989-994, scout_due :997-1012, shared_links :1015-1021, norm_link :1024-1032, check_scout :1035-1081, apply_scout :1084-1103, check_report :1106-1120, task :1126-1148, issue :1151-1211, held_research :1214-1229, step :1232-1271, setaside :1274-1295, advance :1298-1394, answered :1397-1402, touches :1405-1434, adopt :1437-1465, learned :1468-1482, bounce :1485-1496, keep_answer :1499-1515, behaviours_text :1520-1524, task_text :1527-1530, rules :1533-1557, prompt :1560-1663, prompt.framed :1588-1594, inline_prompt :1666-1690, check_spec :1695-1703, check_cmd :1706-1707, offloaded :1710-1715, run_remote :1718-1733, run_check :1739-1785, tail :1788-1792, tracked :1795-1799, linked :1802-1825, merge :1828-1852, unmerged :1855-1862, sent_back :1865-1870, failed_check :1873-1876, same :1879-1880, land :1883-1891, judge :1894-1929, record :1932-1995, seed_scored :1998-2014, nearby :2017-2043, batch :2046-2129, batch.chain :2064-2078, batch.run :2080-2083, batch.settle :2085-2112, work :2132-2171, conflicts :2179-2197, touched :2203-2209, replay :2212-2245, rows :2250-2289, round_rows :2292-2297, text :2300-2325
- `tests/test_board.py` (1252 lines): until :36-47, board_project :50-80, BoardTeam :83-118, BoardTeam.__init__ :84-85, BoardTeam.board :87-88, BoardTeam.post :90-95, BoardTeam.human :97-101, BoardTeam.go :103-115, BoardTeam.main :117-118, Board :121-876, Board.setUp :122-124, Board.team :126-129, Board.test_a_task_is_done_checked_and_landed :131-153, Board.test_a_change_lands_on_its_check_or_with_none_on_its_merge :155-168, Board.test_two_changes_that_collide_one_lands_and_the_other_is_redone_on_top :170-200, Board.test_a_change_that_fails_the_check_goes_back_and_never_lands :202-220, Board.test_a_task_that_keeps_coming_back_waits_for_a_person :223-235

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

`hamstercule/metrics.py` `agents.totals` :103-126 (signature)
```python
    def totals(group):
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
