# T053: task seed, research (R&D loop 1, track `task-seed`)

## Short answer

Build a model-free seed in a new `hamstercule/seed.py`. The hub computes it when it issues a `do` task, at the same
point where it picks lessons (`board.issue`). It goes into the prompt as a short "Where to start" section of about 1 KB.
The seed names up to 5 files. For each file it gives the reason it was chosen and up to 3 `def`s with line numbers.
It also gives one line for each earlier task that changed those files, taken from that task's "Worth knowing".
The files are ranked by reciprocal-rank fusion of three lists:
1. files and identifiers the task text names;
2. BM25 of the task text over each file on `ham/main` (symbol names, docstrings and identifiers from `ast`);
3. BM25 of the task text over earlier landed tasks, with each task's score added to the files it changed (the
   commit-history method of arXiv 2502.07067, without its neural reranker).

**How well it predicts (replayed offline on this run, measured by me).** I used the 31 landed `Tnnn:` commits. For each,
the index was the tree at the commit's parent and the history was the earlier tasks only.
- At least one changed file is in the top 5 for 30 of 31 tasks (hit@5 0.968, 95% bootstrap CI [0.90, 1.0]).
- Recall@5 is 0.665 [0.55, 0.78], precision@5 0.39, MRR 0.70.
- The task text alone names 35% of the changed files by path (R@5 0.41). The fused seed adds +0.25 R@5 over that
  [0.13, 0.38].
- At line level, the top 20 symbols hold 42% of the `def`s that the commit touched.

**How much reading it could save.** The figures come from the stream logs of all three programs on this machine. Before
the first edit:
- Claude makes a median of 16 calls (116 s);
- Codex makes 7 calls (its logs have no clock);
- agy makes 33 calls (about 319 s, by the sum of step durations).

Agents reach a changed file early: Claude in a median of 0 calls, Codex in 1 and agy in 3. So the calls a seed can
save on *finding* files are few: about 1.5 per task for Claude, 1.1 for Codex and 4.3 for agy. Most of the reading
before the first edit is reading for understanding. Only 23% (Claude) or 19–20% (Codex, agy) of the distinct files
read before the first edit are in the seed's top 5. Line pointers and earlier tasks' notes could cut that reading, but
an offline replay cannot show it. The effect has to be measured live with the `measure` track. The literature
expects a small effect on the agent's work, and some tasks may get worse: in the Agent Retrieval Bench pilot,
29% of tasks got worse with a lexical seed.

## Prior art

**On this run**
- Lessons are already matched to tasks. `library.pick` → `library.recall` does BM25-like term weighting over library
  lessons and is called in `board.issue` (`hamstercule/board.py:1196`). The result is stored in `rec["lessons"]`
  and rendered by `render.lessons_text` (`hamstercule/render.py:365`) via `render.closing`
  (`render.py:393`, called from `board.prompt`, `board.py:1570`). Helped and hurt counts are credited when an
  attempt ends (`board.py:1375`, `library.tally`). K010 shows 26 helped and 5 hurt; K013 shows 12 and 1; K018 shows 0
  and 0. Lessons cover only pitfalls, not where code lives. The seed should copy this lifecycle: choose at issue,
  store it in the task record, render it in the closing section, and score it when the task ends.
- T020 cut the board prompt down to "only what applies to that task". A seed must stay small: I propose a 1.5 KB cap.
  In the replay the seeds averaged 1.0 KB, with a maximum of 1.6 KB (`files/out/seed_examples.md`).
- K008 (the fragile, central modules `board.py`, `hub.py`, `cli.py` and `node.py`) explains why the "most changed
  files" prior alone does poorly (R@5 0.23): those files change in almost every task.
- Sibling tracks shared these papers this loop: K019–K028 (AGENTS.md studies, RepoGraph, CodexGraph, context-file
  claims). K023 is Agent Retrieval Bench, shared by T052. My K029 duplicates it, with the seed-pilot numbers added.
  I shared K029–K034 (see Sources).
- The ledger has no verified entries (`.hamstercule/ledger.md`). No earlier task built a seed or a code index.
  `seed.py` and `tests/test_seed.py` do not exist yet.

**Literature (read in full unless marked)**
- *Agent Retrieval Bench* (arXiv 2607.24882; K023/K029) is a file-level retrieval benchmark with 345 positive samples.
  - BM25 alone is weak there (R@20 0.445, MRR 0.152). RepoMap has the best yield at an 8K budget (0.379), embeddings
    the best R@20. No family wins every task.
  - Seed pilot: 45 samples, a single run each, Codex GPT-5.5 with closed tools (list/grep/read only, no editing).
    - A lexical seed raised final file F1 from 0.322 to 0.398 and moved the median first gold hit from step 3 to 2.
    - It used 6.24 calls against 3.71 with no seed, and 2244 post-seed tokens against 2137. So "less
      exploration" holds only against a *random* seed (8.49 calls), not against no seed.
    - Paired: 33% of samples improved and 29% worsened.
  - Logged agents never touched a gold file on 27–35% of samples.
- *Repository-level code search over commit history* (arXiv 2502.07067). BM25 over past commit messages, with scores
  summed onto the files each commit changed: MRR 0.227, P@1 0.139, R@10 0.265 (7 repositories). CodeBERT reranking
  (which needs a model) raises MRR to 0.434. The model-free half is the "history" list in my seed.
- *Agentless* (arXiv 2407.01489; read the first 60K of 136K characters). Its localization goes in three steps: files,
  then classes or functions, then lines. It shows each file to the LLM as a "skeleton" of declaration headers. Ranking
  uses an LLM plus embeddings, so it is not usable on the hub. The skeleton format (names with line numbers) is the
  model-free idea I keep.
- *Subtask-level memory* (arXiv 2602.21611). +4.7 pp Pass@1 mean on SWE-bench Verified. The mechanism needs an LLM to
  segment and abstract. Two findings bear on this track:
  - instance-level memory hurt Claude 3.7 (52.2 → 51.1);
  - raw trajectories gave only +1.2 pp, against +3.9 pp for abstracted insights, which leave out file paths.
- *SWE-ContextBench* (arXiv 2602.08316).
  - Oracle summaries of the related earlier task (about 217 tokens) raised resolution from 26.3% to 34.3%. For Claude
    Code they cut tool calls from 44.7 to 36.2 and time from 344 s to 281 s.
  - Summaries the agent picked itself lowered resolution to 22.2%.
  - Lesson: notes from the *right* earlier task help, and wrong ones hurt.
- *MemDev-Bench* (arXiv 2610.27524).
  - Memory systems raise resolution from 35.3% to about 40%, but harm 5–10% of tasks. Noisy history raises the harm.
  - Memory mostly improves *line and edit* localization. File recall is already 74% without memory.
  - Raw earlier trajectories cut steps from 185 to 113–142.
- *Handoff Debt* (arXiv 2606.02875). For a successor that takes over the *same* interrupted task, notes cut median
  events by 20–46% and raw traces by 57–59%. This bears on retries more than on fresh tasks.

## Approaches compared

All numbers in the table are mine. They come from `files/seed_eval.py`, run on the cluster (`ham compute run`,
4 jobs). The results are in `files/out/seed_summary.json` (summary), `files/out/seed_rows.json` (per task) and
`files/out/seed_examples.md` (the seed text each task would have had).

**Setup**
- The gold set is the files each `Tnnn:` commit changed, without `.hamstercule/`. 6.3% of changed files were new
  files, which no seed can name. That left 119 gold files, a mean of 4.1 per task.
- The index is the tree at the commit's parent. The history is the tasks landed before it.
- RRF uses k=10, and its weights were fixed before the run. On 31 tasks, I did not tune them.

| Seed (files ranked) | R@5 [95% CI] | hit@5 | P@5 | MRR | R@10 |
|---|---|---|---|---|---|
| Paths named in the task text | 0.41 [0.27, 0.55] | 0.65 | 0.24 | 0.54 | 0.44 |
| Most-changed files so far (prior) | 0.23 | 0.52 | 0.16 | 0.41 | 0.42 |
| BM25 over earlier tasks → their files ("history") | 0.26 [0.15, 0.40] | 0.48 | 0.18 | 0.39 | 0.39 |
| BM25 over symbols, max per file | 0.42 [0.30, 0.55] | 0.74 | 0.25 | 0.62 | 0.57 |
| BM25 over whole files | 0.48 [0.36, 0.60] | 0.81 | 0.30 | 0.53 | 0.66 |
| RRF: mentions + symbols | 0.56 [0.44, 0.70] | 0.84 | 0.36 | 0.77 | 0.71 |
| RRF: mentions + symbols + history | 0.62 [0.50, 0.74] | 0.94 | 0.38 | 0.72 | 0.77 |
| **RRF: mentions + whole files + history** | **0.665 [0.55, 0.78]** | **0.97** | **0.39** | **0.70** | **0.80** |
| RRF: all six lists | 0.64 [0.52, 0.76] | 0.90 | 0.40 | 0.76 | 0.79 |

**Paired differences in R@5**
- The recommended fusion minus "paths named": +0.25 [0.13, 0.38].
- Minus mentions + symbols: +0.10 [0.02, 0.20].
- Minus mentions + symbols + history: +0.05 [−0.004, 0.13], so the three fusions are not clearly different.
- Adding history to mentions + symbols: +0.05 [−0.01, 0.12].
- History gets better as the run grows. On the second half of the tasks, history alone has R@5 0.41 and MRR 0.55, and
  mentions + symbols + history has R@5 0.63 with hit@5 0.94.

**What it adds where the task text says little**
- 11 of 31 tasks name none of their changed files by path. On these, the recommended fusion has R@5 0.54 and hit@5 0.91.
- On the 22 tasks with changed files the text does not name, its top 5 holds at least one of them 68% of the time.
- Excluding tests from the gold set: R@5 0.74, hit@5 0.97.

**Symbols (line pointers).** Of the `def`s that a commit touched, 28% are in the top 10 symbols and 42% in the top 20
(29 tasks with Python changes). Symbol pointers are useful leads, not answers. This is why the recommendation shows
only 3 per file.

**Agent reading before the first edit**
The logs I parsed are all logs with an edit, including attempts that were sent back: Claude 18, Codex 19, agy 11. The
"seed" column here is the mentions + symbols + history fusion's top 5.

| | Claude | Codex | agy |
|---|---|---|---|
| Median calls before first edit | 16 | 7 | 33 |
| Median time to first edit | 116 s | no clock in log | ~319 s (sum of step durations) |
| Mean read and search calls before first edit | 7.8 + 6.7 | 3.9 + 1.8 (one shell call often reads several files) | 22.2 + 10.0 |
| Distinct project files read before first edit | 10.3 | 9.6 | 15.4 |
| …of which the task changed | 40% | 28% | 25% |
| …of which in the seed's top 5 | 23% | 19% | 20% |
| Read calls before first edit on seed files | 48% | 63% | 26% |
| Median calls to first contact with a changed file | 0 | 1 | 3 |
| Seed top 5 holds a changed file | 13/13 | 14/15 | 8/9 |
| Upper bound on calls saved in *finding* files | 1.5 | 1.1 | 4.3 |

Reading the table (inference):
- On this run, tasks usually name their files. Claude and Codex find a changed file at once, so a file seed cannot save
  them much.
- Most reading before the first edit goes to files the task did not change (60–75%), and the seed does not name
  most of those either.
- Where a seed can help is narrower reads: symbols and line ranges in place of whole files. Notes from earlier
  tasks can also spare the agent rediscovery. agy has the most headroom.

**The approaches, one by one**
1. **Path and identifier mentions only.** Trivial to build, and precise when present. It misses 65% of changed
   files, and gives nothing on 11/31 tasks. It is also the part agents already do for themselves.
2. **Static BM25 over code (files or symbols).** Stdlib `ast` and BM25, about 150 lines of code, and an index of
   about 120 files that rebuilds in under a second, cached by blob sha.
   - Failure: vocabulary mismatch. The task "make the dashboard look alot better" scores `render.py` and `engine.py`
     above `hubs.py`.
   - Failure: big central files (`cli.py`, `hub.py`) win on many words.
   - ARB finds BM25 the weakest family. Here it is the strongest single list, likely because task texts on this run
     are long and written by agents who name identifiers.
3. **History: BM25 over earlier tasks → the files they changed** (arXiv 2502.07067, without its reranker). It needs
   only board records and `git diff` of landed commits.
   - It is weak early in a run and gets better as the run grows.
   - Failure: it follows topic words. "dashboard" tasks pull in `httpd.py`, which is right, but also earlier tasks'
     test files.
   - It is the only source of notes from earlier tasks, through their reports' `## Worth knowing`, which 14 of 33
     reports have. 26 of 31 replayed seeds carried at least one earlier task that touched a seeded file.
4. **RepoMap-style graph (PageRank on references, Aider).** ARB's best list at an 8K budget, but it is a whole-repo
   map. The `codemap` track covers that idea. Personalising it to the task would need a reference graph from `ast`.
   I did not build it here, and on 31 tasks I could not separate it from BM25 anyway.
5. **Model-based localization (Agentless, embeddings, CodeBERT rerankers, subtask memory).** These are the stronger
   rankers in the papers, but they need a model on the hub or extra dependencies, which the run's tenets exclude.
   Each node's own agent already does model-based localization with grep.
6. **Raw earlier trajectories as memory.** Handoff Debt and MemDev-Bench show the largest step cuts from raw traces.
   But traces are 25K tokens or more each (SWE-ContextBench). They live on each node (`.ham-node/logs`), are
   program-specific, and raise harm under noisy history. That rules them out for a fresh task. They could fit a retry
   of the *same* task later.

## Recommendation

**Build approach 3 fused with 1 and 2: the "mentions + whole files + history" row, plus symbol line pointers for the
seeded files. Make it switchable, so the `measure` track can compare seeded and unseeded tasks.**

### Where it goes in the code

**`hamstercule/seed.py` (new, stdlib only).** Port the functions from `files/seed_eval.py`: `words`, `BM25`,
`py_symbols`, `md_symbols`, `build_seed`, `render_seed`.
- `index(ws, sha)`:
  - Take the tree at `board.MAIN` (`refs/heads/ham/main`, `board.py:38`) with `git ls-tree -r` and
    `gitio.read_blobs` (`gitio.py:88`), with no checkout.
  - Keep text files outside `.hamstercule/` and `compute-out/`.
  - For each file, record its symbols: qualname, start line, end line, and terms (name ×3, docstring ×2, body
    identifiers and strings, path). Markdown gets one section per heading.
  - Cache per blob sha under the workspace's `local/` folder, which is already in `.hamstercule/.gitignore`.
- `history(ws, st)`:
  - List the board items that have `landed` in `state.json` (the hub's in-memory board state).
  - For each: title and body (`board.descriptor`), and the files changed (`git diff --name-only <landed>^ <landed>`,
    without `.hamstercule/`). The landed sha is immutable, so cache this per item.
  - Also the first bullet of `## Worth knowing` from `board/<id>/report.md`.
- `choose(ws, st, title, body, n_files=5, n_syms=3) -> dict`:
  - RRF with k=10 over: mentions (weight 2), whole-file BM25 (weight 1), and history (weight 1). History sums the BM25
    scores of the 5 most similar earlier tasks onto the files they changed.
  - For each chosen file, add the 3 best-scoring symbols in that file with their line numbers.
  - For each of the top 3 similar earlier tasks that changed a chosen file, add a note line (≤240 characters).
  - Return `{"head": sha, "files": [{"path", "why", "syms": [[qualname, line]]}], "notes": [{"task", "files",
    "note"}]}`.
  - Wrap the whole function in try/except and return `{}` on any error. A seed must never stop a task from being
    issued.
- `text(seed) -> str`:
  - The prompt section, capped at 1.5 KB.
  - Header: `## Where to start`, then `Chosen by word match over ham/main at <sha8> and earlier tasks; not checked:
    open them before relying on them.`
  - Label each file "named in the task", "a name in the task is defined here", "changed by similar tasks" or "word
    match". This matters: the replay showed that identifier matches put `engine.py` and `plan.py` into T042's seed as
    if the task had named them.

**`hamstercule/board.py`**
- In `issue` (`board.py:1196`), next to `rec["lessons"]`, for `d["kind"] == "do"` (the kind I evaluated):
  `rec["seed"] = seed.choose(...)`, unless `[seed] files = 0`.
- When `[seed] ab = true`, give no seed to tasks with an odd number and record `rec["seed_off"] = True`, so the
  `measure` track can compare the two groups over the same period.
- When a task lands (where `landed` is set and `library.tally` runs, `board.py:1456–1461`), log
  `ws.event("seed_scored", task=…, files=…, changed=…, recall5=…, hit=…)`. This gives the run a live, model-free
  score of the seed, the same way lessons get helped and hurt counts.

**`hamstercule/render.py`**
- `closing(ws, rules_, lessons, mine, thread, seed=None)`: put `seed.text(seed)` after the Must block and before the
  lessons.
- `board.prompt` (`board.py:1570`) passes `rec.get("seed") if worker else None`.

**Prompts and config**
- `prompts/board_frame.md` and `board_do.md` need no change, because the section explains itself. Do not add a rule
  that tells agents to use it: ARB and MemDev both report harm when agents follow context without checking it.
- Add `[seed] files = 5, symbols = 3, ab = false` to `ws.DEFAULTS` (`ws.py:64` holds `lessons`) and to
  `templates/config.toml`.

**`tests/test_seed.py`.** Build a temporary git repo with three Python files and one Markdown file, plus two
landed-task fixtures. Assert that:
- a file named in the task text ranks first;
- a file changed by a similar earlier task enters the seed;
- symbol line numbers match the `def` lines;
- a file with a syntax error does not crash `index`;
- `text` stays under the cap;
- `files = 0` gives no section.

Keep tests free of `ham` subprocesses, or remove `HAM_ROOT` from their environment (K010).

### What to measure

**Offline, before landing.** Point `files/seed_eval.py` at `seed.choose` (it has the same functions). R@5 should be
about 0.66 or higher and hit@5 about 0.95 on the 31 tasks. Update the replay as more tasks land.

**Online, from the hub:**
1. The `seed_scored` events: recall@5 and hit@5 of the seed against each landed diff. Expect about 0.55–0.7 and 0.9.
   A large drop means that the index or the history broke.
2. With the `measure` track, per program, seeded tasks against unseeded ones (`ab = true`):
   - calls before the first edit;
   - read and search calls before the first edit;
   - distinct files read before the first edit;
   - time to first edit and total time;
   - the rate of tasks sent back.

   On the evidence above, look first at agy (33 calls before the first edit; the first changed file reached after a
   median of 3 calls) and expect Claude and Codex to change little.

   A change counts only if these numbers improve with no rise in tasks sent back. That is the loop's rule. ARB's
   paired result (33% better, 29% worse) says to look at the share of tasks that got worse as well as the mean.
3. Prompt size: the seed section should stay at 1.5 KB or less. The replay averaged 1.0 KB, with a maximum of 1.6 KB
   before the cap.

**Power.** With about 15–30 tasks per loop, a difference in median calls smaller than about 30% will not be
resolvable. Report intervals and do not over-read single tasks.

### What I could not find out, and the limits of this evidence

- I did not measure the effect on agent behaviour. The "calls saved" figures are upper bounds on *finding* files,
  computed from logs of runs that had no seed. Whether line pointers and notes shorten reading for understanding can
  only be measured live.
- The replay is a little optimistic. It indexes the tree at the commit's *parent*, which is `ham/main` when the task
  landed, not when it was issued. Earlier tasks that landed while the task was in progress are counted as history.
- The log parsing uses heuristics. Shell commands are sorted into read, search or edit by regex. Codex logs have no
  timestamps. agy time is the sum of step durations. Claude's "first edit" excludes edits under `.hamstercule/`.
  The logs include attempts that were sent back. The logs were copied to the cluster for the job and are not handed in
  (29 MB, and they hold full transcripts).
- n = 31 tasks from one repository, written mostly by agents who name identifiers. Rankings between the fusion variants
  are not resolved (overlapping intervals).
- `rsrc` is not installed on this machine, so I could not search X, HN, Reddit or YouTube. I used `ham search --arxiv`,
  `ham fetch` and web search, which worked.

## Sources

**Papers**
- Agent Retrieval Bench, arXiv 2607.24882, https://arxiv.org/abs/2607.24882v1. Read in full (all 121K characters
  fetched; sections 1–2, 7, 8.7 and the seed pilot read closely). Shared as K029; it duplicates K023 from T052.
- Repository-level Code Search with Neural Retrieval Methods, arXiv 2502.07067, https://arxiv.org/abs/2502.07067v1.
  Read in full. Shared as K030.
- Structurally Aligned Subtask-Level Memory for SWE Agents, arXiv 2602.21611, https://arxiv.org/abs/2602.21611v1.
  Read in full. Shared as K031.
- SWE Context Bench, arXiv 2602.08316, https://arxiv.org/abs/2602.08316v3. Read in full. Shared as K032.
- MemDev-Bench, arXiv 2610.27524, https://arxiv.org/abs/2610.27524v1. Read the results, analysis and design sections
  (pages 1–11); not the appendices. Shared as K033.
- Handoff Debt, arXiv 2606.02875, https://arxiv.org/abs/2606.02875v2. Read the abstract and results tables (Tables
  1–3). Shared as K034.
- Agentless, arXiv 2407.01489, https://arxiv.org/abs/2407.01489v2. Read the first 60K of 136K characters
  (abstract, approach, localization). Not shared: it needs a model, and only its skeleton format is used here.
- Do Context Files Help Coding Agents?, arXiv 2607.27250, https://arxiv.org/abs/2607.27250v1. Abstract only (from
  `ham search`). Already in the library as K024.
- Reformulate, Retrieve, Localize, arXiv 2512.07022, https://arxiv.org/abs/2512.07022v1. Abstract only. LLM query
  reformulation in front of BM25 (35% better first-file rank); it needs a model.

**Web (search-result summaries only; not opened)**
- Aider repo map: https://aider.chat/docs/repomap.html, https://aider.chat/2023/10/22/repomap.html and
  https://deepwiki.com/Aider-AI/aider/4.1-repository-mapping. Summary only: tree-sitter symbols, PageRank
  personalised to the chat's files and the identifiers it mentions, and a token budget.
- Practitioner posts on hand-off notes, for example
  https://builder.aws.com/content/3LVv7v1qJ7fyd8buaDIKJYZbw9K/why-ai-coding-agents-forget-memory-handoffs-and-latent-context.
  Search summary only; unverified claims, not relied on.

**This run**
- Code read: `hamstercule/render.py` (365–398), `hamstercule/board.py` (1150–1205, 1547–1620),
  `hamstercule/library.py` (519–545, 715–721), `hamstercule/node.py` (1290–1302, what a compute job ships),
  `hamstercule/prompts/board_frame.md` and `board_do.md`.
- Records: `.hamstercule/library/INDEX.md` (K001–K018), `.hamstercule/ledger.md` (empty), K019–K028 (sibling tracks),
  board records T001–T049 and their `report.md` files.
- Stream logs: `~/NewGit/hamstercule-agents/{claude,codex,agy}/.ham-node/logs/T*.do.N.json`.

**Files handed in**
- `.hamstercule/board/T053/files/seed_eval.py`: the replay and log analysis (stdlib).
- `.hamstercule/board/T053/files/out/seed_summary.json`: all aggregate numbers, bootstrap intervals and per-program log
  figures.
- `.hamstercule/board/T053/files/out/seed_rows.json`: per-task rankings and metrics.
- `.hamstercule/board/T053/files/out/seed_examples.md`: the seed text each of the 31 tasks would have received, with
  what it actually changed.

To run `seed_eval.py` again:
```
git bundle create files/_in/repo.bundle HEAD
# copy board/T0*.json, board/T0*/report.md and board/state.json into files/_in/board/
# copy each node's logs into files/_in/agentlogs/{claude,codex,agy}/
ham compute run --output .hamstercule/board/T053/files/out -- python3 .hamstercule/board/T053/files/seed_eval.py \
  --repo .hamstercule/board/T053/files/_in/repo.bundle --board .hamstercule/board/T053/files/_in/board \
  --logs .hamstercule/board/T053/files/_in/agentlogs --out .hamstercule/board/T053/files/out
```
The staging folder must not be named `logs/`, because `.hamstercule/.gitignore` drops it. A job ships only
the task's own `files/` folder from the workspace.
