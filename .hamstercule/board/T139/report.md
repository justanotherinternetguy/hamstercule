# T139: ham metrics names the PREREG and AMEND commits without .git

## What changed
- `hamstercule/metrics.py`: new stamps `PREREG_COMMIT = "1f07d9d"` and `AMEND_COMMIT = "b7640a62"`. I read the AMEND value from git in this worktree with `git log --format=%h -S'AMEND = {' -- hamstercule/metrics.py | tail -1`. The PREREG value is the one the task gives, and `git log -S'PREREG = {'` here gives `1f07d9d8`.
- New helper `landed_in(marker, fallback)`. It runs the same `git log -S<marker>` as before and returns the oldest sha. If git raises OSError, returns a non-zero rc or finds nothing, it returns `fallback`.
- `prereg_commit()` and `amend_commit()` stay `lru_cache`d. They are now thin wrappers that call `landed_in` with their stamp. The `agent_lines` output format is unchanged. `PREREG`, `AMEND` and their digests are unchanged.
- `tests/test_metrics.py` (class `Arms`):
  - `test_landing_commits_are_stamped` covers (a) and (b). It checks the regex on both stamps. Then, in a git checkout where `git log -S'PREREG = {'` finds the commit, it checks that the first 7 characters of each function's result equal its stamp. It calls `skipTest` when no `.git` is found.
  - `test_landing_commits_without_git` covers (c). It mocks `gitio.git_rc` to raise OSError, then to return rc 128, and clears both caches before and after each case. It checks both functions and that `agent_lines` prints `landed in 1f07d9d` and `landed in <AMEND_COMMIT>`.

## How it was checked
I ran one job on pve2-cpu (Jeb6e455179ca). The log is in `files/job.log`.
- `python3 tests/run.py -j 16`: 577 tests, OK.
- In the unpacked copy without `.git`: the stamp test skipped and the no-git test passed.
- In a clone rebuilt from a git bundle of HEAD with `files/in/change.patch` applied (`files/gitcheck.sh`): both new tests passed. In that clone, `prereg_commit()` and `amend_commit()` returned `1f07d9d` and `b7640a6`.

## Worth knowing
- How long a short sha git prints depends on the repo. This worktree gives 8 characters (`b7640a62`) and the clone made in the job gave 7 (`b7640a6`). For that reason, test (b) compares only the first 7 characters.
- With git, `ham metrics` prints git's length. Without git, it prints the stamp as written.
