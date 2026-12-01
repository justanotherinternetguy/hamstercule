# T125: Loop 4 read-census, research

## Short answer

**Before their first project edit, Claude agents on this run spend 80% of their read and search units on two classes: project modules (59%) and tests (21%). In the five window logs this rises to 71% and 21%. Neither class fits in a 1.5–6 KB prompt addition.**

- **Size per task.** A task's distinct module lines read come to a median of **31 KB** (IQR 20–58 KB). Distinct test lines come to **10 KB** (IQR 4–14 KB).
- **The hub already points at these files.** In seeded tasks, 72% of module reads were of a file the seed had named. Only 34% covered a symbol line the seed had named.
- **What a small addition could answer.** These are the classes a hub could cheaply put in the prompt:
  - board and library files, `ham` output, git history, docs, AGENTS.md, problem.md;
  - plus the head and outline of a test file.

  Together they hold at most **17% of units**. They wholly answer **27 of 409 pre-edit calls**, about 0.75 calls per task. In the window logs this falls to **1 of 53 calls**.

**Recommendation.** Build `hamstercule/census.py` as an offline instrument. It should:
- count units per shell segment;
- assign each unit a target class;
- check the module classes against the seed and the code map;
- report an "answerable upper bound" per call.

The prototype in `files/census.py` already does all of this and matches `stream.replay`'s first-edit index on all 36 logs. Loop 5 should not build another prompt-content intervention for pre-edit reads. This data says one would save under one call per task, below what the A/B can detect.

What the data covers:
- **Claude:** 36 saved Claude logs of change tasks.
- **agy:** only `contains` counts and partial heartbeats. No agy log exists on this machine, and agy's heartbeat line drops `read_file`'s path. **agy's targets are therefore unknown for 46% of its visible pre-edit calls and for all of its unseen ones.**

## Prior art

**On this run**
- **Instrument.** stream CLASSIFIER 2 counts calls by kind and `contains` (each call once per kind it holds). `agent_measure.before_edit` stores those counts at the first project edit. Root rule: K051. Batching: K110. Frozen classifier: K061.
- **T099 (K108).** A function-level pack answered **2 of 31** held-out pre-edit read units (2 of 71 overall) and **0 whole calls**. Its parser (`T099 files/pack_eval.py units_of_call`) is the base of this census's segment splitter.
- **T117 (K115, K117).** Pack misses are short functions in files the seed already chose. 2 of 37 pre-edit read units were answered.
- **Loop-3 feedback (K126).** Pack coverage is 0.097 on fresh tasks, and the "2 of 37" figure comes from here.
- **No earlier target census.** No earlier task classified pre-edit reads by target. The ledger has no entry on this (`.hamstercule/ledger.md`, 7 lines).
- **Library entries used:** K019 (trajectory taxonomy), K054 (Graphectory mapPhase), K022/K024 (generic context files do not help), K023/K029 (ARB: seeds raised tool calls in its pilot), K034 (hand-off debt).

**Literature.** The `ham search --arxiv` and `ham fetch arxiv:` commands both failed here with "arXiv answered HTTP 403". A subagent read the papers through web search and a summarising web fetch instead, so the numbers below were not checked against the PDFs. `rsrc` is not installed, so I read no X, HN, Reddit or YouTube threads.

- **FastContext** (arXiv 2606.14066, v1 HTML; withdrawn at v4 "for product IP issues"; shared as K127).
  - Setup: 300 GPT-5.4 Mini-SWE-Agent runs on SWE-bench Multilingual.
  - Before the first source edit: on average 8.47 turns; median 6 exploration turns and **15.5 exploration calls**.
  - Read plus search is 56% of tool turns.
  - It groups calls by **action**, never by **target**.
  - Its trained explorer returns paths with line ranges (at most 20 citations) and cut tokens by 18–26% on SWE-bench.
  - It is a trained model, which Hamstercule cannot run on the hub.
- **The Working Set of a Coding Agent** (arXiv 2608.16630; K128).
  - It defines what an agent must hold at edit time.
  - Its observable proxy, the share of an edited file's import neighbours read before the edit, scores **AUC 0.49** on SWE-bench Verified.
  - It reports no aggregate of files read against files edited.
- **SWE-chat** (arXiv 2604.20779; K129). 2.0M real tool calls.
  - Tool shares: Bash 15.7%, Read 14.7%, Bash file-reading commands 12.3%, git/gh 10.5%, grep 7.7%.
  - There is no split by target.
- **Interpreting Coding Agents Through Their Behavioral Trajectories** (arXiv 2611.17440). Its parser labels test versus non-test targets at 77% agreement and publishes no counts by target.
- **"Before the First Edit?"** (arXiv 2610.35992) and **Open-SWE-Traces** (2606.16038) give no census of what is read.
- **No published census of pre-edit reads by target was found.** The run's own logs are the only evidence.

## Approaches compared

### Data and method (verified by compute jobs)

The final job is Ja1237d547144 (`files/job.log`). It ran on pve1-gpu as one CPU job, from the worktree at 1667ea0 (Python version not recorded). Its inputs are listed in `files/inputs.txt`. They were deleted after the job to keep the hand-in small and can be rebuilt as described there.

- **Logs.** 37 saved Claude logs of `kind: do` tasks, the first log per task: this node's `.ham-node/logs` plus T099's saved T057, T060, T061, T074 and T077.
  - T041 made no project edit and was dropped, leaving **36**: 31 before the A/B window and 5 inside it (T092 on/on, T095 off/off, T102 seed-on, T107 off/off, T114 seed-on).
  - T102's log is a Claude attempt that was released. Its measured unit is agy's run.
- **First edit.** Calls are taken in log order, subagent calls included. The first successful call for which `stream.classify` and `Activity.project_edit` say "project edit" counts, with root = the init `cwd` (K051).
  - **This index equals `stream.replay`'s `before_edit.calls` on 36 of 36 logs.**
- **Units.** Bash calls are split into segments (K110).
  - `sed -n a,bp`, `cat`, `head` and `tail` count as reads.
  - `grep`, `rg`, `git grep` and `sed …/p` count as searches.
  - `ls`, `find` and `wc` count as listings.
  - `ham read/notes/recall/search/status` and `ham compute status` count as `ham` units.
  - `git log/show/blame/diff/status` count as `git` units.
  - `Read`, `Grep`, `Glob` and `LS` calls count one unit each.
  - A unit naming n paths gives 1/n to each path's class.
- **Classes.**
  - `module`: `hamstercule/`.
  - `tests`: `tests/`.
  - `docs`: INFO.md, README*, ONBOARDING.md, plan.md.
  - `instructions`: AGENTS.md, CLAUDE.md, `.hamstercule/prompts/`, problem.md.
  - `board`: the rest of `.hamstercule/`.
  - `ham` and `git`: the commands above.
  - `other-project`: bin/, deploy/, skills/.
  - `repo-wide`: a search of `.`.
  - `outside`: paths outside the root.
- **Did the hub name it?**
  - **Seed:** the task's own prompt's `## Where to start` section, as file path and `symbol :line`.
  - **Map:** rebuilt with `codemap.build` from **that base commit's own** codemap.py. "On" means the task's arms say so, or, before the window, that codemap.py existed at the base.
- **Bytes.** A read costs the bytes of the lines it asked for at the base commit. "Distinct" counts each line once per task.
- **Audit.** I checked a 40-unit sample by hand (`files/out/audit_sample.txt`; the final job drew the same 40 units with the same random seed). 39 of 40 were classed as intended. The miss was `deploy/README.md`, classed `other-project`. The final run counts it as `docs`.

### What the census shows: Claude, 36 saved logs

| | all 36 | window 5 | before window 31 |
|---|---|---|---|
| pre-edit calls, median (IQR; range) | 11 (6–16; 2–26) | 12 (6–13; 2–20) | 10 (6–16; 3–26) |
| read/search/list/ham/git units, median (IQR; range) | 29 (16–38; 3–68) | 32 (15–33; 3–38) | 28 (17–40; 10–68) |
| units per call vs stream `contains` read+search | 955 segment units vs 592 contains = **1.61×** | 1.57× | 1.62× |
| **module** share of units (pooled) | **58.6%** | **70.7%** | 57.0% |
| **tests** | **21.0%** | **21.1%** | 20.9% |
| git history and state | 4.5% | 0 | 5.1% |
| board and library files | 4.2% | 1.7% | 4.6% |
| other project files (deploy/, bin/) | 2.5% | 3.3% | 2.4% |
| repo-wide searches | 2.4% | 0 | 2.8% |
| `ham` commands | 2.1% | 0 | 2.3% |
| docs (INFO.md, README) | 1.6% | 0.8% | 1.8% |
| outside the worktree | 1.6% | 0.8% | 1.7% |
| AGENTS.md, prompt, problem.md | 1.5% | 1.7% | 1.4% |
| calls whose units all target modules / all tests / mixed (of 409; window of 53) | 187 / 50 / 142 | 31 / 6 / 14 | 156 / 44 / 128 |

The tasks' median shares agree: module 0.61 and tests 0.20 per task. The per-task rows are in `files/out/summary.json` → `claude_logs_all.per_task`.

**Modules: what is read, and did the hub name it.**
- **Read shape.** 273 module read units:
  - 32 are whole-file reads;
  - the median range is **56 lines** (IQR 30–109);
  - a task reads a median of **3 distinct module files** (5 in the window).
- **Searches.** 147 module searches look up a named `def` or `class`, usually with `-A` context, which reads a body. Only 3 grep a file's outline.
- **Distinct bytes per task:** median **31.2 KB** (IQR 19.9–58.3 KB); window median 34.6 KB.
- **Seed.** In the 16 seeded tasks, **88 of 122 (72%)** module reads were of a file the seed named. **41 (34%)** covered a seed `symbol :line`. In the window's seeded tasks: 15 of 35 (43%) and 7 (20%).
- **Map.** In the 17 map-on tasks, the map named the file for **112 of 113** module reads, since it lists every module. A map symbol line fell inside the read range for **26 (23%)**.
- So the hub's pointers already reach the files. The agents then read 30–60-line ranges of 3–5 files. That content is 5–20 times a 6 KB budget.

**Tests.**
- 108 read units. 8 are whole-file reads and **25 start at line 1** (the imports and fixtures). The median range is 48 lines.
- A task reads a median of **1 distinct test file**. Distinct test bytes per task: median **9.9 KB** (IQR 3.8–14.2 KB).

**The first edit.**
- Tool used: Bash (here-document Python or `sed -i`) 29, Write 4, Edit 3.
- In **31 of 36** tasks the agent read the first-edited file before editing it.
- So most pre-edit module reads are not the Edit tool's forced Read: Bash edits do not require one.

**What a ≤ 6 KB hub-side addition could answer at most.** This is an upper bound. It assumes the prompt holds every harness-held thing the agent read (board, library, `ham`, git, docs, instructions), plus every test-file head (a read from line 1 ending by line 120), plus test outline greps. A call counts as saved only if every unit in it is answered (K110).

| | all 36 | window 5 |
|---|---|---|
| units answered | **175 of 1,022 (17%)**: git 46, board 43, docs 24, tests:head 23, ham 21, instructions 15, tests:outline 3 | **11 of 121 (9%)** |
| calls wholly answered | **27 of 409 (6.6%), about 0.75 per task** | **1 of 53** |
| bytes these harness classes cost per task, median (p75) | 5.1 KB (18 KB) | 2.0 KB (5.1 KB) |

Most of the harness-held units come from the early tasks T002–T048, such as `git log/show` in T002, T008 and T046, and board reports in test-stage builds. In the window they nearly vanish. That drop is confounded with time: the prompts changed between those eras, and the window has n = 5.

**Seed and map splits (descriptive only).** These splits are confounded with era, because seed-on and map-on tasks are the later ones.

| split | median units |
|---|---|
| seed on (16) | 25 |
| seed off (20) | 29 |
| map on (17) | 20 |
| map off (19) | 33 |

Git units fall from 7.3% with the seed off to 0.2% with it on. The module share barely moves: 63% with the seed on, 56% off. The A/B, not this census, has to settle any effect (track `ab-final`).

### agy, and Claude on other nodes: counts only, targets partial

**`contains` at first edit** (`agent_measure` v2 with `before_edit`, from events.jsonl):

| program | n | calls before first edit, median (IQR; range) | read+search `contains`, median (IQR; range) |
|---|---|---|---|
| Claude, window tasks | 9 | 14 (7–17; 2–20) | 19 (9–23; 3–28) |
| Claude, all with a first edit | 12 | 14.5 (11.5–18.5; 2–33) | 19.5 (15–25.75; 3–45) |
| agy, all window | 10 | **20** (12.75–32; 5–42) | **18.5** (12–32; 5–37) |

- By the 1.61× segment/contains ratio measured on Claude, Claude's window median of 19 `contains` is about 30 segment units.
- **agy's ratio is unknown.** agy's tools take one target per call, so its ratio is probably near 1, but that is inference.

**Heartbeats.** These are `agent_activity.recent`: the last 6 calls per beat, cut at about 100 characters.

- **agy, 10 runs.** 123 of 229 pre-edit calls are visible.
  - **56 of the visible calls are `read_file` with no path in the line.** agy's argument key is not one that `stream.brief` prints.
  - 8 are `search_web`.
  - The resolved units are: module 22, tests 12, git (log/show/diff) 10, `ham` 5, other 6.
  - So module and tests hold most of what can be seen, but **agy's read targets are unmeasured**.
- **Claude on CrippledJevil-fe** (T106, T111, T113, T116, T119) plus T097 and T117. 91 of 129 pre-edit calls are visible and 68 lines are cut.
  - Visible targets: module 25, board 20 (all in the test-stage tasks T097 and T117), tests 16, other 22.
  - This matches the census for change tasks.

### Ways to answer the track question

| approach | what it gives | evidence here | cost | how it fails |
|---|---|---|---|---|
| A. stream `contains` at first edit (exists) | read, search and run counts per program | 22 runs with a first edit | none | undercounts Claude units by 1.61×, and has no targets |
| B. heartbeat `recent` lines (exists) | partial targets for every program | Claude 71% of calls visible, agy 54% | none | lines cut at ~100 characters, at most 6 per beat, agy paths missing |
| **C. per-segment census of saved logs (prototype `files/census.py`)** | **units, targets, named-by-seed/map, bytes, per-call answer bound** | **36 Claude logs, 36/36 first-edit match, 39/40 audit** | small: stdlib, plus `git show` and `codemap.build` at each base | needs saved logs: only this node's Claude logs are here, no agy or Codex logs; segment rules are heuristics |
| D. action taxonomies from the literature (FastContext, Badertdinov K019, Graphectory K054) | action categories, edit detection | no target split published | none | not by target; the test/non-test labeller is 77% accurate |
| E. trained explorer (FastContext) | answers reads at tool time | +3–5 pts and −18–26% tokens on SWE-bench (as reported, unverified) | a model per member | the hub runs no model; out of scope |

**Levers the census rules in or out** (inference from the numbers above):
- **Harness content inline** (`ham notes`, problem.md, prior reports, `git log` of seeded files): at most 0.75 calls per task overall and 1 in 53 in the window. **Out.**
- **Test skeleton** (head and outline of the one test file the seed picks, about 1.5 KB): 26 units, 2.5% of units. It wholly answers almost no call, because test reads sit in calls with module reads. **Out as a standalone lever.**
- **Module content pack** (track `pack-select`): this is where the units are. But they are 31 KB of distinct lines across 3–5 files, and T099 and T117 measured 2 of 37 units answered at 6 KB. **The ceiling is low.** The census gives pack-select the unit set to score on.
- **Tool-time answering** (ContextSniper K098, FastContext): the only class of method shown to cut reads. It needs integration with each program's tools on members' machines.

## Recommendation

**Build `hamstercule/census.py` and `tests/test_census.py`. Leave stream.py untouched (K061).** Port the prototype `files/census.py` as follows.

1. **`units(name, args, root) -> list[Unit]`**
   - `Unit(kind, paths, lo, hi, detail)` with kind in read | search | list | ham | git | other.
   - It ports `units_of_call` and `segments` from `files/census.py`, which derive from T099's parser.
   - Each unit keeps its grep pattern (first 80 characters) in `detail`.
2. **`target(path) -> str`**: the 10 classes listed under "Classes" above, as module-level regexes, so loop 5 can change them in one place.
3. **`pre_edit(log) -> (root, calls, first)`**
   - It finds the first edit only through `stream.classify` and `stream.Activity.project_edit`, with the init `cwd` as root.
   - It also runs `stream.replay(..., out=StringIO)` and **fails loudly when its index differs from `before_edit.calls`**. That agreement is the trust check.
4. **`named(unit, prompt_text, map_text)`**
   - Seed: the paths and `:line`s of the prompt's `## Where to start` section, in the format of `seed.text`.
   - Map: `- \`path\`` lines and `name:line` lists, in the format of `codemap.build`.
   - The map is optional. It needs a repository and the base commit; build it with that commit's own codemap.py.
5. **`summary(rows, answerable=...)`**
   - Per-task and pooled class shares, distinct-line bytes, and seed/map naming.
   - **Per-call answered**: a call counts only if all its units are in the answerable set (K110).
   - `answerable` is a predicate over units, so `pack-select` and loop 5 can score a candidate prompt addition against real reads without a live run.
6. **CLI.** `python3 -m hamstercule.census LOG... --prompts DIR [--events PATH] [--repo DIR]` prints one JSON line per task and a summary. With `--events` it adds the `contains` spread per program and the heartbeat coverage per program.
7. **Tests** (`tests/test_census.py`, stdlib only, synthetic logs):
   - A batched Bash call, `cd W; sed -n 1,40p tests/test_x.py; grep -n "def f" -A5 hamstercule/a.py; ham notes T1.do; git log -3`, gives 4 units in classes tests, module, ham and git.
   - A Python here-document edit is the first edit, and the index equals `stream.replay`'s.
   - An absolute path outside the root is `outside`. A `.hamstercule/board/...` write is not a project edit.
   - Seed and map parsing work on fixed strings.
   - The per-call rule: a call with one unanswered unit is not saved.
   - Running it twice over the same input gives byte-identical output.

**What to measure to know it works:**
- **Reproduction.** On the same 36 logs, the module rewrite must reproduce `files/out/summary.json`'s `claude_logs_all`: units, class shares to ±0.5 points, and the 27-of-409 upper bound.
- **Agreement:** 36 of 36 with `stream.replay`.
- **Audit:** a fresh 40-unit hand audit at 38 of 40 or better.
- **Loop-5 decision rule.** Score any proposed hub-side prompt addition with `answerable`. Do not take it to a live A/B unless it wholly answers **at least 1 pre-edit call per task** on the window logs. This census puts the cheap classes at 0.75 per task overall and 0.02 in the window.

**Gaps the build should close, and must not paper over:**
- **agy targets.** agy's `read_file` path is missing from heartbeats, and no agy log is on this machine. Fixing the line belongs to `stream.brief`, which is frozen. The census can only take agy logs saved on the agy member's node (CrippledJevil-59c78958). I could not verify where that node keeps them.
- **Missing Claude logs.** The 5 Claude window runs on CrippledJevil-fe (T106, T111, T113, T116, T119) have no log here. With them, the window census would be n = 10 instead of 5.

**What I could not find out:**
- Whether agy reads the same classes: about 46% of agy's visible calls have no path.
- Whether pre-window and window agents differ for any reason other than era.
- Any per-target census in the literature: none found.

## Sources

**Papers**

| source | URL | how far it was read |
|---|---|---|
| FastContext, arXiv 2606.14066 | https://arxiv.org/html/2606.14066v1 and https://arxiv.org/abs/2606.14066 | full text of v1, read by a subagent through a summarising web fetch; v4 is withdrawn; numbers not checked against the PDF |
| The Working Set of a Coding Agent, arXiv 2608.16630 | https://arxiv.org/html/2608.16630v1 | full text, same route |
| SWE-chat, arXiv 2604.20779 | https://arxiv.org/html/2604.20779v2 | full text, same route; only Table 5 is used |
| Interpreting Coding Agents Through Their Behavioral Trajectories, arXiv 2611.17440 | https://arxiv.org/html/2611.17440v1 | full text, same route; used only for "no target counts published" |
| TraceLab Bash breakdown (blog) | https://syfi.cs.washington.edu/blog/2026-07-24-tracelab-bash | read in full by the subagent; not relied on |
| "Before the First Edit?", arXiv 2610.35992 | (none) | first part only, by the subagent; no census; not relied on |
| Open-SWE-Traces, arXiv 2606.16038 | (none) | checked by the subagent, which ruled it out (total turns only); not relied on |

**Run material**
- `.hamstercule/board/T099/report.md` and `files/pack_eval.py` (read in full where cited).
- `.hamstercule/board/T117/report.md` (via K115, K117).
- K108, K110, K126 (`ham recall`).
- `.hamstercule/events.jsonl` (`task_open` arms, `agent_measure`, `agent_activity`).
- `hamstercule/stream.py` (`Activity`, `replay`).
- `hamstercule/codemap.py` (`build`).
- `hamstercule/seed.py` (`text`).

**This task's files**
- `files/census.py`: the prototype.
- `files/job.log`: stdout and stderr of the final job.
- `files/out/summary.json`: every number above.
- `files/out/claude_logs.jsonl`: per-task units.
- `files/out/heartbeats.jsonl`: per-run heartbeat units.
- `files/out/audit_sample.txt`
- `files/inputs.txt`: the inputs and how to rebuild them.

**Shared with the run:** K127 (FastContext), K128 (Working Set), K129 (SWE-chat). arXiv's API answered HTTP 403 to `ham search --arxiv` and `ham fetch arxiv:`, and `rsrc` is not installed.
