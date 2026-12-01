## What changed

Worker scheduling now fills spare slots immediately when enough runnable board work remains for idle nodes. Previously, one idle node could hold back every additional task for the 15-second spread window. The hub reserves one eligible task per idle node and allocates surplus work, respecting owner lease limits and task scopes. Alternatives must be eligible for all waiting nodes, so specialist work is not counted as interchangeable. Research/round spreading remains in place.

Added one regression test using five board tasks and three nodes: the first request gets three tasks, and the other nodes each get one without advancing the clock. Documented the policy in INFO.md. This does not create work when the board is empty or bypass dependencies, account capacity, or review requirements.

## How it was checked

Ran `env -u HAM_ROOT python3 tests/run.py test_team test_board` through `ham compute run` (job Jae69079544b2) on pve2-cpu. Output: `91 tests in 41s on 8 workers`, `OK`. Complete output: `files/check.log`.

The initial cluster run exposed a research-allocation regression and a synthetic fixture that spawned additional round tasks. Restricted surplus allocation to worker tasks and replaced the new fixture with real board tasks before the successful run. Initial output retained in `files/initial-check.log`; existing tests were not changed.
