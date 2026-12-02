# T158: no job goes to an executor whose disk is full; an ENOSPC before start goes back to the queue

## What changed

- `hamstercule/executor.py`: each beat now carries `disk`, the free space of the filesystem under the executor's work folder (`~/.cache/hamstercule/executor`): free GB, total GB and percent used as `df` counts it (`compute.disk_here`). If a job fails before its process starts with ENOSPC or EDQUOT (`no_space` follows `__cause__`/`__context__`), its result gets `nospace: True`. For the next `NOSPACE_HOLD` (60 s), the beats also say `disk.nospace`. `tempfile.mkdtemp` has moved inside the `try`. Before, an ENOSPC there escaped the thread and left the job "running" for good.
- `hamstercule/compute.py`:
  - `low_disk(beat, ex)` gives the reason an executor is too full: less than `min_free_gb` free (default 5), `full_pct` or more full (default 95), or `nospace`. Both thresholds can be set per executor in cluster.toml.
  - `place` and `reserve` skip such an executor, so the job goes to another executor or waits in the queue.
  - `Broker.beat` keeps `disk` from the beat. `Broker.finish` sends a job with a no-space result back to `queued` instead of failing it: executor cleared, `requeued` +1, an error that says why, and a `compute_requeued` event. This happens at most `REQUEUE_MAX` (20) times. An executor on older code sends no `nospace` flag, so its result also counts as no-space when it is `OSError: [Errno 28|122]` with no exit and no time-out.
  - `Machine.place` no longer takes a job back to its old executor after a requeue. `requeued` is now in `SLIM`, and a record whose count differs from the job's own is not used.
  - `ham cluster doctor` prints `WARN <exe>: low disk: … ; no job is placed on it until it has space again`, and its OK line gives the free disk space.
- `hamstercule/cli.py`: `ham compute status` shows free disk space and `LOW DISK, no new job (…)`. `Broker.status` now also returns each executor's `min_free_gb` and `full_pct`.
- `hamstercule/node.py`: when a job goes back to the queue, `ham compute run` says why and says not to send it again. This answers the agents that resubmitted 7 times.
- `INFO.md` (A compute cluster): the two new cluster.toml keys and the behaviour above.
- `tests/test_compute_cluster.py`: `Cluster.test_a_full_disk_gets_no_job_and_a_job_that_found_none_waits_in_the_queue` covers the task's test:
  - With two executors, pve2-cpu (the light job's first choice) reports 1 GB free, so the job goes to pve1-gpu.
  - When only the full one has a slot, the job stays `queued`. The doctor prints the low-disk WARN for pve2-cpu and none for pve1-gpu.
  - Once pve2-cpu reports space again, the job starts there.
  - A `nospace` result sends the job back to `queued` (requeued 1, not failed), and the same beat does not give it back to that executor. It runs and finishes `done`.
  - An older executor's bare `[Errno 28]` error is requeued too, and any other error still fails.
  - On the executor, an ENOSPC from unpacking gives `nospace` in the result and in `disk()`.

## How it was checked

Not run. The one run I tried, `ham compute run -- python3 -m pytest -q -x tests/test_compute_cluster.py`, was refused at upload by the hub: "attachments would take more than team.blob_quota_mb (500 MB) on the hub" (tried twice, same as K168). The fallback `pve-run` points at `~/NewGit/proxmox_mgmt/scripts/pve-run`, which does not exist on this machine. Nothing was run locally, as this machine's rules require. The change has only been read through, not run: placement order in the new test, the Machine record across a requeue, the `placed`/`told` keys popped (not set to None) so the "said again" check does not compare with None, and the existing doctor assertion (`pve1-gpu: online` before the first comma still holds). The hub's `tests` check is the first run.

## Worth knowing

- With the default `full_pct = 95`, a large disk that is 95% full but has plenty of free GB also gets no job. Set `full_pct = 100` on that executor to use `min_free_gb` alone.
- The existing Cluster tests run real executors in /tmp of the test machine. A test machine whose /tmp is under 5 GB free or 95% full would get no jobs placed in those tests.
- The disk measured is the executor's work folder only. Podman image storage on another filesystem is not checked.
- T157 landed on `node.py` while I worked. I could not fetch it (this worktree's git dir is read-only). My `node.py` change is two lines in `compute_run`'s wait loop.
