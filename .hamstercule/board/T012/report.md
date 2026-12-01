## What changed

`ham compute run` now accepts jobs without a task lease from a joined clone's root or a subfolder. `-C` selects the folder and is also honored when detecting a task worktree. Files use the existing git-filtered tar upload and output retrieval; node metadata is excluded. Explicit task jobs still require their lease.

The hub submits outside-task jobs through the existing broker with the authenticated member as owner, no lease, the lowest (`speculative`) priority, and the member's requested timeout (existing default: 3600 seconds). Placement and executor/task-spooler execution are unchanged. Status now prints active jobs' members, task, priority and timeout.

## How it was checked

Ran the saved `files/probe.py` on pve1-cpu through live cluster job Jf63de1400ddb, using `ham compute run --timeout 180 --output probe.log -- sh -c 'python3 .hamstercule/board/T012/files/probe.py > probe.log 2>&1; code=$?; cat probe.log; exit $code'`.

The probe starts an isolated hub, joined member and executor on the cluster. With no leases, the root command printed `1`; the subfolder command read its uploaded input, excluded a git-ignored file, and returned `out.txt`. Status printed `by alice, task none, priority speculative, timeout 20s`. It checked stored ownership, null task/lease, requested timeout, priority and rejection of an invalid explicit task. The existing two placement tests and task-job round trip passed: `Ran 3 tests ... OK`. Full output is in `files/probe.log`.

## Worth knowing

The live production hub has not been modified or restarted; the new hub/client path was exercised using an isolated integration fixture on the actual compute guest. Status lists queued/running jobs, not completed history, as before.

The existing `test_two_light_jobs_overlap_and_status_shows_slots` mocks every HTTP response as the cluster-status object. The added job-detail GET requests require that fixture to return job objects too; its test file is outside this task's three-file scope. That test was not run or edited.
