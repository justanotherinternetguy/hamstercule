## What changed

- `INFO.md` (lines 17-19): separated board and round checks so it says board changes land when their check passes, while in rounds only candidates that pass go to a verifier of a different owner.
- `INFO.md` (line 259): changed "reviewed and landed" to "has landed" for the champion merge board task.
- `INFO.md` (lines 404-407): updated the `[runner] wrap` description to match `hamstercule/board.py` (`run_check`, lines 1834-1858) and `hamstercule/gate.py` (lines 148-159): with no `[runner] wrap`, checks and round evaluators run as they are in the hub's own environment, and with a wrap they run inside it.
- `INFO.md` (line 786): updated `drive.activity_events` default from `40` to `200` to match `hamstercule/ws.py:63`.
- `hamstercule/cli.py` (lines 2110-2114): removed reviewer/review promises from `--difficulty` and `--behaviour` help strings in `ham task add --help` (`--difficulty` now stops at "gets twice the time"; `--behaviour` says "listed in the task's instructions").

## How it was checked

- Ran `python3 -m hamstercule task add --help` in the worktree and confirmed it exited 0 and neither `--difficulty` nor `--behaviour` (nor any other option) mentions a review or reviewer.
- Checked `git diff` against `hamstercule/board.py` (`run_check`, `behaviours_text`, `advance`), `hamstercule/gate.py`, `hamstercule/hub.py`, `hamstercule/ws.py`, and `INFO.md` lines 318, 408, and 1183.
- Ran `/home/thinkies/NewGit/hamstercule-agents/agy/bin/ham check T009.do`.
