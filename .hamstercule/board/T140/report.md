# T140: each A/B block reports AMEND's sensitivity split at 1667ea0, masked like its block

## What changed

`hamstercule/metrics.py`
- `AMEND_SPLIT_T = 1796163266` and `PERIODS = ("before", "after", "unknown")`.
- `agents()` records `r["leased_t"]` for each run. This is the `t` of the first `leased` event in log order that has a numeric, finite `t` and whose task's item (`str(task).split(".")[0]`) is the run's item, or None. A `leased` event without a `t` is skipped and the next one is used. This is my reading of "None when no such event has a numeric t".
- `period(r)` returns `before` if `leased_t < AMEND_SPLIT_T`, `after` if it is at or past it, and `unknown` if there is no number.
- `sensitivity(us, prereg, window_ended)` builds `{'label': 'sensitivity (AMEND)', 'periods': {...}, 'effects', 'verdict'}`. The effects and verdict come from `ab_block(us, strata_of=lambda r: f"{period(r)}/{r.get('difficulty', 'unlabelled')}", prereg=..., window_ended=...)`. Each per-program block `a['ab'][prog][v]` gets it as `sensitivity`, with the same `prereg` and `window_ended` as the block. The pooled block does not get it. The block's own `ab_block` call is unchanged.
- `mask()` masks the block's `sensitivity` exactly when it masks the block. Effects with a ratio become `{why: MASKED, n_on, n_off}`, and both verdicts become MASKED.
- `agent_lines.block` prints these lines after the block's map verdict line: `    sensitivity (AMEND <digest>), strata period x difficulty (before n=.., after n=.., unknown n=..):`, then the ten `effect_line`s with two more spaces of indent, then `      seed verdict (first edit): ...` and `      map verdict (first edit): ...`.
- `PREREG`, `AMEND`, their digests, `effect()` and `_verdict` are not changed. The pinned-digest tests still pass.

`tests/test_metrics.py`
- `Arms.run_` has a new `t=1` keyword. Its `leased` event carries that `t`, and `t=None` leaves it out. The default had to be a number: `test_agents_json_is_deterministic_across_hash_seeds` compares in-memory events with the same events written as `{"t": 1, **x}`, and with no `t` in memory the periods differ (unknown against before). With `t=1` that existing assertion passes unchanged.
- New `Arms.test_sensitivity_split_by_period_beside_each_block`:
  (a) `period()` gives before, after and unknown at t 1796163265, at 1796163266 and with no t. `leased_t` is the item's first leased t, and is None without one.
  (b) 20 final units, 5 per cell, 10 before and 10 after. `periods` is 10/10/0. The seed first_edit_ms effect has a ratio with n 10/10. The pooled block has no `sensitivity`. The text holds the header, a `      seed first_edit_ms: ratio ` line and both verdicts. The header comes right after the block's map verdict line, followed by the ten effect lines.
  (c) With 10 units (an interim block), `compute()` masks the sensitivity effects (`{why: MASKED, n_on: 5, n_off: 5}`) and verdicts, the text shows the masked lines, and `: ratio ` does not appear. `agents()` still has the ratio.
  (d) The block's effects and verdict equal a direct `ab_block(us, opened=..., not_settled=...)`. The sensitivity effects and verdict equal a direct `ab_block(us, strata_of=period x difficulty)`.

## How it was checked

- `ham compute run -- python3 tests/run.py -j 16` (pve2-cpu): `578 tests in 46s on 16 workers ... OK`. The first run failed only the hash-seed test described above. After the `t=1` default, everything passes.
- `files/demo.py` (run with `ham compute run`) prints the per-program block for the synthetic fixture of test (b). This is synthetic data, not live `ham metrics` output. The section reads:

```
    map verdict (first edit): not shown
    sensitivity (AMEND 74bdf4b7a253), strata period x difficulty (before n=10, after n=10, unknown n=0):
      seed first_edit_ms: ratio 0.54 (90% CI 0.52-0.55), p=0.000 (model-based: the arms follow task-number bits), on n=10 / off n=10
      ... (8 more effect lines)
      map before_search: ratio 1.00 (90% CI 1.00-1.00), p=1.000 (model-based: the arms follow task-number bits), on n=10 / off n=10
      seed verdict (first edit): success
      map verdict (first edit): not shown
```

The block's own seed first_edit_ms reads `ratio 0.52 (90% CI 0.50-0.55)` on the same fixture. So the two stratifications give different estimates, and both appear.

## Worth knowing

- The six-space sensitivity verdict lines contain the four-space strings `    seed verdict (first edit): ...` as substrings. An `assertIn` on a block verdict can therefore also match the sensitivity line. Tests that must tell them apart should match whole lines, as test (b) does with `lines.index(...)`.
- I did not run `ham metrics` on the live run. Its output would show interim numbers (K139).
