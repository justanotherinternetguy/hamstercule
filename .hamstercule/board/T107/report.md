# T107: a dirty node on the hub's offered commit counts as stale

## What changed
- `hamstercule/selfupdate.py`: new `_dirty_status(d) -> (paths, why)` runs the one `git status --porcelain --untracked-files=no`. `unmovable(d, status=None)` and `Keep.why_unmovable(status=None)` can take its result, and their return strings are unchanged. `Keep.report()` calls git status once and adds `"dirty": bool(paths)`. A clean clone that is the joined project clone itself, or that is not a git clone, reports `dirty: False`. `Keep.wants()` is not changed.
- `hamstercule/hub.py`:
  - New module helper `_is_dirty(rec)`. It is true when `dirty is True`, or when `unmovable` contains "uncommitted changes". The text check keeps 53bc0b3 nodes and old `local/node_code.json` records working.
  - `record_code`: normalizes `unmovable` once and stores `dirty`. `dirty` is part of the flush key, so a change from clean to dirty is written to disk.
  - `code_gate`: never refuses a dirty node. It adds `and not _is_dirty(rec)` as a second guard.
  - `node_stale`: a node with no commit, or behind the offer, is stale as before. A node on the offer or later is stale with `uncommitted changes on <sha10>` when it is dirty. The node_stale event is still deduplicated by `(node, commit, want)`.
  - `code_view`: adds `dirty`.
  - The comment in `on_want` now says this: a node on stale code (behind the hub, dirty even on the hub's commit, failed to update, or from before code reports) leaves the task for spread_seconds to an idle, clean, up-to-date node, and takes it when no such node is around.
- `tests/test_node_update.py`, section 5 `StaleNodeGating`, has three new tests:
  - `test_e`: covers (a) and (b), with both the 53bc0b3 wire shape and `dirty: True`.
  - `test_f`: covers (c), a clean joined-project clone on the offer, which is not stale.
  - `test_g`: covers (d), `Keep.report()["dirty"]` on a scratch git clone.

## How it was checked
- `ham compute run --heavy -- python3 tests/run.py -j 16`: 516 tests, OK. The log is in `files/tests.log`.
- In the first run, `test_e` failed. When carol registered without code, the hub logged an earlier `node_stale` event with `commit=None`. The test now counts only carol's events with `commit == OFFER`, and it checks that there is exactly one, with `why == "uncommitted changes on <OFFER[:10]>"`.

## Worth knowing
- `test_e` uses `alice` and `bob` as the idle, up-to-date nodes, one for each dirty wire shape. Each one takes the lease that carol left.
