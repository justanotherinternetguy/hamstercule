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

**The tests were not run in this attempt.** I sent the change to the cluster three times. The hub refused the upload
before it queued a job each time (`files/compute-refused.log`):
`the hub did not take the upload: {"error": "justanotherinternetguy@github's attachments would take more than
team.blob_quota_mb (500 MB) on the hub; ..."}`. The commands were:
- `ham compute run --heavy --timeout 3000 -- python3 tests/run.py -j 16` (the whole suite)
- `ham compute run --heavy --timeout 1200 -- python3 tests/run.py -j 8 test_compute_cluster test_fix_f`, twice

`ham compute status` shows that the cluster can be reached: pve1-cpu is online, and pve1-gpu, pve2-cpu and pve2-gpu
are "not heard from". Following the rules, nothing ran on this machine.

The earlier attempt was sent back because its hub check gave `FFFF..` and then "pve1-gpu no longer runs it (the
executor restarted?)" after 4280 s. run.py starts its slow `test_team.*` tests first, so the first four results
were those. Each test has a 600 s timeout. pve1-gpu then had 0.1 GB of RAM free and a load of 7.4, and it went
silent while the check ran. test_team does not use the compute broker (`grep compute tests/test_team.py` finds only
`metrics.compute`), and this change touches only `compute.py`'s broker, `Hub.on_compute`/`refused_compute`, one
config default and docs. So I read those failures as the starved executor, not this change. That is an inference;
no run confirmed it.

I traced the new test by hand against `fits`, `place`, `Machine.place` and `Broker.beat`/`orphans`:
- `placement.json` measures silence by the machine's real clock, not the test's. So the test backdates the silent
  guests' `wall` there (`hush`). Otherwise pve1-cpu's beats would see pve1-gpu as live and place the pinned job.
- With the default wait, the submit is at clock 10610 against pve1-gpu's last beat at 10000. 610 s is more than
  300 s, so `HostDown` is raised with "for 10 minutes". With 60 minutes, the same submit is accepted. After 610 s
  more of pve1-cpu beats, the job is still queued (610 s ≤ 3600 s). pve1-gpu's next beat starts it.
- With the wait back at 5 minutes, the running job is kept at 250 s of silence and fails at the beat 310 s after
  pve1-gpu's last beat. The job placed on pve2-gpu goes back to the queue at the same beat. pve1-gpu's returning
  beat with `own: [pinned]` gets `stop: [pinned]`, because the job is no longer live.
- The one-hour jump: the beat sees `heard` 3600 s old, so it sets `resumed`. The running job is kept, and it fails
  310 s later.
- `refused_compute` twice: the second call finds the hub's `compute_refused` note from under an hour ago, with the
  same node, task and host prefix. So the thread has one note.
- The existing `test_a_job_that_names_an_executor_is_refused_or_fails_when_it_is_not_there` jumps the clock by
  `HOST_WAIT + 1` with no beats in between. That sets `resumed`, so its placed jobs are not touched. Its queued
  `--host` job fails as before, with the same "5 minutes" text.
- No other test uses `Broker` with a fake clock. The cluster tests use the hub's real clock, and their executors
  beat every few seconds.

The hub runs the `tests` check on the merge, and that check is the first real run of this code.

## Worth knowing

- When the only executor in the inventory is silent, no beat arrives, so nothing is judged until it returns. Then
  its jobs are judged against its new beat and kept. In the incident, pve1-cpu (the hub's guest) kept beating, so
  pve1-gpu's running jobs would fail after the wait.
- A run that sets a long wait (60 minutes) also keeps a job *running* on a silent executor that long. One setting
  covers both cases, as the task asks.
- When a member's blob quota is full, none of that member's agents can run `ham compute run` until uploads age out
  (a day). That blocked every run in this attempt and in the one before.
