## What changed

- **`hamstercule/board.py`**: Added `covered_by(old, new)` and `set_scope(ws, st, item_id, scope, by="human", now=0)`. It validates and normalises paths with `shape` and `norm_scope`, enforces authorization (person on the hub machine, maintainer, task poster, or the agent holding the task), requires a holder-only caller to narrow rather than widen (every new path must be covered by the old scope), writes the updated descriptor so `board.descriptor` picks it up immediately for overlap checks, appends a `scope` note on the task, and emits a `task_scope` event (`task`, `by`, `old`, `new`).
- **`hamstercule/httpd.py`**: Added `POST /v1/task/scope` in `do_POST` to apply `board.set_scope` under `hub.ws.lock()` as the authenticated member and wake waiters / publish state (`hub.stale.set()` + `hub.changed.notify_all()` when deferred, `hub.handle([])` otherwise).
- **`hamstercule/cli.py`**: Added `scope` to `ham task` (`ham task scope TASK --scope PATH [--scope PATH ...]`), calling `POST /v1/task/scope` from a joined clone via `_place` (without needing a full board sync) and `board.set_scope` directly on the hub machine.
- **`skills/work/SKILL.md`**: Added one line under `## Board tasks` advising agents to narrow a folder-wide declared scope with `ham task scope` when changing only a few files.
- **`tests/test_task_scope.py`**: Added `TaskScope.test_holder_narrows_scope_to_unblock_other_task_and_cannot_widen`, verifying holder narrowing via CLI/HTTP unblocks an open task in another file of the same folder, event and note recording, refusal when a holder attempts to widen or an unrelated member attempts to change scope, and hub-machine replacement.

## How it was checked

- Ran `ham compute run -- python3 -m unittest -v tests/test_task_scope.py` on `pve2-cpu` (`J25bc3f042e79`): 1 test ran in 0.937s, `OK`.
- Previously ran `tests/test_scope_busy.py` (2 tests) and `tests/test_http.py` (6 tests) on `pve2-cpu` (`J93b20cadcc77`): all 8 passed.
- Verified modified files match the declared scope via `git status -s`, checked `ham notes T115.do`, and ran `ham check T115.do`.
