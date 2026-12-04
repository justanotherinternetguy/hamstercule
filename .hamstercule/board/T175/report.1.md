# T175: per-run host wait, silent executors lose their jobs, down-host refusals recorded on the task

## What changed

- **`[compute] host_wait_minutes`** (default 5, in `ws.DEFAULTS` and the config template). `compute.host_wait(ws)`
  turns it into seconds, never less than `STALE`. It replaces the fixed `HOST_WAIT` in `Broker.submit` (when a
  `--host` job is refused) and in `Broker.orphans` (when a queued `--host` job fails). `HOST_WAIT` (300 s) stays as
  the default. With `host_wait_minutes = 60`, a job pinned to an executor silent for 10 minutes is accepted and
  stays queued.
- **Silent executors lose their jobs** (`Broker.orphans`, which runs at every executor beat). A job `placed` or
  `running` on an executor not heard from for the host wait is handled as follows:
  - `running` (the executor said it runs the job): it fails with
    `executor <x> went silent: not heard from for N minutes while it ran the job`.
  - `placed` (the executor never said it runs it): it goes back to the queue (`requeued` +1, error
    `back in the queue: executor <x> went silent before it started`).

  Both free the executor's slot. They also free the task's lease, because `pending()` counts only live jobs. When
  the executor comes back, its beat already gets `stop` for the failed job. Event: `compute_silent`.
- **Guard against the hub's own outage.** `beat()` now records `heard` (the last beat of any executor). If no
  executor was heard for more than `STALE` before this beat, it also records `resumed`. Silence of a placed or
  running job is counted from `max(executor's last beat, placed, resumed)`, and nothing is judged while the hub
  hears no executor. So after a hub restart or network loss, the first executor to beat does not fail the jobs of
  the others before they beat again.
- **Item 3, the simpler option: the refusal is recorded on the task.** `submit` raises `compute.HostDown` (a
  `HamError`) for a down host. When the job has a task, `Hub.on_compute` catches it and calls
  `Hub.refused_compute`. That writes a `compute_refused` event and a hub note on the task's thread
  (`<node> could not run a compute job for T…: <host> has not been heard from …`). The note is written at most
  once per node, task and host per hour. Then the hub re-raises, so the client still gets the same HTTP 400.
  Reviewers and later holders see the note in the task's notes. The answer is not blocked. With a long
  `host_wait_minutes`, the refusal does not happen in the first place.
- Docs: the module docstring of `compute.py`, INFO.md "A compute cluster", and a new `[compute]` section in
  `templates/config.toml` with `host_wait_minutes = 5`. That value matches `DEFAULTS`, as
  `test_fix_f.Template` requires.
- Test: `SharedPlacement.test_a_long_host_wait_queues_pinned_jobs_through_an_outage_and_a_silent_executor_loses_its_jobs`
  in `tests/test_compute_cluster.py` checks these cases:
  - With the default wait, a `--host` job is refused after 10 minutes of silence (`HostDown`).
  - With 60 minutes, it is accepted, stays queued through 10 more minutes of silence, and starts when the executor
    beats again.
  - A running job whose executor is silent for longer than the wait fails with "executor pve1-gpu went silent", and
    the returning executor is told to stop it.
  - A job only placed on a silent executor goes back to the queue.
  - After an hour in which the hub heard nobody, a running job is not failed at the first beat. It fails once its
    executor has been silent for the wait counted from then.
  - The refusal note is written once on the task's thread.

## How it was checked

**Not run.** `ham compute run --heavy -- python3 -m unittest tests.test_compute_cluster tests.test_fix_f.Template`
was refused before any job was queued:
`the hub did not take the upload: {"error": "justanotherinternetguy@github's attachments would take more than
team.blob_quota_mb (500 MB) on the hub; ..."}`. The cluster itself is reachable (`ham compute status`: pve1-cpu
online). The fallback `pve-run` is a dangling link in this sandbox (`~/.local/bin/pve-run` points to
`~/NewGit/proxmox_mgmt/scripts/pve-run`, which is not visible here). Following the rules, nothing ran on this
machine.

Instead, I traced the new test by hand against `place()`, `Machine.place` and `Broker.beat`:
- `placement.json` measures executor silence by the machine's real clock, not the test's. Because of that, the test
  backdates the silent guests' `wall` there (`hush`), as `test_rules_and_priority_hold_across_runs` does. Without
  this, the record would see pve1-gpu as live and place the pinned job at pve1-cpu's beat.
- The existing `test_a_job_that_names_an_executor_is_refused_or_fails_when_it_is_not_there` is unaffected:
  - Its jump of `HOST_WAIT + 1` with no beats in between sets `resumed`, so its placed jobs are not touched.
  - Its queued `--host` job still fails the same way, with the same "5 minutes" text.
- No other test moves a fake clock while compute jobs are live. `test_join_summary` only beats once.

The hub runs the `tests` check on the merge. That check is the first real run of this code.

## Worth knowing

- With a single executor in the inventory, nothing beats while it is silent, so the "nothing is judged while the
  hub hears no executor" guard keeps its running jobs live until it returns. Then they are judged against its new
  beat, so they are not failed. In the incident, pve1-cpu (the hub's guest) kept beating, so pve1-gpu's jobs would
  be failed after the wait.
- A run that sets a long wait (60) also keeps a job *running* on a silent executor for that long. That is the
  trade-off the task asks for, because the same wait applies to both.
- Edge case not handled: a requeued job can go back to the same executor at the beat where it returns while it
  still runs the old copy. That beat says `stop` for the old copy, and the executor then ignores `start` for an id
  it still runs. The job then ends as failed ("stopped by the hub"), no worse than before this change. Only jobs
  the executor never said it runs are requeued, which keeps this rare.
