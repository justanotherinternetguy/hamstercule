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

## How it was checked

Not run. Both tries at `ham compute run -- python3 tests/run.py -j 8 test_compute_cluster.Cluster test_handoffs test_progress test_board.Board.test_a_heartbeat_lets_the_hub_notice_a_silent_node_in_minutes` were refused when the job's files were uploaded:
`the hub did not take the upload: justanotherinternetguy@github's attachments would take more than team.blob_quota_mb (500 MB) on the hub`. This is the member's blob quota (K173, K168, and T176's "Worth knowing"). The cluster itself was online: `ham compute status` showed pve1-cpu and pve1-gpu online and the queue empty. Per the rules, I ran nothing on this machine.

What was checked without running:
- All changed Python files parse (`ast.parse`).
- I read the code paths the new test goes through:
  - `expire` keeps `rec["lease"]` while it writes the note.
  - `on_release` clears the lease first, so it now passes it to takeover.
  - `messages.render` puts every line of a takeover note into the next holder's prompt.
  - `Broker.finish` keeps only outputs with 64-hex hashes, so `blob_path` cannot raise in `kept`.
  - `Broker.referenced` keeps output blobs while their job is kept (the last `KEEP_JOBS` = 500 finished jobs).
  - `Refused` is a `HamError`, so the test's `assertRaisesRegex(HamError, ...)` matches the 403 answers.
- No existing test looks for the changed sentence ("without those changes"), and the note is the same as before when no job is kept.

The hub's `tests` check on the merged change is the first run of this code.

## Worth knowing

- `GET /v1/blob/<sha>` still serves any blob to any member, as before. The fetch endpoint is the access check the task asks for: it gives out the job→blob mapping only to a holder of the job's task. Anyone who already knows a hash, such as a reader of the takeover note, can download the blob directly. Restricting blobs by owner would be a separate change.
- "Same task" means the same task id (e.g. `T466.do`). That id stays the same when a task is handed out again. A `T466.review` holder cannot fetch the `.do` task's jobs.
- MCP agents (no clone) are not given a fetch tool. `compute_job` already shows a job's output hashes.
