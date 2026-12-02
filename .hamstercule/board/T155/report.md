# T155: heavy jobs keep a host from light ones; a lease waiting on its own job keeps its lease

## What changed

This is attempt 2. Attempt 1 (`c10422d2`) was sent back only because the executor that ran the hub's `tests` check
had no disk space left (`OSError: [Errno 28] No space left on device` in `tests/run.py` when it printed a dot). That
failure is in the machine, not in the change. I applied attempt 1's diff unchanged and read it again.

- `hamstercule/compute.py`: the given patch. In `place`, the first heavy CPU job that cannot start, when only light
  jobs hold a host, gets that host kept for it (`reserve`). The host is not the hub's guest, it is the fastest CPU,
  and the job must fit there once the light jobs end. Jobs after it in the queue keep off that host. Jobs before it
  (checks) do not. One host is kept at a time. The module docstring says this.
- `hamstercule/hub.py`, `expire`: the given patch. A leased task whose own lease has a live (queued, placed or
  running) compute job gets its `until` moved forward in steps, to at most `rec["ceiling"]` (the first ceiling)
  + `ttl`. If its beat carries a progress digest, the beat's `changed_at` is set again, so the stall check does not
  fire. The deadline is now `min(beat.t + beat_minutes, rec.until)`, so a beat that `on_beat` cut at the old ceiling
  does not end the lease.
- `hamstercule/hub.py`, lease grant in `want` (attempt 1's fix to the patch): `rec.pop("ceiling", None)`. Without
  it, `rec["ceiling"]` stays on the task after a lease ends, and `setdefault` keeps it for the next lease. The next
  lease's job wait would then be capped at the old lease's ceiling + ttl, which can be earlier than the new lease's
  own `until`.
- Tests: both tests from the task are kept unchanged:
  `test_compute_cluster.Placement.test_light_slots_host_exclusion_and_one_job_per_card` and
  `test_progress.Progress.test_a_lease_waiting_on_its_own_cluster_job_neither_stalls_nor_hits_its_ceiling`.

## How it was checked

The tests were not run by me. `ham compute run --heavy -- python3 -m unittest tests.test_compute_cluster
tests.test_progress` was refused two times by the hub before upload: "justanotherinternetguy@github's attachments
would take more than team.blob_quota_mb (500 MB) on the hub" (`files/unittest.log`). The cluster was up (`ham compute
status`: 4 executors online, nothing queued). The quota is shared by all of this member's agents, so I cannot clear
it from this task. The hub's `tests` check on hand-in is the real check. The task says the same patch passed the
full suite on pve2-cpu (583 tests).

I traced both new tests by hand against the code:
- Progress test (beat_minutes 15, a lease of 180 minutes): with the job queued, `until` moves
  180 → 220 → 260 → 300 → 340 minutes, which is not more than 360. At minute 330, after the job is done, the deadline
  is min(345, 340) and the lease holds. At minute 361 the deadline (340) has passed and the task is open again.
- Placement test: the check job is first in the queue and goes to pve2-cpu. The heavy job cannot start, so pve2 is
  kept for it. The later light job goes to pve1-gpu. With a second heavy job, no second host is kept. When pve2's
  light job ends, the heavy job starts on pve2-cpu.

Other points I checked: nodes do not stop an agent at `until` (only the hub's `expire` ends a lease, and
`Broker` cancels the job when the lease is gone). `Hub.compute` is a property that returns a `Broker`, and
`Broker.load` returns empty jobs when there is no `compute.json`.

## Worth knowing

- When a member's blob quota is full, none of that member's agents can run `ham compute run`. Attachments that no
  entry uses are removed after a day.
- `reserve` keeps only a host that light jobs alone hold. A GPU job on a host's GPU guest can still keep a heavy CPU
  job off that host for a long time. The task did not ask for a change here, so I did not make one.
- `expire` now reads `local/compute.json` on each cycle. It holds at most KEEP_JOBS (500) finished jobs plus the live ones.
