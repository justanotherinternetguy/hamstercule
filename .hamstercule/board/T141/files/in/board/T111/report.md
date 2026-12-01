# T111: the replay baseline is do-only, with stratified before/after, an A/A line and deterministic replay ids

## What changed

- `hamstercule/stream.py` `replay()`: `said["run"] = hashlib.sha256(data).hexdigest()[:12]`, from the log's own bytes, so two replays of a log are byte-identical. The classifier, `CLASSIFIER` (2), `RULES_DIGEST` and the live path (`Activity.begin`'s uuid) are untouched.
- `hamstercule/metrics.py`:
  - `baseline(ws, agents)`: `compute()` passes the whole `out["agents"]`. A row's item is its `log` up to the first '.'. Its kind is `task_kind(ws, item + ".do")`. Only `do` rows count toward any number. The others are counted in `skipped_kinds`, top-level and per program, sorted by count and then name. Each program record gains `elapsed_ms`, `by_difficulty` (easy/medium/hard/unlabelled: `n` plus `{median, n}` for first_edit_ms, elapsed_ms and calls) and `units`. The top level gains `do_logs` and `aa`. `lines` is still every valid line.
  - `baseline_units(rows)`: one unit per do item, the first log by `_log_key`: lowest attempt, then lowest index (a name with no index counts as index 1, so `T046.do.1.json` comes before `T046.do.1.2.json`). Names that do not parse sort last. Units are sorted by task number.
  - `before_after(programs, by_program, runs, base_units)`:
    - It runs over the union of live and baseline programs.
    - A program with no live units (`units(..., need_arms=False)`) gets `{"compared": False, "why": "no live runs"}`.
    - Otherwise each version is handled as before (no baseline logs, or a different classifier, is not compared). The medians are taken over units (`unit_medians`; the unknown share is pooled over the units' calls, as `tally` does), and `n_after` is the number of units.
    - New `historical` = {control, all}: `historical()` runs `effect()` for every metric in METRICS, with live = on, baseline units = off, and difficulty strata. It is labelled "historical, confounded with time". A metric with no baseline values gives `{"why": "no baseline values"}`.
    - Rework is now the sent-back rate over units (`sent_back`, `rework_rate`), shown beside BASELINE_REWORK.
  - `aa(base)`: takes the baseline units that have a first edit and gives each the arms that board.issue's bits would give (bit 0 set: seed off; bit 1 set: map off). It returns `effect()` on log first edit per factor with difficulty strata, plus `excludes_1`.
  - `baseline_lines()`:
    - The new header is `N do logs, M other kinds skipped: steer 3, ...; B bad line(s) skipped`.
    - The medians line now says "settled units after", and the historical control-cell and all-units lines follow it.
    - A program with no live runs gets `    <prog>: no live runs: not compared`. When no program has any, there is one line, `    no live runs: not compared`.
    - Each program has A/A lines ending "includes 1" or "EXCLUDES 1: the task-number bits track task size; read the A/B effects with that". A program with no first edits says "no baseline first edits"; one with too few units for an interval says so.
    - The drift checks are unchanged.
  - `PREREG`/`PREREG_DIGEST`, `ab_block` and the A/B part of `agents()`/`agent_lines()` are untouched.
- Tests:
  - `tests/test_stream.py::test_two_replays_of_a_log_print_the_same_bytes`: two replays (with `--calls` traces) print identical bytes, and `run` is the sha256 prefix. The RULES_DIGEST pin is unchanged.
  - `tests/test_metrics.py` class `Baseline` has 4 new tests: steer/intake descriptors are skipped and counted in the header; no live runs at all, and codex with baseline logs but no live runs; historical and A/A lines with ratios and intervals, one A/A that excludes 1 and one that includes it; by_difficulty medians and the first log per item.
  - Two existing assertions changed wording only: "2 ended runs after" became "2 settled units after" (both T101 and T102 are settled first attempts, so the number stays 2; a comment says so), and the header became "3 do logs, 0 other kinds skipped; 3 bad line(s) skipped".

## How it was checked

- `ham compute run` (job Jca4350911e19, pve2-cpu): `python3 -m unittest tests.test_metrics tests.test_stream` ran 57 tests, OK (`files/out/unittest.log`). I did not run the full `python3 tests/run.py -j 16`; the hub runs it. The other test files that call `metrics.compute` write no `measure/baseline.jsonl`, so they take the unchanged "no baseline" path.
- Same job, `files/real.py`: `baseline()` on T080's frozen `replay-v2.jsonl` (61 logs, traces stripped, in `files/in/`) with the board's T001-T049 descriptors and no live runs (`files/out/real.txt`):
  - Header: `52 do logs, 9 other kinds skipped: steer 6, intake 1, research 1, triage 1`. Claude's 6 match T097's list.
  - Claude: 16 do logs, calls median 41.5, elapsed median 429.9 s. This matches T097/K105's 41.5 and 430 s.
  - `no live runs: not compared` is printed once.
  - The A/A lines reproduce T097: `claude ... seed: ratio 0.82 (90% CI 0.24-2.37): includes 1` and `map: ratio 1.26 (90% CI 0.31-6.02): includes 1`, on n=12 units with a first edit. Codex and agy print `no baseline first edits`.

## Worth knowing

- Real data shows a historical line only once live v2 do units exist. Before that the report says `no live runs: not compared`. Codex and agy will always give `no baseline values` for first_edit_ms and elapsed_ms, because their replays have no timestamps.
- `effect()` falls back to 10,000 sampled relabellings when a stratum split has more than 20,000. With about 15 baseline units plus live ones, each historical metric costs a few hundred thousand comparisons. That is fine at this size but grows with the baseline.
