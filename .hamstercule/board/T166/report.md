# T166: a compute job can require one executor (`--host`)

## What changed

- `hamstercule/compute.py`
  - `request()` takes a `host` field: an executor name, or `fastest`.
  - `place()` skips every executor except the named one. A pinned job stays queued while that executor is busy and never goes anywhere else.
  - `reserve()` looks only at the named executor. So a pinned heavy job that only light jobs hold up still has its host kept, as before.
  - `fits()` refuses a job at submit when:
    - the executor name is unknown (the error lists the real names);
    - a heavy CPU job names the hub's own guest;
    - a GPU job names an executor without a matching GPU;
    - the job asks for more RAM than the executor has.
  - New `fastest(inv)` picks the executor a heavy CPU job goes to first when all are free: not the hub's guest, a CPU guest before a GPU guest, then the highest `cpu_speed × cpus`. On this cluster that is pve2-cpu. `Broker.submit` turns `host=fastest` into that name.
  - `Broker.submit` refuses a pinned job if its executor has not been heard from for `HOST_WAIT` (300 s), or has never been heard from.
  - New `Broker.orphans()` fails a queued pinned job whose executor has been silent for `HOST_WAIT` since the later of its last beat and the job's submit time. It runs on every executor beat and in `Broker.get()`, which the submitting node polls, so the job ends even if no executor beats at all. The job's error says why, and the event is `compute_host_gone`.
  - `host` is added to `SLIM`, so the shared `placement.json` (`Machine`) keeps the pin when another run's hub places the job.
  - Plain `--heavy` without `--host` takes the same path as before.
- `hamstercule/cli.py`: new `ham compute run --host EXECUTOR|fastest`, with help text and an updated usage line.
- `hamstercule/node.py`: sends `host` with the job. While the job is queued, the message adds "it waits for <host>".
- `hamstercule/mcp.py`: `tool_compute_run` and its schema take `host`.
- `INFO.md` (A compute cluster): new paragraph on `--host` for timing and benchmark jobs.
- `tests/test_compute_cluster.py`: two new tests.
  - `Placement.test_a_job_that_names_its_executor_goes_there_or_nowhere`:
    - pve2-cpu holds a heavy job, and a heavy job with host=pve2-cpu is placed nowhere;
    - a plain heavy job in the same situation goes to pve1-gpu;
    - once pve2-cpu is free, the pinned job goes there and the plain one goes to pve1-gpu;
    - a light job with host=pve1-gpu goes only there, and waits when that executor's slot is full;
    - a pinned heavy job held up only by light jobs gets its host reserved;
    - `fits` refuses an unknown host, the hub guest for a heavy job, and a GPU job on a CPU guest; `fastest(inv) == "pve2-cpu"`.
  - `Cluster.test_a_job_that_names_an_executor_is_refused_or_fails_when_it_is_not_there` drives `Broker.submit` and `beat` with a fake clock:
    - an unknown host is refused at submit;
    - an executor never heard from is refused at submit;
    - `fastest` resolves to pve2-cpu;
    - the pinned job waits while the plain heavy job goes to pve1-gpu, then starts on pve2-cpu when it frees up;
    - a pinned job whose executor stays silent for more than 300 s fails, and a later submit to it is refused.

## How it was checked

**The new code and tests have not been run.** `ham compute run` failed twice on upload: the hub answered `justanotherinternetguy@github's attachments would take more than team.blob_quota_mb (500 MB)`. The cluster itself was online and idle (`ham compute status`), but no job could be sent. The planned job was `py_compile` of the four modules, then `python3 tests/test_compute_cluster.py -v`, then `ham compute --help`.

Instead I traced both new tests by hand against `place()`, `reserve()`, `Broker.beat()`, `Broker.finish()` and `Machine.place()`: the queue order, the host-exclusion checks, the slot counts (pve1-gpu has 1 slot, pve2-cpu has 2) and the reserve condition `kinds == {"light"}`. The hub's `tests` check on the merged change is the first real run.

## Worth knowing

- `HOST_WAIT` is 300 s. A pinned job is refused at submit only when its executor has been silent longer than that, or was never heard from. A hub restarted in the last few seconds, before any beat, therefore refuses `--host` jobs until the first beat (about 5 s).
- A pinned job still waits behind higher-priority jobs, and behind an unpinned heavy job earlier in the queue that reserves the same host. It is exact about where it runs, not about when.
- The quota block is on the member `justanotherinternetguy@github`. Until old attachments expire (after a day), none of this member's agents can run `ham compute run`.
