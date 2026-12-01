## Code to start from

Cut from ham/main at d6da3dc7 by word match, not checked; line numbers are where the code was then.

- `hamstercule/seed.py` (551 lines): words :47-59, BM25 :62-83, BM25.__init__ :63-68, BM25.idf :70-71, BM25.scores :73-83, _sym :88-89, py_symbols :92-131, py_symbols.body_terms :100-111, py_symbols.visit :113-121, md_symbols :134-146, _python_script :149-150, symbols :153-156, _kept :164-167, index :170-216, _store :219-233, rrf :241-247, _indexes :253-262, mentions :265-293, rank :296-341, section :346-348, worth_knowing :351-356, changed :359-365, _changed_cached :371-389, _order :392-396, earlier_tasks :399-411, choose :414-429, text :432-457, landed_tasks :462-486, metrics :489-495, _mean :498-499, replay :502-520, main :523-547
- `tests/test_seed.py` (178 lines): git :32-34, commit :37-42, Seed :45-122, Seed.setUp :46-69, Seed.test_index_lines_and_broken_files :71-86, Seed.test_choose_ranks_named_first_and_brings_history :88-110, Seed.test_nothing_to_give :112-116, Seed.test_replay :118-122, BoardSeed :125-174, BoardSeed.setUp :128-130, BoardSeed.team :132-137, BoardSeed.prompt :139-142, BoardSeed.test_a_do_task_starts_where_the_seed_points_and_is_scored_when_it_lands :144-159, BoardSeed.test_no_seed_when_seed_files_is_zero :161-164, BoardSeed.test_the_odd_half_has_a_seed_but_is_not_shown_it :166-174
- `hamstercule/board.py` (2325 lines): Duplicate :52-57, Duplicate.__init__ :55-57, find :62-73, load :76-80, save :83-84, descriptor :90-101, digest :104-110, similar :113-116, norm_scope :121-131, covers :134-141, overlaps :144-147, busy_scopes :150-154, changed :157-160, within :163-165, alone :168-171, norm_behaviours :174-183, owner_of_poster :186-191, current :194-200, taken :203-208, replaceable :211-235, waits_for :238-251, replace :254-263, post :266-333, proposals_full :336-339, shape :342-369, proposer :372-375, within_quota :378-393, quota :396-404, reverted :410-421, acceptance :424-454, approve :457-474, ask :477-484, flag :487-496, defer :499-516, answer :519-530, cancel :533-551, reopen :554-570, check_triage :575-609, proposal :612-626, links :629-637, proposed :640-644, apply_triage :647-681, refused :684-686, triage_due :689-708, intake_due :711-713, check_intake :716-777, strings :780-783, apply_intake :786-835, steering :838-874, give_up :882-897, check_steer :900-940, apply_steer :943-965, split :968-986, scouting :989-994, scout_due :997-1012, shared_links :1015-1021, norm_link :1024-1032, check_scout :1035-1081, apply_scout :1084-1103, check_report :1106-1120, task :1126-1148, issue :1151-1211, held_research :1214-1229, step :1232-1271, setaside :1274-1295, advance :1298-1394, answered :1397-1402, touches :1405-1434, adopt :1437-1465, learned :1468-1482, bounce :1485-1496, keep_answer :1499-1515, behaviours_text :1520-1524, task_text :1527-1530, rules :1533-1557, prompt :1560-1663, prompt.framed :1588-1594, inline_prompt :1666-1690, check_spec :1695-1703, check_cmd :1706-1707, offloaded :1710-1715

`hamstercule/seed.py` `rank` :296-341
```python
def rank(title, body, files, earlier, n_files=5, n_syms=3) -> dict:
    """The seed for one task: `files` from `index`, `earlier` the landed tasks before it, oldest first, each
    {"id", "title", "body", "changed": [paths], "note"}."""
    text = f"{title}\n{title}\n{body}"
    q = words(text)
    paths, file_bm, flat, sym_bm = _indexes(files)
    fs = file_bm.scores(q)
    by_file = [paths[i] for i in sorted(range(len(paths)), key=lambda i: -fs[i]) if fs[i] > 0]
    named, mentioned = mentions(text, files)
    hist, similar = [], []
    if earlier:
        hs = BM25([words(f"{e['title']} {e['title']} {e.get('body') or ''}") for e in earlier]).scores(q)
        agg = defaultdict(float)
        for i in sorted(range(len(earlier)), key=lambda i: -hs[i])[:5]:
            if hs[i] <= 0:
                continue
            similar.append(i)
            for f in dict.fromkeys(earlier[i].get("changed") or []):
                if f in files:
                    agg[f] += hs[i]
        hist = [f for f, _ in sorted(agg.items(), key=lambda x: -x[1])]
    ranked = rrf(mentioned, by_file, hist, weights=WEIGHTS)
    chosen = ranked[:max(0, n_files)]
    want = set(chosen)
    ss = sym_bm.scores(q) if chosen else []
    best = defaultdict(list)
    for i in sorted(range(len(flat)), key=lambda i: -ss[i]):
        f, s = flat[i]
        if ss[i] <= 0:
            break
        if f in want and not s["q"].startswith("<") and len(best[f]) < n_syms:
            best[f].append([s["q"], s["line"]])
    out = []
    for f in chosen:
        why = ("named in the task" if f in named else
               "a name in the task is defined here" if f in mentioned else
               "changed by similar tasks" if f in hist[:5] else "word match")
        out.append({"path": f, "why": why, "syms": best.get(f, [])})
    notes = []
    for i in similar:
        e = earlier[i]
        touched = [f for f in dict.fromkeys(e.get("changed") or []) if f in want]
        if touched and len(notes) < 3:
            notes.append({"task": e["id"], "title": e.get("title") or "", "files": touched[:3],
                          "note": " ".join((e.get("note") or "").split())[:NOTE_CHARS]})
    return {"files": out, "notes": notes, "ranked": ranked, "named": named}
```

`hamstercule/seed.py` `BM25` :62-83 (signature)
```python
class BM25:
# methods: __init__ :63, idf :70, scores :73
```

`hamstercule/seed.py` `rrf` :241-247
```python
def rrf(*rankings, k=K, weights=None):
    s = defaultdict(float)
    for i, r in enumerate(rankings):
        w = (weights or [1] * len(rankings))[i]
        for rank_, f in enumerate(r):
            s[f] += w / (k + rank_ + 1)
    return [f for f, _ in sorted(s.items(), key=lambda x: -x[1])]
```

`tests/test_seed.py` `Seed.test_replay` :118-122 (signature)
```python
    def test_replay(self):
```

`hamstercule/seed.py` `_indexes` :253-262 (signature)
```python
def _indexes(files):
```
