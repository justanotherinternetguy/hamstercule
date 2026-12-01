# T048: one holder per task, no take-and-give-back loop, revoke frees leases

## Cause (for the commit note)

Double lease: the hub's lease table never had two holders. I checked this in events.jsonl on pve1-cpu. Pommedeterre
took T046 at 16:14:23, 29, 34 and 43 and gave it back each time. claude-laptop took it at 16:14:58, while it was open.
Pommedeterre's next take was at 16:25:54, after claude-laptop's node stopped and gave it back. `on_want` leases only
tasks in state `open`, and nothing else sets `leased`. The overlap was only in the log: a give-back with no `why`
wrote no event, so the log showed takes and never the give-backs between them.

Loop: in the node's outbox, the replies repeat in threes: `want` (new lease), `want` (the same lease, held), and
then the bare `{"ok": true}`. That reply is `on_release` returning early on a release with no `why`. Pommedeterre
gave each lease back within seconds, without a hand-in or a heartbeat. On the hub, a bare give-back cost nothing:
it did not count toward `expiries`, did not set `not_before`, and wrote no event. The task reopened with
`opened=now`. The node's `idle()` long-poll woke on that change and asked again, and got the same task. That
repeated every 5 to 26 s.

I could not find out why Pommedeterre's agent quit at once. The hub has no record of that. In `serve()`, a bare
give-back comes from a failed hand-in, an exception on the node, stopping, out of usage, not logged in, or no free
slot. T044's change in `on_want` only decides which open tasks a node that already holds a lease waits on. It is
not the cause.

## What changed

- `hamstercule/hub.py`
  - `on_release`: every give-back now writes `lease_released`, with `why` only when the node gave one. When one
    node gives back the same task with no `why` 3 times in a row (`GIVE_BACKS`, counted per node in
    `rec["given_back"]`), the third give-back counts as a stalled lease, and so does each one after it in the row:
    `expiries` +1, `expired_in_a_row` +1, the doubling `not_before` wait, and `max_expiries` fails the task
    ("its agents gave it back without handing anything in too many times"). The wait applies only to that node
    (`not_before_node`), so other nodes can take the task at once. A hand-in resets the count. Give-backs that
    have a `why` are not counted, the same as before, except `stuck`/`refused`, which still count.
  - `eligible`: a `not_before` that has a `not_before_node` holds back only that node. `expire` clears
    `not_before_node`, so an expiry still holds back every node.
  - `revoke(name, freed=None)` cancels the keys and then calls the new `free(name)`, under the same lock.
    `free` reopens every task the node holds at once, writes `lease_released` (`why`: "its agent's key was
    revoked", `revoked: true`), counts nothing, and returns the tasks. `revoke_owner` and `remove_person` free
    leases through `revoke` too.
  - `log_line`: the hub log now shows give-backs ("T046.do handed back by X[: why]", and notes when a give-back
    was counted as a stalled lease).
- `hamstercule/node.py`, `serve()`: each give-back that is not the task's fault now sends a short `why`: "this
  node is stopping", "this node's <program> account is out of usage", "this node is stopping: <program> is not
  logged in", "this node has no free slot for it". `describe()` handles a `lease_released` that has no `why`.
- `hamstercule/cli.py`: `ham hub revoke AGENT` prints the tasks it reopened ("open again at once: T046.do,
  T047.do") or "it held no task". `--owner` and `ham hub remove` say that the tasks are open again. Revoke then
  calls `h.handle([])`, as `ham task cancel` does.
- Tests (outside the declared scope; the task asked for the new test):
  - New: `tests/test_progress.py::test_one_task_is_never_held_twice_and_a_node_that_keeps_giving_it_back_loses_it`.
    It uses two nodes and one task. bob gets nothing while alice holds the task. After alice's 3rd bare
    give-back, the task counts as a stalled lease (`expiries` 1, `expired_in_a_row` 1, `not_before` +10 s), alice
    is held back, and bob takes the task at once. bob's give-back with a `why` is not counted. `revoke("bob")`
    reopens the task at once and names it. alice's 4th to 6th bare give-backs each count, with a wait of 10, 20
    and 40 s, and the task fails at `expiries` 4 > `max_expiries` 3.
  - `tests/test_stream.py`: `test_a_plain_release_says_nothing_as_before` checked the old behaviour that
    requirement 3 removes. It is now `test_a_plain_release_is_logged_and_does_not_count_once`: one event, no
    `why`, `expiries` 0.
  - `tests/test_agents.py`: two `n.release` mocks took only `tid`. They now accept `why=None`, because `serve()`
    passes it on the out-of-usage and not-logged-in paths.

## How it was checked

- I read the run's events.jsonl, the outbox of `Pommedeterre08314-bfbf1c9f` and `journalctl --user -u
  ham-hub@hamstercule` on pve1-cpu, read-only. The findings are under "Cause".
- I ran the full suite (`python3 tests/run.py -j 16`) through `ham compute run --heavy`: 437 tests, OK.
  Log: `files/tests-all.log`. An earlier targeted run found the `test_agents` mock failure fixed above:
  `files/tests-targeted.log`. `ham/main` is at 9e96d04, the same commit as this worktree's base, so the merged
  result is the same as this tree.

## Worth knowing

- A give-back with a `why` from a board task still posts a "released" note on the task's thread, as before. So a
  node that stops now leaves the note "this node is stopping" there. Before, it left no note.
- `ham work release TASK`, run by hand, sends no `why`, so 3 of those in a row on one task count too.
- The count is per node and per task. It stays until a hand-in, so a node that loops again after its wait is
  counted at once.
