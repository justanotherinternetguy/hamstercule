# T156: nodes sharing one slot pool take the slots before asking the hub

## What changed

This attempt builds on attempt 1 (`f284419c`) and fixes the reason it was sent back.

**Why attempt 1 hung `test_node_update`.** Its `Pool.reserve(n)` acquired `pool.active` when the pool went from 0 to
1 used slot. `pool.active` is the cross-process `selfupdate.Active` lock, and it acquires `LOCK_SH` with a blocking
call. Attempt 1 reserved a slot on every pass of the loop, before every ask, even when no task came. In
`test_a_sibling_moving_the_clone_is_said_to_be_updating_not_finishing_a_task`, a sibling process holds that lock
exclusively. On its first pass (before `want_code` is known) the node reserved a slot and blocked forever in
`flock`, so `serve` never stopped and `th.is_alive()` stayed True. The old loop took a slot, and so `active`, only
when a task had come.

**`hamstercule/node.py`, `Pool`.** A reserved slot and a running task are now counted apart:
- `reserve(n)`: under the pool's lock, takes up to `n` free slots (none while draining) and returns how many it got.
  It only adds to `used` and never touches `active`.
- `unreserve(n)`: gives back reserved slots that no task came for.
- `start()`: a task runs in a reserved slot. It adds 1 to `running` and acquires `active` when `running` goes from
  0 to 1, as `take()` did.
- `give()`: the task's thread ends. It takes 1 from `used` and from `running`, and releases `active` when
  `running` reaches 0, as before.
- `take()` is gone. Its only caller was the loop.

So `active` is held exactly when it was before: while a task of this process runs. A node that only asks the hub
never waits on a sibling that is moving the clone, and never holds one off.

**`Node.serve`.** The loop order is the same: drain, then the busy/room check, then the usage pause, then the ask.
After the pause the node calls `slots = pool.reserve(parallel - len(busy))`. If it got none, it waits 0.3 s and goes
round. If not, it asks for `len(busy) + slots`. Each task it gets is `pool.start()`ed in one reserved slot. A
`finally` gives back the slots no task came for, also when the ask raises (out of reach, 401). The release
"this node has no free slot for it" can now happen only when the hub returns more tasks than were asked for. It
can no longer happen because a sibling node took the slot. `skip=busy`, the failed-setup releases, usage pauses,
draining and the idle wait are unchanged.

**`tests/test_agents.py`, `SeveralProjects`.** The task asked for this test (the file is outside the declared scope).
`test_nodes_sharing_one_slot_never_ask_for_a_task_they_have_no_slot_for` is from attempt 1, with a longer
deadline (20 s, not 5 s). Two nodes share `Pool(1)`, and each fake hub has three tasks open. The fake `ask` takes
20 ms and hands out `k - leases held` tasks. A release puts the task back and records it. The test checks that all
6 tasks are worked, that nothing is released, and that no ask is for more than 1. With the old loop both nodes see
`room() == 1` and both ask, so one releases a task for "no free slot". The deadline is longer because a node with a
task at work looks again only after 2 s (`stop.wait(2)`). By my reading of the timings, six alternating tasks take
about 4.4 s, which is too close to 5 s on a loaded machine.

## How it was checked

**Not run.** Both tries of `ham compute run -- sh .hamstercule/board/T156/files/check.sh` were refused before the
job was queued:
`justanotherinternetguy@github's attachments would take more than team.blob_quota_mb (500 MB) on the hub`
(`files/check.log`). The machines were online and idle (`ham compute status`). I did not go around the hub's queue.
`files/check.sh` is what I wanted to run. It runs `test_agents` and `test_node_update` in full, runs the new test 10
times, and then runs it against the old `node.py` (`files/in/node_old.py`) to show that it fails there.

Checked by reading the code:
- The hang: no `Active.acquire` is left on any path that a pass with no task takes. `reserve`, `unreserve`, `room`
  and the reads in `drain`/`move` take only the pool's thread lock. In the sibling-moving test the node now asks,
  hears `c2`, gets no tasks and gives back the slot. On the next pass it drains and calls `move`, which logs
  "finish updating" and returns 0.5, as on main.
- `moved_by_sibling` / `tries_to_move` tests: the same. `active` is acquired only by `start()`, and those tests hand
  out no tasks.
- `drain`/`move` read `room() != slots`. Another node's reservation during its ask can delay a move by one pass
  (2 s). A node that has begun draining makes `reserve` return 0, so siblings stop asking at once. Before, they asked
  and then released the task.
- `grep` finds no other user of `Pool.take`, `give` or `used` in `hamstercule/` or `tests/`.

## Worth knowing

- This member's hub attachment quota (500 MB) blocks every `ham compute run`. Attempt 1 was blocked the same way.
  Until it clears, the hub's own `tests` check is the only run this change gets.
- Changed behaviour: a slot reserved just before a sibling starts draining is still worked, and draining waits for
  it like any task at work. Before, that task was released for "no free slot".
