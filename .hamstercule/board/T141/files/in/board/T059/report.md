# T059: hamstercule/seed.py

## What changed

- New stdlib-only module `hamstercule/seed.py`, ported from T053's `files/seed_eval.py`. It keeps only the method
  T053 recommends: `rrf(mentioned, by_file, hist, weights=[2, 1, 1])` with k=10. There is no log analysis.
  - `index(repo, sha, cache=None)` reads the tree with `git ls-tree -r -l -z` and `gitio.read_blobs`, with no
    checkout. It keeps files with the listed text extensions, and `bin/` files only when they start with a python
    shebang. Files under `.hamstercule/` or `compute-out/` are skipped, and so are files of 200 KB or more.
    - Python files get one symbol per def/class from `ast`, plus `<module>`. A file that fails to parse gets a
      single `<module>` symbol and does not raise.
    - Markdown files get one symbol per heading, plus `<top>`. Other text files get one `<file>` symbol.
    - Symbols are memoized in memory per (blob sha, path), and each index per commit sha (the last 8 are kept).
      With `cache`, each blob is also stored as `<cache>/<blob>.json` = `{path: symbols}`. The path is part of the
      key because the terms include the path.
  - `rank(title, body, files, earlier, n_files, n_syms)` returns `files` (path, why, syms), `notes`, `ranked` and
    `named`, as the task specifies. Each note also carries the earlier task's `title`, because `text` prints it.
  - `choose(ws, st, title, body, ...)` indexes `refs/heads/ham/main` with the cache at `ws.p("local", "seed")`.
    `earlier` comes from the items in `st["items"]` whose `landed` is a sha, ordered by `done`, then by task number.
    Their changed files come from `git diff --name-only --no-renames <landed>^1 <landed>`, cached in memory and in
    `local/seed/diff-<sha>.json`. The function returns `{}` when `n_files <= 0`, when ham/main is missing, or on
    any exception. It does not import `board`, so `MAIN` is a copy of `board.MAIN`.
  - `text(seed, cap=1500)` writes the `## Where to start` section in the format the task gives. When it is over
    the cap, it drops notes from the end, then files from the end.
  - `python3 -m hamstercule.seed replay --repo <dir|bundle> --board <dir> [--out f.json]` ports `landed_tasks` and
    `metrics`. It prints the summary JSON (`n`, `fused` and `named` means of R@5, hit@5, P@5 and MRR, and
    `max_text_bytes`). `--out` gets the same summary plus a row for each task.
- New `tests/test_seed.py`, 4 tests. They build a temporary repo with 3 Python files, a broken Python file, a
  README and two landed `Tnnn:` commits with board fixtures, and use a stub `ws`. They check that:
  - a file named in the task ranks first, and a file changed by a similar earlier task comes second;
  - symbol lines match the `def` lines;
  - the broken file is indexed as `<module>`, and the blob cache is written and read back;
  - the notes carry the first bullet of `Worth knowing`;
  - `text` stays under 1500 bytes, and under a 300-byte cap it drops the notes;
  - `choose` returns `{}` when `n_files=0` and when ham/main is missing, and `text({})` returns `""`;
  - `replay` runs on the fixture.

## How it was checked

- `ham compute run -- python3 tests/run.py test_seed` on pve2-cpu: 4 tests, OK (`files/test_run.log`). The first
  run had one failure. Both tests use the same blobs, so the cache-file assertion found them in the in-memory memo
  and no cache file was written. The test now clears the memo first. The code did not change.
- Replay on this run's history: I bundled HEAD (c5798a0) and staged copies of `board/T0*.json` and `T0*/report.md`,
  then ran it with `ham compute run` (job J85cfea2a7562, pve2-cpu). Result: `files/replay_summary.json`. Rows for
  each task: `files/out/replay.json`.

  | ranking | n | R@5 | hit@5 | P@5 | MRR |
  |---|---|---|---|---|---|
  | fused (seed) | 32 | **0.630** | **0.938** | 0.388 | 0.712 |
  | paths named in the task (baseline) | 32 | 0.410 | 0.656 | 0.244 | 0.555 |

  The largest `text(seed)` was 1459 bytes. Both thresholds are met (R@5 ≥ 0.60, hit@5 ≥ 0.90), and the baseline is
  below the fused ranking on every metric. T053 measured 0.665 / 0.968 on 31 tasks.
- I removed the staging copies (`files/_in`, about 3.4 MB including the bundle) after the run. They are not handed in.

## Worth knowing

- The scores are a little below T053's. I did not isolate the cause. The differences I know of:
  - The task's filter keeps `bin/` files only when they have a python shebang. All of this repo's `bin/` scripts
    are `sh`, so they are no longer indexed. The reference's operator precedence kept every `bin/` file.
  - The gold set and the history use `--no-renames`, so a renamed file counts under its old name, which existed at
    the parent.
  - There are 32 tasks here, against T053's 31.
- The weakest tasks are the broad ones that change many files (T013, T017, T037). The fused list also often holds
  `plan.md` and `INFO.md` because of word matches.
- Nothing calls `choose` yet. Wiring it into `board.issue` and `render.closing`, and adding the `[seed]` config, is
  the follow-up T053 describes. The board item's landed field is assumed to be the landed commit sha, which is what
  the hub sets (`res["landed"]`).
