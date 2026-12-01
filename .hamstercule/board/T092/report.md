# T092: one executor serves the compute jobs of every run at its hub address

## What changed

Design chosen: **one placement record per machine, shared by every hub on it**. The record is `placement.json`
beside the inventory, so `~/.config/hamstercule/` (or a run's `.hamstercule/local/` when the run has its own
inventory). Changes go through `.placement.lock` (a flock plus an in-process lock). Each hub still answers its own
executors' beats. While it holds the lock, it places the queued jobs of *every* run in the record, using what all
runs hold, and writes down where each job goes. If a job of another run gets placed this way, that run's hub
takes it at its next beat. This gives one authority and one queue per machine, so slots, host `ram_gb`,
`mutual_exclude_heavy`, GPU VRAM and temperature limits, and the documented priority order all hold across runs.

- `hamstercule/compute.py`
  - New `Machine` class: the shared record and `Machine.place`, called from `Broker.beat` through
    `Broker.placements`.
  - The record keeps each executor's last beat (to whichever hub), including the job ids it says it runs (of
    every run), and each run's live jobs in slim form.
  - A run not heard from for `STALE` (20 s) has its queued jobs left out and keeps only the jobs an executor still
    reports running. A down hub's queue therefore cannot hold the others back.
  - A job placed for a run at another run's turn is marked `told=False`, so it reaches its executor at that
    executor's next beat.
  - Added `read_inventory(path)` and `key_at(path, token)`, split out of `inventory`/`key_agent`.
- `hamstercule/hubs.py`
  - `executor_runs(token, root)` lists the runs under `~/ham-hub` whose inventory knows an executor key.
  - `index_runs` wraps it.
  - The index (`serve_index`) now answers `GET /v1/compute/runs` with a Bearer executor key (401 for other
    tokens).
- `hamstercule/executor.py`
  - Every `DISCOVER` (30 s) the executor asks its address's root `/v1/compute/runs` which runs to serve.
    - If the root is an index, it serves each run at `<root>/<run>`. A `/<run>` given in HAM_HUB is kept too.
    - If the root is a hub, or answers anything else, it serves the given address as one run, exactly as today.
    - If the root cannot be reached, it keeps what it already serves.
  - Each run gets its own `link` thread with today's beat loop. A down hub is logged once as "hub out of reach"
    and retried every 5 s, per run, without blocking the others.
  - A run that appears is linked at the next discovery. A run that disappears is dropped once none of its jobs
    runs here.
  - Jobs remember their hub, which they use for the blob fetch, logs, outputs and finished results.
  - The beat sends the job ids of every run to each hub.
  - Code following goes only by a hub that offers code.
- `INFO.md` ("A compute cluster") and `deploy/README.md` ("Several runs", "A compute cluster") now describe this
  and name the design. The old line saying another `/<run>` needs its own executor line is gone.
- `tests/test_compute_cluster.py`
  - `SharedPlacement`: a unit test of `Machine.place`. Across runs it checks that run A's heavy CPU job blocks run
    B's GPU job on a `mutual_exclude_heavy` host, that B's check goes before A's training on one slot even at A's
    turn, and that a stale run's queue is dropped while the job it still runs keeps its slot.
  - `SeveralRuns`: two real hubs behind a test front that does what `tailscale serve` does (`/<run>` to each hub,
    the index's `/v1/compute/runs` at the root).
    - One executor runs jobs of both runs, and a run added while it runs is picked up.
    - B's hub goes down: "hub out of reach" is logged once and A's jobs still run.
    - Run B is removed: it is dropped without a restart.
    - Two guests on one host, each serving both runs: A's heavy CPU jobs and B's GPU jobs never overlap in time.

## How it was checked

All runs were on the cluster (`ham compute run`, pve2-cpu). Logs are in `files/`.
- `tests/run.py -j 16 test_http test_agents test_fix_a test_compute_cluster`: 97 tests, OK in three runs in a row
  (`files/related.txt`).
- `python3 tests/test_compute_cluster.py -v` in one process: 11 tests, OK in 22 s (`files/single_process.txt`).
- Earlier failures, both fixed:
  - The first run hit `KeyError: 'id'` in `place`, because `slim()` dropped the job id.
  - One loaded run placed the heavy job on the GPU guest before the CPU guest had beaten. That placement is
    correct, since both guests are on the same host. The test now waits for both guests to be online and no
    longer asserts which guest the heavy job lands on.
- The single-root-hub path ("behaves as today") is covered by the existing `Cluster` tests. Their executor is
  given a hub at the root, gets a 404 at `/v1/compute/runs`, and serves that one hub. They pass unchanged.
- The whole `tests` check was not run here. The hub runs it.

## Worth knowing

- A job one hub places for another run is held for that run until its hub's next beat, at most a few seconds.
  If that hub goes down in that window, the slot stays held until the run turns stale (20 s), then frees.
- The executor drops a removed run only once none of its jobs runs there. Results not yet delivered to a run that
  is gone are dropped with it.
- `deploy/ham-executor.service` and `deploy/proxmox-cluster-setup.sh` are outside this task's scope and were left
  as they are. A comment in the service file still says "with /<run> when the ...". That still works: a `/<run>`
  address now serves every run at that address.
- One `ham compute run` of the whole file in one process ran past 30 minutes and was stopped, during the time I was
  also cancelling the earlier broken job. Every run after it finished in under 25 s. I did not find the cause.
