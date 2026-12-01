# T071: loop 2 research, track `measure-v2`

## Short answer

Build **CLASSIFIER=2 as a static, parse-only refinement of CLASSIFIER=1**, plus a **versioned, arm-aware report in `metrics.py`**:

1. **Root.** `stream replay` takes `--root DIR`. Without one, it takes the root from the log: Claude's first `system`/`init` event carries `cwd` (checked: all 175 Claude runs in this node's `.ham-node/logs` have one, and it is the task worktree). If that is missing, it falls back to the longest `…/.ham-node/wt/<task>` prefix found in the log, as T067's `analyze.py` did. Each replay line reports `root` and `root_source` (`arg|init|path|none`). Live timing does not change, because the node already passes `ws.root` (`node.py:1079`).
2. **Inline Python.** `_scan` keeps here-document bodies instead of dropping them. A Python interpreter fed a here-doc, `-` or `-c CODE` has its source parsed with `ast` (never run). Writes to literal paths are `edit` with those paths: `open(p, 'w'|'a'|'x'|'+')` (positional or `mode=`), `Path(p).write_text/bytes`, `os.replace/rename/remove`, `shutil.*`, `mkdir`. Names bound once to a constant (`p='x.py'; open(p,'w')`) resolve to that constant. Writes whose path cannot be resolved are `edit` with no path, so they never time a first edit. `subprocess`/`os.system`/`exec` stay `unknown`. Read-only scripts become `read`, and scripts with no file effect become `run`.
3. **Shell rules.**
   - `ssh [opts] host 'cmd'` takes the inner command's kinds, with its paths dropped (remote files are never project edits).
   - `for/while/if … do … done` takes the union of the body's kinds. A path made from a loop variable is unresolved.
   - `cd DIR &&` is tracked, so a relative path after `cd /tmp` is not the project's.
   - `sort -o F` and `uniq IN OUT` are edits.
4. **Metrics.** `metrics.agents` keeps `v` (the classifier version, today dropped at `metrics.py:76`). It groups runs per `(program, v)` and never pools versions. It puts each `do` run in a 2×2 cell (seed × code map) read from an **arm recorded at issue**. It reports per-program before/after deltas against a v2 replay baseline file. It also prints drift checks: version mix, unknown share against the baseline, and a rules digest.

Why: Graphectory's open code is direct prior art for the AST rule, and the prototype handles every case it was tried on. The rule fixes K051 and T037's null first edit without node changes. EPISTEME and ParseGap both say that text rules miss some writes, so the design is *conservative*: only literal in-root paths time a first edit, and everything else stays countable but untimed.

## Prior art

**What the run has (read in full with `ham read`):**
- K041 (T051 research): the versioned deterministic classifier and per-run measure. Its 61-log, 1,844-call baseline is in `.hamstercule/board/T051/files/`.
- K050 (T067 test): replay matches the census. Claude unknown share is 18.2% (`shell.inline-script` 103, `substitution` 28, `control-flow` 19, `unrecognised:ssh` 6, `too-long` 5, from `T067/files/summary.json`). "Actual" agreement is 21/30. 7 Claude `do` logs have `first_edit: null`, including T037, which landed 18 files with inline-script edits only.
- K051: replay without a root skips Claude's absolute-path edits. T017 comes out +35.6 s late and T046 +113.3 s late. With the root the gaps are −0.49 s and −0.12 s.
- K053 (loop 1 feedback): 0 `agent_measure` events, because nodes run T045 code. The `node-update` track owns that fix.
- K049: agy truncates long `CommandLine` values with `…`, so parse errors there are data, not bugs.
- K019 (arXiv:2611.17440): a deterministic cross-agent taxonomy with 82.4% agreement against model consensus. It recommends conservative rules and keeping unknowns.
- Loop feedback `loops/L001/feedback.md` Next #2, #3 and #6 are the specification for this track. The ledger (`ledger.md`) has no measure entries.

**What I checked in the code at this commit (a92090f):**
- `stream.py:241` `_scan` discards here-doc bodies. `_program` returns `unknown("shell.inline-script")` for `python -`/`-c` and for interpreters fed by a here-doc. `_CONTROL` makes every loop `unknown`. `ssh` falls to `shell.unrecognised`. `cd` is structural and does not change where relative paths point. `sort`/`uniq` are in `_READERS`, so `sort -o out` and `uniq in out` count as reads.
- `stream.py:1024` `replay` builds `Activity(clock=…)` with no root, and `Stream(program, act, repeats=0)` also has none.
- `metrics.py:76` copies a fixed field list from each run, without `v`. `totals()` groups by program only, so v1 and v2 runs would pool silently.
- The seed A/B arm is decided at issue (`board.py:1200`: odd task number means `seed_off`) and kept in `st["tasks"][tid]`. That record is popped when the task ends (`board.py:481` and others). After that the arm survives only in `seed_scored.off`, which is written only for tasks that **land**. Sent-back and not-handed-in runs have no recorded arm. The `task_open` event carries only `task` and `cap`.
- Codex and agy saved logs have no timestamps, so replay cannot time them (T067: `elapsed_ms` null on all 39). Root inference only changes Claude's replay timing. For Codex and agy it changes only which edits count as project edits.

## Approaches compared

| Approach | Evidence | Cost here | How it fails |
|---|---|---|---|
| **A. Static AST rule for inline Python plus root inference plus shell rules (recommended)** | Graphectory's `mapPhase.py::_extract_edited_files_from_python_code` does the same thing (read in full; no accuracy figure published for it). My prototype (`files/proto_inline.py`, job `J151c697ade5b`) passes 10/10 synthetic cases. Over the 4 local Claude `do` logs that contain inline Python, it labels all 7 v1 `inline-script` calls: 5 `edit` with literal in-root paths (`hamstercule/board.py`, `tests/test_seed.py`, `hamstercule/codemap.py`, `hamstercule/instructions.py`) and 2 `run`. | Only stdlib `ast`. About 150 lines in `stream.py`, all in the classifier. No node or hub change. Applies to live runs and replay alike. | Misses writes made through helpers (`ws.write_json(...)`, `json.dump(obj, fh)` to a handle opened elsewhere) and dynamic paths. These become `edit` without a path, or `run`, so the result is a false *negative*, never a false first edit. A script that does not parse (truncated agy `CommandLine`, K049) stays `unknown`. |
| B. Effect-based: snapshot `git status`/hashes per call or per beat on the node (EPISTEME's method) | EPISTEME hashes the workspace before and after every call; its authors say text "proves nothing" and only effects prove a write. | Changes `node.py`/`drive.py`, which are out of this track's scope. Per-call snapshots cost one `git status` per tool result. It **cannot** fix the 61-log replay baseline, because the effects were never recorded. | Per beat, the resolution is coarse (seconds to minutes). With concurrent processes in one worktree, the write cannot be attributed to a call. Before and after would be measured by different instruments, which is drift by construction. |
| C. Heuristic regex on the script text (`write_text`, `'w'`) | T067's audit used a hand codebook only. No published accuracy found. | Trivial. | False positives: `'w'` in strings, writes to `/tmp`, mode in a variable. No path, so it cannot tell project files from others. This is what EPISTEME warns about. |
| D. Leave inline scripts `unknown` and time the first edit from `git diff` at hand-in | Nothing measured. | Small. | Gives only the *last* edit time, not the first. Does not fix replay. |
| E. LLM labelling of calls | K019 reports 82.4% agreement against model consensus, not human ground truth. | Needs a model on the hub, which problem.md rules out. | Non-deterministic, so drift between loops. |

**Shell rules (part of A).** These come from T067's recommendations, sized from T067's Claude rule counts:
- `ssh` (6 calls): take the inner command's kinds, drop its paths, rule `shell.ssh`.
- `for`/`while`/`if` (19): union of the body's kinds; a word containing a loop variable is an unresolved path. `case` stays unknown. Graphectory also gives up on control flow, so this goes past the prior art. It is safe because a loop body labelled `edit` with no path never sets a first edit.
- `$(…)` substitution (28): optional second step. Classify the inner command and replace the substitution with an unresolved word. It is the largest remaining unknown bucket after inline scripts.
- `cd` tracking: needed so the new rules add no false positives. ParseGap names stateful `cd` chains as a boundary of its own parser. With today's code, `cd /tmp && sed -i … f` would count as a project edit once a root is given.

**Literature and how it bears here:**
- **ToolRosetta (K056)** shows that judging the same action in shell form instead of structured form moves specialized guards by 21–47 false-positive points, and that a parser restoring the canonical call removes the shift. The analogue here: Claude writes through Bash and inline Python, while Codex reports `file_change`. Per-program comparisons are biased until the shell and inline forms are parsed into the same kinds. That makes the per-program unknown share a necessary drift column.
- **ParseGap (K057; abstract and intro only)** shows "read-only" utilities whose arguments write files, which is why `sort -o` and `uniq IN OUT` are added.
- **EPISTEME (K055)** is the reason an effect check (approach B) should be the later live validator, not the replay instrument.
- **Graphectory Viewer (K054)** is the closest code to copy from. Its weaknesses, read in its code: flow-insensitive variable tracking (a reassigned name keeps one value, which is a false-positive risk), `mode=` keyword ignored, no `os`/`shutil` writers, no `cd`.

**2×2 A/B reporting.** I found no paper with a small-n design for coding-agent A/B tests that I could rely on. What follows is inference:
- With about 25 `do` runs per loop across 3 programs, a cell holds about 2–4 runs per program. Interaction effects cannot be estimated.
- Report **main effects** (seed on vs off pooled over map, and the reverse) per program. For each give median first edit, reads before the first edit, elapsed time, rework rate, and n.
- Print a delta only when each side has n ≥ 5, otherwise "n too small".
- Add an exploratory permutation p-value (stdlib `random`, fixed seed) for the pooled-over-program main effects only.
- Show the 4 cells as counts, so imbalance is visible.

## Recommendation

**Build approach A in two parts. Keep the CLASSIFIER=1 behaviour as a strict subset.**

### Part 1: `hamstercule/stream.py`, `CLASSIFIER = 2`

1. **`_scan`**: return the here-doc bodies alongside the text, as a list in the order the heredocs open, instead of dropping them. `_commands` attaches each `<<` redirection target to its body, giving `(op, target, body)`. A `<<<` here-string is treated as a one-line body.
2. **`_program` for a Python/pypy interpreter:**
   - The source is the `-c` argument, or the stdin body when the script is `-`, absent, or comes from a here-doc.
   - New function `_python_effects(src) -> (kinds, rule, paths)`, built from `ast.parse` with no exec:
     - Constant environment: straight-line module-level `Assign` of a `str` constant, `Path(const)`, `os.path.join(consts)` or `const / const`. A name assigned twice, or inside `for`/`while`/`if`/`try`/`def`, is unresolved. This is the fix to Graphectory's flow-insensitive tracking.
     - Writers: `open`/`io.open`/`codecs.open` with a mode containing `w`, `a`, `x` or `+` (positional or `mode=`); `.write_text/.write_bytes/.unlink/.rename/.replace/.touch/.mkdir` on a resolvable `Path`; `os.remove/unlink/rename/replace/makedirs/mkdir/rmdir`; `shutil.copy*/move/rmtree/copytree` (destination argument).
     - Opaque: `subprocess.*`, `os.system/popen`, `exec`, `eval`, `__import__`. Result `unknown` unless a literal write is also present, which gives `edit`.
     - Labels: literal or unresolved writes give `{"edit"}` (paths = literals, capped at 4); else reads of literal paths give `{"read"}`; else `{"run"}`. `SyntaxError` gives `unknown("shell.inline-script")`, as today.
     - Rules `shell.python-inline-edit`, `-read`, `-run`.
   - Raise the length cap for here-doc bodies only (for example 64 KiB) and keep `SHELL_MAX` for the shell text. `ast.parse` on 64 KiB is cheap. Measure it in the test task.
3. **`cd` tracking** in `shell_kinds`: a `cd DIR` stage in a `&&`/`;` sequence sets the directory for later stages. Relative paths after it are joined onto DIR. If DIR is absolute the result is absolute, and `project_edit` judges it against the root. If DIR is unresolvable (`cd $X`, `cd -`), the relative paths are dropped. The same applies to `os.chdir(const)` inside Python.
4. **`ssh`**: strip options. The valued ones are `-p -i -o -l -F -J -L -R -D -b -c -E -e -m -O -Q -S -W -w`. The host is the first operand, and the remaining words joined form the remote command. Result: `shell_kinds(remote, depth + 1)` kinds, paths `()`, rule `shell.ssh`. With no remote command the result is `other`.
5. **Control flow**: in `_commands`/`shell_kinds`, treat `for NAME in WORDS; do … done`, `while/until … do … done` and `if/elif/else/fi` as structure. Classify their condition and body commands as stages and merge them. Words that reference `$NAME` of a loop variable are unresolved paths. `case`, functions and subshell groups stay `unknown("shell.control-flow")`.
6. **Writers disguised as readers**: `sort -o F`/`--output=F` gives `edit [F]`. `uniq IN OUT` (a second operand) gives `edit [OUT]`.
7. **Root**:
   - `Stream.on_claude`: on `type=system, subtype=init` with an absolute `cwd`, and only when `activity.root is None`, set `activity.root` and `self.root`. Live runs are unchanged because the node always gives a root.
   - `replay(program, logs, calls, out, root=None)` gets `--root DIR`. Without it, Claude takes the init `cwd` and any program falls back to the regex `(/[^"\s\\]*?/\.ham-node/wt/T\d+\.\w+(?:\.\d+)?)` over the log bytes (T067's `ROOT`).
   - The output line adds `root` and `root_source`.
8. **Version safety**: add `RULES_DIGEST` = sha256 of the classifier tables plus the sources of `_program`, `_python_effects` and `shell_kinds` (via `inspect.getsource`, falling back to `""` when the source is missing). Emit it in the replay output. In `tests/test_stream.py`, pin `{2: "<digest>"}`. A rule change without a `CLASSIFIER` bump then fails the test, which gives instrument drift a guard.

**Invariant to test (prevents false positives).** On the shared fixtures, every call v1 labels something other than `unknown` keeps the same label under v2. The one exception is the `cd`/`sort -o`/`uniq` rules, each listed in the test. v2 may only turn `unknown` into a label. `project_edit` may newly fire only for `shell.python-inline-edit` calls with a literal in-root path.

### Part 2: `hamstercule/metrics.py`

1. **Keep `v` per run.** Group by program, and put each program's runs under `by_program[prog][f"v{v}"]`, or emit one key per `(program, v)`. Never sum across versions. A `versions` count per program shows when stale nodes (v0/v1 measures) are still reporting. This pairs with the `node-update` track's commit-in-beat.
2. **Arms.** Each run's cell is `(seed, map)`, each `on`, `off` or `unknown`, read from the event log:
   - Preferred: `task_open` or `leased` events carry `arms: {"seed": bool, "map": bool}`. That is a **one-line change in `board.py` owned by `context-v2`**, which is adding the code-map switch. This track's plan must state the contract and test the reader against fixture events.
   - Fallback for older events: `seed_scored.off`, which exists only for landed tasks, and otherwise `unknown`. Never recompute the arm from task-number parity in metrics. The `seed_ab` config can change between loops, and if `context-v2` also used parity, both arms would be identical (confounded). Tell `context-v2` that the map switch needs a different split, such as `(n // 2) % 2`, or a hash.
3. **2×2 block** `agents.ab[program]`:
   - The 4 cells, each with `n`, `first_edit_ms` spread, `before_edit.read` median, `elapsed_ms` spread, `landed`, `sent_back` and `rework_rate`.
   - Main effects `seed_on − seed_off` and `map_on − map_off` (medians), printed only when each side has n ≥ 5.
   - Pooled over programs, an exploratory two-sided permutation p-value with `random.Random(0)` and 2,000 shuffles. Label it "exploratory".
   - Only `do` runs that ended.
4. **Before/after.**
   - `compute(ws)` reads an optional baseline, `.hamstercule/measure/baseline.jsonl`, which is `stream replay` output with a `classifier` field.
   - Per program it gives medians of `first_edit_ms`, `before_edit.read`, `calls` and `unknown_share`, and `after − before`, **only when the baseline's classifier equals the runs' `v`**. Otherwise it prints "baseline is v1, runs are v2: not compared".
   - The baseline's rework rate is the 14–16% from feedback.
   - Where the file lives is a choice. It must be copied into a job's `files/` to be used there (K039).
5. **Drift lines in `agent_lines`**:
   - (a) Runs by `v` per program.
   - (b) Live unknown share against the baseline unknown share per program, flagged when the gap exceeds 5 points.
   - (c) The baseline's `rules_digest` against the running `stream.RULES_DIGEST`.
   - (d) Count of runs with `root_source != "arg"` in the baseline.

**Tests to write** (`tests/test_stream.py`, `tests/test_metrics.py`):
- Here-doc and `-c` cases: T037-style `p='hamstercule/x.py'; open(p,'w').write(...)`, `Path(...).write_text`, a `mode=` keyword, a reassigned name, a loop variable, `subprocess`, a syntax error, and `cd /tmp && python3 - <<EOF open('x','w')`, which must **not** be a project edit.
- `ssh host 'grep -rn x .'` is search, and `ssh host 'sed -i … f'` is an edit with no paths.
- `for f in a b; do ham read $f; done` is read.
- `sort -o`, plus the v1-subset invariant.
- A Claude fixture with an `init` `cwd` replayed without a root, where the first edit equals the one given by the root.
- For metrics: two versions are never pooled; cells come from `arms`; deltas are suppressed below n=5 and for a mismatched baseline version.

**What to measure (the loop's test task, with a different model family auditing).**
1. Re-run the 61-log corpus with v2, with roots inferred and no `--root`:
   - Claude unknown share 18.2% → **≤ 8%**. Codex (2.3%) and agy (3.6%) do not rise.
   - Kinds still sum to calls, and call counts still equal T051's census.
   - T017 and T046 first edits within **±2 s** of T051's 391.9 s and 114.3 s without `--root`.
   - Claude `do` logs with a null first edit **7 → ≤ 2**, and T037 non-null.
2. **Blind audit:** labeller does not see v2's label, sample drawn with a fixed seed, 30 calls per program, plus every call newly labelled `edit`.
   - Precision of the new `edit` labels **≥ 0.95**.
   - **Zero** false project edits (an in-root first edit that git history shows did not touch the project).
   - Agreement of actual labels with v2 ≥ 26/30 for Claude (21/30 today).
3. **Drift check (feedback Next #6):** keep both `replay-v1.jsonl` and `replay-v2.jsonl` of the same frozen corpus, with their sha256. Each later loop re-runs v2 on it and must reproduce the file byte for byte, unless `CLASSIFIER` was bumped.
4. Once nodes self-update, which is the `node-update` track: `ham metrics` shows a per-program v2 row, a 2×2 block with counts, and before/after deltas against the v2 baseline.

**Verified versus inferred.**

Verified, by reading code and data at a92090f:
- The rule counts, the `v` drop in metrics, the arm being lost when the task record is popped, the init `cwd` in local logs, and the prototype results.

Inferred:
- That the corpus logs from the other machines carry an init `cwd`. I could not open the raw corpus, which lives in T067's compute job inputs, not in this checkout. The path regex fallback covers that case.
- The ≤8% target, which assumes inline scripts make up most Claude unknowns (103 of 161).
- The n ≥ 5 threshold, which is a judgement.

## Sources

- **Graphectory Viewer: process-centric analysis of agentic software trajectories**, arXiv:2608.17195. https://arxiv.org/abs/2608.17195. Read in full (via alphaXiv). I also read its code: `graph_construction/mapPhase.py` lines 215–360 and `commandParser.py` (grep of its heredoc and complexity handling), fetched with `gh api` from https://github.com/Intelligent-CAT-Lab/Graphectory. Shared as K054.
- **EPISTEME: Trustworthy coding agents through tool call intent**, arXiv:2611.06563. https://arxiv.org/abs/2611.06563. Read in full. Shared as K055.
- **ToolRosetta: Surface-form invariance of tool-call guards**, arXiv:2610.24055. https://arxiv.org/abs/2610.24055. Read in full. Shared as K056.
- **ParseGap: Testing what coding agents authorize and what shells execute**, arXiv:2611.29546. https://arxiv.org/abs/2611.29546. Read the abstract and introduction only (the full text was too long to load). Shared as K057.
- **Interpreting coding agents through their behavioral trajectories**, arXiv:2611.17440 (K019). Used via the run's library entry only; not re-read.
- Run records, all read in full:
  - Library entries K019, K041, K049, K050, K051 and K053.
  - Loop 1 feedback, `.hamstercule/loops/L001/feedback.md`.
  - T067's `report.md` (relevant parts), `files/summary.json` and `files/analyze.py` (its root regex).
  - T069's `brainstorm.json`.
- Code at a92090f: `hamstercule/stream.py` (classifier, `Activity`, `Stream`, `replay`), `hamstercule/metrics.py` (all), `hamstercule/hub.py` (`measure`, `activity`), and `hamstercule/board.py` (seed A/B at 1185–1205, `seed_scored`, task record pops).

**Tools and limits.**
- `rsrc` is not installed here, so no X, Hacker News, Reddit or YouTube threads were read.
- `ham fetch arxiv:ID` failed ("pdftotext is not installed"). I read the papers through the alphaXiv tool instead.
- `ham search --arxiv` works. One search found no paper beyond those above that bears on this track.

**Files.**
- `.hamstercule/board/T071/files/proto_inline.py`: the prototype, which is not the build.
- `.hamstercule/board/T071/files/stream_v1.py`: a copy of `stream.py` at a92090f, which the prototype imports.
- `.hamstercule/board/T071/files/logs/`: the 4 local Claude logs it read (T057, T060, T061, T066).
- Output of job `J151c697ade5b`, run through the compute queue: `.hamstercule/board/T071/files/proto_result.jsonl`, copied from the job output, whose `compute-out/` copy I removed.
- Caveat: these logs are my own model family's runs on this node, n = 4. This shows the rule works on these inputs; it is not an accuracy estimate.
