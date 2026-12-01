# T134: seed replay --select simtask

## What changed

`hamstercule/seed.py` (offline only; `rank()`, `choose()`, `text()`, `pack()` and `_named_first()` are unchanged):

- `_changed_syms(repo, parent, sha, files)`: for each hunk of `_hunks` in an indexed file, each old-side line (a..a+n-1,
  or a and a+1 for an insertion; at most 400 a hunk) goes to its innermost real symbol at the parent (smallest
  `end - line`, ties to the lower line), or to `(path, "<module>")`. The result is sorted and deduplicated, and cached in
  `_CHANGED` per `(repo, sha)`.
- `_sel_simtask(ctx)`, registered as `SELECTORS["simtask"]`: the top 5 similar earlier tasks as `rank()` computes them
  (hs > 0). Each one adds hs to the (path, q) pairs it changed. The selector keeps the defs of at most 80 lines in the
  seed's chosen files (first symbol with that q), sorts by (-score, path, line), and RRF-fuses them (K=10, weight 1)
  with `order[len(named):]`. The result is `named` + the fused items, sorted by (-fused, path, line). Keys in `named`
  are left out. With no candidates, it returns `list(order)`. `index(repo, e["parent"])` runs only when the cache has
  no entry for that commit.
- One small choice that the task did not ask for: hs is rounded to 9 decimals before ranking and summing.
  `BM25.scores` sums its terms in `set(query)` order, so the last bits of a score follow PYTHONHASHSEED. A near tie
  between two earlier tasks could then flip. Real ties stay ties. To undo it, delete the one line.

`tests/test_seed.py`: two tests on a synthetic repo (`_simtask_repo`):
- `test_changed_syms_maps_each_changed_line_to_its_innermost_def`: a change in `Box.put` gives `Box.put`, not
  `Box`. A change to `LIMIT` gives `<module>`. The cache returns the same list.
- `test_simtask_moves_what_similar_tasks_changed_up_after_the_named_symbols`: the named prefix (`export_report`) is
  kept exactly. The order has no duplicates and the same keys as today's order. `zz_fill` moves up from far down
  today's order: today it is past position named+4, and with simtask it is in the first 3 after named, with the two
  other candidates. With no similar earlier task, the result is today's order. `replay(select="simtask")` keeps
  today's pack unchanged and the candidate pack is at most 6000 B. Then the CLI (`--select simtask --pack 6000
  --out`) runs in two subprocesses with PYTHONHASHSEED=1 and 2. stdout and the full JSON are the same.

## How it was checked

- `ham compute run -- python3 -m unittest tests.test_seed`: 22 tests OK (pve2-cpu). This includes the earlier
  replay tests, so replay without flags is still identical. I did not run the whole `tests/run.py -j 16` (the hub
  runs it).
- Real history: `files/run.sh` ran `python3 -m hamstercule.seed replay --repo <bundle of f0b6199> --board <board
  copy> --pack 4500 --after 85058f3 --select simtask --out ...` under PYTHONHASHSEED=1 and 2 (job J863c604c2d40).
  The summary and the full per-task JSON are byte-identical (`cmp`). The summary has `pack.cand` and `pack.paired`
  for every slice (`files/out/summary.json`). The named prefix held on all 71 tasks: `replay` raises if a selector
  drops it, and it did not raise. The inputs (bundle, board copy) were deleted after the run to keep `files/` small.
- Result at 4500 B (`files/out/deltas.txt` lists every task that changed):
  - all: 182 vs 174 of 1200 hunks, +8/-4 tasks, net +8 (+2 without T012);
  - eval (12 tasks after 85058f3): 40 vs 44 of 215 hunks, +3/-2, net -4; func hit@1 6 vs 5, hit@3 7 vs 7.
    T103 loses 5 (6 -> 1) and T116 loses 2.

## Worth knowing

- On the eval slice, simtask is net negative at 4500 B (-4 hunks; T103 alone is -5). On development tasks it gains
  only +8, and most of that is T012 (+6). This agrees with T126: the signal is small, and promoting it to the live
  pack is not supported by this data.
- `paired.eval.largest_gain_task` is T115 (+1). T103 is the largest loss and is not reported by `_paired`. Read
  `files/out/deltas.txt` for the losses.
