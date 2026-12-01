# T083: ham agent nodes follow the hub's code

## What changed

**hamstercule/node.py**
- `Pool` gets `active` (a `selfupdate.Active`, taken on the 0→1 change in `take()` and let go on 1→0 in `give()`), `want_code`, `draining`, `waiting` and `moving`. These are shared by every node of one `ham agent`, so `ham agent DIR1 DIR2` drains as one. `take()` refuses while `draining`.
- `Node` gets the class defaults `keep = None`, `draining = False`, `well = False`, `tried = 0.0` (and `pinged`, `hub_code`), so the `Node.__new__` nodes in tests/test_agents.py still work.
- `code_report()` gives `keep.report()`, or `{"commit": head(HERE)}`, which is computed once per process. `register()`, the `want` in `ask()` and `beat()` send `"code"` and `"draining"`. `ask()` returns the reply's commit under `"code"`. In `ask()` only the `send("want", ...)` line and the final return changed. `get_code()` is `GET /v1/code` (timeout 600), written like `get_blob()`.
- `idle()` returns True at once when `/v1/tasks` (before or after the long-poll) names a commit that `keep.wants()` accepts. It keeps that commit in `hub_code`.
- `serve()` reads the hub's commit from `ask()`, from `beat()` replies and from `idle()`. When `keep.wants(want)`, the new `drain()` sets `pool.draining`/`self.draining` and calls no `ask()`. Beats keep going for the tasks at work. With nothing at work it sends a `ping` with `draining: true` once per `beat_every`, because `beat` sends only for leases. It waits about 2 s per pass. When `pool.room() == pool.slots`, `move()` lets `pool.active` go, then calls `try_exclusive_active`. While that gives None, it logs `waiting for another ham process in <dir> to finish its task before updating to <sha>` once and tries again every 3 s. When it holds the lock, it calls `keep.take(want, self.get_code)`, at most once a minute after a failed try, and closes the fd if `take` returns. Draining clears as soon as `not keep.wants(want)`, so the next request reports `failed`.
- First cycle: the first `ask()` or `beat()` that reaches the hub sets `well` and calls `selfupdate.healthy`. In the generic `except Exception`, with `keep` set, `not well` and `starting(keep.path)`, the exception is raised again. Without `keep`, the 15 s retry is unchanged.

**hamstercule/cli.py**
- `ham agent --no-self-update`, and `HAM_SELF_UPDATE=0` (also `false`/`no`/`off`), turn it off. Otherwise `mark = <first clone>/.ham-node/host/selfupdate.json`. `selfupdate.boot(mark)` runs before the nodes are made. One `Keep(mark.parent, HERE, proj=...)` is given to every node. `proj` is the node's clone that equals HERE when there is one, so `why_unmovable` refuses it. `pool.active = Active(HERE)`. On a run that is not Hamstercule, the hub names no commit, so the nodes never drain.
- The start line reads `up to N task(s) at once (code <sha10>; follows the hub)` or `(...; does not follow: <why>)`.
- New `_serve_nodes()`: it runs the serve threads and passes a thread's exception to the main thread. That stops every node, then calls `selfupdate.crashed(mark, e)` and raises. Ctrl-C/SIGTERM and a normal end call `interrupted(mark)`. `Unauthorized` never rolls back. An exception while the nodes are made and `ready()` runs is handled the same way. `cmd_up` is unchanged (`keep` stays None).

**tests/test_node_update.py**, section 3 (`StubHub`, an HTTP stub hub, and `NodeFollowsTheHub`, with a hub code clone at C1 with C2 landed, a node code clone at C1, and `exec_again` patched). The tests cover (a) to (f) from the task:
- (a) `beat` names C2 while a task runs: no new lease. After the task ends, the node fetches `/v1/code`, HERE moves to C2 and the marker shows `moved_head: true`. Then `boot()` and a first cycle make the phase `ok`.
- (b) `idle()` wakes on `code.commit` with no open task.
- (c) a first-cycle exception leaves `serve()`. Through `_serve_nodes`, `crashed()` resets HERE to C1, and the next `keep.report()` shows the failure.
- (d) a sibling's `Active` holds the move off. Nothing is fetched and nothing is marked failed.
- (e) with a dirty HERE or proj == HERE, HERE does not move and the node does not drain. Each `want` sends `unmovable`.
- (f) Ctrl-C (`interrupt_main`) or `Unauthorized` while starting causes no rollback.

**Change outside section 3 (same file, section 2):** `test_a_legacy_want_is_accepted_and_the_member_shows_stale` stood for a pre-update node with the Team fixture's `bob`. Now `register()` sends `code`, as this task requires, so `bob` has a record at join. The test therefore failed on its `node_code.json` assertion. In a git clone it would also fail on `stale_why`, because bob reports a real commit. The test now invites a member `dave` and registers it with an envelope that has no `code`. Every assertion is unchanged; only the member name differs.

## How it was checked

All runs used `ham compute run`; the summary is in `files/test-run.txt`.
- `python3 -m unittest test_node_update test_agents test_team test_http test_progress test_stream test_fix_a test_fix_b test_fix_c test_board test_metrics`: 280 tests, OK.
- `test_node_update` again in a `git init` copy of the tree, where `HERE` is a git clone as on the hub: 15 tests, OK.
- The full `python3 tests/run.py -j 16` was not run here. The hub runs it.

## Worth knowing
- `beat` sends only for leases. A node that drains with nothing at work therefore sends a `ping` (`code` + `draining: true`) once per `beat_every` (60 s by default). The ping reply can name a newer commit.
- `Keep.take` records a fetch failure (for example, a 404 from `/v1/code`) as `failed`. The node then goes back to work at once, and the next commit that lands is tried. This is how executors behave too.
- `tried` is per node. In a multi-project `ham agent`, `pool.moving` lets only one node move at a time, but another node may try again sooner than one minute after a sibling's failed try.
