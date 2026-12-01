# T136: the A/B window ends when the loop-4 ab-final test task opens

## What changed

`hamstercule/metrics.py` (AMEND, PREREG and their digests untouched):
- `AB_FINAL_TEST = {'n': 4, 'track': 'ab-final', 'stage': 'test'}` and `window_end(ws, ev)`: index of the first
  `task_open` whose item's descriptor has `loop == AB_FINAL_TEST`, else None; each item's descriptor is read once.
- `agents()`: the `opened_items` loop now records each `do` item's first task_open index (`first_open`). Items first
  opened after `window_end` are left out of SRM `opened` and `not settled`; their `do` runs get
  `after_window: True` (every `do` run now carries the key).
- `EXCLUDE_REASONS` gains `"after window"` at the end. `units()` checks it first, and only for A/B units
  (`need_arms=True`), so `before_after`'s live-vs-baseline sample (`need_arms=False`) is unchanged.
- `ab_block(..., window_ended=False)`: `final_by` is `count` (wins when both hold), `window end`, or None, and
  `status` is `final` when `final_by` is set. Per-program blocks get `window_ended=window_end(...) is not None`;
  the pooled block does not get it (as specified), so it stays count-only and its line stays `exploratory`.
- `agents()` returns `ab_window_ended`; `mask()` unmasks pooled blocks only when it is true.
- Text: a final per-program block reads `status: final by count (n=...; AMEND ...)` or
  `status: final by window end (n=...; AMEND ...)`. The rest of the line is unchanged.

`tests/test_metrics.py`:
- New `Arms.test_window_ends_at_the_loop_4_ab_final_test_task` covers (a) to (d) of the task. It also checks
  that a never-started run after the window counts as `after window`, and that an item first opened before the
  window stays a unit even when it is reopened after the window.
- Two existing assertions were changed because the task changes the output they check:
  `test_exclusions_attempts_and_units` compares the whole `excluded` dict, so it now includes `"after window": 0`.
  `test_status_verdict_and_all_new_lines` now expects `status: final by count (n=16; ...` and `final_by == 'count'`.

## How it was checked

`ham compute run -- python3 tests/run.py -j 16`: 565 tests, OK (log in `files/tests.log`). The first run failed
only on the old `status: final (n=16;` assertion, which was then updated to the new wording. The
PREREG_DIGEST and AMEND_DIGEST pin tests pass unchanged.

## Worth knowing

- Order in `units()`: `after window` is checked before `never started`. A run of an item opened after the
  window is outside the A/B, whatever else is true of it.
- A run whose item has no `task_open` at all (only `leased`) is never `after window`.
