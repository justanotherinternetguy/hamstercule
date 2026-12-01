## What changed

- Updated `cmd_task` (`ham task show`) in `hamstercule/cli.py` so it no longer crashes with `StopIteration` when `board.rows()` omits a completed hub housekeeping item (`triage`, `scout`, `intake`, `steer`), falling back to `item["state"]` when no row is returned (also guarded the state lookup at the end of `cmd_task`).
- Added `_HOUSEKEEPING_FILES`, `_clip`, and `_housekeeping_lines` in `hamstercule/cli.py` to print the kind, state, target (for `steer`), who held or completed the item, what it made, and a short summary of its hand-in file (`plan.json`, `intake.json`, `finds.json`, or `decision.json`).
- Changed the missing-task lookup to check `st["items"]` before reading the descriptor and raise `HamError(f"no task {args.task}")` so an unknown id prints `ham: no task T999` (exit 2) without a traceback.

## How it was checked

- Ran a verification job on `pve2-cpu` via `ham compute run` that exercised `./bin/ham task show` on completed `triage`, `intake`, `scout`, and `steer` items, an open/leased `triage` item, and missing id `T999` (verified exit code 2, `ham: no task T999`, and no traceback).
- Ran `env -u HAM_ROOT python3 tests/run.py test_board.Board.test_the_board_from_the_command_line test_board_more.Behaviours.test_the_command_line_adds_behaviours_links_and_deferrals_on_the_hub` in the same cluster job: 2 tests passed (`OK`).
