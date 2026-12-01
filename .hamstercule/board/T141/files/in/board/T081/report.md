# T081: selfupdate.Keep is safe on a code clone shared by several node processes

## What changed

`hamstercule/selfupdate.py` (stdlib only; `fcntl` is optional, without it every lock is a no-op):

- `git_common(d)`: `git rev-parse --git-common-dir` resolved against `d`, or None when `d` is not a git clone.
- `clone_lock(d)`: a context manager that holds `LOCK_EX` (blocking) on `<common>/ham-selfupdate.lock`. It is taken around the fetch in `Keep.take`, the merge in `switch`, the reset in `back` and the fetch in `Follow.poll`. It is not reentrant, and none of those calls nest it.
- `Active(d)` (`acquire`/`release`, idempotent and thread-safe, also a context manager) holds `LOCK_SH` on `<common>/ham-selfupdate-active.lock`. `try_exclusive_active(d)` returns an fd holding `LOCK_EX|LOCK_NB`, or None while a shared holder exists. `release_exclusive(fd)` lets it go. The docstrings say that flock locks belong to an open file description, so a process must release its own `Active` first, and that `exec_again()` lets every lock go (close-on-exec). When `d` is not a clone, no lock is taken and `try_exclusive_active` returns an fd on `os.devnull`.
- `Keep(workdir, d=HERE, out=print, proj=None)`: `why_unmovable()` adds "`<d>` is the joined project clone itself" when `proj` resolves to `d`. `wants()` uses it, and `report()` now has an `unmovable` key. `take()` also refuses the project clone before it fetches anything, so that clone never moves even if `take` is called without `wants`.
- `switch(path, new, d, running=None)` (`Keep.take` passes `running=self.commit`): this runs under `clone_lock`. If HEAD is already `new`, nothing is merged and the marker says `moved_head: False, from: running or cur`. Otherwise the old checks and the ff-only merge run, and the marker says `moved_head: True, from: cur`. The lock is released before `exec_again()`.
- `back()` checks before it resets. It runs `git reset --keep old` only when `moved_head` (default True for old markers) is set, `old` is set and HEAD == `new`, all under `clone_lock`. Otherwise, or when the reset fails, it writes `failed.rollback_failed = True` with `"<why> (rollback failed: <reason>)"` after the git attempt, says so through `out`, and does not call `exec_again()`.
- `shown(failed, running)`: `Keep.report()` and `Follow.status()` now show a `failed` with `rollback_failed` even when its commit is the running one.
- `Follow.bundle_path()` makes or reuses `local/code-<offer[:12]>.bundle`. `bundle()` returns its bytes.

`tests/test_node_update.py`: a new file with the five-section skeleton. Section 1 has the shared helpers (`tmpdir`, `hamstercule_project` with `land`, `QUIET`) and the class `SharedClone`, which covers (a) through (e):
- the project clone and a tracked dirty edit are unmovable, and `take` does not move them;
- `Active` and the exclusive lock, including idempotence and a directory that is not a clone;
- two `Keep`s on one clone give `moved_head` True and then False, with `from == C1` and separate markers;
- `back()` with `moved_head: False`, and with the reset patched to fail, gives `rollback_failed` without a restart, and `report()` shows it at the running commit. An old marker without `moved_head` still rolls back;
- `bundle_path`/`bundle`, and `Follow.status()` shows `rollback_failed`.

`executor.py` and `tests/test_compute_cluster.py` were not changed.

## How it was checked

- `ham compute run -- python3 tests/run.py -j 8 test_node_update test_compute_cluster.SelfUpdate test_compute_cluster` ran on pve2-cpu: 14 tests, OK (`files/targeted.log`).
- `ham compute run --heavy -- python3 tests/run.py -j 16` ran on pve2-cpu: 480 tests in 38s, OK (`files/full-suite.log`).

## Worth knowing

- `Keep.commit` is still read lazily, as before. A node process that builds its `Keep` (or reads `.commit`) only after a sibling has moved HERE would take the new HEAD as the code it runs. node.py should read `keep.commit` when it starts.
- `switch()` called by the hub (`httpd.py`, no `running`) on a clone that a co-located node already moved records `from = new` and `moved_head: False`. A failed start then gives `rollback_failed` and no restart. That is safe, but the hub cannot go back. Passing `running=follow.commit` from httpd.py would fix it, and that file was outside this task's scope.
- If the lock file cannot be opened (for example, a read-only `.git`), `clone_lock` and `Active` go on without a lock. git itself then fails on that clone and says why.
