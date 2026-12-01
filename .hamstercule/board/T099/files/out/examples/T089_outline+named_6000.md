## Code to start from

Cut from ham/main at 37ff5cd4 by word match, not checked; line numbers are where the code was then.

- `hamstercule/board.py` (2325 lines): Duplicate :52-57, Duplicate.__init__ :55-57, find :62-73, load :76-80, save :83-84, descriptor :90-101, digest :104-110, similar :113-116, norm_scope :121-131, covers :134-141, overlaps :144-147, busy_scopes :150-154, changed :157-160, within :163-165, alone :168-171, norm_behaviours :174-183, owner_of_poster :186-191, current :194-200, taken :203-208, replaceable :211-235, waits_for :238-251, replace :254-263, post :266-333, proposals_full :336-339, shape :342-369, proposer :372-375, within_quota :378-393, quota :396-404, reverted :410-421, acceptance :424-454, approve :457-474, ask :477-484, flag :487-496, defer :499-516, answer :519-530, cancel :533-551, reopen :554-570, check_triage :575-609, proposal :612-626, links :629-637, proposed :640-644, apply_triage :647-681, refused :684-686, triage_due :689-708, intake_due :711-713, check_intake :716-777, strings :780-783, apply_intake :786-835, steering :838-874, give_up :882-897, check_steer :900-940, apply_steer :943-965, split :968-986, scouting :989-994, scout_due :997-1012, shared_links :1015-1021, norm_link :1024-1032, check_scout :1035-1081, apply_scout :1084-1103, check_report :1106-1120, task :1126-1148, issue :1151-1211, held_research :1214-1229, step :1232-1271, setaside :1274-1295, advance :1298-1394, answered :1397-1402, touches :1405-1434, adopt :1437-1465, learned :1468-1482, bounce :1485-1496, keep_answer :1499-1515, behaviours_text :1520-1524, task_text :1527-1530, rules :1533-1557, prompt :1560-1663, prompt.framed :1588-1594, inline_prompt :1666-1690, check_spec :1695-1703, check_cmd :1706-1707, offloaded :1710-1715, run_remote :1718-1733, run_check :1739-1785, tail :1788-1792, tracked :1795-1799, linked :1802-1825, merge :1828-1852, unmerged :1855-1862, sent_back :1865-1870, failed_check :1873-1876, same :1879-1880, land :1883-1891, judge :1894-1929, record :1932-1995, seed_scored :1998-2014, nearby :2017-2043, batch :2046-2129, batch.chain :2064-2078, batch.run :2080-2083, batch.settle :2085-2112, work :2132-2171, conflicts :2179-2197, touched :2203-2209, replay :2212-2245, rows :2250-2289, round_rows :2292-2297, text :2300-2325
- `tests/test_board.py` (1252 lines): until :36-47, board_project :50-80, BoardTeam :83-118, BoardTeam.__init__ :84-85, BoardTeam.board :87-88, BoardTeam.post :90-95, BoardTeam.human :97-101, BoardTeam.go :103-115, BoardTeam.main :117-118, Board :121-876, Board.setUp :122-124, Board.team :126-129, Board.test_a_task_is_done_checked_and_landed :131-153, Board.test_a_change_lands_on_its_check_or_with_none_on_its_merge :155-168, Board.test_two_changes_that_collide_one_lands_and_the_other_is_redone_on_top :170-200, Board.test_a_change_that_fails_the_check_goes_back_and_never_lands :202-220, Board.test_a_task_that_keeps_coming_back_waits_for_a_person :223-235

`hamstercule/board.py` `issue` :1151-1211 (signature)
```python
def issue(ws, st, item_id, part, now, errors=()):
    """Open (or reopen) one leased task of an item, with everything the hub needs to lease and accept it."""
```

`hamstercule/instructions.py` `write` :159-187
```python
def write(wt, ws) -> list:
    """Write the shared section into AGENTS.md at the root of a task's worktree, and the imports that let Claude
    Code and Gemini CLI read it. Returns the names written."""
    body = section(ws, wt=wt)
    if not body:
        return []
    root = Path(wt).resolve()
    main = root / MAIN
    if main.is_symlink():               # AGENTS.md -> CLAUDE.md: the section goes into the file it names, if
        target = main.resolve()         # that is one of these, in this worktree
        main = target if target.parent == root and target.name in IMPORTS else None
    done = []
    if main is None or _plain(main) is None or ws.protected(MAIN) or ws.protected(main.name):
        return done
    old = _text(main)
    if old is None:
        return done
    Workspace.write_text(main, put(old, body))
    done.append(main.name)
    for name, line in IMPORTS.items():
        f = root / name
        if f == main or _plain(f) is None or ws.protected(name):
            continue
        old = _text(f)
        if old is None or re.search(r"^@(\./)?AGENTS\.md\s*$", strip(old), re.M):
            continue                    # the project imports it already
        Workspace.write_text(f, put(old, line))
        done.append(name)
    return done
```

`hamstercule/metrics.py` `arms_of` :162-177
```python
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
```

`hamstercule/ws.py` `Workspace` :248-518 (signature)
```python
class Workspace:
# methods: __init__ :249, p :255, rel :258, abs :270, autonomous :274, team :279, lock :284, read_json :315, write_json :340, write_text :373, append_jsonl :385, read_jsonl :398
```

`hamstercule/ws.py` `load_config` :155-173 (signature)
```python
def load_config(path: Path) -> dict:
```
