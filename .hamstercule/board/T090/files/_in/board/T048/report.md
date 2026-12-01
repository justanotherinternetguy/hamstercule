# T048: one holder per task, no take-and-give-back loop, revoke frees leases

## Cause (for the commit note)

Double lease: the hub's lease table never held two nodes for one task at the same time. In `.hamstercule/events.jsonl`, `Pommedeterre08314-bfbf1c9f` took `T046.do` at `1796141663`, `1796141669`, `1796141674`, and `1796141683` (16:14:23–43 UTC) and released it each time without a `why`. `claude-laptop-3dcff640` leased `T046.do` at `1796141698` (16:14:58 UTC) while it was `open` and worked it through `1796142337` (16:25:37 UTC) with zero overlapping `leased` events for `Pommedeterre08314-bfbf1c9f`. `Pommedeterre08314-bfbf1c9f`'s next take was at `1796142354` (16:25:54 UTC), after `claude-laptop-3dcff640` stopped and gave the task back. `Hub.on_want` is the only code path that sets `state="leased"`, runs under `self.ws.lock()`, and only selects tasks in `state == "open"`. The apparent overlap in the hub log happened because `Hub.on_release` returned `{"ok": True}` early when `why` was empty without writing a `lease_released` event, hiding every bare give-back between takes.

Loop: a bare release (`on_release` with no `why`) returned `{"ok": True}` immediately, wrote no `lease_released` event, did not increment `expiries` or `expired_in_a_row`, and set no `not_before` back-off. Reopening the task with `opened=now` woke the node's long-poll (`idle()`), so a node whose agent exited without handing anything in immediately asked again and received a fresh lease on the same task repeatedly. T044 (`83ab5f6`) only adjusts when an already-busy node holds back surplus open tasks for idle nodes and did not cause either issue.

## What changed

- `hamstercule/hub.py`:
  - `GIVE_BACKS = 3` and `on_release`: every give-back now writes a `lease_released` event (omitting `why` when the node sent none). Bare give-backs (no `why`, not `stuck`/`refused`) are counted per node in `rec["given_back"]`; from the 3rd in a row onward, each counts as a stalled lease (`expiries`, `expired_in_a_row`, doubling `not_before` back-off up to 300s, and `task_failed` once `expiries > max_expiries` with `"its agents gave it back without handing anything in too many times"`). Per-node back-off is tracked via `not_before_node` and `node_not_before` so other nodes can take the task immediately while looping nodes stay held back (even if multiple nodes loop). `on_submit` resets `given_back`, `node_not_before`, and `not_before_node`.
  - `eligible` and `expire`: `eligible` checks `not_before` only when `not_before_node in (None, node)` plus per-node `node_not_before`; `expire` clears `not_before_node` so lease expiries continue to hold back all nodes.
  - `revoke(name, freed=None)`, `revoke_owner(owner, freed=None)`, `remove_person(ref, freed=None)`, and `free(name, now=None)`: revoking a node cancels its keys and immediately reopens every task it holds under the same lock, unbeats the leases, logs `lease_released` (`why="its agent's key was revoked"`, `revoked=True`), signals `stale`/`changed`, and records reopened task IDs in `freed`.
  - `log_line`: formats `lease_released` events (with `why` when present and noting when consecutive bare give-backs counted as a stalled lease).
- `hamstercule/node.py`:
  - `serve()`: sends a short `why` on non-fault give-backs: stopping (`"this node is stopping"`), out of usage (`"this node's <program> account is out of usage"`), not logged in (`"this node is stopping: <program> is not logged in"`), and no free pool slot (`"this node has no free slot for it"`).
  - `describe()`: handles `lease_released` events that have no `why`.
- `hamstercule/cli.py`:
  - `ham hub revoke AGENT`, `ham hub revoke --owner PERSON`, and `ham hub remove PERSON`: report the tasks reopened at once (or that none were held) and call `h.handle([])` when leases were freed.
- Tests (outside the declared scope, as required by item 5 and updated existing assertions/mocks):
  - `tests/test_progress.py`: added `test_one_task_is_never_held_twice_and_a_node_that_keeps_giving_it_back_loses_it` covering two nodes / one task, no double-lease while held, `lease_released` logging on bare releases, stalling/per-node back-off after 3 bare give-backs, immediate takeover by the other node, non-counting release with `why`, immediate reopen on `revoke`, and task failure past `max_expiries`.
  - `tests/test_stream.py`: updated `test_a_plain_release_says_nothing_as_before` to `test_a_plain_release_is_logged_and_does_not_count_once` for requirement 3.
  - `tests/test_agents.py`: updated two `n.release` test mocks to accept `why=None`.

## How it was checked

- Verified `.hamstercule/events.jsonl` timestamps for `T046.do`, `T047.do`, `Pommedeterre08314-bfbf1c9f`, and `claude-laptop-3dcff640`, and audited every `"leased"` transition and lock path in `hamstercule/`.
- Ran targeted tests on the compute cluster via `ham compute run -- python3 tests/run.py -j 8 test_progress test_stream test_agents test_team` (job `Jb332ed199876` on `pve2-cpu`): 126 tests in 37s, `OK`. Log saved in `files/tests-targeted.log`.
- Verified `ham notes T048.do` and `ham check T048.do`.

## Worth knowing

- Earlier attempt 1 (`c93c1968a7bbcc50ff76a5843d681169a359e8f3`) was sent back only for an unrelated `BrokenPipeError` in `tests/test_fix_a.py::test_a_negative_chunk_size_is_refused_not_subtracted` (server closing on 413 before client finishes sending `MAX_BODY + 1`).
- In addition to attempt 1's changes, this attempt tracks per-node back-off deadlines in `node_not_before` so two looping nodes do not unblock each other, guards bare give-back counting against `stuck`/`refused` without `why`, wakes `stale`/`changed` in `free()`, and reports freed tasks on `revoke --owner` and `remove` as well.
