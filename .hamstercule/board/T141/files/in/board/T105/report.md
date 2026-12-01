## What changed

Shared per-clone commit states (`trying`, `ok`, `failed`) are now recorded in `<git_common(d)>/ham-selfupdate-commits.json` in `hamstercule/selfupdate.py`, so sibling `ham agent` processes sharing `HERE` never re-try a commit that another process already found broken:

- Added `COMMITS = "ham-selfupdate-commits.json"`, lock-free reader `commit_state(d, sha)`, and atomic writer `_put_commit(d, sha, state, why="")` (called under `clone_lock(d)`, trimming to the 20 newest entries by `at` while always keeping `sha`).
- Updated `switch()` to check `commit_state(d, new)` first under `clone_lock(d)` and refuse commits marked `failed` without merging or writing `phase="switching"`, and to write `"trying"` after a successful fast-forward merge in the `moved_head=True` branch (leaving the record untouched when `cur == new`).
- Updated `back()` to write `"failed"` under `clone_lock(d)` before `git reset` (even when `moved_head` is false or `HEAD != new`).
- Updated `healthy()` to take `clone_lock(d)` and write `"ok"` for `head(d)` when `phase == "starting"` and `to` matches (or is unset), before updating the process marker.
- Updated `Keep.take()` to write `"failed"` to the shared record under `clone_lock(self.d)` only when `trial()` returns an error (not on fetch errors or `does not follow`).
- Updated `Keep.wants()` (right after the own-marker `failed` check, leaving `Keep.report()` untouched) to check `commit_state(self.d, want)`, copy any `"failed"` state into the node's own marker via `fail()` so `Keep.report()` reports `failed.commit == want` to `Hub.code_gate()`, log once, and return `False`.
- Added four unit tests in `SharedClone` (section `# ==== 1. selfupdate core ====`) of `tests/test_node_update.py` covering sibling skip + own-marker copy + `switch()` refusal after rollback, `healthy()` marking `"ok"` without sibling overwrite, `trial()` vs. fetch-error shared recording, and the 20-commit cap.

## How it was checked

- Ran the full test suite on the compute cluster via `ham compute run --heavy -- python3 tests/run.py -j 16` (job `J1bdd18e060ad` on `pve2-cpu`): all 510 tests (including `tests/test_node_update.py` and `tests/test_compute_cluster.py`) passed in 44s (`OK`).
- Verified `git diff --stat` stays within `hamstercule/selfupdate.py` and `tests/test_node_update.py` and ran `ham check T105.do`.
