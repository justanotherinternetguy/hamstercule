# T147: the census expands simple shell variables in paths

## What changed

- `hamstercule/census.py`: `_bash` already remembered bare `NAME=value` segments (with or without `export`). Now a
  new `_expand` replaces every `$NAME` / `${NAME}` that a remembered assignment holds in **every** word of a later
  segment of the same call, before the program is taken and paths are resolved and classed. Unknown variables are
  left as they are.
  - A value that has a command substitution (`$(...)` or a backtick) is not remembered, and it drops an earlier
    value of the same name. So `X=$(pwd); cat $X/a.py` keeps the path `$X/a.py` (other-project, as before).
  - A value can use an earlier variable (`F=.hamstercule/board/T066/files; G=$F/_in; du $G` gives board).
  - The old special case "`$H` as the first word" is removed. The general expansion covers it:
    `H=/p/bin/ham; $H notes` is still `ham`.
- `tests/test_census.py`: `test_bash_segments_by_class` has new asserts for `$H/events.jsonl` -> board,
  `${H}/prompts/T066.do.md` -> instructions, a chained/exported variable -> board, `$(pwd)` and backtick values not
  substituted, and `${H} notes` -> ham.

## How it was checked

One job (Jb902df26e91f, pve2-cpu, `files/job.sh`; the output is in `files/job.log`, the inputs are in `files/inputs.txt`):

- `tests/run.py test_census`: 10 tests OK.
- First the provisional claim was confirmed. The old census (e4ef1ce0) classes `H=.hamstercule; grep x $H/events.jsonl`,
  `$H/prompts/T066.do.md` and `F=.hamstercule/board/T066/files; du $F/_in` as other-project. The new census classes them
  as board, instructions and board. `X=$(pwd); cat $X/a.py` stays other-project, and `H=/p/bin/ham; $H notes` stays ham
  in both.
- Replay stays deterministic: the new census ran two times on 18 saved Claude logs, and the outputs are byte-identical (`cmp`).
  The CLI exits 0, so replay agreement is unchanged.
- Old vs new on those 18 logs (`files/compare.py`): 430 pre-edit calls and 1283 units. 19 calls had changed units, and 34
  units moved: 31 other-project -> board and 3 other-project -> outside (`H=/home/.../hamstercule; sed ... $H/hamstercule/executor.py`,
  which is a file outside the worktree). I read each moved unit in `job.log`. Each one is a path built from a
  variable, and its new class is correct. No other unit moved. `O=compute-out/J.../$F` correctly stays other-project.
  On these logs, the summary's answered units go from 183.33 to 203.33, and calls_wholly goes from 47 to 56.
- T066's log (the source of T142's 5 misses) is not on this node, so I did not re-score T142's audit itself.

## Worth knowing

- `shlex` (posix) removes quotes before the census sees the words. Thus a single-quoted `'$H'` is also expanded.
  This changes only a grep pattern's `detail` text, not a path's class.
- Assignments are remembered only from assignment-only segments, as before. A prefix such as `H=x cmd $H` does not
  set H for its own arguments, which is what the shell does too.
