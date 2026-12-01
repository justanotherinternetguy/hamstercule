## What changed

Updated the HTTP mock in `test_two_light_jobs_overlap_and_status_shows_slots` to return the captured cluster status for `/v1/compute/status` and the broker's matching job for `/v1/compute/jobs/<id>`. The mock also checks the GET method and job path prefix. Existing overlap and slot assertions remain intact. No changes to `cli.py`.

## How it was checked

Ran `ham compute run --heavy -- python3 tests/run.py test_compute_cluster` on the cluster, job `J2b6abd242377` on `pve2-cpu`: all 5 tests passed in 5 seconds, including the overlap/status test. No tests ran locally. The full suite is left to the hub's hand-in check.
