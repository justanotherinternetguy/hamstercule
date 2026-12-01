## What changed

Executor slots default to max(1, cpus // 4), with per-executor cluster.toml overrides retained. Light jobs use available non-hub CPU guests, then GPU guests, then the hub. Heavy CPU jobs reserve their physical host exclusively; GPU jobs reserve one card each independently of executor slots. Compute status exposes slots and slots_used and prints used/capacity counts. Existing executor threading and task-spooler slot configuration needed no changes.

Changes are limited to compute.py, compute-status formatting in cli.py, and focused tests in test_compute_cluster.py, using the scope expansion recorded in this task's answer.

## How it was checked

Ran through ham compute run on pve1-cpu, job J27b7ac8c2ec1:
`env -u HAM_ROOT -u PYTHONPATH python3 -m unittest discover -s tests -p test_compute_cluster.py -v`
Result: five tests passed in 9.816 seconds. Full output: files/focused.log.

The overlap regression runs a temporary hub and executor with an isolated /usr/bin/tsp queue. Two light subprocesses must both start before either can finish. It checks both successful results, broker occupancy 2/2 during execution and 0/2 after completion, and CLI rendering of `slots: 2/2 used`. Placement coverage checks hub fallback after GPU guests, slot limits, explicit overrides/core-derived defaults, heavy host exclusion even without the legacy flag, and one GPU job per card with multiple executor slots. Existing end-to-end compute tests also passed. git diff --check passed.

The first cluster run exposed a test setup call to Node.http with an unsupported raw argument; corrected to Node.put_blob before the successful run above.

## Worth knowing

No live cluster configuration or deployed services were modified. Explicit slots values in existing inventories remain authoritative. The nearby T006 commit mentioned in task notes was unavailable in this checkout; cli.py changes here touch only compute-status formatting.
