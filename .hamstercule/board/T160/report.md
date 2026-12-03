# T160: executors kill jobs the hub has canceled or forgotten

## What changed

**The likely cause of the incident.** The hub already canceled a job when its task's lease ended, but it said
`stop` to the executor only once. It set `stopped` on the job when it built the beat's reply, whether or not the
executor got that reply. On a guest that thrashes, the executor's beat times out (60 s) and the reply is lost.
After that the hub never says stop again, and its status shows the job as canceled, not running. That matches
what was seen. I could not read the executor's log on pve1-gpu (no plain ssh), so this cause is likely, not proven.

- `hamstercule/executor.py`, `Executor.beat`: each beat to a run's hub now also sends `own`, the ids of the jobs
  the executor runs for that run. (`running` lists the jobs of every run, which one hub cannot judge.)
- `hamstercule/compute.py`, `Broker.beat`: for each id in `own`, if the hub does not have that job live (queued,
  placed or running) on this executor, the id goes in the reply's `stop`. This covers jobs that were canceled,
  whose lease ended, that ended, or that the hub does not know. Because the hub decides this at every beat, `stop`
  is sent again every 5 s while the executor still names the job, so one lost reply costs only one beat. The
  executor's existing `stop` → `kill` path kills the process group of the tsp job and of each child. An executor on
  older code sends no `own`. For it, the hub uses the ids in `running` that it knows.
- In the same place: when an executor that sends `own` leaves out a job the hub has `running` there for
  `LOST_BEATS` = 3 beats in a row, the job fails ("pve1-gpu no longer runs it (the executor restarted?)", event
  `compute_lost`). One missing beat is not enough, because a late beat sent before the job started can arrive out
  of order. Before this change such a job stayed `running` for good, and kept its lease extended while it
  "waited".
- Lease ends: the existing paths already cancel the job at the next executor beat when the node stops (the node
  hands its tasks back as it stops), when a task is handed back, or when a lease expires. With the re-sent stop,
  the executor now kills it within a beat or two, even if replies get lost.
- RAM guard: `executor.CARGO_JOBS` is a shell line that runs as the job leaves the tsp queue (it comes right after
  `: > started`). If the job's environment does not set `CARGO_BUILD_JOBS`, the line sets it to MemAvailable / 2 GB,
  with at least 1 and at most `nproc`, and exports it. A container job gets it through `-e CARGO_BUILD_JOBS`. On
  the 10 GB pve1-gpu guest, a build that would have started 5 rustc processes starts about 4 when the guest is
  idle, and fewer when it is busy.
- `INFO.md` ("A compute cluster") and the `executor.py` module docstring describe this.
- `tests/test_compute_cluster.py`: new test
  `Cluster.test_a_job_whose_lease_ends_or_that_the_hub_forgot_is_killed_on_its_executor`, with a real executor
  thread:
  - A job, for a task alice holds, starts a shell and a background child. alice hands the task back, and the test
    checks that both processes are dead within 15 s and the job is `canceled`.
  - A beat that still names that job gets `stop` again.
  - A running job removed from the hub's `compute.json` is killed at the executor's next beat.
  - A `running` job that the executor does not name fails after `LOST_BEATS` beats, and not before.

## How it was checked

**Not run.** `ham compute run` was refused twice: "justanotherinternetguy@github's attachments would take more
than team.blob_quota_mb (500 MB) on the hub". This member's blob quota is full, so no job could upload its files.
The new test, the existing compute tests and `files/cargo_jobs_check.py` (it checks that the `CARGO_JOBS` line
sets MemAvailable/2 GB capped by nproc when the variable is unset, and keeps a value that is set) have not run.
The hub's `tests` check will be their first run. I checked by reading the code:

- the beat and finished hand-off under `Executor.mu`
- the out-of-order beats that `LOST_BEATS` guards against
- jobs placed but not yet named, which stay live, so no stop is sent for them
- that old hubs ignore `own`, and that the hub covers old executors through `running`

## Worth knowing

- An executor that is restarted outside systemd while a job runs leaves that job running with nobody tracking it.
  Under systemd, `ham-executor.service` uses the default KillMode=control-group, so a restart kills the job too.
  The hub now fails such a job after three beats instead of keeping it `running` for good.
  This change does not kill jobs that a dead executor process left behind on the machine.
- `ham compute status` at 2026-12-02 showed pve1-gpu "not heard from" with 1.3 GB RAM free. Someone should check that
  guest.
