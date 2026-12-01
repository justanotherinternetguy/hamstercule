# T138: ham metrics prints n/a, never n/as

## What changed
- `hamstercule/metrics.py`, `agent_lines`: `sec_s` (`n/a` with no unit, or `12s`) is now defined above `line()`, and the per-program line uses it for first edit and elapsed median/p90. `sec` is kept for the latest-runs table (its header names the unit).
- `baseline_lines`: a local `sec_s` replaces `sec`, which is no longer used there and is removed. The before/after line is now `first edit median {sign(delta, sec_s)} ({sec_s(after)} vs {sec_s(before)})`. This gives `+15s`, `-3s` or `n/a`.
- A grep for `)}s` in metrics.py now finds nothing. `PREREG`, `AMEND` and their digests are not changed.
- `tests/test_metrics.py`: two new tests.
  - `Arms.test_missing_times_print_n_a_without_a_unit` covers (a) and (c). Runs with `fe=None` print `first edit median n/a p90 n/a (n=0), elapsed median 100s p90 100s` and no `n/as`. Normal runs print `first edit median 60s p90 60s (n=2)`.
  - `Baseline.test_a_baseline_without_first_edits_prints_n_a_without_a_unit` covers (b). A baseline whose first edits are all None prints `first edit median n/a (60s vs n/a)` and no `n/as`.
- No existing assertion changed. The existing `+15s (60s vs 45s)` assertion still passes.

## How it was checked
I ran `ham compute run -- python3 tests/run.py -j 16` (job Jcbf934770268 on pve2-cpu). Result: 575 tests, OK. The log is in `files/tests.log`.
