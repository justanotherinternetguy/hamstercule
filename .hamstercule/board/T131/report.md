# T131: census checks module reads against the seed and code map, and counts read bytes at the base commit

## What changed

`hamstercule/census.py` (stream.py is not changed, K061):

- **What the hub named.** `where_to_start(text)` returns the body of a prompt's `## Where to start` section, up to the next `## ` heading.
  - `seed_index(prompt_text)` reads seed.text's lines (- `path` (why): `sym` :12, …) and returns `{path: [lines]}`.
  - `map_index(map_text)` reads codemap.build's format (- `path` (NL) — doc, then indented `name:line` items) and returns `{path: [lines]}`. TOC lines like `Intro (:1)` and `- … and N more` are not read as items.
  - `named(unit, seed_idx, map_idx)` returns seed_file, seed_sym, map_file and map_sym. It accepts a row unit dict or a `Unit` and uses the clamped `lines` when the unit has them. A field is None when its index is not known. A `*_sym` is also None for a tail read whose file length is not known.
- **Inputs.** `Repo(path)` takes a git directory, or a bundle, which it clones with `--mirror` into a temp dir that `close()` removes.
  - `file_lines(base, path)` is cached. It returns the lines as bytes, or None when there is no such blob. It uses `git show base:path` after a `cat-file -t` check, so a directory or a missing path gives None.
  - `code_map(base)` is cached. It runs a detached `git worktree add` in a temp dir, then `python -c` with `codemap.build(Path('.'), instructions.MAP_BUDGET or 5000)` from that commit's own code (PYTHONPATH dropped). It always runs `worktree remove --force` and `prune`. It returns None when the commit had no `hamstercule/codemap.py`, or when the build failed (with a stderr line).
  - `Sources(repo, state, prompts, events)` reads the task_open `arms` per task and gives `task(tid)`: `{base, arms, window, seed_on, seed_idx, map_on, map_idx}`.
    - map_on comes from `arms['map']`. Without arms (and only when --events was given), map_on is true when codemap.py exists at the base.
    - When the map is off, `map_idx = {}`, so map_file is False and not null.
    - A base that is in the state but not in the repo prints a warning and becomes null.
- **`row(task, log, root=None, src=None)`.** With a base, each read gets `lines` (clamped; a negative lo counts from the end), `bytes` (line bytes + 1 each) and `whole`.
  - A read of a path that is not at the base costs its call's share.
  - Search, list, ham and git units get the call's `out_bytes` shared over the call's RS units.
  - Each module read gets seed_on and map_on, plus the `named()` fields.
  - The row adds `base`, `arms`, `window`, `seed_on`, `map_on`, `first_edit_file_read_before` and, with a base, `distinct_read_bytes` (`{class: bytes}`, each line once per task).
- **`summary()` additions:**
  - `module_reads`: the 8 keys asked for, plus `unknown_seed` and `unknown_map`. A count counts only known True values, so missing inputs are never counted as "not named".
  - `module_reads_seeded_tasks`.
  - Over rows that have a base: `tasks_at_base`, `bytes_per_task` per class, `harness_bytes_per_task`, `distinct_read_bytes_per_task` (module, tests), and `module_read_shape` / `tests_read_shape` (whole_file, from_line_1_partial, range_lines, distinct_files_per_task).
  - `first_edit.file_read_before`.
  - LIGHT already preferred `lines`. Because reads now get clamped `lines`, a Read of a short test file counts as a test head.
- **CLI:** new flags `--repo`, `--state`, `--prompts` and `--events`. The last line gets `splits`: all, window, prewindow, seed_on, seed_off, map_on and map_off, each a `summary()`. A row with an unknown value (null) is in neither half of a split.

`tests/test_census.py` adds tests for:
- `seed_index` and `map_index` on fixed strings in each format;
- `named()` with the range in and out of a seed line, and with clamped `lines` overriding lo/hi;
- a tiny git repo. Three overlapping reads (`sed 2,5p`, `sed 4,8p`, `tail -n 3`) count their shared lines once. A whole short test file is a LIGHT test head. Without Sources there are no bytes.

## How it was checked

One compute job, J5383e7bef614 on pve1-gpu (`files/job.sh`, output in `files/job.log`, inputs in `files/inputs.txt`):

- `python3 tests/run.py -j 4 test_census`: 8 tests, OK.
- The CLI on 64 saved Claude logs with every input (prompts, a bundle of HEAD, board state.json, events.jsonl):
  - exit 0, replay agreement 40/40, 24 logs skipped (no project edit);
  - two runs byte-identical;
  - no `census-*` temp dirs left behind.
- The same logs with no flags: exit 0. Every seed and map field is unknown, there are no bytes, and every split but `all` is empty.
- The results match T125's: distinct bytes read per task have a median of **31.5 KB of modules and 9.2 KB of tests** (T125: 31 KB and 10 KB).
  - Of 309 module reads, the seed named the file in 87 and a symbol in range in 42. The map named the file in 119 and a symbol in range in 33. Neither named the file in 159.
  - The map turns on at base 49a0e4e (the commit that adds codemap.py), from T063 on.

I did not run the whole `tests` check (the hub runs it).

## Worth knowing

- "Window" means "has task_open arms", as the task defines it. T126 and T136 have no arms but are later than the A/B tasks, so `prewindow` holds every task without arms. It is not only the tasks before the A/B.
- Without `--events`, `window` and the pre-window map rule are unknown, so `map_on` is null when no arms are known.
- To fit the 20 MB job cap, T097, T124 and T046 (21 MB of logs) were left out of the check run. The 68 MB of inputs were deleted after the job.
