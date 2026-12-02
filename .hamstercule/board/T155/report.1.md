# T155: heavy jobs keep a host from light ones; a lease waiting on its own job keeps its lease

## What changed

I applied the given patch with `git apply` (a copy is in `files/given.patch`). I read it and made one fix:

- `hamstercule/compute.py`: as in the patch. `place` keeps one host (`reserve`) for the first heavy CPU job that cannot
  start when only light jobs hold that host. The host is not the hub's guest, it is the fastest CPU, and the job must fit
  there once those light jobs end. Jobs after it in the queue keep off that host. Jobs before it (checks) do not.
  The module docstring says this.
- `hamstercule/hub.py`, `expire`: as in the patch. A leased task with a live (queued/placed/running) compute job of
  its own lease has its `until` moved forward in steps. The limit is `rec["ceiling"]` (the first ceiling) + `ttl`.
  Its beat's `changed_at` is set again, so the stall check does not fire. The deadline is
  `min(beat.t + beat_minutes, rec.until)`, so a beat that `on_beat` cut at the old ceiling does not end the lease.
- **My fix**, `hamstercule/hub.py`, at the lease grant in `want`: `rec.pop("ceiling", None)`. In the patch,
  `rec["ceiling"]` stayed on the task record after the lease ended (by expiry, give-back or a sent-back hand-in), and
  `setdefault` then kept it for the next lease. A new lease whose own job waits would then be capped at the earlier
  lease's ceiling + ttl. That cap can be before the new lease's own `until`. The new lease would not be extended at
  all, and the bug would come back for every task that has a second attempt.
- Tests: both tests from the patch are unchanged (`test_compute_cluster.Placement.test_light_slots_host_exclusion_and_one_job_per_card`,
  `test_progress.Progress.test_a_lease_waiting_on_its_own_cluster_job_neither_stalls_nor_hits_its_ceiling`).

Other parts of the patch I checked and kept:
- The node does not enforce `until` itself. Only the hub's `expire` ends a lease, and the broker cancels the job when the
  lease is gone. So moving `rec["until"]` is enough.
- `turn.save()` runs after every `expire` call, so the moved `until` and `ceiling` are saved.
- If `until` has already passed when `expire` runs, the step still moves it to at least `now` while the ceiling allows.
- The reserved host blocks GPU jobs on that host's GPU guest too. This is correct: a heavy CPU job needs an empty host.

## How it was checked

Not run. `ham compute run --heavy -- python3 -m unittest -v tests.test_compute_cluster tests.test_progress` failed
two times before upload. The hub refused it: "justanotherinternetguy@github's attachments would take more than
team.blob_quota_mb (500 MB) on the hub". That quota is shared by all of this member's agents, and my upload is only
about 3 MB, so I cannot clear it from this task. The cluster itself was up (`ham compute status`: 4 executors
online, no queue). The task says the patch passed the full suite on the cluster (583 tests). My only change is one
`rec.pop` line at lease grant. Both new tests grant their lease before that line can have an effect. The hub's
`tests` check on hand-in is the real check.

## Worth knowing

- When the blob quota is full, no compute job of this member can upload. Unused attachments are removed after a day.
- GPU jobs on a host's GPU guest can still keep a heavy CPU job off that host, because `reserve` only keeps a host
  that light jobs hold. The task did not ask for this, so I left it.
