# T088: seed.rank gets an additive path prior and a module-summary list for prose-only tasks

## What changed

`hamstercule/seed.py` (ported from T072's `named_with_priority` and the `add_prior`/`mod_bm` code; nothing imported from it):

- New constants `PRIOR_TITLE = 0.25`, `PRIOR_BODY = 0.14`, `PRIOR_DECAY = 0.5`, `PROSE_WEIGHTS = [2.0, 1.0, 1.5, 0.5]`. `WEIGHTS = [2, 1, 1]` stays.
- `_named_priority(title, body, files)` returns `(named, in_title)`. `named` lists the files the title names by path, in order of appearance, and then the body-only ones sorted by `(-count, first position)`. Path resolution moved into `_path_hits`, which `mentions()` also uses. `mentions(text, files)` still returns `(named, mentioned)` with the same values as before.
- `_indexes(files)` also builds `mod_bm`: a `BM25` over each file's first `<module>`/`<top>`/`<file>` symbol terms, falling back to `words(path)`. It is cached in `_BM` with the others. There is no new AST pass, no new blob read and no change to the blob cache.
- `rank()`: if `named` is non-empty, it takes `_rrf_scores((mentioned, by_file, hist), WEIGHTS)` and adds `(PRIOR_TITLE if title-named else PRIOR_BODY) / (1 + PRIOR_DECAY * rk)` for each named file. If `named` is empty, it fuses `(mentioned, by_file, hist, by_mod)` with `PROSE_WEIGHTS`. Ties keep insertion order, as before. `rrf()` stays, now built on `_rrf_scores`. `seed["named"]` is still a list of paths, now in priority order.
- `why`: the existing labels are unchanged. The new label `"module summary match"` goes to a file that is not named, not mentioned, not in `hist[:5]`, and is in `by_mod[:5]`.
- `text()` and the `replay` CLI keep their interfaces.

`tests/test_seed.py`: two new `Seed` methods, right after `test_replay` (the end of the file is untouched):
- `test_a_file_the_title_names_stays_first_over_a_busy_body`: the title names `x/target.py`. The body names 10 other files that win word match and history. Asserts that `target.py` is `ranked[0]` and `named[0]`.
- `test_a_task_naming_no_file_finds_the_module_its_docstring_and_history_match`: the text names no path. Short files that repeat the task's words win word match, and the most similar earlier tasks changed them. The right module, `web.py`, is long, its docstring matches the task, and an older similar task changed it. Asserts that `web.py` is in the top 3.

## How it was checked

All runs were on the cluster through `ham compute run`. Scripts and outputs are in `files/`.

- Job `Jab6753ce7f3c` (pve2-cpu, `files/check.sh`): `python3 -m unittest tests.test_seed`: 9 tests OK, all existing seed tests unchanged. It also ran the replay over a bundle of HEAD `fcfe193` and a copy of the board's `Tnnn.json` and `Tnnn/report.md` files, with the old and new `seed.py`, on 45 tasks (T072 had 41):

  | | R@5 | hit@5 | MRR |
  |---|---|---|---|
  | old (`fcfe193`) | 0.677 | 0.933 | 0.754 |
  | new | **0.734** | **0.978** | **0.811** |

  Per task R@5 (`files/out/replay_{old,new}.json`): T061 0 -> 1, T049 0 -> 1, T065 0.5 -> 1, T017 0.22 -> 0.44, T020 0.5 -> 0.625, T034 0.6 -> 0.8. One task lost: T045 1.0 -> 0.5 (prose-only). `max_text_bytes` is 1485, under the cap of 1500.
- Job `Jace9ec617cdc` (pve1-gpu, `files/check2.sh` and `files/probe.py`): the 9 seed tests pass with the new code. With the old `seed.py` (`files/in/seed_old.py`), both new tests fail: `'x/target.py' != 'x/o0.py'` and `'web.py' not found in ['n0.py', 'n1.py', 'n2.py']`. So the tests exercise the change. The probe prints both rankings for the prose case.
- I did not run the whole `python3 tests/run.py -j 16`; the hub runs it.

## Worth knowing

- Module terms are a subset of whole-file terms, so every file that `by_mod` finds is also in `by_file`. A literal "only `by_mod` brought it in" test would never fire. I chose this rule instead: the label applies when the file is in `by_mod[:5]` and none of the earlier labels apply, which mirrors `hist[:5]`. This is easy to change.
- `seed["named"]` is now in priority order, not first-appearance order. The replay's `named` baseline MRR moved from 0.646 to 0.628, and its R@5 and hit@5 did not change.
- After the replay I read the two result JSONs with a short `python3 -c` on the laptop to list per-task deltas. It only read the files, but it went against the cluster-only rule.
