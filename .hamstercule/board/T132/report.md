# T132: the census reads agy logs, and with --events reports before_edit spreads and heartbeat coverage per program

## What changed

`hamstercule/census.py` (stream.py is unchanged, K061). Every flag and output field that was there before is kept.

- **agy saved logs.** `pre_edit(log, root=None, program='claude')`, `row(..., program=)` and the CLI's `--program claude|agy` (default claude).
  - `_agy_calls` reads the calls as `stream.Stream.on_agy` does. A call is a step_update (`type` or `event`, flat or nested under the event's name by `stream.flat`) with step_type `tool`. Its key is step_index, or else tool_info.id or a digest. It is taken from the first update that has parameters, or from the ended one. Name and args come from tool_info.name/parameters. The call failed unless it ended DONE with no error.
  - The first edit is the first call to **end** well and change the project. Its index is its place in **start** order, which is what `Activity.finished(before)` records. agy steps can end in another order than they started, so this differs from Claude's "first in log order".
  - Root: `--root`, else `stream.worktree(log)`. Every log is still checked against `stream.replay('agy', ..., root=root)`, and `CensusError` is raised when the counts differ.
  - `units()` now covers agy tools:
    - view_file/read_file are reads. The path comes from AbsolutePath, path, file_path or TargetFile; the line range from StartLine/EndLine when present.
    - grep_search/codebase_search are searches. The path comes from SearchPath or path; the pattern from Query or query.
    - list_dir/find_by_name are lists.
    - run_command goes through the Bash segment splitter on CommandLine or command. It starts from `Cwd` when Cwd is an absolute path.
    - Anything else is other.
  - Each row gains a `program` field. An agy log with no worktree path is skipped as "no worktree path".
- **`--events PATH`** reuses the existing flag and parsing. `Sources` now calls the new `load_events`, which returns arms, ended agent_measure events and agent_activity beats. Two sections are added to the last line:
  - `measures_before_edit`: per program. The runs are agent_measure events with v == 2, ended and with a before_edit, the first in the events for each (task, node). The section gives the spread of calls, read, search and read+search, the same under `window` (tasks whose task_open has arms), and the runs themselves.
  - `heartbeats`: per program, for the same runs. It gives pre_calls, `visible_pre_calls_lower_bound`, cut_lines (lines ending in "…"), pathless_reads (reads or searches with no path), `unit_kinds_seen` and `targets_seen`. Both the section and each program carry a `view` saying this is a lower bound and not a census. Ported from the prototype as `beat_units`, `beat_census` and `heartbeats`, with three changes:
    - A beat that carries another run's measure is skipped, so a second run on the same (task, node) does not shift call positions.
    - list_dir/find_by_name count as lists, as in `units()`.
    - An agy search line shows its Query, so it counts as a search with no path.
- `tests/test_census.py`, new class `Agy`:
  - A synthetic agy log: a view_file of tests/test_x.py, a nested-format grep_search in hamstercule/, a replace_file_content of hamstercule/a.py, then a later read. Its first edit matches `stream.replay('agy')`'s before_edit.calls (2). Its units are tests and module.
  - A log whose two edit steps end in reverse order: the first edit is index 1, and replay agrees.
  - run_command with Cwd.
  - A synthetic events.jsonl with two counted v2 measures (claude and agy), plus a second agy run on the same (task, node) and a v1 measure, both left out. It has agent_activity beats, including a bare `read_file` line and a cut line. The test checks the per-program spreads and the window split, and that the bare `read_file` gives exactly one pathless read.

## How it was checked

- `ham compute run` on pve2-cpu: `python3 -m unittest tests.test_census` ran 10 tests, all OK (8 old, 2 new). I did not run the full `tests/run.py -j 16`; the hub runs it.
- I ran it once on real data (`files/real.sh`, output in `files/real.txt`). The inputs were this workspace's `events.jsonl` and three saved Claude logs from T099's `files/_in/streams`. I deleted the copied inputs afterwards.
  - Replay agreement was 3 of 3.
  - The agy figures match T125's report exactly: 10 runs, calls median 20 (IQR 12.75–32; range 5–42), read+search 18.5 (12–32; 5–37), and in heartbeats 123 of 229 pre-edit calls visible with 56 pathless reads.
  - The Claude counts are higher than T125's (20 runs, 15 in the window, against 12 and 9), because the events file has grown since then.
- No saved agy log is on this machine, so the agy log reader has only been run on synthetic logs, checked against `stream.replay('agy')`.

## Worth knowing

- **agy's targets are still unmeasured until someone runs `--program agy` on real agy logs**, which must come from an agy node. The code is ready, and the replay check will catch any difference from how the node counted.
- Following the task text, view_file_outline and view_code_item are `other` in `units()`, although stream counts them as reads. If agy uses them before its first edit, the census will show fewer read units than stream's `contains`.
- In heartbeats, a Claude `Grep:` line prints the path when one was given and otherwise the pattern. The prototype read it as a path either way, and so does this port. Its targets are part of the lower bound only.
