## What changed

- `hamstercule/selfupdate.py` `unmovable()`: each `git status --porcelain` line now gives its path as what follows the status word (`ln.split(None, 1)[-1]`), not `ln[3:]`. `git_rc` strips its output, so the first line's leading space of ` M` is gone. A fixed cut of three characters then lost the path's first letter ("amstercule/gitio.py"). `git_rc` is not changed.
- `tests/test_compute_cluster.py`: new `SelfUpdate.test_unmovable_names_every_uncommitted_path_whole`. In a throwaway repo, a clean tree gives ''. An unstaged edit to hamstercule/gitio.py gives exactly "<d> has uncommitted changes (hamstercule/gitio.py)". A staged-then-edited gitio.py (`MM`) plus an unstaged hub.py gives both paths whole.

## How it was checked

`ham compute run -- python3 -m unittest tests.test_compute_cluster.SelfUpdate -v` on the cluster: both SelfUpdate tests pass, the new one and the existing one. I did not run the new test against the old code, and I did not run the whole `tests` check.
