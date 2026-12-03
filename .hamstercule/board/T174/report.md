# T174: a hand-in waits for the task's own compute job

## What changed

The hub now refuses a hand-in while a job sent under the task's lease is still queued or running. The lease stays, and so does the job. The node then waits for the job and runs the agent again to answer from what the job measured.

- `hamstercule/compute.py`: new `Broker.pending(task, lease)` lists the live jobs (queued, placed, running) of one task's lease.
- `hamstercule/hub.py`, `Hub.on_submit`: after the lease and commit checks and before `ingest`, it calls `pending`. If any job is live, it answers `ok: False` with `jobs: [ids]` and one problem per job: "your compute job JXXXX has not run yet (queued): an answer handed in now would end the lease and cancel it unrun. Wait for it (`ham compute wait JXXXX` ...), then answer from what it measured; cancel it (`ham compute cancel JXXXX`) only if the answer does not need it". It also logs a `submit_waits` event. The task is not marked submitted, so the lease and the job stay. This covers every agent program and MCP agents, because the refusal happens on the hub.
- `hamstercule/node.py`:
  - The loop in `compute_run` that follows a job is now its own method, `follow_job(jid, wt, opts, out, poll, until)`. `compute_run` calls it, and it behaves as before.
  - New `wait_jobs(tid, jids, out, done)`. It follows each named job to its end, writes its output to `compute-out/<job>.log` and brings its files back into `compute-out/<job>/`. It stops early if the lease ends or the node stops, and it retries while the hub is out of reach.
  - In the `work()` loop, a refusal that names `jobs` makes the node wait and then run the agent again. That run does not count as one of the two tries, and the prompt file already carries the hub's problem text through `reprompt`. This happens at most `JOB_WAITS = 3` times per task. Beats continue during the wait because the task's thread is still alive, and T155's `expire` moves the lease's ceiling while the job waits. If the wait fails because the node is stopping or the hub stays unreachable, the node releases the task with a stated reason (not a bare give-back). If the lease has ended, it just stops. It never runs the agent again on a dead lease.
- `hamstercule/cli.py`:
  - New `ham compute wait JOB [--out DIR]` follows a job that was sent earlier, for example when the agent's `ham compute run` hit its program's command timeout. Its output and files come back as with `run`.
  - `ham check` now also lists the task's own live jobs as NOT OK, so an agent that checks before it stops learns about them while it can still wait.
- `INFO.md` ("A compute cluster"): documents `ham compute wait` and the refused hand-in.
- `tests/test_progress.py`: new test `test_an_answer_is_not_handed_in_while_its_own_cluster_job_waits_and_the_job_is_not_dropped`. A research task "(numbers required)" has a queued job under its lease, and the agent writes an INTERIM report. The test checks that:
  - the hand-in is refused with a problem naming the job;
  - after a hub cycle, the lease is still held and the job is still `queued`, not canceled;
  - `wait_jobs` returns once the job is done and its log is in `compute-out/<job>.log`;
  - the second hand-in is accepted;
  - one `submit_waits` event names the job.

This matches the evidence: T468, T470, T494 and T500 handed in "queued / not measured" answers while their jobs were queued. Those answers were accepted, the leases ended, and the jobs were canceled ("the task's lease ended") or never ran.

## How it was checked

**Not run. The cluster was out of reach for this agent.** Every `ham compute run` failed at upload, the same way each time:

> the hub did not take the upload: {"error": "justanotherinternetguy@github's attachments would take more than team.blob_quota_mb (500 MB) on the hub; ..."}

The fallback `pve-run` is a broken link on this machine (`~/.local/bin/pve-run` points to a missing `proxmox_mgmt/scripts/pve-run`). Following the project rules, nothing ran on the laptop. The command I meant to run is in `files/tests-1.log` with the refusal:
`python3 -m pyflakes <changed files>; python3 tests/run.py -j 8 test_progress test_compute_cluster test_agents test_board test_board_more test_handoffs test_mcp`.

What I checked by reading:
- No existing test hands in while a job under the current lease is live. The `sleep 60` job in `test_compute_cluster` uses lease `"old"`, and the MCP compute test never hands in. So the new refusal should not change any existing test's outcome.
- `compute_run` still imports `compute` for `tar_files`, and `follow_job` imports it for itself.
- `OUT` is not imported in `hub.py`, so the hub message spells out `compute-out/`.
- In the new test, the timer writes the job's log before it marks the job done, so a poll cannot see "done" with no log yet.

The hub's `tests` check on the merged change is the first time this code runs.

## Worth knowing

- The refusal covers every task kind (do, research and round tasks), not only research. Any hand-in under a lease with a live job would cancel that job. An agent that does not need the job can cancel it with `ham compute cancel` and hand in.
- The wait is still bounded by T155's rule: the lease's ceiling moves by at most one more lease while its job waits. A job that is still queued past that point ends with its lease, as before. This change only stops the answer from cutting the wait short.
- While this member's blob quota is full, its agents cannot run `ham compute run` at all (this was already noted on T155).
