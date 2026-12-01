# T130: hamstercule/census.py, a pre-edit read census of saved Claude logs

## What changed

- New `hamstercule/census.py`, ported from T125's prototype (`board/T125/files/census.py`). It is stdlib only and uses `hamstercule.stream` read-only. `stream.py` is not changed. The interface uses the names the task gives:
  - `Unit(kind, paths, lo, hi, detail)`, a frozen dataclass.
  - `units(name, args, root)`: one unit per Read/NotebookRead/Grep/Glob/LS call, one `other` unit per Task/Agent call. A Bash call gives one unit per shell segment, with the prototype's rules for read/search/list/ham/git/other.
  - `CLASSES`, the class regexes (`MODULE`, `TESTS`, `DOCS`, `INSTRUCTIONS`, `BOARD`), `target(path)` and `targets(unit)`.
  - `pre_edit(log, root=None) -> (root, calls, first)`. It raises `CensusError`, naming the log, when `first` differs from `stream.replay`'s `before_edit.calls`.
  - `row(task, log, root=None)`.
  - `HARNESS`, `outline(pat)` and `LIGHT(u, cls)`. `LIGHT` uses `u['lines']` when a row has it, else `(lo, hi)`.
  - `summary(rows, answerable=LIGHT)`: pre_calls, units, pooled_units/pooled_share, task_median_share, calls_single_target, answered, segment_units_vs_contains, first_edit, per_task. Each per_task row also holds `calls_wholly`.
  - CLI: `python3 -m hamstercule.census LOG... [--root DIR]`. It prints one sorted-key JSON line per counted log and a last line `{"summary", "skipped", "replay_agreement"}`. A log whose first edit disagrees with replay prints `{"task", "log", "error"}`, is listed in `replay_agreement.differ` and makes the exit status 1.
- Changes from the prototype. Each is small and can be undone:
  - Here-document bodies are cut out, and the commands after the end line are still parsed. The prototype dropped everything after the first `<<`.
  - `git -C DIR` applies only to that git command. `git grep` is parsed like grep (its pathspec gives the paths, and its detail is `git grep|pattern`).
  - `cd ~…` makes the later relative paths `<outside>`.
  - An assignment-only segment (`H=/…/bin/ham`) is remembered, so `$H notes` counts as a `ham` unit. In the 5 real logs, 15 `$H …` units were `other` before this change.
  - Calls are collected as `stream.Stream` collects them: a tool_use id is ignored while it is still open, and a `permission_denied` event fails the call. The census index therefore uses the same rules as replay.
  - When there is no `--root` and no absolute init cwd, `pre_edit` returns `first=None` and does not run the replay check. The CLI then skips the log with "no init cwd".
- New `tests/test_census.py` (5 tests) covers the five cases the task lists, plus `$H recall` and a patched `stream.replay` that disagrees (exit 1, log named).

## How it was checked

- Compute job J6d7bf43844d3 on pve2-cpu, Python 3.13.5 (`files/check.sh`, `files/job.log`):
  - `python3 tests/run.py -j 8 test_census test_stream`: 38 tests, OK.
  - The CLI ran twice over 13 real saved Claude logs from this node (T041, T102, T104, T107, T114, T122–T129). Both runs exited 0, and `cmp` found the outputs byte-identical. The output is in `files/census.jsonl`. The input logs were deleted after the job to keep the hand-in small.
  - Replay agreed on 5 of 5 logs (T102, T107, T114, T124, T126). The other 8 were skipped as "no project edit" (question and research tasks).
  - T102, T107 and T114 have 12, 2 and 20 pre-edit calls, which fits T125's window range of 2–20.
- I did not run the whole `tests` check here (`python3 tests/run.py -j 16`). The hub runs it.

## Worth knowing

- In the 5 real logs, the segment units are 1.53× stream's `contains` read+search (179 vs 117). T125 found 1.61×.
- `LIGHT` with no `lines` treats a `Read` with no limit as lines 1–2000, so it is never a test head. The prototype clamped this range to the file's length at the base commit. Its numbers will match again only after a later task adds `lines`.
- `answered` and `calls_single_target` count only read/search/list/ham/git units, as the prototype does. A call that is a git log plus a python script counts as wholly answered.
