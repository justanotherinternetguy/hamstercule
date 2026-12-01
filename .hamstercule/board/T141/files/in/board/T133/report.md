# T133: seed replay scores an eval slice by commit (--after SHA) and a paired candidate pack (--select NAME)

## What changed

All in `hamstercule/seed.py`, offline replay only. `rank()`, `choose()`, `text()`, `pack()`, `pack_text()` and `_named_first()` are unchanged.

- `replay(repo, board, pack_budget=0, after=None, select=None)`. The CLI `replay` gets `--after SHA` and `--select NAME` (`choices=sorted(SELECTORS)`). If neither flag is given, the result keeps the same keys in the same order.
- `--after SHA`: `_after()` resolves the SHA with `git rev-parse --verify --quiet SHA^{commit}`. An unknown SHA raises `ValueError`, and the CLI exits 2 with a usage error. A row is in the eval slice when its commit is not in `git rev-list SHA`. This adds `res["after"]`, `res["eval_ids"]` (in commit order), `res["eval"] = {n, fused, named}` and, with `--pack`, `res["pack"]["eval"]`.
- `_pack_row` is split into two functions. `_pack_inputs(repo, t, sd, files)` returns texts, tests and hunks once per task. `_pack_row(t, order, files, budget, texts, tests, allh)` takes the order as a parameter, so base and cand use the same inputs. `_pack_slice(packs)` now takes the pack dicts of a slice, and `replay` builds the slices (`all`, `held_out`, `post_t089`, `eval`) as row lists.
- `SELECTORS = {"bm25": _sel_bm25}`. The ctx has repo, task, earlier, seed, files, texts and named, and `replay` builds it only when `select` is given. `replay` raises `ValueError` in three cases: the selector's order does not start with `ctx["named"]`, `select` is given with `pack_budget <= 0`, or the selector name is unknown. The CLI reports these as usage errors.
- With `--select`, each row's `pack` gets `cand`. `res["pack"]` gets `select`, `cand[S]` and `paired[S]` for each slice. `_paired` computes the paired summary over rows with hunks > 0. Ties go to the first task in commit order, and `max(max d, 0)` is subtracted for `net_without_largest_gain`.
- `tests/test_seed.py`: there is one new test, `test_replay_slices_by_commit_with_after_and_pairs_a_selected_pack`. It uses a repo where T005 lands after T009. It checks these things:
  - With no new flags, the key lists of the result, its rows and `pack` are exact, and `main` prints exactly the summary JSON.
  - `--after` with a short SHA gives `eval_ids == [T005, T012]`, and the eval means and slice are correct.
  - `--select bm25` gives cand == base on every row and on every slice, and all paired values are zero.
  - `_paired` gives the right result on hand-made rows that differ.
  - These calls fail: `--select` without `--pack`, an unknown `--after`, and an unknown selector.

## How it was checked

There was one compute job, Jf7ef525d7fa2 on pve2-cpu. Its log is in `files/job_Jf7ef525d7fa2.log` and its script is in `files/job.sh`. The script's inputs (a `git bundle` of HEAD 1667ea0, the board records of the landed tasks, and the old seed.py) were removed after the run because they are 4.3 MB. `job.sh` shows how to make them again.
- `python3 tests/run.py -j 16`: 557 tests OK.
- I ran replay on the real history with the old seed.py (HEAD) and with the new one. Without the new flags, stdout is byte-identical with no pack and with `--pack 4500`. The `--out` full JSON at `--pack 4500` is also byte-identical.
- `--pack 4500 --after 85058f3` gives these results:
  - `eval_ids` = T107 T115 T110 T111 T116 T106 T102 T093 T103 T108 T119. These are the 11 tasks that T126 found by commit position, with T093 and T108 among them.
  - `pack.eval` = 44/198 = 0.222, with hit@1 5/11 and hit@3 7/11. This is T126's frozen 4500 B baseline.
- Adding `--select bm25`: `cand.eval == eval`, and `paired` has up = down = net_hunks = 0 on every slice. In `paired.eval`, `largest_task` is T119, and `pooled_without_largest_task` is 0.347 for both base and cand.
- `--after 0000000` exits 2 with "no such commit".

## Worth knowing

- `paired.*.largest_gain_task` is the first task in commit order when every delta is 0, so with bm25 it means nothing. Read it only when `up > 0`.
- `res["after"]` is the full SHA even when a short one is given.
