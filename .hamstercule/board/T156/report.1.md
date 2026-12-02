# T156: nodes sharing one slot pool take the slots before asking the hub

## What changed

- `hamstercule/node.py`, `Pool`: new `reserve(n)`. Under the pool's lock it takes up to `n` free slots and returns
  how many it got. It returns 0 while draining, and acquires `active` when the pool goes from 0 to a positive count,
  as `take()` did. `give(n=1)` can now give back several slots. `take()` is now `reserve(1) == 1`.
- `Node.serve`: the loop order is the same. The order is the busy/room pre-check, the usage pause, then the slots.
  After the pause check the node calls `pool.reserve(parallel - len(busy))`. If that returns 0 (a sibling took the
  room since the pre-check), it waits 0.3 s and goes round again. If not, it asks the hub for
  `len(busy) + reserved` leases. Each task it gets uses one of the reserved slots. Its work thread gives that slot
  back when it ends, as before. A `finally` gives back the slots no task came for, even if the ask raises. Two nodes
  of one process can no longer count the same free slot, so the "this node has no free slot for it" release no
  longer happens because of a sibling. It stays only as a fallback for when the hub returns more tasks than were
  reserved (a lease the hub still counted as held). `skip=busy`, the failed-setup releases, usage pauses and the
  idle wait are unchanged.
- `tests/test_agents.py`, `SeveralProjects`: new test
  `test_nodes_sharing_one_slot_never_ask_for_a_task_they_have_no_slot_for`. Two nodes share `Pool(1)`, and each has
  three tasks open on its own fake hub. The fake `ask` sleeps 20 ms (a round trip), and it hands out
  `n - leases held` tasks. A release puts the task back as open and records it. The test checks that all 6 tasks of
  both projects are worked, that nothing is released, and that no ask is for more than 1 lease. With the old loop,
  both nodes see `room() == 1` and both ask, so one of them gets a task it cannot start and releases it.

## How it was checked

Not run. Every `ham compute run` failed before it was queued. The hub refused the upload:
`justanotherinternetguy@github's attachments would take more than team.blob_quota_mb (500 MB) on the hub`.
The job itself was about 124 KB. The machines were online and idle (`ham compute status`). I did not bypass the
queue. The script I wanted to run is in `files/check.sh`. It runs `test_agents.SeveralProjects` and
`test_node_update`, runs the new test 5 times, and then runs it against the old `node.py` to show that it fails
there.

What I checked by reading the code:
- No other code calls `Pool.take`, `give` or `used` (grep of `hamstercule/` and `tests/`). `drain`/`move` still
  read `room() != slots`. A reservation held during one ask only delays a move by one pass.
- In the existing `test_one_agent_works_several_projects_within_one_limit_and_one_usage_pause`, the fake `ask`
  ignores `n`. The new loop calls it only with at least one slot reserved, so it still runs at most one task at a
  time. Its `released` assertion comes from the out-of-usage release, which is unchanged.

## Worth knowing

- One small change in behaviour: before, a sibling could start draining between the ask and the take. The task was
  then released ("no free slot"). Now its slot was reserved before draining began, so the task is worked, and
  draining waits for it like any task already at work. The hub is told `draining` on the next ask, as before.
- The test is in `tests/test_agents.py`, outside the declared scope (`hamstercule/node.py`). The task asked for it.
- The hub's 500 MB attachment quota for justanotherinternetguy@github blocks all `ham compute run` jobs for this
  member until old attachments expire (about a day).
