# T078: ham metrics against a frozen replay baseline

## What changed

`hamstercule/metrics.py`:
- `baseline(ws, by_program)` reads `.hamstercule/measure/baseline.jsonl` (`ws.p("measure", "baseline.jsonl")`), the
  output of `python3 -m hamstercule.stream replay PROGRAM LOG... > FILE`. It skips lines that are not JSON, error lines
  (`{"log", "error"}`) and lines without a str `program`, int `classifier`, int `calls` and a `kinds` dict. If the
  file is absent, `compute` sets `out["agents"]["baseline"] = None` and changes nothing else. The docstring says that a
  cluster job must copy the file into its task's `files/` (K039).
- Per program it holds `classifier`, `rules_digest`, `logs`, the medians `first_edit_ms`, `before_edit_read`,
  `calls` and `unknown_share` (unknown/calls per log, then the median), `no_first_edit` and `root_sources` (Counter).
  It also holds `rules_digests` (the number of distinct digests) and `other_classifier_logs`.
- `before_after`: for each live program and version from `agents.by_program` it gives `after - before` of the four
  medians, but only when the baseline classifier is that version. Otherwise it gives
  `{"compared": false, "why": "baseline is v1, runs are v2"}`. Each compared entry also holds `rework_rate` (live) and
  `baseline_rework = BASELINE_REWORK = (0.14, 0.16)`. `live_versions` also accepts a plain per-program tally and
  labels it `v?`, which is then never compared.
- `baseline_lines` is added at the end of `agent_lines`. It prints the after-minus-before lines, or
  `not compared (...)`, and then the drift checks for each program: (a) runs by version; (b) live unknown share
  against the baseline, with `DRIFT` when the gap is more than 5 points; (c) the baseline `rules_digest` against
  `getattr(stream, "RULES_DIGEST", None)`, with `MISMATCH` when they differ under the same classifier and
  `not compared` when the classifiers differ; (d) the number of baseline logs whose `root_source` is not `arg` or
  `init`. With no baseline it prints only one line: `Baseline: no baseline (...)`.

`tests/test_metrics.py`: a new `Baseline` class with 6 tests. They cover numeric deltas for 3 v2 Claude lines against
v2 runs, `compared: false` for a v1 baseline, `DRIFT` at a 10-point gap (not at exactly 5), a digest `MISMATCH`, the
skipping of malformed lines, and that output with no baseline differs only by the 'no baseline' line.

## How it was checked

- `ham compute run -- python3 -m unittest tests.test_metrics -v` (job J7a387742de53, pve2-cpu): 12 tests OK.
- The test files that use metrics (test_metrics, test_board_more, test_fix_d, test_board, test_team, test_rounds;
  job J2a86b7d4a215, pve2-cpu): 181 tests OK. Output is in `files/test-run.txt`.
- I did not run the full `python3 tests/run.py -j 16` check. The hub runs it.

## Worth knowing

- If a program's baseline has lines from more than one classifier, only the newest classifier's lines are kept, and
  `other_classifier_logs` counts the others, so versions are never pooled.
- The tests patch `stream.CLASSIFIER` to 2 because the shipped classifier is still 1.
- The baseline file is not created by this task. Write it with `stream replay` (pass `--root` or rely on root
  inference, K051).
