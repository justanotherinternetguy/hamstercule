# T177: a running job holds its lease to its own end

## What changed

I took option (a): while a lease's own job is **running**, the lease's ceiling follows that job's end, not one more `ttl`.

- `hamstercule/compute.py` (`Broker.beat`): when an executor says it runs a placed job, the job's record gets `started=now` along with `state="running"`.
- `hamstercule/hub.py` (`Hub.expire`): `waiting` is now a dict that maps `(task, lease)` to the latest end of that lease's running jobs. A job's end is `started` (or `placed` on older records) + `timeout` (default 3600) + 2 × `beat_minutes` (30 min by default, so the agent can read the output).
  - The ceiling is `max(first ceiling + ttl, that end)`.
  - Queued and placed jobs work as before: one more `ttl` at most (T155).
  - `until` still moves in the same 2–4 beat steps, so a holder that goes silent still lapses after `beat_minutes`.
  - The stall exemption is unchanged.
  - Once the job ends, or passes its own timeout plus the margin, the normal clocks apply again.
- In the T329 case (a heavy job started 56 min before the old ceiling, default timeout 3600 s), the lease now stands until the job ends. Because the lease does not end, `Broker.beat` no longer cancels the job with "the task's lease ended".
- `tests/test_progress.py`: new test `test_a_running_job_holds_its_lease_past_the_ceiling_until_its_own_timeout`. It sets up a hard task (180 min lease) with a job queued until minute 310, which then runs with `timeout` 5400 s.
  - At minute 360 (the old ceiling, 50 min into the run) and up to minute 420, the lease stands at `until = 430`, no `lease_expired` fires and the job is still running.
  - At minute 431 the task reopens.

## How it was checked

**Not run.** `ham compute run` was refused by the hub: "justanotherinternetguy@github's attachments would take more than team.blob_quota_mb (500 MB) on the hub". The house rules say not to run anything on this laptop, so neither the new test nor the existing ones ran here. The hub's `tests` check on hand-in is the first run.

By reading the code:
- I worked through the new test by hand against `expire`. `until` steps 350 → 390 → … → 430. At minute 431 the deadline is `min(420 + 15, 430) = 430 < 431`, so the task reopens.
- The hub's cycle does not fail the test's job as orphaned on its never-heard-of executor. `Broker.orphans` is called only from `Broker.beat` and `Broker.get` (for queued jobs), and it skips jobs when no executor has been heard from (`listening` is false).
- The existing queued-job test (`test_a_lease_waiting_on_its_own_cluster_job_neither_stalls_nor_hits_its_ceiling`) has no running job, so its `waiting` value is 0 and its ceiling is unchanged.

## Worth knowing

- A running job now holds its lease for up to its own `timeout`, which `ham compute run` allows to be up to 7 days. That is the job's declared bound; a silent holder still lapses after `beat_minutes`.
- This member's blob quota on the hub is full, so none of its agents can send compute jobs until unused attachments age out (about a day).
