# T176: a task's own compute job is no longer canceled when its agent ends without its report

## What changed

- `hamstercule/node.py`, `Node.serve.work`: when `submit()` is refused locally with problems (for example
  `missing file: .hamstercule/board/T343/report.md`) and the hub never heard of it, the node now asks the hub
  whether the task has compute jobs under its current lease that are still queued, placed or running. If it does,
  the result gets `jobs`, so the same T174 path runs: `wait_jobs` follows each job while the lease stands, writes
  its output to `compute-out/<job>.log` and its files to `compute-out/<job>/`, and runs the agent again. That run
  does not count as a retry. Before this change the node went straight to `release`. The lease then ended and
  `compute.beat()` canceled the job with "the task's lease ended" (swc-next T343, jobs J49add7b20533 and
  Jf19d179dc18c).
- New `Node.own_jobs(tid)`: reads `GET /v1/compute/status` and `GET /v1/compute/jobs/<id>` (the same lookup as
  `ham check`'s `_jobs_waiting`). It returns the live jobs whose task and lease match. If the hub cannot answer, it
  returns `[]` and the node releases as before. A 401 still stops the node.
- New `Node.told_jobs(...)`: rewrites the prompt's retry section. It names each job, says where its output is, and
  says not to send the job again (the third agent in T343 sent the job again). These lines come before the
  missing-output problems, so the 12-line cap on the retry section cannot cut them.
- The limits are the same as T174/T155: at most `JOB_WAITS` (3) waits per task. `wait_jobs` stops when the lease
  ends, when the node stops, or when the hub stays out of reach. The hub's ceiling gives a waiting lease at most one
  more lease time (`Hub.expire`). The hub was not changed.
- `INFO.md` (A compute cluster): one paragraph on this case.
- `tests/test_progress.py`: new test
  `test_an_agent_that_ends_without_its_report_while_its_job_waits_is_run_again_once_the_job_ran`. The fake agent's
  first run puts a queued job under the task's lease and ends without `report.md`. Two seconds later the "cluster"
  marks the job done. The test checks:
  - the agent ran twice;
  - its second prompt names `compute-out/<job>.log`;
  - the job's log was in the worktree;
  - the job ended `done`, not canceled;
  - there was no `lease_released`;
  - the task was handed in.

## How it was checked

- **Not run.** `ham compute run` failed three times, before and after the edits, with: `the hub did not take the
  upload: ... attachments would take more than team.blob_quota_mb (500 MB) on the hub`. This laptop could not
  reach `pve-run` either: its target, `~/NewGit/proxmox_mgmt/scripts/pve-run`, is not visible from the agent's
  sandbox. The rules forbid running anything on the laptop, so the new test and the existing suites were not run
  by me. The hub's `tests` check is the first run of this change.
- What I checked by reading the code:
  - The node test harness (`tests/test_team.py` Team) serves the hub over real HTTP, so `own_jobs`'s GETs work
    in the test. `wait_jobs`/`follow_job` already use these GETs in the T174 test.
  - `retried()` replaces the retry section and does not append to it, so the second reprompt does not duplicate it.
  - Tests that stub `submit` on a bare `Node.__new__` return `ok` or raise. `own_jobs` catches every error except
    `Unauthorized`, so a stub node without `cfg["hub"]` still releases as before.

## Worth knowing

- The hub's blob quota for this owner (500 MB) was full during this task, which blocks every `ham compute run`
  from this member until unused attachments age out (a day).
- When the local check refuses, `own_jobs` costs 1 + N small GETs (N = the cluster's live jobs). It runs only when
  a hand-in is refused locally while the lease is still held.
