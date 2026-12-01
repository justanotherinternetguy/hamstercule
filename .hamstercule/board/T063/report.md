# T063: stream.classify and `python3 -m hamstercule.stream replay`

## What changed

`hamstercule/stream.py` (stdlib only):

- **Classifier, version 1.** `CLASSIFIER`, `KINDS`, `LABELS`, `Kind(kinds, rule, paths)`, `classify(name, args)`,
  `label(kind)` and `shell_kinds(command)` use the names given in the task. `classify` takes a dict, a JSON string, or
  for a Codex command a string or a list of words. It catches every exception and returns `unknown` (rule `error`).
  - Tool names are mapped as the task says for Claude Code, agy and Codex. MCP tools are matched as
    `mcp__<server>__<tool>` (Claude) or `<server>.<tool>` (Codex).
  - Shell commands are never run. The input is capped at 8 KB. A short pre-scan, which knows about quotes, removes
    comments, line continuations and here-document bodies. It hides `;|&<>()` and newlines inside quotes, and it
    returns `unknown` for `$(…)`, backticks and `<(…)`. Then `shlex(posix=True, punctuation_chars=…)` with
    `whitespace_split` splits the text into simple commands and pipeline stages.
  - Wrappers are unwrapped to depth 3: `bash`, `sh` and `zsh` by any path (Codex uses `/bedrock/cross/bin/zsh -lc`),
    plus `env`, `timeout`, `nice`, `command`, `nohup`, `exec`, `time`, `stdbuf` and `xargs`. Structural words, and
    pipeline stages that only filter stdin, add nothing to the result.
  - Output redirection outside quotes is an edit, but not to `/dev/null` and not fd duplication.
  - Inline interpreter scripts, `if/for/while/case`, and unknown programs are `unknown`. If any part of a compound
    command is unknown, the whole call is unknown.
- **Wiring.**
  - `Activity.started(line, kind=None, child=False)` adds to lifetime counters: `total`, `child`, `kinds` (all seven
    LABELS) and `contains`. `reset()` and `take()` do not clear them. `Activity.counts()` returns them.
  - `Activity(trace=[])` adds `[line, label, rule]` for each call.
  - `Stream.pending` tuples now have a fifth element, the Kind. Every place that unpacks them is updated.
  - Claude: `parent_tool_use_id` not null → `child=True`.
  - agy: a call is classified on the first step_update that has parameters, or on the ending update if no update has
    them. A DONE without parameters keeps the Kind from its ACTIVE update.
  - Codex: a `file_change` item is counted once per item id as one edit call, however many files it changes.
    `changed(path)` works as before. A failed patch counts in `failed`.
  - Codex items without an id no longer share one `('started', None)` key. A completed item is matched to the started
    item with the same content; if there is none, it is a new call.
  - `take()`, `files` and `recent` behave as before. The only difference is that `recent` and `calls` now include the
    Codex file_change calls that were not counted before.
- **Replay.** `python3 -m hamstercule.stream replay PROGRAM LOG [LOG ...] [--calls]` prints one JSON line per log. An
  unreadable log prints a line with `error`. The exit code is 0.

`tests/test_stream.py`:

- New class `Classify`, with 4 tests:
  - A table of every tool family for the three programs, including MCP.
  - A table of 37 shell commands, which includes all the cases the task names.
  - Lines from each program fed through `Stream`, with checks that `kinds` sum to `calls`, that a Codex file_change is
    counted once even when `item.completed` repeats, that a call with no id pairs with its own start, that an agy
    DONE without parameters keeps the ACTIVE classification, and that Claude child calls are counted.
  - `replay` of a temporary log plus a missing file, run in a subprocess.
- One existing assertion changed: the Codex stream test now expects `calls: 3` and `file_change: calc.py` in `recent`.
  The task requires this new behaviour; the test was not made weaker.

Choices I made that the task does not specify (small, and easy to undo):

- `other` counts only when nothing else in the call does. `echo ---; cat a; ham check` is labelled `read`, not
  `mixed`. Without this rule, `echo` separators made many plain reads look mixed (Claude logs: 381 mixed calls before
  this rule, 334 after).
- `VAR=/path/ham; $VAR notes` resolves `$VAR` from a literal assignment earlier in the same command. Agents often do
  this; it was the largest source of `unrecognised`.
- Extra rules that the task does not list:
  - `Path` is also used as an agy edit path key. The agy logs from this run use `{"Path": …}` for `edit_file` and
    `write_file`.
  - `tar t` is read and other `tar` modes are edit.
  - `find -delete` and `find -exec` take the kind of the command they run.
  - `[`, `test` and `wait` are structural.
  - `git check-ignore` and `count-objects` are read. `git rm`, `mv`, `restore` and `clean` are edit.
  - `curl` and `wget` are other.
  - Any program given by a path that is not otherwise known (`./x`, `tests/run.py`) is run.

## How it was checked

All runs were on the cluster through `ham compute run`, using `files/check.sh`.

- `python3 tests/run.py -j 16 test_stream`: 21 tests (17 existing and 4 new), result OK (`files/tests.txt`).
- Replay of every saved node log of this run: 29 Claude, 17 agy and 35 Codex logs, copied into `files/` for the job
  (K039) and deleted afterwards. All three exited 0. `kinds` sum to `calls` in every log (`files/replay-*.jsonl`).
  Totals:

  | program | calls | read | search | edit | run | other | unknown | mixed |
  |---|---|---|---|---|---|---|---|---|
  | claude | 1103 | 202 | 188 | 128 | 20 | 22 | 209 | 334 |
  | agy | 828 | 433 | 152 | 142 | 9 | 30 | 26 | 36 |
  | codex | 456 | 87 | 28 | 70 | 29 | 68 | 8 | 166 |

  The behaviour the task names: `replay claude T017.do.1.json` →
  `{"log": "T017.do.1.json", "program": "claude", "classifier": 1, "calls": 80, "child": 0, "kinds": {"read": 16, "search": 13, "edit": 18, "run": 3, "other": 1, "unknown": 5, "mixed": 24}, "contains": {"read": 35, "search": 32, "edit": 30, "run": 4}}`.
- I read the unknown calls in the traces: `files/rules.txt` has label/rule counts per program. Most Claude unknowns are
  real inline scripts (`python3 - <<EOF` edit scripts, `python3 -c`), plus `$(…)` and loops. All 19 agy `parse-error`
  results are commands that agy saved cut off with `…`, so their quotes really are unclosed. `ssh` and one external
  tool stay unknown on purpose.

## Worth knowing

- Claude has a high `mixed` share. The rules follow the task, so `sed -n 1,80p f; grep -n x f` is read+search. A later
  metric probably wants `contains` rather than the exclusive label.
- Agents often edit files with `python3 - <<EOF` scripts, and these are `unknown`. Per T051 §2, a whitelisted `ast`
  read of literal `Path(...).write_text` would be the next coverage gain. That needs a classifier 2.
- In this repo, `compute-out/` is tracked: two `probe.log` files are committed. I removed it with `rm -rf` by mistake
  and restored it with `git checkout`. Nothing outside the two scope files changed.
