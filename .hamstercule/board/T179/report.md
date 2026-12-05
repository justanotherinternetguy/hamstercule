# T179: a takeover names the ended lease's finished jobs, and the next holder fetches their outputs

## What changed

- `hamstercule/compute.py`: `Broker.kept(task, lease=None)` returns the jobs of a task that ended `done` with exit 0. With `lease`, only that lease's jobs count. Each job keeps only the outputs whose blob is still in `library/blobs/`, and a job with no such output is left out.
- `hamstercule/hub.py`:
  - `Hub.takeover` takes the ended lease: `expire` still has it in the record, and `on_release` (stuck) now passes it because it has already cleared `rec["lease"]`. Takeover gives the lease's kept jobs to the note. If the lookup fails, the note goes out without them.
  - New endpoint `POST /v1/compute/jobs/<J>/fetch` (`Hub.fetch_job`) with body `{task, lease}`. The caller must hold that lease now (403 if not), and the job's `task` must be the same task id (403 "is not a job of ..." if not). The job must be `done` with exit 0 (409 if not), and its outputs must still be in the blob store (410 if not). It answers `{job, cmd, ended, outputs: {path: blob}, missing}` and logs a `compute_fetched` event. Any holder of the task can fetch: the one that sent the job or a later one.
- `hamstercule/render.py`: `takeover(..., jobs=())`.
  - With jobs, the "Now true" sentence reads "...without those changes, but with the outputs of its finished compute jobs, which the hub keeps (below)."
  - A `Kept:` line tells the holder to reuse the outputs with `ham compute fetch JOB` instead of running the job again.
  - Each job gets one line (`kept_jobs`): its id, its command, its end time in UTC, "with exit 0", and each output as `` `path` (blob <sha256>) ``.
  - With no such jobs, the note is the same as before.
- `hamstercule/node.py`: `Node.fetch_job(tid, jid, dest=None)` calls the endpoint and downloads each blob. It checks each blob's sha256 against its hash and writes the file to `compute-out/<job>/<path>` in the task's worktree (or to `dest`), the same place `follow_job` uses. It names any outputs the hub no longer has.
- `hamstercule/cli.py`: new `ham compute fetch JOB [--out DIR] [--task ID]`. It finds the task from the worktree it runs in, as `run` does, and exits 1 if it wrote no file.
- `INFO.md` ("A compute cluster"): one paragraph on the kept jobs in the note and on `ham compute fetch`.
- `tests/test_compute_cluster.py`: new test `Cluster.test_a_takeover_names_the_ended_leases_finished_jobs_and_the_next_holder_fetches_their_outputs`. It follows the task's own test steps:
  1. Alice's lease runs a job on the in-process executor with `--output eval.log` (10 KB of binary bytes plus `score 7`). The job ends with exit 0.
  2. The lease runs to its end. The takeover note names the job id, its command, "with exit 0", `` `eval.log` (blob <sha>) `` and `ham compute fetch JOB`.
  3. Bob takes the same task. His prompt shows the kept line, and `bob.fetch_job` writes `compute-out/<job>/eval.log` byte for byte.
  4. Alice, now holding a different task, is refused ("not a job of T….do"). A POST with the ended lease is refused too ("holds no lease").

This attempt hands in the first attempt's change (commit e746db22) again, applied to ham/main at 7c781625 with no conflict. No line differs from that commit.

## How it was checked

The tests were not run. Two tries at `ham compute run --timeout 1200 -- timeout 1100 python3 tests/run.py -j 8 --timeout 300 test_compute_cluster [test_handoffs test_progress]` were refused at upload: `justanotherinternetguy@github's attachments would take more than team.blob_quota_mb (500 MB) on the hub`. This is the member's blob quota (K173, K168). `ham compute status` showed pve1-cpu and pve1-gpu online. Per the rules, I ran nothing on this machine.

Why the first attempt was sent back: the hub's `tests` check ran past its 4500 s with "...." as its log, so only 4 tests had finished. I looked at whether this change can hang a test:
- `tests/run.py` gives each test 600 s and prints its dots in submission order (`pool.map`). Slow `test_team`/`test_board.test_standing` tests go first. So "...." means the 5th of those slow tests, not the new one, held the output. The new test is in `test_compute_cluster`, which runs late.
- The new code has no loop and no wait. `Broker.kept` reads `compute.json` once without a lock. `takeover` wraps it in `try`. The fetch endpoint runs under the same re-entrant `ws.lock` as the other compute calls. `Node.fetch_job` makes one POST and one blob GET per output, each with a timeout.
- The new test follows the same steps as `test_handoffs`' and `test_board`'s takeover tests (a clock jump, `hub.cycle`, `bob.next(1)`). Its job is the same in-process executor job as `test_a_job_runs_on_an_executor...`. `next(1)` has `wait=0` and returns at once.
- The same "ran past its time" failure, with a short log, sent back T174 (check.1, 1212 s) and T175 (check.1, 4280 s, "pve1-gpu no longer runs it (the executor restarted?)"). Both passed the same check on the next try. `.hamstercule/board/T17*/check*.json` show this.

So I found no part of this change that can make the suite run past its time. This is a reading, not a run. The hub's `tests` check on the merged change is the first run of this code.

Checked without running, as in the first attempt: the changed files parse; `expire` keeps `rec["lease"]` while it writes the note; `on_release` passes the lease it cleared; `Broker.finish` keeps only 64-hex output hashes, so `blob_path` cannot raise in `kept`; `Node.http` raises `Refused` (a `HamError`) on 403, which the test's `assertRaisesRegex(HamError, ...)` needs.

## Worth knowing

- `GET /v1/blob/<sha>` still serves any blob to any member, as before. The fetch endpoint is the access check the task asks for: it gives out the job→blob mapping only to a holder of the job's task. Anyone who already knows a hash, such as a reader of the takeover note, can download the blob directly. Restricting blobs by owner would be a separate change.
- "Same task" means the same task id (e.g. `T466.do`). That id stays the same when a task is handed out again. A `T466.review` holder cannot fetch the `.do` task's jobs.
- MCP agents (no clone) are not given a fetch tool. `compute_job` already shows a job's output hashes.
- `tests/run.py` kills a test that runs past `--timeout`, but `subprocess.run` then waits for the pipes to close. A grandchild that holds them, such as a served hub or an agent of a `test_team` test, can make the whole suite run past the check's time. I did not change it, because the check's runner is not this task's to change.
