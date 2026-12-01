# T077: metrics keeps classifier versions apart and reports a seed x code-map 2x2 per program

## What changed
- `hamstercule/metrics.py`, `agents(ws, ev)`:
  - Each run record keeps `v`, the classifier version, as an int (0 when it is missing).
  - `by_program` and `by_program_other_kinds` are now keyed `[prog]["v<N>"]`, with the same totals as before. Versions are never pooled. Each program also has `versions: {"v1": n, ...}`.
  - Each `do` run gets `arms = {"seed", "map"}`, each `on`, `off` or `unknown`. The new `arms_of` reads them, in this order:
    1. the `arms` of the latest `task_open` or `leased` event for the run's lease id or item id, at or before the run's first measure. Only bool values are taken.
    2. for `seed` only, the item's `seed_scored.off`.
    3. otherwise `unknown`.
    
    Task-number parity is never used. Lookups go through an index built in one pass over the log.
  - `agents()["ab"][prog]["v<N>"]` is built over ended `do` runs. It holds `cells`: the four `seed_*/map_*` cells plus `unknown`, each with n, first_edit_ms spread, before_edit_read median, elapsed_ms spread, landed, sent_back and rework_rate. It also holds `effects` for seed and map: medians on each side, pooled over the other factor, and `delta = on - off`. The delta is given only when both sides have n >= 5; otherwise it is `null` with `"why": "n too small"`.
  - `agents()["ab_pooled"]["v<N>"]` has the same effects pooled over programs, labelled `"exploratory"`. Each factor gets `p_first_edit`, a two-sided permutation p-value of the difference in first-edit medians (`random.Random(0)`, 2000 shuffles, stdlib only).
  - `agent_lines` prints one line per (program, version), such as `claude v2: ...`. Under that it prints an A/B cell-count line per program and version, the seed and map effect lines ("n too small" when a side is short), and the pooled exploratory block with p-values.
- `tests/test_metrics.py`:
  - I updated the existing test to the new shape (`["claude"]["v1"]`, the `versions` count, and the `claude v1:` line). Every assertion it already had is still there.
  - New `Arms` class:
    - versions are kept apart and their run counts add up to the total;
    - arms come from `task_open.arms` (non-bools ignored, a later `task_open` ignored), fall back to `seed_scored.off`, and are otherwise `unknown`;
    - with 4 runs per side the deltas are null with "n too small", and with 5 per side they are numbers;
    - the p-value is the same across two calls;
    - `metrics.text` renders after `compute`.

## How it was checked
- I ran `ham compute run -- python3 tests/run.py test_metrics`: all 6 tests passed (3 existing, 3 new).
- I ran a sample render with `files/demo.py`; its output is in `files/demo_output.txt`. It shows separate `claude v1` and `claude v2` lines, the cell counts, a seed delta of -30s with p=0.0395, and "n too small" for map (6 vs 4).
- I did not run the full `python3 tests/run.py -j 16` here. The hub runs that check. I grepped `hamstercule/` and `tests/`: nothing else reads `by_program`.

## Worth knowing
- `p_first_edit` appears only in `ab_pooled`. It is `null` whenever the delta is `null`.
- A run whose seed or map arm is unknown goes only into the `unknown` cell. It still counts toward the main effect of the factor whose arm is known.
- Today board.py writes no `arms` on `task_open`, so until the context-v2 track adds it, `map` is `unknown` for every run and `seed` is known only for landed tasks (from `seed_scored`).
