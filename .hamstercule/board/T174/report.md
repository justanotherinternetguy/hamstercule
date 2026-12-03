# T174: a hand-in waits for the task's own compute job

## What changed

The hub now refuses a hand-in while a job sent under the task's lease is still queued or running. The lease and the job both stay. The node waits for the job, then runs the agent again so it answers from what the job measured. This attempt builds on attempt 1 (commit 95821402) and adds limits to every wait it introduced (see the end of this section).

- `hamstercule/compute.py`: new `Broker.pending(task, lease)`. It lists the live jobs (queued, placed or running) of one task's lease, oldest first.
- `hamstercule/hub.py`, `Hub.on_submit`: after the lease, commit and agent checks and before `ingest`, the hub calls `pending`. If a job is live, it answers `ok: False` with `jobs: [ids]` and one problem per job: "your compute job JXXXX has not run yet (queued): an answer handed in now would end the lease and cancel it unrun. Wait for it (`ham compute wait JXXXX` …), then answer from what it measured; cancel it (`ham compute cancel JXXXX`) only if the answer does not need it". It logs a `submit_waits` event. The task is not marked submitted, so the lease and the job stay. The refusal happens on the hub, so it applies to every agent program and to MCP agents.
- `hamstercule/node.py`:
  - The loop in `compute_run` that follows a job is now its own method, `follow_job(jid, wt, opts, out, poll, until)`. `compute_run` behaves as before.
  - New `wait_jobs(tid, jids, out, done)` follows each job to its end. It writes the job's output to `compute-out/<job>.log` and brings its files back into `compute-out/<job>/`. It stops if the lease ends, the node stops, or `done()` says to stop. If the hub cannot be reached, it tries again (up to 20 times, 15 s apart). If the hub answers that the job is gone (4xx), it does not wait or try again.
  - In the `work()` loop, a refusal that names `jobs` makes the node wait and then run the agent again. That extra run is not counted as one of the two tries. The hub's problem text reaches the agent through `reprompt`. This happens at most `JOB_WAITS = 3` times per task. The task's thread stays alive during the wait, so beats continue, and T155's `expire` moves the lease's ceiling while the job waits. If the node is stopping or the hub stays out of reach, the node releases the task and says why. If the lease has ended, the node stops and does not run the agent again.
- `hamstercule/cli.py`:
  - New `ham compute wait JOB [--out DIR]` follows a job sent earlier, for example when the agent's `ham compute run` hit its program's command timeout.
  - `ham check` now also lists the task's own live jobs as NOT OK, so an agent learns about them before it stops. Each HTTP call it makes has a 10 s timeout (this attempt).
- `INFO.md` ("A compute cluster") documents `ham compute wait` and the refused hand-in.
- `tests/test_progress.py`, new test `test_an_answer_is_not_handed_in_while_its_own_cluster_job_waits_and_the_job_is_not_dropped`. A research task "(numbers required)" has a queued job under its lease, and the agent writes an INTERIM report. The test checks that:
  - the hand-in is refused with a problem that names the job;
  - after a hub cycle, the lease is still held and the job is still `queued`, not canceled;
  - `wait_jobs` returns once the job is done, and the log is in `compute-out/<job>.log`;
  - the second hand-in is accepted;
  - one `submit_waits` event names the job.
  This attempt gives the test's wait a 60 s limit, so a wait that never ends fails the test and does not hang the suite.

This matches the evidence. T468, T470, T494 and T500 handed in "queued / not measured" answers while their jobs were queued. Those answers were accepted, the leases ended, and the jobs were canceled ("the task's lease ended") or never ran.

### Changes made after attempt 1 was sent back

Attempt 1 was sent back because the `tests` check "ran past its time" (job Jd787606859d4 on pve1-gpu). The check's limit is 900 s and the job took 1212 s in total, which includes time in the queue. Its log is empty, so the test that ran long is unknown. I read every code path the change adds that existing tests reach:
- `on_submit` makes one extra read of compute.json.
- `compute_run` now calls `follow_job`, with the same loop.
- `ham check` makes extra HTTP calls. It is run in `test_board` and in `test_team.CommandLine`.

None of them waits without a limit unless a submit refusal carries `jobs`. Only the new test does that. One data point suggests the executor was slow: on T172's passing check (also pve1-gpu), `test_one_command_serves_a_run_and_works_it_with_local_agents` took 317 s. It takes 36 s on pve2-cpu and on other pve1-gpu runs. Because I could not run the suite, this attempt makes three changes so that nothing the change adds can hang:
1. The new test's wait stops after 60 s.
2. `wait_jobs` does not try again on a hub refusal, such as 404 "no such job". Before, it could spend up to 20 × 15 s on one.
3. The HTTP calls that `ham check` makes for jobs have a 10 s timeout.

## How it was checked

**Not run. The cluster was out of reach for this agent, as it was for attempt 1.** Both `ham compute run` attempts in this session failed at upload, before any job was queued:

> the hub did not take the upload: {"error": "justanotherinternetguy@github's attachments would take more than team.blob_quota_mb (500 MB) on the hub; …"}

The command I meant to run (pyflakes on the changed files, then `python3 tests/run.py -j 16 --timeout 300`) and the refusal are in `files/tests-2.log`. `pve-run` cannot be used either: `~/.local/bin/pve-run` points to `~/NewGit/proxmox_mgmt/scripts/pve-run`, which does not exist. The project rules forbid runs on this laptop, so nothing ran here.

What I checked by reading:
- No existing test hands in while a job under the current lease is live. The `sleep 60` job in `test_compute_cluster` uses lease `"old"`, and the MCP compute test never hands in. No hub reply other than the new refusal has a `jobs` key. So existing tests do not reach the node's wait path.
- `Refused` and `Unauthorized` are imported in `node.py`, and `Unauthorized` is a subclass of `Refused`. `wait_jobs` re-raises `Unauthorized` before it handles `Refused`.
- `Node.http` accepts the `timeout=` argument that `_jobs_waiting` now passes.
- In the new test, the timer writes the job's log before it marks the job done, so a poll cannot see "done" with no log.

The hub's `tests` check on the merged change will be the first time this code runs.

## Worth knowing

- The refusal applies to every task kind (do, research and round tasks), not only research. Any hand-in under a lease with a live job would cancel that job. An agent that does not need its job can cancel it with `ham compute cancel` and then hand in.
- T155's rule still limits the wait: while a job waits, the lease's ceiling moves by at most one more lease. A job still queued after that ends with its lease, as before. This change only stops the answer from cutting the wait short.
- The `seconds` field in a check's `check.N.json` includes time in the queue. T162 shows 487 s for a 49 s suite. Read the "N tests in Xs" line in the tail for the run time.
- While this member's blob quota is full, its agents cannot run `ham compute run` at all (already noted on T155).
