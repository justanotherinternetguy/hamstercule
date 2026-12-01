# T137: SRM opened and not-settled counts leave out canceled and superseded items

## What changed
- `hamstercule/metrics.py` `agents()`: before the `opened_items` loop, it collects `dropped`, the set of items (`str(task).split('.')[0]`) named by any `task_canceled` or `task_superseded` event. Those items are skipped when `opened_items` is built, so SRM `opened` and `not settled` leave them out. `first_open` is still recorded for them, so the after-window marking of runs and the units are unchanged. `task_failed` and sent-back items are still counted. PREREG, AMEND and their digests are unchanged.
- `tests/test_metrics.py` `ABTrust.test_srm_leaves_out_canceled_and_superseded_items`: (a) a superseded item (`task='T205'`) with arms and no run is in neither `opened` nor `not_settled`; (b) the same for a canceled item with `task='T207.do'`; (c) a `task_failed` item with arms and no settled run is still counted in both. The units are checked as well. `test_srm_flag_zero_cell_at_eight_and_never_started_item` is unchanged.

## How it was checked
`ham compute run -- python3 tests/run.py -j 16` (job J2a83e968e2ea, pve1-gpu): 571 tests, OK. I did not replay the real run's events, so the run's 3/5/5/6 → 3/4/5/6 figure is not verified here; it follows from T118 being the only superseded item named in the T124 report.
