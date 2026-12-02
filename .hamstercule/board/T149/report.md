# T149: a node waiting on a sibling that is updating says so

## What changed

- K124's race exists at 97b71aff. `Node.move` releases its own `Active`. It then holds `try_exclusive_active` for the whole of `Keep.take`: the fetch, the `trial`, and the `switch` merge. The shared commit record gets `trying` only after the merge (`switch`, `_put_commit`). So a sibling that wakes while HEAD is still the old commit finds no record and is refused the lock. Before this change it always printed "... to finish its task ...".
- `hamstercule/selfupdate.py`: a new lock file `MOVING` (`ham-selfupdate-moving.lock` in the git common dir) and two helpers:
  - `moving(d)`: a context manager that holds the file with LOCK_EX.
  - `sibling_moving(d)`: a non-blocking LOCK_SH probe. It returns True while another open file description holds `moving`.
  Like the other locks here, the fd is close-on-exec. The lock is let go when the mover restarts, crashes or returns, so it never goes stale.
- `hamstercule/node.py` `Node.move`:
  - It wraps `keep.take` in `selfupdate.moving(...)`, inside the exclusive lock it already holds. Who may move the clone, and when, does not change.
  - When `try_exclusive_active` is refused and `sibling_moving` is True, it prints once per offer `waiting for a sibling process in <dir> to finish updating to <sha10>`. It then returns 0.5 s instead of 3 s, so the next pass soon sees HEAD at the offer and takes the existing `trying`/`ok` path. This uses no blocking lock.
  - When `sibling_moving` is False (a sibling runs a task), the old message and the 3 s wait stay.
- `tests/test_node_update.py`:
  - New `NodeFollowsTheHub.test_a_sibling_moving_the_clone_is_said_to_be_updating_not_finishing_a_task`. The test holds the exclusive lock and `moving` as a sibling in `keep.take` would, with HEAD still at c1. It checks that the node says "finish updating to c2" once and never "finish its task", does not move or fail, and that the probe is False once the move ends.
  - `test_a_sibling_process_at_work_holds_the_move_off_without_failing_it` now also checks that the old "to finish its task before updating to" wording is printed and the new wording is not. These are added assertions; none were removed.

## How it was checked

- I read `selfupdate.py` (`try_exclusive_active`, `_put_commit`, `switch`, `Keep.take`) and `Node.move` at the base commit to confirm the race described above.
- **Not run.** `ham compute run -- python3 -m unittest -v tests.test_node_update` was refused by the hub: "attachments would take more than team.blob_quota_mb (500 MB) on the hub". That quota is for the member's account, not this upload (the worktree code is about 3 MB). `ham compute status` showed all four machines online and idle. Neither the new test nor the suite has run; the hub's `tests` check is the first run.

## Worth knowing

- A small window is left: a sibling refused in the microseconds between the mover getting the exclusive lock and entering `moving` still prints the old message once. It then moves on as before. Taking `moving` first would make a refused prober look like a mover to a third process, so I did not do that.
