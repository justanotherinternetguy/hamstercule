# T109: Pre-registered A/B (PREREG), K077 fix, and stratified effects in `hamstercule/metrics.py`

## What changed

All changes are in `hamstercule/metrics.py` and `tests/test_metrics.py` (stdlib only).

- **K077 fix (`metrics.agents`):** `opened` now records every `task_open` event (so an arms-less `task_open` still resets arms to `unknown`) and only those `leased` events whose `arms` field is a `dict`. Arms set at `task_open` now survive hub-logged arms-less `leased` events.
- **Per-run metadata (`metrics.agents`):** Every run record now carries:
  - `item`: task id before its first dot.
  - `started`: `calls > 0`.
  - `difficulty`: descriptor difficulty when in `("easy", "medium", "hard")`, else `"unlabelled"`.
  - `attempt`: `1 +` count of `task_sent_back` events naming `item` or `f"{item}.do"` before the run's first measure index (reissued `task_open` events without a send-back do not increment `attempt`).
- **Pre-registration (`PREREG`, `PREREG_DIGEST`, `prereg_commit`):**
  - Added the `PREREG = { ... }` constant with T097's pre-registered window, unit, exclusions, primary/secondary metrics, strata, stopping/decision/guardrail rules, estimator, and assignment note.
  - Added `PREREG_DIGEST = hashlib.sha256(json.dumps(PREREG, sort_keys=True).encode()).hexdigest()[:12]` (`fa555fc75447`), pinned in `tests/test_metrics.py`.
  - Added `prereg_commit()`, cached once per process via `functools.lru_cache(maxsize=1)`, running `git log --format=%h -SPREREG = { -- metrics.py` via `gitio.git_rc` in `Path(__file__).resolve().parent` and returning `"unknown"` if git/clone/match is unavailable.
- **Unit selection and transforms (`units`, `METRICS`, `value`):**
  - Added `units(runs, program, v, need_arms=True) -> (list, Counter)` applying the exclusion rules in order (`never started`, `arms unknown` when `need_arms`, `attempt > 1`, `not handed in`, `pending`, `duplicate`), returning the earliest settled run per item sorted by integer task number and a `Counter` with all six reasons present even at 0.
  - Added `METRICS = ("first_edit_ms", "elapsed_ms", "calls", "before_read", "before_search")` and `value(run, metric)` (`log(max(x, 1))` for durations, `log1p` for counts, `None` when missing/non-numeric), compatible with both live run records and replay baseline rows.
- **Stratified randomization estimator (`effect`):**
  - Implemented `effect(y, on, strata, alpha=0.10)` with size-weighted stratified mean differences over two-sided strata (one-sided strata listed in `dropped` and excluded from `n_on`/`n_off`).
  - Uses exact enumeration (`itertools.combinations` across sorted strata) up to 20,000 relabellings (`exact: True`), otherwise 10,000 draws from `random.Random(0)` plus the observed labelling (`exact: False`).
  - Precomputes `(A_h, B_h)` once per relabelling so shift tests `stat_h(d) = A_h - d * B_h` evaluate with a single float pass; walks `est + 0.02 * k` outward from `k = 0` (`|k| <= 150`) to invert the 90% interval, rounding floats to 4 places.
- **A/B blocks and rendering (`ab_block`, `agents`, `agent_lines`):**
  - Reworked `ab_block(units)` to operate on first settled attempts, computing `cells` and `effects[factor][metric]` across `ARMS x METRICS` (requiring at least `MIN_SIDE = 5` units per side in two-sided strata, else `{"why": "n too small", "n_on", "n_off"}`). Removed `side`, `permutation_p`, `SHUFFLES`, and `delta`.
  - `agents()` builds `ab[prog][f"v{v}"]` for every `(program, v)` with `do` runs (including `units`, `excluded`, and `prereg: v == stream.CLASSIFIER`) and keeps `ab_pooled[f"v{v}"]` as an exploratory block stratified by `(program, difficulty)`.
  - `agent_lines()` prints the `A/B pre-registered: PREREG <digest> (landed in <commit>); primary: ...` header once before A/B blocks, `(not pre-registered)` on non-`CLASSIFIER` blocks, `(first settled attempts)` cell headers, the `excluded:` line, and one line per factor/metric with ratio, 90% CI, model-based p, side counts, and any `dropped strata:`.
- **Tests (`tests/test_metrics.py`, class `Arms`):**
  - Extended `Arms.run_` to emit an arms-less `leased` event after `task_open` (verifying K077) and accept optional `calls` and `difficulty` (writing `.hamstercule/board/<item>.json`).
  - Added tests for exclusions/attempts/units/integer ordering, `effect()` (exact, dropped stratum, 30-unit sampled reproducibility, `value()` on replay rows), pinned `PREREG_DIGEST`, and `PYTHONHASHSEED=1` vs `2` subprocess JSON determinism.
  - Updated `test_effects_need_five_a_side_and_the_p_value_is_fixed` for the new interface (`n too small` at 4/side, ratio near 0.5 and exact `p = 2/252` at 5/side, cells/excluded/ratio text lines).

## How it was checked

All runs executed on the compute cluster via `ham compute run`:

1. **Benchmark and unit tests (`J6f565d26a389` on `pve2-gpu`):**
   - Verified `PREREG_DIGEST == "fa555fc75447"` and `prereg_commit() == "unknown"` (before commit).
   - Benchmarked `effect()` on 24 units at 19,845 exact relabellings (3 strata of sizes 10, 7, 7): completed in **0.011 s** (shifted) and **0.010 s** (null), well under the 1 s budget.
2. **Full test suite (`Jb7c7f12c4b29` on `pve2-cpu` via `ham compute run --heavy -- python3 tests/run.py -j 16`):**
   - **510 tests in 42s on 16 workers — OK** (note: an earlier unflagged run `J109c2cf5e198` landed on `pve2-gpu`, where `test_compute_cluster` saw the live RTX 5070 instead of RTX 3080; `--heavy` matches `config.toml`'s `tests` check placement on `pve2-cpu`).
3. **Scope and hand-in check:**
   - Verified `git diff --stat` touches only `hamstercule/metrics.py` and `tests/test_metrics.py`, and ran `ham check T109.do` until OK.
