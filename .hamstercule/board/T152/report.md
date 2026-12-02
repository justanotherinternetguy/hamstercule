# T152: CLASSIFIER 3

## What changed

`hamstercule/stream.py`: `CLASSIFIER = 3` (the header comment says what 3 changes). The new `RULES_DIGEST` is
`2f8592fd6d8fa4aa`.

1. **`( ... )` subshell groups.** `_commands` now gives a group's `(` and `)` as markers between the pipelines.
   `shell_kinds` reads the commands inside as ordinary stages. At `(` it saves `cwd`, the pushd stack and the
   depth of open loops and ifs; at `)` it restores them, so a `cd` inside the group does not move the paths after
   it. A `(` counts as a group only where a command can start: at the beginning, after `;`, `&&`, `||`, `&`, `|`,
   a newline or `(`, or after `if`, `then`, `do` and the other flow keywords. These stay
   `unknown shell.control-flow`:
   - a function (`f()`, `f () {`);
   - a case (`a)`, `(a)`, `;;`);
   - an unmatched or unclosed parenthesis;
   - a group that starts or ends inside a loop or an if.

   A redirection after `)` (`(a; b) > out`) is an edit of `out`, as in v1.
2. **`$( ... )` substitutions.** `_scan` uses a new `_close` to find the closing `)`. It handles quotes and
   nested `$(`. `_scan` keeps the inner command aside and puts a private-use mark in the text. Each stage
   classifies the substitutions in its own words and redirection targets with `shell_kinds(depth + 1)` and merges
   the results into the stage, as `ssh` does. The paths it writes count, joined to the outer `cd`. Other rules:
   - A path or `cd` target built from a substitution is not known.
   - A `$X` set earlier by `X=$(...)` does not count the substitution a second time.
   - If an inner command is unknown, the stage is `unknown shell.substitution`.
   - Backquotes, `$(( ))`, `<( )` and an unclosed `$(` stay `unknown shell.substitution`.
3. **Inline Python, names assigned more than once.** The rule applies to a name whose every binding is a
   module-level `NAME = ...`. At each use, the name takes the value of the last such assignment before it. The
   same applies to `os.chdir` arguments and the Path checks on `.open`, `.rename` and `.replace`. Inside a
   function body the name stays unresolved, because the body runs later. A name with any other binding (in a
   loop, a branch, `+=`, a function, `global`) stays unresolved. A name bound once is resolved as in v2. For
   T041's shape (`p=...; write; p=...; write`) the result is `edit` with both paths.

`_close` is added to the functions that `_rules_digest` hashes.

`tests/test_stream.py`:
- The PINNED table now has `3: "2f8592fd6d8fa4aa"` beside v1 and v2.
- The five Claude commands from K078 are in the V1 table, with the labels that T080's replay of `a92090f` gave
  them (mixed, run, read, mixed, read).
- New cases for groups (cd scoping, redirection, loops), for functions and cases that stay unknown, for `$( )`
  (both of the task's examples, a for list, nested, `cd $(...)`, `X=$(...)`, unknown inner, backquotes and
  arithmetic), and for reassigned Python names.
- `ls $(pwd)` is now `search`. `p='a.py'; p='b.py'; open(p,'w')` now gives `b.py`. The replay line says
  classifier 3.

**`hamstercule/metrics.py` (outside the declared scope, needed by the task's own requirement):**
- New constant `PREREG_CLASSIFIER = 2`. The five `prereg = (v == stream.CLASSIFIER)` tests now compare with it.
- Why: at HEAD, an A/B block counts as pre-registered only if its runs' classifier is the *current* one. With
  CLASSIFIER 3, every v2 block of the closed seed x code-map A/B prints "(not pre-registered)" and its verdict
  becomes "not pre-registered".
- `tests/test_metrics.py::Arms.test_versions_are_kept_apart` asserts that v2 is pre-registered, so the `tests`
  check would fail without this fix.
- PREREG, AMEND and AMEND-2 already say "CLASSIFIER 2" is unchanged. Their dicts and digests are not touched.

## How it was checked

All runs were on pve2-cpu (Python 3.12.3). The details are in `files/jobs.md`.

- **J098c80781750**, on the code as handed in: `python3 tests/run.py -j 8 test_stream test_metrics` ran 68 tests,
  all OK. `CLASSIFIER` is 3 and `RULES_DIGEST` is `2f8592fd6d8fa4aa`, the pinned value. These tests cover the
  three behaviours the task names:
  - `(git cat-file -e x || git fetch o); git show x` is `read`;
  - the `for ... echo "$f: $(grep -rnw ...)"` loop is `search`;
  - v3 is pinned beside v1 and v2.

  The V1-subset test passes with the five K078 commands added.
- **Jaef1347a135b**: `ham metrics` and `--json` on a copy of this workspace's events, state and board descriptors,
  run three ways:
  - HEAD's code;
  - v3 stream with HEAD's metrics.py: every A/B block changed, as described above;
  - this worktree: `--json` A/B blocks equal to HEAD's, and **no text line differs**.

  So the closed A/B prints the same blocks as before.
- **Not run: the v2-vs-v3 replay over the 82 saved Claude logs** (`files/compare.py`, `files/check.sh`). The first
  attempt stopped on a bug in my script. After that the hub refused every upload, even a bare `echo ok`, because
  the team's attachment quota (`team.blob_quota_mb`, 500 MB) was full. The codex and agy logs T080 used are no
  longer on this machine.
- **The invariants ("no v2 kind replaced", "no v2 label becomes unknown") hold by construction, from reading the
  code, not from a corpus run:**
  - v2 returned unknown for any command with an unquoted `(`, `)`, `;;`, `$(` or backquote. For every other
    command, `_scan`, `_commands` and `shell_kinds` do the same in v3: the new branches need one of those
    characters.
  - In `_python_effects`, names bound once resolve as in v2. Names bound more than once were never resolved in
    v2, and v3 only adds values for them. So a v2 result can only gain paths, or (via a Path receiver) turn into
    `edit`. That is case 3.
- **K078's "confirm on HEAD first":** I did this by reading HEAD's code, not by a run. HEAD's `shell_kinds`
  returns `shell.control-flow` for any `(` operator token. All five commands (full text taken from the saved
  logs) have one, and T080's `changes.json` records them as v2 `unknown shell.control-flow`.

## Worth knowing

- To replay the corpus once the quota frees: stage the inputs under `files/in/` as the header of `compare.py`
  says, then run `SKIP_METRICS=1 sh .hamstercule/board/T152/files/check.sh`. The script prints every v2-known
  call that v3 changes. Expect only unknown→known, plus path changes from reassigned Python names.
- `metrics.py` (on `PREREG`, the `exclude` text) still says "classifier v != CLASSIFIER". `PREREG_CLASSIFIER` is
  that CLASSIFIER, frozen at 2. v3 runs get their own blocks, marked "(not pre-registered)", as v1 runs already
  did.
- Any later classifier bump would break the A/B in the same way if `metrics.py` compared with
  `stream.CLASSIFIER` again.
