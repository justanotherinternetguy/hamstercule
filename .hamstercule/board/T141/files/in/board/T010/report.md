## What changed

- `hamstercule/render.py` `compute_text`: the "really minor runs stay here" exception is gone. On a run with
  `cluster.json` the prompt now says "No run happens on this machine": any project code at all (tests, even one,
  linters, type checkers, syntax checks, compilers/builds, installs, scripts, the program) goes through
  `ham compute run`; software is compiled and built only on the cluster; reading commands (git, ls, grep, cat)
  are not runs. If the cluster is unreachable, the agent reports it and leaves the run undone instead of running locally.
- `ONBOARDING.md` §4: same rule, no minor-run exception.
- `hamstercule/prompts/board_do.md`: installs and the run-once check go through `ham compute run` where there is a cluster.
- `hamstercule/prompts/prover.md`: the reproduce-it-once run and long-running compute go through `ham compute run` where there is a cluster.
- Without a cluster `compute_text` still returns "", so nothing changes there.
- `tests/test_compute_cluster.py` (outside the declared scope, but the task asks for it): the prompt assertion now
  checks for "No run happens on this machine" and that "really minor" is absent.

## How it was checked

`ham compute run -- sh -c 'python3 tests/run.py test_compute_cluster test_prompts'` ran on pve1-cpu:
9 tests, OK (it includes the do-task prompt assertion above).
