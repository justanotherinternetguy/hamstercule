# T159: compute-out/ job outputs are never committed with a change

## What changed

- `hamstercule/node.py`: new constant `OUT = "compute-out"` next to `LITTER`. It names the folder where `ham compute run` brings a job's outputs back by default.
- `Node.stage` (node.py:956): the `git add -A` for a code task now has `:(exclude)compute-out` with the `.hamstercule` exclude. A job's outputs left in the worktree root are no longer staged into the submitted tree, so the hub's scope check does not send the task back for them.
- `Node.compute_run` uses `OUT` for its default destination. The behaviour is the same.
- A task that wants to keep an output can still copy it under `.hamstercule/board/<task>/files/`. Those paths are staged by the `keep` step (`git add -f` on `rec["files"]`/`rec["prefixes"]`), which this change does not touch.
- I did not add `exclude_locally(wt, "compute-out")`. `info/exclude` lives in the shared git dir, so it would also hide a `compute-out/` in the person's own project clone. The pathspec in `stage` is enough and only affects what a submission commits.
- `tests/test_board.py`, `test_what_an_answer_relies_on_is_handed_in_with_it_and_litter_is_not`: the code task also writes `compute-out/J1/out.txt`. The test asserts that `ham/main` has the code change (`pkg/a.py`) and no `compute-out/` path. This is the node-to-hub test the task asked for. It goes through `Node.stage`.

## How it was checked

- Not run. `ham compute run` was refused before the job started: "justanotherinternetguy@github's attachments would take more than team.blob_quota_mb (500 MB) on the hub". `ham compute status` showed all four machines online and idle, so the block is the member's blob quota, not the cluster. Following the task rules, the run was left undone and nothing was run on this laptop.
- I planned one job: run the changed test, then remove the exclude from the job's copy and run it again to show it fails without the fix. Anyone with quota can run that command:
  `python3 -m unittest tests.test_board.Board.test_what_an_answer_relies_on_is_handed_in_with_it_and_litter_is_not`
- By reading the code: the pathspec is relative to the worktree root (git runs with `cwd=wt`). It has the same form as the existing `:(exclude){WS}`, so it excludes only the top-level `compute-out/`. The default `--out` writes exactly there.

## Worth knowing

- If a project's base commit already tracks files under `compute-out/` (from an earlier bad landing), `read-tree` keeps them and the exclude does not delete them. The exclude only stops new outputs from being added.
- A custom `--out` inside the worktree (other than `compute-out/`) is still staged. That matches the task's scope.
