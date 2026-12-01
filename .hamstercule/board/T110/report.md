# T110: A/B trust checks in `hamstercule/metrics.py`

## What changed

- **`hamstercule/metrics.py`**
  - Added `srm_p(counts) -> float | None`: exact multinomial test against equal cell shares by exact integer enumeration over sorted partitions with `math.comb` and factorials (with `1e-9` relative tolerance on the probability comparison), returning `None` when the total count is 0.
  - Updated `agents()` to count run-wide opened `do` items per cell from each item's first `task_open` carrying a dict `arms` with boolean `seed` and `map` entries, and to compute `not_settled` as opened items with no settled unit in any program/version yet. Added `ab_no_units` to the returned JSON dict for programs with `do` runs and 0 units.
  - Extended `ab_block()` (with optional `opened`, `not_settled`, `prereg` parameters) to populate:
    - `srm`: `opened`, `opened_p`, `units`, `units_p`, `not_settled`, `not_settled_p`, and `flag` (set when any p < 0.05 or when units `n >= 8` and any cell has 0 units).
    - `balance`: units per difficulty (`easy`, `medium`, `hard`, `unlabelled`) x `CELLS`.
    - `summary`: `spread()` of `first_edit_ms`, `elapsed_ms`, and `calls`, medians of `before_edit.read` and `before_edit.search`, and `sent_back` / `n` / `rework_rate` over settled units.
    - `guardrail`: per-factor sent-back count, unit count, rate on each side, and `ok` when `(sent_back_on - sent_back_off) <= 1` and `sent_back_on / n_on <= 0.25`.
    - `status`: `'final'` when `n >= 16` and every cell has `>= 3` units, else `'interim'`.
    - `verdict`: per-factor `first_edit_ms` verdict (`'not pre-registered'`, `'n too small'`, `'success'`, `'harm'`, or `'not shown'`), appending `' (untrusted: sample ratio mismatch)'` when `srm['flag']` is set and `' (guardrail failed)'` on a `'success'` with a failed guardrail.
  - Updated `agent_lines()` to print the `status`, `units`, `sample ratio` (with ` SRM: do not read the effects` when flagged), `by difficulty`, `<factor> guardrail`, and `<factor> verdict (first edit)` lines under each A/B block, and to print `  <prog>: no live units in the A/B window` for programs with `do` runs and 0 units (while preserving `Arms.test_versions_are_kept_apart` when no A/B window or unstarted run is present).
  - Left `PREREG`, `PREREG_DIGEST`, `baseline()`, `before_after()`, `baseline_lines()`, and `compute()` untouched.

- **`tests/test_metrics.py`**
  - Added `class ABTrust` right after `class Arms` (reusing `Arms.run_`), covering `srm_p` exact values (`[0,0,0,0]`, `[3,3,3,3]`, `[12,0,0,0]`, `[2,1,0,0]`), SRM zero-cell flag at `n >= 8`, attrition and never-started run exclusion as runs rather than items, difficulty x cell balance, guardrail ok/failed cases, interim (15) vs final (16 with >=3 per cell) status, verdicts (`success`, `not shown`, `harm`, `not pre-registered`, `guardrail failed`, `untrusted: sample ratio mismatch`), missing-units program line (`codex: no live units in the A/B window`), every new formatted text line, and JSON serialization.
  - Left `replayed`, `class Baseline`, and existing assertions untouched.

## How it was checked

- Ran the full test suite on the compute cluster via `ham compute run -- python3 tests/run.py -j 16` (job `J768df006bb4c` on `pve2-cpu`): `528 tests in 43s on 16 workers ... OK` (exit code 0).
- Ran `ham notes T110.do` and `ham check T110.do`.
