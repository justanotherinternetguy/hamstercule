# Loop 1 Research Report: `codemap`

## Short answer

Build a **factual, zero-instruction, tiered compact code map** (`hamstercule/codemap.py`, stdlib only) generated **per task from the checked-out worktree** inside `instructions.write(wt, ws)`, capped at **6,000 characters** (~70–80 lines) within `instructions.BUDGET = 12_000` so trusted ledger, library, and skill entries always have headroom. Each non-test Python module gets one line with its path, line count, and sanitized first-sentence docstring, ordered by a blend of **AST import/reference PageRank, recent git churn, and file size**; remaining budget is filled round-robin across modules with **module-qualified, PageRank-ranked public symbols (functions, classes, and key class methods) with exact 1-based line numbers**, followed by a compact `tests/` file list and an H2 line-number index of `INFO.md`. Emit the map only for non-trivial repos (e.g., `>= 5` non-test source files or `>= 500` lines), which avoids noise on tiny repos and keeps `tests/test_skills.py::test_nothing_trusted_writes_nothing` passing without weakening any test.

Why this design: full-text review of the conflicting `AGENTS.md` studies shows that ETH Zurich's +19–23% cost increase and wider exploration (`arXiv:2602.11988v3`) are driven by **prescriptive testing/tooling instructions** and **prose directory overviews**, while vectorless repo maps lead 8K budgeted context yield (`arXiv:2607.24882v1`) and exact code-derived regeneration eliminates the path staleness and monotonic bloat observed in hand- or LLM-maintained context files (`arXiv:2611.29916v1`, `arXiv:2608.11095v2`). Empirical measurements on this repository (35 non-test `.py` files, 21,187 non-test lines) show pure AST PageRank completely misses `hamstercule/cli.py` and `hamstercule/httpd.py` (#1 and #3 most-edited files across historical tasks `T001`–`T049`), that pure-stdlib extraction + PageRank + `INFO.md` indexing takes **~210 ms** on `pve2-cpu`, and that a 6,000-char round-robin tiered map fits all 33 package modules, ~111 line-numbered symbols across 31 modules, all 26 test file stems, and all 19 `INFO.md` H2 sections in **72 lines**.

---

## Prior art

### What this run already has and tried

- **Ledger (`.hamstercule/ledger.md`)**: Empty so far (0 verified entries).
- **Library (`.hamstercule/library/INDEX.md`)**: Contains 18 prior entries (`K001`–`K018`), all marked `provisional` (none confirmed by a person or verified cross-family), plus papers newly shared during loop 1 (`K020`–`K028`).
  - **`K001` (`provisional`, Project overview)**: Documents the repository architecture, conventions (stdlib only, do not split `cli.py`/`board.py`/`hub.py`, prompt-prefix caching tested by `tests/test_prompts.py`), and module layout — but is only reachable via `ham recall`/`ham read K001` and is already partially stale relative to recent landings (`T034`–`T049`, e.g., `plan.py` removed, `loop.py` added).
  - **`K008` (`provisional`)**: Identifies `board.py`, `hub.py`, `cli.py`, and `node.py` as the four largest, most frequently changed modules (high merge-conflict risk).
  - **`K009` (`provisional`)**: Notes `INFO.md` (~107 KB, 1,305 lines) has drifted in places from the code.
  - **`K010`–`K018` (`provisional` lessons)**: Matched to task prompts via `render.lessons_text`, covering pitfalls rather than code navigation.
- **Current `AGENTS.md` pipeline (`hamstercule/instructions.py`, `hamstercule/node.py`)**:
  - `node.prepare()` (`hamstercule/node.py:691`) calls `instructions.write(wt, ws)` once per fresh worktree.
  - `instructions.section(ws)` (`hamstercule/instructions.py:40-97`) builds a single delimited block (`BEGIN`..`END`) capped at `BUDGET = 12_000` characters (noting Codex's 32 KiB combined `AGENTS.md` cap and Antigravity's 24 KB per-file cap) from live ledger entries, human-confirmed or cross-family-verified library entries, and approved skills. When all four are empty — as on this run today — it returns `""` and writes nothing (`tests/test_skills.py:206`).
  - `instructions.write()` writes `AGENTS.md` plus `@AGENTS.md` in `CLAUDE.md` and `@./AGENTS.md` in `GEMINI.md` (skipping symlinks and protected files). `instructions.unchanged()` (`node.py:1176`) and `instructions.keep_out()` (`node.py:792`) guarantee the injected section never appears in `touched()` or landed commits.
- **Baseline measurements in `.hamstercule/problem.md` and `T050/brainstorm.json`**: On Claude nodes, first edits on larger tasks occurred 124–425 s in (`T017`: 903 s total, first edit at 425 s; `T046`: 432 s total, first edit at 124 s), with roughly half of sampled calls being reads. Codex and `agy` read shares are not yet measured (the parallel `measure` track owns `stream.py` and `metrics.py`).

### Published research and open-source systems

*(Verified facts from full-text reads unless explicitly marked abstract/summary-only; note that `rsrc` is not installed in this environment, so live X, Hacker News, and Reddit threads could not be fetched directly.)*

1. **Reconciling the `AGENTS.md` empirical studies**:
   - **Lulla et al. (ICSE JAWs 2026, `arXiv:2601.20404v2`, shared as `K021`; also `K020`)** ran OpenAI Codex (`gpt-5.2-codex`) paired with/without root `AGENTS.md` across 10 repos and 124 small code-only PRs (`<= 100` LoC, `<= 5` files), filtered to files containing conventions, architecture/structure, and project description. Presence of `AGENTS.md` lowered median wall-clock time by **28.64%** (98.57 s → 70.34 s, Wilcoxon `p < 0.05`) and median output tokens by **16.58%** (2,925 → 2,440, `p < 0.05`), with median input tokens slightly higher (+3.41%, non-significant). **Critical limitation**: no full automated test-pass correctness evaluation — only a 50-PR manual sanity check for non-degenerate diffs.
   - **Gloaguen et al. / ETH Zurich (Sept 2026 v3, `arXiv:2602.11988v3`, shared as `K022`)** evaluated Claude Code (`Sonnet-4.5`), Codex (`GPT-5.2`, `GPT-5.1 Mini`), and Qwen Code (`Qwen3-30B-Coder`) on SWE-bench Lite (300 tasks) and CTXbench (138 tasks across 12 Python repos with developer-written context files). Reading the full paper (especially §4.2–4.3 and Appendix B) resolves the apparent contradiction:
     - **Success rates**: Neither LLM-generated (`-0.5%` SWE-bench `p=0.87`; `-2.0%` CTXbench `p=0.37`) nor developer-written (`+2.4%` CTXbench `p=0.21`) context files moved pass rate significantly vs. `None`, though developer-written significantly beat LLM-generated (`p=0.038`).
     - **Why cost (+19–23%, `p < 0.001`) and steps (+2.5 to +3.9) rose**: Trace analysis (§4.3, Fig. 5, Fig. 9, Fig. 11) and category ablations on GPT-5.2 (**Appendix B Table 7**) show agents *strictly follow prescriptive instructions* in context files (`uv`, `pytest`, linters, repo tools), driving more test runs, quality checks, and +14–22% more reasoning tokens. Removing the **testing** section cut cost significantly on both benchmarks (CTXbench `$0.4715 → $0.3730`, `p=0.023`; SWE-bench `$0.3272 → $0.2756`, `p=0.0035`), and removing **tooling** cut cost on SWE-bench (`p=0.0012`). Removing **overview** had no statistically significant cost reduction (`p=0.24` / `p=0.10`) and lowered CTXbench accuracy slightly (`68.12% → 62.32%`, `p=0.15`).
     - **Why prose overviews failed to speed up first-file discovery (Fig. 4)**: The tested overviews were narrative/directory-level prose (mean 641 words across 9.7 sections; only 4/12 even enumerated directories, with no symbol/line pointers), and `GPT-5.1 Mini` wasted early steps searching for and re-reading the context file itself. Notably, when all repo documentation (`.md`, `docs/`, examples) was removed (**Appendix B Fig. 12**), LLM context files *consistently improved accuracy by +2.7%*.
   - **Khatri (July 2026, `arXiv:2607.27250v1`, shared as `K024`)** ran a 288-cell controlled ablation (`NONE`, `ALWAYS ON`, `SELECTIVE` wiki) across Claude Code (`sonnet-4-6`) and Codex (`gpt-5.5`) on 17 tasks across 3 Python repos (`pdm`, `firebase-admin-python`, `opshin`) with hidden gold tests. Correctness showed a bounded null (`<= 10–15 pp` via TOST) because near-miss failures stemmed from implementation skill rather than missing repo facts. Two process findings matter directly here: (1) borderline task difficulty is agent-specific (Spearman `ρ = 0.75`), explaining why single-agent studies disagree, and (2) `turn` metrics are non-portable (Codex emits 1 `turn.completed` per session), confirming Hamstercule must evaluate tool-call counts and time-to-first-edit per agent program.
   - **Staleness and bloat of static context files**:
     - **Ghimire & Damian (Nov 2026, `arXiv:2611.29916v1`, shared as `K025`)** audited 41,090 path claims and 184 dependency rules across 3,602 context files in 3,346 repos. About 2.2% of path claims are real errors (44% from code moves going stale; 39% of stale claims remain unfixed at a median age of 59 days), while 18% of written dependency rules were already broken on the day they were authored.
     - **Chakrabarti (Aug/Nov 2026, `arXiv:2608.11095v2`, shared as `K028`)** tracked 247,694 instruction lifetimes across 1,867 repos and found hand-maintained context files grow nearly monotonically (+226%, +4.7 net instructions/commit) because maintainers lose the rationale to delete old rules, progressively degrading instruction adherence.

2. **Repository maps and code graphs**:
   - **Aider RepoMap (`aider/repomap.py`, read in full)**: Extracts `def`/`ref` tags via `tree-sitter` (with Pygments fallback), builds a `networkx.MultiDiGraph` over files weighted by `sqrt(ref_count)` with multipliers (`10x` for `snake_case`/`CamelCase` identifiers `>= 8` chars, `0.1x` for `_private` or identifiers defined in `> 5` files, `50x` for chat files), runs PageRank, distributes each file's rank across outgoing edges to `(definer_file, ident)`, renders elided source signatures via `grep-ast`, and **binary-searches** the top-`k` tags to fit a token budget (default 1,024 tokens, up to `8x` when no chat files are open). Requires heavy third-party deps (`tree-sitter`, `grep-ast`, `networkx`, `diskcache`, `pygments`).
   - **RepoMapper (`pdavis68/RepoMapper`, read in full)**: Standalone CLI and MCP server re-implementing Aider's Tree-sitter + PageRank + binary-search map, displaying explicit line numbers beside signatures (`46: class RepoMap:`). Same heavy third-party dependency stack.
   - **Agent Retrieval Bench (Qin & Xie, July 2026, `arXiv:2607.24882v1`, shared as `K023`)**: Across 345 positive workflow-retrieval samples in 25 repos, vectorless `aider-style-repomap` achieved the **highest sample-weighted BCY@8k (0.3788)** overall — beating `Qwen3-Embedding-8B` (0.3732), `Qwen3-Embedding-4B` (0.3409), path-aware Lexical (0.2650), and BM25 (0.2051) — and won `trace2code` outright (R@20 `0.8366`, MRR `0.2742`). Two caveats from the full text: (a) under equal repository weighting (Table 5), RepoMap's R@20 dropped from `0.6333` to `0.4619`, showing sensitivity to repo structure; (b) across 345 samples, median gold files are **515 lines** (24.1% `> 1,000` lines) while median labeled evidence spans only **27 lines (4.7%)** (Table 11), showing why file-only maps leave substantial within-file search work on large modules.
   - **RepoGraph (Ouyang et al., ICLR 2025, `arXiv:2410.14684v2`, shared as `K026`)**: Builds a line-level AST def/ref graph (explicitly filtering Python `builtins`, stdlib, and third-party imports) and exposes 1-hop ego-graph lookup via `search_repograph()`. Boosted SWE-bench Lite resolve rate by `+2.00` to `+2.66 pp` across 4 frameworks (RAG, Agentless, AutoCodeRover, SWE-agent) at modest token overhead (`+4%` to `+31%`). Requires an interactive tool action in the agent scaffold, which Hamstercule cannot inject uniformly across Claude Code, Codex, and `agy`.
   - **CodexGraph (Liu et al., 2024/2026, `arXiv:2408.03910v3`, shared as `K027`)**: Stores AST graphs (`MODULE`/`CLASS`/`METHOD`/`FUNCTION`/`USES`/`INHERITS`) in Neo4j and uses a second translation LLM to generate Cypher queries. Strong on CrossCodeEval/EvoCodeBench with GPT-4o and matches AutoCodeRover on SWE-bench Lite (`22.96%`), but raises token cost (`102.25k` vs `76.01k`), OOMed on 43 SymPy instances, and requires both Neo4j and an extra LLM.
   - **Industry context-file size guidelines** (from web search summaries, unverified primary benchmarks): OpenAI Codex truncates combined `AGENTS.md` files at 32 KiB (`project_doc_max_bytes`), Claude Code recommends keeping `CLAUDE.md` under ~200 lines to preserve attention budget, and `hamstercule/instructions.py:37` sets `BUDGET = 12_000` chars specifically to fit Codex's 32 KiB and Antigravity's 24 KB limits.

---

## Approaches compared

### Empirical grounding on this repository

To compare candidate static map formats without guessing, we ran three pure-stdlib scripts on the Proxmox cluster (`pve2-cpu`) against this repository's tracked files and the last 100 commits (supporting scripts and full logs in `.hamstercule/board/T052/files/measure_map.py`, `measure_tiered.py`, `measure_rr.py`, `measurements.txt`, `measurements_tiered.txt`, `measurements_rr.txt`, and `git_log_snapshot.txt`).

**Verified repository facts (`measurements.txt`, `measurements_tiered.txt`)**:
- **Codebase size**: 115 tracked files; 61 `.py` files total (35 non-test = 21,187 lines; 26 test = 11,593 lines); 34/35 non-test modules have module docstrings; 756 top-level defs/classes (636 public); `INFO.md` is 107,350 bytes (1,305 lines, 19 H2 headings).
- **Pure-stdlib build latency on `pve2-cpu`**:
  - AST-parsing all 35 non-test `.py` files: **198.3 ms** (all 61 `.py` files: 313.5 ms).
  - Cross-file reference graph + 30-iteration pure-Python PageRank: **4.6 ms**.
  - `INFO.md` H2 heading scan: **0.5 ms**; `git log -n 100` churn scan: **1.2 ms**.
  - **Total end-to-end build time: ~210 ms** (no third-party packages, no cache required).
- **Critical ranking finding (`measurements.txt` §3 & §6)**:
  - Across the 31 completed board-task commits (`T001`–`T049`) in the last 100 commits, the most-edited production files were `hamstercule/cli.py` (10 tasks; 29 commits in last 100), `hamstercule/hub.py` (8 tasks; 26 commits), `hamstercule/httpd.py` (7 tasks; 18 commits), `INFO.md` (6 tasks), `hamstercule/ws.py` (6 tasks; 15 commits), and `hamstercule/board.py` (5 tasks; 28 commits).
  - **Pure AST PageRank ranked neither `cli.py` nor `httpd.py` in the top 15 modules**, because CLI/HTTP entry points import many modules but are rarely imported themselves (high out-degree, near-zero in-degree). Conversely, pure churn under-ranks core foundational utilities like `gitio.py` and `messages.py`. A weighted blend (`0.45 * PR + 0.40 * churn + 0.15 * lines`) places `board.py`, `hub.py`, `ws.py`, `cli.py`, `node.py`, `library.py`, `compute.py`, `httpd.py`, `render.py`, `drive.py` in the top 10.
- **Two empirical pitfalls caught by inspecting sample outputs (`measurements_tiered.txt`, `measurements_rr.txt`)**:
  1. **Unbounded global symbol pooling**: Letting symbol scores compete without per-module caps let `board.py` take 90 of 103 symbol slots at a 6,000-char budget, starving `cli.py`, `httpd.py`, `render.py`, `drive.py`, and `engine.py` of all symbols. Round-robin per-module capped allocation fixed this immediately: 111 symbols distributed across 31 of 33 package modules in 5,992 chars (72 lines).
  2. **Bare attribute-name collisions**: Matching bare `ast.Attribute` names against `defines` inflated generic method names (`split`, `strip`, `replace`, `read`, `close`, `get`, `run`) because stdlib/builtin type methods (`str.split`, `dict.get`, `file.read`) are not in `dir(builtins)`. Resolving module-qualified references (`alias.attr` from `import`/`from ... import`) plus penalizing common Python method names and boosting `len >= 8` compound identifiers (as in `aider/repomap.py:492-502`) is essential.

### Comparison matrix

| Approach | Evidence (published + measured here) | Fit & cost in Hamstercule | Primary failure modes |
|---|---|---|---|
| **1. Hand-written / LLM-generated prose overview in `AGENTS.md`** (status quo in most repos; `K001`-like) | ETH (`2602.11988v3`): no significant accuracy gain, +19–23% cost, prose overviews did not speed up first-file discovery; Ghimire (`2611.29916v1`): 2.2% path errors (44% stale); Chakrabarti (`2608.11095v2`): +226% monotonic bloat. | Violates hub-no-model tenet if LLM-generated; human-written requires manual upkeep; `K001` is already drifting. | Goes stale on renames/splits; prescriptive prose triggers ETH over-exploration/testing overhead; violates `instructions.py` trust rule if agent-written and unconfirmed. |
| **2. Aider-style signature skeleton (pure AST PageRank, binary-searched to budget)** | Agent Retrieval Bench (`2607.24882v1`): best weighted BCY@8k (`0.3788`) and `trace2code` winner (`R@20=0.8366`). Measured here (`Format B`): at 6,000 chars fits 174 signatures across **only 27/35** modules (93.2% historical task file coverage; omits low-in-degree files). | Pure-stdlib approximation is ~150 LOC and ~210 ms, but Aider's full version needs `tree-sitter`, `grep-ast`, `networkx`. | Pure PageRank drops entry-point modules (`cli.py`, `httpd.py`); signature lines lack module docstrings explaining *why* a module exists; 8/35 modules vanish completely at 6K chars. |
| **3. Flat module + docstring index only (no symbols/line numbers)** | Measured here (`Format C`): all 35 non-test modules + 1-sentence docstrings = 4,313 chars (~37 lines); +524 chars for `INFO.md` TOC. | Trivial (~80 LOC, ~180 ms), 100% file coverage, zero risk of symbol noise. | Agent Retrieval Bench Table 11 shows median gold files are 515 lines with 27-line evidence spans; Hamstercule's 6 biggest files are 919–2,432 lines (`cli.py`, `hub.py`, `board.py`, `engine.py`, `node.py`, `httpd.py`), so file-only pointers still force multiple greps/reads inside large modules. |
| **4. Tiered compact code map: all modules (path + lines + short docstring) + round-robin capped `symbol:line` pointers (hybrid PageRank + churn + size) + `tests/` stems + `INFO.md` H2 TOC** *(Recommended)* | Combines ETH's no-prescription lesson, ARB's RepoMap + span-density evidence, and Ghimire/Chakrabarti's zero-staleness requirement. Measured here (`Format D-RR`): at **6,000 chars**, fits **33/33 package modules, 111 `symbol:line` entries across 31 modules, 26 test stems, and 19 `INFO.md` H2 headings in 72 lines** (~210 ms). | Pure stdlib (`ast`, `re`, `pathlib`, `subprocess`), ~200–250 LOC in `hamstercule/codemap.py` + small hook in `instructions.py`; zero new deps; works on Claude, Codex, and `agy`. | Python-specific AST (other languages need a light regex/file-tree fallback if Hamstercule runs on non-Python repos); docstring text comes from source files and must be single-line sanitized; untested whether static symbol lines outperform flat module index on this run (must be A/B tested). |
| **5. Interactive code graph (`RepoGraph` / `CodexGraph` / MCP RepoMapper)** | RepoGraph (`2410.14684v2`): `+2.0–2.66 pp` on SWE-bench Lite. CodexGraph (`2408.03910v3`): `22.96%` SWE-bench Lite at `102k` tokens. | High complexity; requires custom tool registration or Neo4j/MCP server across heterogeneous member harnesses, breaking Hamstercule's zero-dependency + multi-harness simplicity. | Fails across agents without MCP/custom tools; CodexGraph OOMed on large repos and increased token cost; overlaps with interactive grep/read agents already have. |

---

## Recommendation

### 1. Method: Tiered, factual, zero-instruction code map (`hamstercule/codemap.py`)

Build a deterministic, pure-stdlib map generator with **no prose instructions, no testing/tooling commands, and no aspirational rules** (directly avoiding the cost/exploration mechanism identified in `arXiv:2602.11988v3` Appendix B Table 7):

1. **File discovery (tracked source files, safe against symlinks and `.hamstercule/`)**:
   - Prefer `git ls-files -z` in `wt`, falling back to a filtered filesystem walk when `.git` is absent (skipping `.git`, `.hamstercule`, `__pycache__`, `.venv`, `node_modules`, hidden dirs, and symlinks).
   - Separate production Python files (excluding `tests/`, `examples/`, `benchmarks/` unless no other `.py` files exist) from test files (`tests/*.py`).
   - **Non-Python fallback (for Hamstercule runs on other repos)**: if a repository has `< 5` non-test `.py` files, optionally fall back to a compact top-level directory/file count index only if total tracked source files `>= 10`; otherwise return `""`.
   - **Minimum-size threshold (critical for both signal-to-noise and existing tests)**: Return `""` when the repo has fewer than `MIN_FILES = 5` non-test source files **and** fewer than `MIN_LINES = 500` non-test source lines. On tiny 1–2 file repos (including `tests/test_skills.py::test_nothing_trusted_writes_nothing`, which uses a 2-file, 9-line `calc.py`/`check.py` repo), no map is needed and no `AGENTS.md` is written.

2. **AST parsing and collision-free reference graph (`ast` only)**:
   - Parse only non-test `.py` files (cuts build time from 314 ms to ~200 ms; skip files with `SyntaxError` or `> 1 MB` gracefully).
   - Extract per module: line count, sanitized first-sentence module docstring (collapsed to one plain line, leading `#` stripped, capped at **75 characters**), top-level `def`/`async def`/`class` with 1-based `node.lineno`, and public methods of top-level classes (`ClassName.method:lineno`) so class-centric modules (`hub.py`, `node.py`, `ws.py`, `httpd.py`, `stream.py`) expose real internal landmarks.
   - Build cross-file directed edges cleanly:
     - **Import edges** (`import x`, `from . import y`, `from pkg.y import z`) with weight `2.0`.
     - **Module-qualified symbol references** (`alias.attr` where `alias` was imported as a local module, plus `from .mod import sym` names) — this directly resolves `board.post`, `instructions.write`, `library.entries` without false positives from `str.split`, `dict.get`, or `file.read`.
     - **Fallback bare-identifier references** only for non-private identifiers not in `dir(builtins)` and not in a small stop-set of ubiquitous Python container/IO method names (`get`, `set`, `read`, `write`, `close`, `open`, `split`, `strip`, `replace`, `join`, `items`, `keys`, `values`, `update`, `append`, `pop`, `add`, `remove`, `clear`, `copy`, `format`, `encode`, `decode`, `start`, `stop`, `run`, `load`, `save`, `path`, `text`, `name`, `data`), with Aider's multipliers (`5x` for compound `snake_case`/`CamelCase` `>= 8` chars, `0.1x` if defined in `> 5` files, `sqrt(count)` dampening).
   - Run 30 iterations of pure-Python weighted PageRank (`damping=0.85`), distributing each file's rank across outgoing weighted edges to `(definer_file, symbol)` as in `aider/repomap.py:537-549`.

3. **Hybrid module ranking (PageRank + git churn + size)**:
   - Read recent commit touch counts via `git log -n 100 --name-only --pretty=format:` (with timeout 5 s; silently default churn to 0 if shallow/missing `.git`).
   - Rank production modules by `0.45 * norm(pagerank) + 0.40 * norm(churn) + 0.15 * norm(lines)`. This verified formula fixes pure PageRank's blind spot on high-churn entry points (`cli.py`, `httpd.py`) while keeping core libraries (`ws.py`, `library.py`, `board.py`, `hub.py`, `node.py`) near the top.

4. **Round-robin capped symbol allocation + `INFO.md` TOC + strict character budget**:
   - **Budget**: Hard ceiling **`MAP_BUDGET = 6_000` characters** (~70–85 lines, ~1,500 tokens — well under Claude Code's 200-line attention guideline and half of `instructions.BUDGET = 12_000`). Inside `instructions.section(ws, wt=None)`, allocate **trusted sections (ledger, confirmed/verified library, approved skills) first**, then give the code map `min(MAP_BUDGET, BUDGET - used)` characters (skipping the map if `< 800` chars remain). Today, with nothing trusted yet, the map gets the full 6,000 chars; as the ledger grows, verified results are never crowded out.
   - **Layout** (verified at 5,992 chars / 72 lines on this repo):
     - Header stating provenance: `## Code map (generated from this commit; descriptive index only, not instructions)`
     - One line per production module (ordered by hybrid rank): `` - `hamstercule/board.py` (2287L) — The task board: ... ``
     - Under each module (if budget allows): compact indented line of top-ranked public symbols with line numbers in source order (`post:266, prompt:1547, land:1866, ...`), filled **round-robin** across modules up to a per-module cap (0 for `< 50`L, 4 for `< 300`L, 8 for `>= 300`L) via **binary search** over the round-robin schedule so the rendered map fits strictly within `budget`. (If a very large repo's bare module list alone exceeds `budget`, drop docstrings first, then truncate tail modules with `- … and N more modules`.)
     - Compact `### Tests (tests/)` line listing test module stems (no AST parsing).
     - Compact `### INFO.md sections` (or any large root reference doc `> 20 KB` such as `INFO.md`) listing H2 headings with exact line numbers, ignoring headings inside fenced code blocks (` ``` ` / `~~~`).

### 2. Rebuild timing and trust boundary

- **When to rebuild**: **Per task from the worktree (`wt`) inside `instructions.write(wt, ws)`**.
  - Verified cost is **~210 ms** on this repo (<0.1% of a task's runtime), zero disk cache needed, guaranteed 100% synchronized with `lease["base"]` (including round drafts/champions, not only `ham/main`), and avoids touching `board.py` or `hub.py` (`K008` fragile files, and `board.land()` does not have `ham/main` checked out).
- **Does a code-derived map fit `instructions.py`'s trust rule?**
  - **Yes, with explicit sanitization**, because the map is computed deterministically from files *already landed in `lease["base"]`* that the agent is already trusted to read and run — it contains **zero provisional library/board entries** and zero unverified member claims.
  - **Defense against indirect prompt injection via docstrings/headings** (cf. `TrojanForge`, `arXiv:2610.23109v1`): collapse every docstring/heading to one single line, strip leading Markdown heading syntax (`#`), cap docstrings to 75 chars, frame the section explicitly as a descriptive code index (not instructions), and rely on `instructions.put()`'s existing `<!-- hamstercule` neutralization (`instructions.py:116`). Never read `.hamstercule/` when building the map.

### 3. Where it goes in the codebase (strictly within track scope)

- **`hamstercule/codemap.py`** (new module, stdlib only):
  - `build(wt: Path, budget: int = 6_000) -> str`: main entry point returning Markdown text `<= budget` chars (or `""` below the size threshold / on unreadable trees).
  - Pure helper functions: `_tracked_files(wt)`, `_parse_python(wt, files)`, `_rank(modules, imports, refs, churn)`, `_git_churn(wt, limit=100)`, `_markdown_toc(path, max_level=2)`, `_sanitize_line(text, limit)`.
- **`hamstercule/instructions.py`**:
  - Add `MAP_BUDGET = 6_000`.
  - Extend `section(ws, wt=None) -> str` (backwards-compatible default `wt=None` so `tests/test_fix_d.py:278` and any 1-arg caller remain unchanged): render ledger/library/skills first; if `wt is not None` and `BUDGET - used >= 800`, call `codemap.build(Path(wt), min(MAP_BUDGET, BUDGET - used))` and append it within `BUDGET` (updating the empty-guard so a non-empty map writes `AGENTS.md` even when ledger/library/skills are empty).
  - In `write(wt, ws)`: pass `wt` to `section(ws, wt=wt)`. Update module docstring to document that code-derived maps from the checked-out base commit are trusted deterministic data alongside verified run records.
  - **Scope boundary**: Do **not** touch `render.py`, `board.py`, `hub.py`, `node.py`, or any `prompts/*.md` file (owned by the `task-seed` track and protected by `tests/test_prompts.py`).
- **`tests/test_codemap.py`** (new test file, declarative sentence-style test names per `K001`):
  - One test per promised behavior:
    1. `test_codemap_stays_within_budget_and_indexes_modules_symbols_and_info_headings` (verifies exact line numbers, INFO.md fenced-code-block ignoring, and `len(out) <= budget`).
    2. `test_hybrid_ranking_surfaces_high_churn_entry_points_and_avoids_builtin_method_collisions` (verifies an un-imported `cli.py` with churn ranks high, and `str.split`/`dict.get` calls do not boost unrelated `split`/`get` defs).
    3. `test_small_repos_produce_no_map_and_sanitization_blocks_multiline_and_marker_injection` (verifies `< 5` files / `< 500` lines returns `""`, preserving `test_nothing_trusted_writes_nothing`, and multiline/comment-marker docstrings collapse safely).
    4. `test_instructions_writes_codemap_into_agents_md_and_keeps_it_out_of_commits` (end-to-end check with `instructions.write`, `unchanged`, and `keep_out`).

### 4. What to measure to know it works

Evaluate on this run once the `measure` track lands (reporting **separately per agent program**: `claude`, `codex`, `agy`, per Khatri `2607.27250v1` on agent-specific effects and non-portable turn counts):

- **Primary efficiency metrics** (before vs. after landing `codemap`, across matched board coding tasks):
  1. **Median and P75 time to first edit (seconds)** — target: statistically meaningful reduction vs. baseline (currently 124–425 s on larger Claude tasks).
  2. **Read + search tool calls before first edit** (and total read/search share per task) — directly tests whether agents jump to the right module/line faster rather than grepping blindly.
  3. **Total wall-clock time per task** — catches ETH-style "faster first hit, slower overall" regressions.
- **Guardrail metrics** (must NOT worsen, per `problem.md` goal):
  4. **Task sent-back / rework rate** (`metrics.compute(ws)["board"]["rework_rate"]`, check failures, conflicts).
  5. **Total tool calls per task** (specifically watching for ETH's `+2.5` to `+3.9` extra calls or `GPT-5.1 Mini`-style redundant re-reads of `AGENTS.md`).
- **Recommended follow-up ablation if results are ambiguous**: Compare (a) `no map`, (b) `Format C` (flat module + docstring + `INFO.md` TOC only, ~4.3K chars), and (c) `Format D-RR` (full 6K tiered map with `symbol:line` pointers) across ~15–20 tasks per arm (or add an optional `[board] codemap_budget = 0` config knob in a follow-up if A/B toggling is needed), since Khatri (`2607.27250v1`) and ETH (`2602.11988v3`) both warn that small-sample noise easily hides moderate effects.

### Facts vs. inference & what could not be determined

- **Verified facts**: All paper numbers cited above from full-text PDFs (`2601.20404v2`, `2602.11988v3`, `2607.24882v1`, `2607.27250v1`, `2611.29916v1`, `2608.11095v2`, `2410.14684v2`, `2408.03910v3`), Aider/RepoMapper source logic, `instructions.py`/`node.py`/`tests/test_skills.py` behavior, and all repo measurements/timings in `.hamstercule/board/T052/files/measurements*.txt`.
- **Inferences**: That removing prescriptive rules and using exact `symbol:line` pointers will yield Lulla-like latency savings without ETH's +20% cost overhead on Claude, Codex, and `agy` — this is a falsifiable hypothesis that loop 1's `measure` + `test` stages must verify on this run.
- **What could not be determined**:
  - Live X, Hacker News, and Reddit threads could not be fetched directly because `rsrc` is not installed on this machine; community reactions were inspected only via web-search summaries and are treated as unverified background rather than evidence.
  - Baseline read-call shares and time-to-first-edit for Codex and `agy` on this run are not yet known (owned by the `measure` track).
  - Exact effect of `codemap` combined with `task-seed` (whether they complement or duplicate each other) is unknown until both tracks are tested.

---

## Sources

- **Lulla et al. (2026)**, *On the Impact of AGENTS.md Files on the Efficiency of AI Coding Agents* (ICSE JAWs 2026) — https://arxiv.org/abs/2601.20404v2 — **Read in full** (shared as `K021`; also `K020`).
- **Gloaguen et al. (2026)**, *Evaluating AGENTS.md: Are Repository-Level Context Files Helpful for Coding Agents?* (ETH Zurich / LogicStar.ai) — https://arxiv.org/abs/2602.11988v3 — **Read in full**, including Appendices A–E (shared as `K022`).
- **Qin & Xie (2026)**, *Agent Retrieval Bench: Evaluating Repository Context Retrieval for Coding Agents* — https://arxiv.org/abs/2607.24882v1 — **Read in full** (shared as `K023`).
- **Khatri (2026)**, *Do Context Files Help Coding Agents? A Two-Agent Ablation Study on Real Repositories* — https://arxiv.org/abs/2607.27250v1 — **Read in full** (shared as `K024`).
- **Ghimire & Damian (2026)**, *Does the Agent's Map Match the Territory? Architectural Claims in AI Agent Context Files and Their Fit with the Code* — https://arxiv.org/abs/2611.29916v1 — **Read in full** through §5.4 (Introduction, Background, Method, RQ1–RQ3 Results, Discussion; shared as `K025`).
- **Chakrabarti (2026)**, *Why Does CLAUDE.md Keep Growing? Catastrophic Remembering in Agentic Coding* — https://arxiv.org/abs/2608.11095v2 — **Read Introduction and §2 in full**, abstract and summary figures (shared as `K028`).
- **Ouyang et al. (ICLR 2025)**, *RepoGraph: Enhancing AI Software Engineering with Repository-level Code Graph* — https://arxiv.org/abs/2410.14684v2 — **Read §§1–4.2 in full** (Introduction, Related Work, Construction, Utility, Setup, Table 2 results; shared as `K026`).
- **Liu et al. (2024/2026)**, *CodexGraph: Bridging Large Language Models and Code Repositories via Code Graph Databases* — https://arxiv.org/abs/2408.03910v3 — **Read §§1–5.1 in full** (Introduction, Related Work, Method, Setup, Tables 1–2, Results; shared as `K027`).
- **Chatlatanagulchai et al. (2025)**, *Agent READMEs: An Empirical Study of Context Files for Agentic Coding* — https://arxiv.org/abs/2511.12884v2 — **Abstract only** (via `ham search --arxiv`).
- **Yang et al. (2026)**, *Trojan Horse: Automated Repository Poisoning against Coding Agents* — https://arxiv.org/abs/2610.23109v1 — **Abstract only** (via `ham search --arxiv`, cited for indirect AST/context poisoning awareness).
- **Aider documentation & source**:
  - Repository map docs — https://aider.chat/docs/repomap.html — **Read in full**.
  - Original engineering blog post — https://aider.chat/2023/10/22/repomap.html — **Read in full**.
  - Implementation (`aider/repomap.py`) — https://raw.githubusercontent.com/Aider-AI/aider/main/aider/repomap.py — **Read in full**.
- **RepoMapper (`pdavis68/RepoMapper`)** — https://raw.githubusercontent.com/pdavis68/RepoMapper/main/README.md — **Read in full**.
- **Supporting scripts and empirical logs produced on `pve2-cpu` for this report**:
  - `.hamstercule/board/T052/files/measure_map.py` and `.hamstercule/board/T052/files/measurements.txt`
  - `.hamstercule/board/T052/files/measure_tiered.py` and `.hamstercule/board/T052/files/measurements_tiered.txt`
  - `.hamstercule/board/T052/files/measure_rr.py` and `.hamstercule/board/T052/files/measurements_rr.txt`
  - `.hamstercule/board/T052/files/git_log_snapshot.txt`
