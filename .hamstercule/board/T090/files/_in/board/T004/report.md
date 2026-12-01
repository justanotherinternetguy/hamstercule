## What changed

Restored the previous attempt onto the current integration checkout and resolved its test fixture conflict. Preserved cluster.json publication from the newer branch, after configuring the concurrent fixture.

Executors default to max(1, cpus // 4) slots, with per-machine cluster.toml overrides. Light CPU jobs prefer non-hub CPU guests, then GPU guests, then the hub. Heavy CPU jobs reserve their physical host exclusively; GPU jobs reserve one card each. Compute status reports occupied/total slots. Existing executor threading and task-spooler slot configuration need no changes.

## How it was checked

Ran `ham compute run --heavy -- env -u HAM_ROOT -u PYTHONPATH python3 tests/run.py test_compute_cluster -j 2` on pve2-cpu (job J2abd3bb6a087): five tests passed in five seconds, printing OK. Output is in files/compute-tests.txt.

The overlap regression runs two real subprocess jobs against a test hub/executor, requiring both to start before either can finish; it checks successful completion, status showing 2/2 used, and slots returning to zero. Placement regressions cover hub-last fallback, host exclusivity, and one job per GPU card. The end-to-end tests also passed with the retained cluster publication fix. The runner does not expose whether the overlap fixture selected task-spooler or direct subprocesses. No live cluster configuration was changed.

`git diff --cached --check` passed. The final check reported nearby T009 commit ede7ce99a64c in cli.py; `git show` could not inspect it because the commit is not available in this clone. This task changes only the compute-status formatting in cli.py.

## Worth knowing

The prior task answer explicitly expanded scope to hamstercule/cli.py and tests/test_compute_cluster.py; both remain necessary for status output and regression coverage despite the stale two-file scope in the task summary.
