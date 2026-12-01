# T099: Loop 3 evidence-pack, research

## Short answer

Not by much, on this run's own data. A model-free function-level pack is cheap to build, and its best per-byte setting is clear:

- **Setting:** symbols the task names go first, then the seed's own symbol-BM25 order. Each one is shown as its whole body when it is ≤ 80 lines, otherwise as its signature (Rivet's ladder), at **6,000 bytes**.
- **Hunk coverage:** on the 13 tasks landed after the T072 tuning set, this pack holds **31–33% of the landed diff hunks**. The ceiling with the answer known is 42% at the same budget.
- **Budget:** coverage per KB peaks at 4.5–6 KB and drops by 4–5x after that.
- **Reads:** it would have answered only **2 of 31** of the reads and searches the agents made before their first edit (T074, T077, T084), and **0 of 18** of those calls in full.
- **Why so few:** agents read far more than the code they change (test fixtures, whole test files, usage greps), and they batch several reads per call. A pack holding exactly the changed functions answers only 3 of 31.
- **code2test:** a test-file link adds nothing on held-out tasks, because the changed test is already in the seed's top 5 for 11 of 12.

Recommendation: build the pack small and **off by default** in `seed.py`, together with replay scoring (`seed replay --pack`). Carry this offline prediction to loop 4: about 0–1 pre-edit calls saved per task, below what a 12–24-task live A/B can detect. Do not build callers, outlines or a separate code2test section. Details are under Recommendation.

## Prior art

**What the run has.**
- The seed (`hamstercule/seed.py`; L1 a0e6879/d5c80e3, L2 37ff5cd) gives 5 files, each with 3 `symbol :line` pointers and earlier tasks' notes, in at most 1,500 bytes (`seed.text`).
- The T090 replay (n=49, `.hamstercule/board/T090/report.md`) measured R@5 0.752 and hit@5 0.980 overall. On the 10 tasks after T072, fused R@5 is 0.98, the same as named-only.
- Live, T084 (seed on) made its first edit at 83.4 s, with 13 calls before it (`before_edit`: read 7, search 10, from `events.jsonl` `agent_measure` v2).
- The ledger is empty: nothing here is verified by the harness.
- Library entries used: K064 (Rivet), K065 (granularity), K023/K029 (Agent Retrieval Bench), K022 (Gloaguen), K024 (Khatri), K034/K032 (hand-offs), K075 (seed prior lesson), K038/K073 (the L1/L2 seed research answers), K060 (arms are lost for unlanded tasks).
- New entries I shared: K097 (RepoNav), K098 (ContextSniper), K099 (Stratum).
- No earlier task built or scored inlined code in the seed. This track's question is new to the run.

**What the literature shows** (details and how much I read of each under Sources):
- **Rivet** (arXiv 2610.34967, K064). Context construction for *single-function generation* (DevEval, RepoExec) at 4K/8K tokens, Mini-SWE-Agent scaffold.
  - Ablations (Table 3, 4K): removing Signal Grounding costs 21.7 pp Pass@1 and removing Utility Linking (deps, callers, config) 16.8 pp. Removing Budget Shaping, the ladder of full snippet → signature → summary, costs only 2.9 pp.
  - The authors note that later stages *amplify* grounding errors: wrong anchors fill the budget with irrelevant code.
  - It reports Pass@1 and cost, not exploration calls. Its setting is not an exploring agent that edits several functions.
- **Fault-localization granularity** (2604.00167, K065). Under perfect localization in Agentless, function/class-level context beats file-level (45.6% vs 42.6% resolved). I read only the abstract; K065 is another agent's full reading.
- **Agent Retrieval Bench** (2607.24882, K023/K029).
  - The median gold evidence is 27 lines (4.7% of its file), and 14 lines for code2test (Table 11).
  - In its seed-intervention pilot (45 samples, Codex, single runs, Table 16), *every* seed **raised** tool calls over no seed: 3.71 with no seed, 5.42–6.24 with retrieval seeds, 8.49 with a random seed, 4.18 with oracle. Seeds reached gold earlier and raised file F1 (0.32 → 0.40), and 29–36% of samples got worse.
  - 62 of 106 code2test samples are "workflow-conventional", meaning the test is found by naming convention.
- **ContextSniper** (2607.01916, K098). Function-level evidence packets with path:line headers, served *at tool time* in place of whole-file reads and grep output.
  - Over 50 tasks it used 51.5% fewer tokens and 46.4% fewer actions (OpenClaw), and 40% fewer tokens and 28% fewer rounds (OpenCode).
  - Resolved rates were 24% vs 26% and 58% vs 60%. One run per instance, and two re-runs were swapped in.
  - The savings come from intercepting reads, which a prompt-time seed cannot do.
- **RepoNav** (2609.08355, K097).
  - "Correct file, wrong function" is 44–58% of function-level misses. The cause is premature anchoring on a salient nearby symbol, and flat snippet lists reinforce it.
  - A file-centred scaffold with sibling symbols raised Function Acc@5 from 0.484 (flat snippets) to 0.557, averaged over 7 models.
- **Stratum** (2610.36153, K099). Selection, not capacity, is the bottleneck: the median fix touches 2 files. Even with transitive imports and test-naming links, 47.3% of co-edited file pairs stay disconnected.
- **Generic context does not help:** Gloaguen (2602.11988, K022) and Khatri (2607.27250, K024).
- **No study I found compares inlined snippets with file pointers for an *exploring* agent and measures its calls.** The brainstorm said the same; I confirm it for arXiv up to 2026-11.
- **Posts and threads:** `rsrc` is not installed here, so I could not read X, HN, Reddit or YouTube. Two web searches turned up only blog-level claims (summaries listed under Sources, none read in full, none relied on).

## Approaches compared

**Measurement.** All numbers come from compute jobs over a clean clone of ham/main 53bc0b3 (`files/_in/repo.bundle`, full history):
- `files/pack_eval.py`: job J5faca9853158, re-run with two more variants as J715b6b4583fb.
- `files/pack_stats.py`: job J53c78ffc0ff9.
- All ran on pve1-gpu, Python 3.12.

For each landed task, the script ranks the seed exactly as `python3 -m hamstercule.seed replay` does: `seed.rank` at the task's parent, with earlier landed tasks as history. It cuts a pack from the seed's 5 files at budgets of 1.5, 3, 4.5, 6, 9, 12 and 18 KB, then scores two things:
- **(1) Hunk coverage:** the share of `git diff -U0` hunks in pre-existing files lying wholly inside the packed lines. A pure insertion counts when it sits next to a packed line.
- **(2) Read coverage:** the share of read and search units before the first project edit that the pack answers.
  - Units are taken from the saved Claude logs by parsing each Bash call into its `sed -n`, `cat`, `head`, `grep` and `rg` segments, plus `Read` and `Grep` calls. The first edit is found with `stream.classify` and `Activity.project_edit`, rooted at the init `cwd`.
  - A read is *answered* when at least half its lines are packed. A search is answered when every matched line, with its `-A`/`-B` context, is packed.
  - "Hit" means any overlap.

The held-out slice is tasks > T072: n = 13, with 255 hunks. Read logs are thin:
- After T072: T074 and T077 (saved logs) and T084 (live v2 heartbeats: the last 6 calls per beat, cut at about 100 characters, so 7 of its 13 pre-edit calls are visible). That gives 31 code units in 18 calls.
- In all: T057, T060 and T061 are added, for 71 units in 34 calls.
- T038, T046 and T047's logs hold no tool calls.

Each log's first edit came after 6 calls. Full tables are in `files/out/summary.md` and `files/out/stats.md`.

| approach | held-out hunks inside the pack at 6 KB | at 18 KB | pre-edit units answered at 6 KB (held-out / all) | any-line hit at 6 KB | cost here | how it fails |
|---|---|---|---|---|---|---|
| A. Today: pointers only (≤ 1.5 KB) | 0 (no code inlined) | – | 0 | – | none | the agent opens every file; of the functions today's seed names, the first 3 hold 22% of hunks and the first 10 hold 37% |
| B. Whole bodies, seed symbol-BM25 order | 0.239 | 0.408 | 0/31, 0/71 | 8/31 | small | big functions eat the budget; coverage is not monotonic in budget (0.133 at 3 KB, 0.110 at 4.5 KB) |
| C. Rivet ladder (body ≤ 80 lines, else signature) | 0.141 | 0.365 | 0/31, 0/71 | 13/31 | small | signatures of big classes (`class Node:` plus a method list) cost bytes and cover no hunk |
| **D. Named-first ladder** (symbols the text names first) | **0.329** | 0.467 | **2/31**, 2/71 | 11/31 | small | needs the task to name a symbol; T085's named symbols were not the changed ones (0 hunks in its top 3 functions) |
| E. D plus a code2test line (≈ 90 B per module) | 0.314 | 0.463 | 2/31, 2/71 | 14/31 | small | held-out: test already in top 5 for 11/12, link adds 0; all tasks: +7/37 (20 → 27) |
| F. E plus up to 3 call sites per anchor (Rivet usage) | 0.325 | 0.463 | 2/31, 2/71 | 17/31 | small | more overlap, no more answers; agents' usage greps span 4–6 files |
| G. Outline: every def with `:start-end` for seeded and test files | 0.086 | 0.106 | 0/31, 0/71 | 15/31 | small | answers 0/11 held-out searches: agents' outline greps mix in `self.nodes`, `root` and constants |
| H. Outline (≤ half) plus D | 0.208 | 0.416 | 2/31, 2/71 | 19/31 | small | half the budget buys no answers |
| reference: gold (the changed functions, ladder) | 0.416 | 0.600 | 3/31, 5/71 | 11/31 | needs the answer | ceiling: 15% of hunks are module-level (imports, constants), 16.5% are in functions > 80 lines |
| I. Tool-time packets (ContextSniper, FastContext) | – | – | – | – | needs integration with each program's read/grep tools on members' machines (Claude, Codex, agy) | out of this track's scope (seed.py); the paper's own correctness signal is a slight loss |

**Budget, for approach E (held-out).** "Average" is coverage per KB of the bytes actually packed; "marginal" is the extra coverage per extra KB.

| budget | 1.5 KB | 3 KB | 4.5 KB | **6 KB** | 9 KB | 12 KB | 18 KB |
|---|---|---|---|---|---|---|---|
| average coverage per KB | 0.045 | 0.048 | 0.052 | **0.055** | 0.041 | 0.031 | 0.026 |
| marginal coverage per KB | 0.045 | 0.051 | 0.058 | **0.066** | 0.014 | 0.001 | 0.017 |

- On all 52 tasks, average coverage per KB is flat at 0.030–0.034 from 1.5 to 6 KB (0.183 coverage at 5.7 KB) and falls after that (0.025 at 9 KB). The marginal gain peaks at 6 KB (0.037).
- Approach D at 4.5 KB has the same efficiency, 0.055/KB, with 0.247 coverage.
- With n = 13 the curve is noisy: approach B is not monotonic. I would not claim a sharper optimum than "4.5–6 KB".

**Function localization is good at the top and thin below it** (held-out, `stats.md`):
- The function the symbol order ranks first is one the task changed in 10 of 13 tasks (BM25 order) or 9 of 13 (today's 3-per-file order). The median rank of the first changed function is 1.
- Tasks change many functions, so the top 1 holds 11–16% of hunks, the top 3 holds 22–33%, and the top 10 holds 37–57%.
- Where hunks lie:

| location | share of held-out hunks |
|---|---|
| functions ≤ 80 lines | 64.3% |
| functions > 80 lines | 16.5% |
| module level | 14.9% |
| class body outside methods | 3.9% |

This matches K065 and ARB: function level is the right *unit*. But on this run a task's change is spread over 4–10 functions.

**Why the pack answers so few reads** (`stats.md`, all six logged tasks):
- There were 37 reads. The median read per task was 26–153 lines, and 10 of the 37 were over 80 lines. Examples: whole `cat` of `metrics.py` (344 lines) and `test_metrics.py` in T077, and `sed -n 177,560p tests/test_node_update.py` in T084.
- 16 of the 37 reads were of test files, looking for fixtures and patterns (T084: 4 of 4).
- Only 16 of the 37 reads touched a function the task then changed.
- The 34 searches had a median of 3.5 matches, and 9 spanned several files.
- Each call batches about 2 units (3–6 `sed`/`grep` segments in one Bash call), so a call is saved only if all its units are answered. No variant ≤ 12 KB fully answers any held-out pre-edit call.
- One more constraint: Claude Code's Edit tool requires a prior Read of the file. This is stated in this session's own tool definition. Most logged edits used `python3 - <<EOF` scripts, which bypass it, so it binds rarely here.

**Facts vs inference.**

Verified by the jobs: every number above, on this repository at 53bc0b3, with the stated criteria.

Inference:
- That "answered" units are calls an agent would skip.
- That an agent given the pack would read the same way otherwise. ARB's pilot suggests seeded agents may read *more*.
- That Claude's patterns hold for Codex and agy, which have no logs here.

I could not:
- Test the 61-log corpus T080 used. It lives under `/home/thinkies/...` on another machine and is not on this one.
- Get more than partial calls for T084.
- Measure any live effect.

## Recommendation

**Build:** a small, off-by-default function-level pack in `hamstercule/seed.py`, with replay scoring. Tests go in `tests/test_seed.py`. No other file changes, so the live seed arm stays byte-identical during the live-ab window.

1. **Keep the order.** In `rank()`, keep the symbol order it already computes and return it as `seed["order"]`: a list of `[path, q, line, end]`. Today it computes the order and keeps only the top 3 per file.
   - Put symbols the task text names first: `MENTION_SYM` identifiers matched to `q`, `q`'s last part, or `stem.q`, in the seed's 5 files, at most 6.
   - Then use the symbol-BM25 order restricted to the 5 files. Approach D measured this order.
2. **`pack(order, files_text, budget)`, a new function.** Walk the order:
   - A symbol already inside packed lines is skipped.
   - A body of ≤ 80 lines that fits goes in whole, as `` `path` `q` :start-end `` plus a fenced block.
   - Otherwise its signature goes in: the def line or lines up to the colon, plus the first docstring line, plus a class's method list. Signatures go in only while they fit.
   - Return entries `{path, q, line, end, mode, text}`. They stay below `budget` bytes, default 6000.
   - Text comes from the blobs at `head`, read with `gitio.read_blobs`, as `index()` already does.
   - Add one test line per seeded module (`tests/test_<stem>.py`, else the test file that names the module most) **only when that test file is not already among the seed's files**. On all 52 tasks this added 7 hits; on held-out tasks, 0.
   - Do not add callers or outlines (approaches F, G, H: no gain).
3. **The flag.** `choose(ws, st, ...)` builds the pack only when `ws.cfg["board"].get("seed_pack", 0) > 0` (bytes). Use `getattr(ws, "cfg", {})` so the test fixtures' `SimpleNamespace` still works. It stores the entries as `res["pack"]`.
   - `text(seed, cap)` appends a `## Code to start from` section after today's section, and only when `seed.get("pack")` is there. With the flag off, the output is exactly today's.
   - `board.py` already stores `rec["seed"]` whole, so no board change is needed. The pack adds ≤ 6 KB per open do task to `state.json`.
4. **Replay.** `python3 -m hamstercule.seed replay --pack 6000` adds, per task and pooled over all tasks and over tasks > T072:
   - pack bytes;
   - hunks inside packed lines (`git diff -U0` parent..commit, existing files);
   - function hit@1 and hit@3 (classes excluded, because a class span such as `Node`'s covers most of its file).
   - `files/pack_eval.py` has working versions of the hunk parser, the ladder and the coverage test to port.
5. **Tests.**
   - The pack respects its budget.
   - A named symbol comes first.
   - Body or signature is chosen by the 80-line cap, and every `:start-end` matches the AST.
   - Off by default: `text()` is byte-identical with no `pack` key.
   - Replay `--pack` reports coverage on the fixture repository.

**What to measure.**
- **Offline acceptance**, `replay --pack 6000` at 53bc0b3 on tasks > T072:
  - pooled hunk coverage ≥ 0.30 (this study: 0.314–0.329);
  - mean pack ≤ 6,000 bytes;
  - function hit@1, in the pack's own order, in ≥ 8 of 13 tasks (this study: 8 named-first, 10 in BM25 order);
  - today's seed text unchanged.
  - Re-run it as new tasks land: the prediction should be re-checked on tasks after T089, not tuned on them.
- **Live (loop 4), only if someone switches it on.**
  - Primary measure: `before_edit.read + before_edit.search` per do run from `agent_measure` v2, against the seed-on, pack-off runs. Secondary: `first_edit_ms`, calls, and the sent-back rate.
  - Write down beforehand that the pack counts as working only if the median pre-edit read+search count drops by ≥ 3 per task (T084: 17) with no rise in sent-back.
  - This study predicts about 0–1 calls saved and 2 of 31 units answered, so expect a null result. With n ≈ 12–24 mostly-Claude runs, a pack arm would also halve the cells live-ab needs.
- **What would change this verdict:** read coverage measured on a larger log sample, such as the 61-log corpus on the hub owner's machine or new v2 runs that keep full call text, showing ≥ 25% of pre-edit units answered at 6 KB.

## Sources

**arXiv** (`ham fetch` worked; the arXiv search worked):
- Rivet, Pan et al., https://arxiv.org/abs/2610.34967v1. **Read in full** (characters 0–100,000 of 104,673: all sections through threats to validity; not the references).
- Agent Retrieval Bench, Qin & Xie, https://arxiv.org/abs/2607.24882v1. **Read** sections 1–8 (0–80,000 of 121,194 characters), including Tables 2, 9–12 and 16–17. Not the appendix.
- ContextSniper, Luk et al., https://arxiv.org/abs/2607.01916v6. **Read** 0–60,000 of 81,848 characters: design, synchronization, main results.
- RepoNav, Chai et al., https://arxiv.org/abs/2609.08355v1. **Read** intro, method and main results (0–40,000 characters). Not the appendix.
- Stratum, Sehgal et al., https://arxiv.org/abs/2610.36153v1. **Read** the first 20,000 characters (abstract, introduction, the three measurements). Not the experiment section.
- Fault-localization granularity, Townsend et al., https://arxiv.org/abs/2604.00167v1. **Abstract only** (the library's K065 reports a full reading by another agent).
- PAUSE, Patel et al., https://arxiv.org/abs/2610.29870v1. **Abstract only**: agents reach their first source edit at a median of 60% of the trajectory.
- FastContext, Zhang et al., https://arxiv.org/abs/2606.14066v4. **Abstract only**: `ham fetch` failed with HTTP 404 on the PDF.
- In Line with Context (InlineCoder), Hu et al., https://arxiv.org/abs/2601.00376v3. **Abstract only.**
- Evaluating AGENTS.md, Gloaguen et al., https://arxiv.org/abs/2602.11988v3, and Do Context Files Help Coding Agents?, Khatri, https://arxiv.org/abs/2607.27250v1. **Abstracts only** (library K022, K024).

**Web** (search-result summaries only, none read in full, none relied on):
- CORVUS, https://www.alphaxiv.org/abs/2607.22711
- aider repo map docs, https://aider.chat/docs/repomap.html

**X, Hacker News, Reddit, YouTube:** not read. `rsrc` is not installed here.

**Run data** (in `.hamstercule/board/T099/files/`):
- Inputs in `_in/`:
  - `repo.bundle`: ham/main 53bc0b3.
  - `board/`: Tnnn.json and reports.
  - `streams/`: copies of `.hamstercule/board/T075/files/corpus/T0{57,60,61,74,77}.do.1.json`.
  - `t084_activity.jsonl`: T084's `agent_activity` events from `.hamstercule/events.jsonl`.
- Scripts: `pack_eval.py`, `pack_stats.py`.
- Job logs: `job1.log`, `job2.log`, `job3.log`. Job 3 re-ran job 1 with two more variants and overwrote `out/` with a superset.
- Results in `out/`:
  - `summary.md`, `hunks.json`, `reads.json`;
  - `units.jsonl`, `units_audit.jsonl` (every pre-edit unit, with answered/hit under four packs);
  - `stats.md`, `stats.json`;
  - `examples/` (rendered packs for T074, T077, T082, T084, T088, T089).
- Also used: `.hamstercule/board/T090/report.md`, `.hamstercule/prompts/T084.do.md`, `.hamstercule/events.jsonl`.
- On this machine I only staged inputs, inspected JSON with a few read-only `python3 -c` one-liners, and patched `pack_eval.py` once with a small Python string replacement. Every number in this report comes from the three compute jobs' outputs.
- I changed no project file.
