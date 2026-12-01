# T072: Loop 2 `context-v2` research

## Short answer

Build **three coordinated, stdlib-only changes** across `codemap.py`, `seed.py`, and `ws.py`/`board.py`/`instructions.py` (with `render.py` unchanged):

1. **Code map (`hamstercule/codemap.py`) — Rivet-style docstring representation ladder + bare-attribute collision fix + single-doc TOC**: Drop secondary/obsolete root docs (`plan.md`, capping `_docs()` to 1 doc prioritizing `INFO.md`), replace all-or-nothing docstring dropping with a 4-rung word-boundary docstring ladder (`70 -> 45 -> 30 -> 0` chars) gated on preserving `>= 33%` symbol character share and `>= 80` symbols (for `budget >= 4500`), stop bare `ast.Attribute` calls from matching unimported class methods (which let `ws.cfg` and `Path.unlink` bury `class Hub` and `class Node`), and anchor container classes plus `main`/`cmd_*` entry points. Measured on `ee51576` (`pve2-cpu`, job `Jb327c08ae817`): `b=5000` jumps from **5 symbols (51L)** to **128 symbols (76L, all 34 docstrings kept at 30 chars, 128/128 AST-exact)**; `b=6000` jumps from **78 symbols** to **160 symbols (76L, 45-char docstrings, 160/160 AST-exact)**, surfacing `class Hub:342`, `class Node:181`, `class Workspace:248`, `class Server:1031`, and `cli.py`'s `cmd_*`/`main` at **323 ms median** (+7 ms over baseline).
2. **Task seed (`hamstercule/seed.py`) — Rivet-style additive path-mention prior + prose-only fallback reusing `<module>` terms**: Replace unpinned pure RRF with a decaying additive prior for explicitly path-named files (`+0.25` title-named, `+0.14` body-named, divided by `1 + 0.5 * rank`, with title paths ordered first and body paths ordered by `(-count, first_pos)`), and on prose-only tasks (`not named`) fuse a 4th BM25 list over the `<module>`/`<top>`/`<file>` docstring terms **already cached in `files[path]`** (zero extra AST passes) at weight `0.5` while raising `hist` from `1.0` to `1.5`. Measured on all 41 landed `Tnnn:` commits at `ee51576` (`pve1-gpu`, job `Jae6942fe10a8`): `R@5` rises **0.646 -> 0.708** (`+0.062`), `hit@5` **0.927 -> 0.976 (40/41)**, `MRR` **0.743 -> 0.792**, T066's 35-task slice **0.609 -> 0.667**, and the 6 unseen post-T060 tasks **0.861 -> 0.944** (`6 wins / 1 partial loss`, recovering both `T061` `0.0 -> 1.0` and `T049` `0.0 -> 1.0`, while transparently leaving `T015` as the single unbridgeable lexical gap).
3. **Orthogonal 2×2 A/B split (`hamstercule/ws.py`, `hamstercule/board.py`, `hamstercule/instructions.py`, `hamstercule/templates/config.toml`)**: Register `seed_files`, `seed_symbols`, `seed_ab`, `codemap`, `codemap_ab` in `ws.DEFAULTS["board"]` (defaulting both `*_ab` flags to `False` so external runs and existing tests are unaffected), record which `[board]` keys `config.toml` explicitly set (`ws.explicit`), and auto-activate both A/B splits **only** when unset in `config.toml`, an R&D loop is live (`loop.live(st)`), and the project is Hamstercule itself (`selfupdate.MARKERS`). Assign `seed_off = bool(num & 1)` and `codemap_off = bool((num >> 1) & 1)` at `board.issue`, emit `arms={"seed": ..., "map": ...}` on `task_open` (matching landed `metrics.py:88-89, 162-177` at `ee51576`), and enforce `codemap_off` inside `instructions.write(wt, ws)` by looking up `Path(wt).name` in materialized `board/state.json` — requiring **zero edits to protected `.hamstercule/config.toml` and zero changes to `node.py`**.

---

## Prior art

### What the run already tried and verified

- **Ledger (`ledger.md`)**: Empty so far (verified directly). All run findings below come from the library and board artifacts.
- **Loop 1 `codemap` (`K035`, `K044`, `K045`, `K053`, landed `49a0e4e` in T061, tested in T062)**:
  - Built pure-stdlib AST + weighted PageRank + git-churn + size ranking (`K037`), round-robin symbol allocation, and `INFO.md` H2 TOC wired into `instructions.py` (`BUDGET = 12_000`, `MAP_BUDGET = 6_000`, `MIN_MAP_HEADROOM = 800`).
  - Offline test (`K044`, job `J501d56746a80`): 39/39 tests passed, 78/78 symbol lines exact, 19/19 `INFO.md` headings exact, `cli.py` #4 / `httpd.py` #6, 293 ms median latency.
  - **Three offline defects exposed (`K044`, `K045`, `K053`)**: (1) `codemap.py:472-485` keeps all 34 75-char docstrings whenever `render(0, with_doc=True) <= budget`, starving symbols to **5 symbols / 51 lines at `b=5000`** (re-verified at `ee51576` in `J0ce1f589e237`; T062 saw 53 lines at `49a0e4e`) and leaving only **78 symbols** at `b=6000` (below the `>= 80` target); (2) `_docs()` includes obsolete `plan.md` (`K004`, 26.6 KB, 161 chars wasted); (3) giant modules surface noisy methods (`Hub.cfg`, `Hub.seen`, `Events.tail`, `Node.unlink`, `cli.mcp_lines`) instead of `class Hub`, `class Node`, or `cmd_*` handlers.
- **Loop 1 `task-seed` (`K038`, `K042`, `K053`, landed `a0e6879`/`d5c80e3` in T059/T060, tested in T066)**:
  - Model-free stdlib RRF (`k=10`, weights `[2, 1, 1]`) over `(mentioned, whole-file BM25, commit-history BM25)` with a 1,500-byte prompt cap and `seed_scored` logging on landing.
  - Offline test (`K042`, job `Jf1e70e1a5095`): `R@5 = 0.609`, `hit@5 = 0.914`, `MRR = 0.713` on `n=35` tasks vs `0.437` / `0.686` paths-named baseline — down from `0.630` on the first 32 tasks, leaving only a `0.009` margin above the `0.60` bar.
  - **Two offline defects exposed (`K042`, `K053`)**: (1) `T061` scored `0.0` despite naming `hamstercule/instructions.py` in both title and body first (baseline `1.0`), because 13 background path mentions plus hub-wide BM25/history boosted `board.py`/`cli.py`/`hub.py`/`INFO.md`/`ws.py` above `instructions.py`; (2) prose-only tasks `T015` and `T049` (no file names) scored `0.0`.
- **Loop 2 `measure-v2` (`K058`, `K060`, landed `4503639`/`ee51576` in T074/T077)**:
  - **Verified directly in `hamstercule/metrics.py:86-91, 156-177`**: `metrics.py` is already live on `ham/main` (`ee51576`) and reads 2×2 arms (`seed`, `map`) from `task_open` or `leased` events carrying `arms: {"seed": bool, "map": bool}`, reporting all 4 cells (`seed_on/map_on`, `seed_on/map_off`, `seed_off/map_on`, `seed_off/map_off`), per-program main effects (gated on `n >= 5` per side), and an exploratory permutation p-value (`random.Random(0)`, 2,000 shuffles). It explicitly forbids recomputing arms from task parity (`K060`) and expects `context-v2` to emit `arms` on `task_open` with an orthogonal split.
- **Deployment gap (`K047`, `K053`, `T069/brainstorm.json`)**: Worker nodes are still running `9e96d04` (T045), which is owned by the parallel `node-update` track. Because `hamstercule/node.py` is in `node-update`'s scope, `context-v2` must **not** modify `node.py`.

### External literature (verified directly via `ham fetch` / `ham search --arxiv`)

- **Rivet: Utility-Preserving Context Control for Repository-Level Coding Agents** (`arXiv:2610.34967v1`, Pan et al., Oct 2026; **read in full**, shared as `K064`): Evaluates repository context construction under tight 4K and 8K token budgets on DevEval (1,825 tasks) and RepoExec (355 tasks) across 4 models (`DeepSeek-V3.2`, `GPT-5-mini`, `Qwen3.5-397B-A17B`, `MiMo-V2.5`) and 8 baselines. Directly informs two parts of `context-v2`:
  1. *Budget Shaping with a Representation Ladder* (§3.4, Table 3): Instead of greedily filling until truncation or dropping items binary-style, Rivet degrades lower-priority text through a representation ladder (`full snippet -> signature -> compact summary`) while reserving room for high-priority structural anchors. Removing Budget Shaping drops Pass@1 by **2.88 pp** on average (`0.93–8.45 pp` at 4K).
  2. *Signal Grounding with Fielded BM25F + Deterministic Code-Mention Prior* (§3.2, §4.4, Table 6): Rivet fuses BM25F (`path w=3.0 b=0.40`, `symbol w=2.5 b=0.50`, `sigdoc w=1.5 b=0.60`, `content w=1.0 b=0.75`), LSA, and PPR via RRF (`kappa=60`), then **adds a deterministic code-mention prior $\pi(u) = +0.05$ on top of the fused RRF score** so explicitly mentioned files stay ahead of non-mentioned candidates (achieving `Target@1` 90.36% / 98.59% and `Target@5` 97.97% / 99.44% on DevEval / RepoExec).
- **A Study on the Impact of Fault Localization Granularity for Repository-Scale Code Repair Tasks** (`arXiv:2604.00167v1`, Townsend et al., Mar 2026; **read in full**, shared as `K065`): Isolates localization granularity under perfect localization on SWE-Bench-Mini (50 instances × 10 trials, `Qwen3-Coder-30B` in Agentless). Function/class-level granularity achieved the highest resolve rate (**45.6%, $\sigma=1.5$**) and lowest run-to-run variance vs line-level (**43.6%, $\sigma=2.6$**) and file-level (**42.6%, $\sigma=1.6$**; Friedman $\chi^2=12.8, p=0.0017$), with optimal granularity shifting by difficulty tier. Directly supports prioritizing **function/class `symbol:line` pointers** over long prose docstrings when codemap budget tightens to 5,000 chars.
- **Improving BM25 Code Retrieval Under Fixed Generic Tokenization: Adaptive q-Log Odds as a Drop-In BM25 Fix** (`arXiv:2605.18561v1`, Radha & Goktas, May 2026; **read in full**, shared as `K066`): Tests replacing BM25's log-IDF with a Box-Cox `q`-logarithm across 6 CoIR-CodeSearchNet languages. Crucially, on **CoIR-Python (280K docs)**, oracle `q_opt = 1.00` (exact standard BM25, $\Delta = 0.000$), and across languages an identifier-aware tokenizer emitting whole identifiers + split sub-tokens removes almost all `q`-IDF gain (Go `+0.2%` vs `+71.9%` under generic tokenization; Python prefers preserving whole identifiers). Confirms `seed.py` should **keep standard BM25 log-IDF and whole+part identifier tokenization**.
- **Agent Retrieval Bench** (`arXiv:2607.24882v1`, Qin & Xie, Jul 2026; `K023`/`K029`, Table 4–6 **verified directly**): Over 345 positive samples across 25 repos, vectorless aider-style `RepoMap` achieves the highest sample-weighted `BCY@8k = 0.3788` (vs `0.3732` Qwen3-8B, `0.2051` BM25) and wins `trace2code` (`MRR = 0.2742`), while no single retriever dominates all task families — motivating combining a compact global code map with task-specific lexical/history retrieval.
- **Context-file efficiency vs overhead studies** (`K021` `arXiv:2601.20404v2`, `K022` `arXiv:2602.11988v3`, `K024` `arXiv:2607.27250v1` — abstract/intro verified directly, `K025`, `K028`): Concise structural root context cuts Codex runtime (`-28.6%`), whereas bloated/prescriptive files add `+19–23%` cost without raising pass rate (`K022`), and correctness deltas are bounded (`<=10–15 pp`) with agent-specific difficulty bands (`Spearman rho=0.75`, `K024`). This confirms measuring per-program efficiency (`first_edit_ms`, `before_edit.read`) and rework via a controlled 2×2 A/B split.

---

## Approaches compared

All empirical comparisons below were executed on the Proxmox compute cluster against a full-history git clone of HEAD (`ee51576`) and the full board snapshot, using `.hamstercule/board/T072/files/proto_eval.py` (job `J0ce1f589e237`, `pve2-cpu`), `proto_eval2.py` (job `Jb327c08ae817`, `pve2-cpu`), and `proto_seed_final.py` (job `Jae6942fe10a8`, `pve1-gpu`). Results are stored in `.hamstercule/board/T072/files/out/`.

### Sub-problem 1: Codemap 5K symbol starvation, obsolete `plan.md`, and core-module symbol selection

First, we verified realistic live headroom on this run's current `.hamstercule/` (`J0ce1f589e237`): `instructions._trusted(ws)` is currently **1,923 chars** (leaving `10,075` chars of `BUDGET = 12,000`, so `effective_map_budget = 6,000`), and as verified library/ledger entries grow toward 6,000–7,000 chars, effective headroom tightens directly into the **4,500–5,500 char** band where current `codemap.py` suffers its cliff.

We also diagnosed **why `hub.py` missed `class Hub` and `node.py` surfaced `Node.unlink`** (`results.json` lines 10–60): in `codemap.py:240-241, 295-301`, `defines[method_name].add(f)` matches every bare `ast.Attribute` across the entire repo regardless of whether `f` is even imported! Thus `ws.cfg` and `self.cfg` in 30 files gave `Hub.cfg` a `sym_rank` of `0.02196` (swamping `class Hub`'s `0.001` tie-break by 22×), and `Path.unlink()` across the repo boosted `Node.unlink` to #1 in `node.py`. In `cli.py`, no module imports `cmd_*` handlers, so all `sym_rank`s tied at `0.0` and line-number tie-breaking picked lines 45 and 81 (`mcp_lines`, `locked`).

| Approach | `b=3000` (ch / L / syms) | `b=5000` (ch / L / syms / docs) | `b=6000` (ch / L / syms / docs) | `Hub` / `cmd_*` / AST acc | Cost here | How it fails |
|---|---|---|---|---|---|---|
| **Baseline** (`codemap.py` at `ee51576`) | 2994 / 79L / 43 | 4993 / **51L / 5** / 34 | 5999 / 79L / 78 / 34 | No / No / 100% | 0 | Starves symbols at 5K (`sym_share = 1.5%`); misses `>=80` at 6K; wastes 161 ch on `plan.md`; bare-attribute collisions bury `class Hub`. |
| **A. Drop `plan.md` only** (`_docs_v2`, same binary docstrings) | 2991 / 76L / 56 | 4984 / 60L / **17** / 34 | 5998 / 76L / 93 / 34 | No / No / 100% | ~10 lines | Still starves at `b=5000` (17 symbols, `4.6%` share) because 34×75-char docstrings take ~4,600 chars. |
| **B. 3-rung ladder `(60, 42, 0)` + `>=33%` sym share** + `_parse_python_v2` + `_symbols_v2` | 2995 / 76L / 52 | 4982 / 76L / **196** / **0** | 5990 / 76L / **170** / 34 | Yes / Yes / **100%** | ~70 lines | Clean at 6K (`dl=42`), but at 5K skips straight to `dl=0` (drops all docstrings rather than keeping compact 1-phrase summaries). |
| **C. 4-rung word-boundary ladder `(70, 45, 30, 0)` + `>=33%` sym share & `>=80` sym floor + `_parse_python_v2` + `_symbols_v2` (recommended)** | 2995 / 76L / **52** (`dl=0`) | **5000 / 76L / 128** (`dl=30`, 34 docs) | **5989 / 76L / 160** (`dl=45`, 34 docs) | **Yes / Yes / 100%** (128/128 & 160/160) | ~75 lines, **323 ms** (+7 ms) | At 30 chars, a few verbose docstrings cut to 4–5 words (still readable at word boundaries, e.g. `The hub's HTTP front door…`); 3/128 (2.3%) top-level defs with stop-set names (`start`, `load`) appear once modules get 4–6 slots (still well under the `<=5%` threshold). |
| **D. Selective docstrings (top-15 modules get 45-ch docs, rest 0)** | 2995 / 76L / 52 | 4987 / 76L / 147 (15 docs) | 5995 / 76L / 216 (15 docs) | Yes / Yes / 100% | ~80 lines | Tail modules (ranked 16–35, like `instructions.py`, `metrics.py`, `selfupdate.py`) lose their one-line purpose summaries even at `b=6000`, which hurts agents scanning for specialized modules. |

**Why C wins**: Approach C keeps **all 34 module docstrings** at readable word boundaries at both `b=5000` (30 chars, **128 symbols**) and `b=6000` (45 chars, **160 symbols**), smoothly drops docstrings to `0` at tighter budgets (`b=3000`: 52 symbols; `b=4500`: 160 symbols), and eliminates bare-attribute symbol pollution (`Hub.cfg` -> `class Hub:342`, `class Events:117`, `log_line:238`, `private_dir:230`).

### Sub-problem 2: Task-seed RRF inversions (`T061`) and prose-only tasks (`T015`, `T049`)

Measured across all **41** landed `Tnnn:` commits on `ee51576` (split into T066's exact 35-task slice `<= T060` — reproducing T066's `0.609` / `0.437` bit-for-bit — plus the 6 unseen post-T060 tasks `T065, T058, T063, T064, T074, T077`, and the 12 prose-only tasks with `named == []`).

| Approach | All (`n=41`) R@5 / hit@5 / MRR | T066 (`n=35`) R@5 | Unseen (`n=6`) R@5 | Prose (`n=12`) R@5 | W / L vs V0 | `T015 / T049 / T061` | Cost here | How it fails |
|---|---|---|---|---|---|---|---|---|
| **Baseline: paths named only** | 0.495 / 0.707 / 0.612 | 0.437 | 0.833 | 0.000 | 2 / 16 | 0.0 / 0.0 / 1.0 | 0 | Misses every prose-only task and every unnamed companion/test file. |
| **V0: Current `seed.py`** | 0.646 / 0.927 / 0.743 | 0.609 | 0.861 | 0.470 | 0 / 0 | 0.0 / 0.0 / 0.0 | 0 | Hub-wide BM25+history inverts title-named `instructions.py` on `T061`; generic verb `"remove"` drowns `hist[0]` on `T049`. |
| **A: Hard-pin `named[:2]` above RRF** (`A_pin2`) | 0.670 / 0.951 / 0.773 | 0.638 | 0.861 | 0.470 | 1 / 0 | 0.0 / 0.0 / **1.0** | ~8 lines | Fixes `T061`, but rigid pinning locks noisy first-mentioned background files (e.g. `plan.md` in `T034`, `config.toml` in `T013`) and misses multi-file wins (`T020`, `T034`, `T065`); leaves `T049` at `0.0`. |
| **B: Rivet-style additive path prior only** (`B_prior_only`) | 0.690 / 0.951 / **0.796** | 0.647 | **0.944** | 0.470 | **4 / 0** | 0.0 / 0.0 / **1.0** | ~18 lines | Zero regressions across all 41 tasks (fixes `T061`, improves `T020`, `T034`, unseen `T065` `0.5->1.0`), but does not address prose-only `T049`. |
| **C: Fielded BM25F + comments + prior** (`V12_rivet_prior_bm25f_comm`) | 0.685 / 0.951 / 0.790 | 0.640 | 0.944 | 0.470 | 5 / 1 | 0.0 / 0.0 / **1.0** | ~90 lines + new blob cache | Higher complexity and blob-cache schema change, yet scores *lower* than `B` and still misses `T015`/`T049`. |
| **D: Prior + `<module>` BM25 on *all* tasks** (`C_prior_plus_moddoc_0.5`) | 0.677 / 0.927 / 0.805 | 0.632 | 0.944 | 0.426 | 6 / 4 | 0.0 / 0.0 / **1.0** | ~25 lines | Applying `<module>` BM25 unconditionally adds noise on path-grounded and prose tasks (4 losses, drops `T044` `0.333->0.0`). |
| **E: Rivet-style additive path prior + prose-only fallback (`hist=1.5`, `<module>` BM25 `=0.5`)** (`B2_prior_plus_prose_hist15_mod05`, **recommended**) | **0.708 / 0.976 / 0.792** | **0.667** | **0.944** | **0.530** | **6 / 1** | 0.0 / **1.0** / **1.0** | ~25 lines, **0 extra AST passes**, median `rank()` ~2 ms | 1 partial regression (`T045`: `1.0 -> 0.5`, still `hit@5=1.0`). Cannot recover `T015` (pure vocabulary mismatch with zero prior dashboard commits). |
| **F: Prior + prose `hist=1.5` only (no `<module>` BM25)** (`B1_prior_plus_prose_hist15`) | 0.690 / 0.951 / 0.785 | 0.647 | 0.944 | 0.470 | 5 / 1 | 0.0 / **1.0** / **1.0** | ~20 lines | Drops `T045` all the way from `1.0` to `0.0` (losing a hit@5) without the `<module>` anchor that keeps `T045` at `0.5` and lifts `T017` (`0.222->0.444`). |

**Verified empirical findings on `T015`, `T049`, and `T061` (why `E` works and where lexical retrieval stops)**:
- **`T061`**: `instructions.py` is named in the title and first in the body, among 14 path mentions. An additive prior `+0.25 / (1 + 0.5 * rank)` for title-named files (`+0.14` for body-named) guarantees rank #1 (`0.25 + 2/11 = 0.432` vs max non-named `by_file + hist = 2/11 = 0.182`), fixing `T061` (`0.0 -> 1.0`) while letting strong RRF signals outrank incidental body mentions on multi-file tasks (`T020`, `T034`, `T065`).
- **`T049`** (`"remove Pommedeterre08314-bfbf1c9f from dashboard"`): `hist` already ranked `hamstercule/httpd.py` **#1** (via earlier dashboard task `T046`), but `named` was empty and `"remove"` matched generic files in `by_file`, tying/outranking `hist[0]` in unweighted `[2, 1, 1]` RRF. On prose-only tasks (`not named`), shifting weights to `[2.0, 1.0, 1.5, 0.5]` over `(mentioned, by_file, hist, by_mod)` breaks the tie in favor of `hist` + module summaries, recovering `T049` (`0.0 -> 1.0`) and lifting `T017` (`0.222 -> 0.444`) while keeping `T045` at `hit@5 = 1.0`.
- **`T015`** (`"make a dark mode toggle for the dashboard website"`): **Verified negative result** — neither module docstrings, nor `# comments`, nor BM25F recover `T015`. At `T015`'s parent commit, zero earlier dashboard tasks existed (`hist = []`), and `httpd.py`'s docstring describes `"The hub's HTTP front door: envelopes from nodes, MCP for agents without a clone, and a status page"` — sharing **zero** non-stopword tokens with `"dark mode theme toggle dashboard website"`. A hand-written synonym map (`dashboard -> httpd`) would overfit this single repository; leaving `T015` as the lone 1/41 lexical miss (**97.6% hit@5**) is the honest, generalizable ceiling for a model-free retriever.
- **Zero-cost `<module>` index**: `seed.py:126-130` already emits a `<module>` symbol (`words(path)*3 + words(module_docstring)*2 + module constants`) and `md_symbols` emits `<top>`/`<file>`. Building `mod_bm` inside `_indexes(files)` from those existing entries requires **zero extra AST parsing, zero blob reads, and zero cache invalidation**.

### Sub-problem 3: Orthogonal 2×2 A/B split without editing protected `.hamstercule/config.toml`

| Mechanism | Respects frozen `config.toml`? | Passes all existing tests unmodified? | Safe for external user runs? | Works autonomously on this run after landing? | How it fails |
|---|---|---|---|---|---|
| **1. Set `DEFAULTS["board"]["seed_ab"] = True, "codemap_ab" = True` globally** | Yes | **No** — breaks `tests/test_seed.py:144` (`T001` is odd, loses seed) | **No** — hides seeds/codemaps on 75% of tasks on every user's repo | Yes | Unacceptable regression in tests and user UX. |
| **2. Non-protected workspace file (`.hamstercule/ab.json` or `st["ab"]`) only** | Yes | Yes | Yes | **No** — no `do` task may write workspace files; requires human action on hub | Stalls autonomous Loop 2/3 measurement unless a human intervenes. |
| **3. Explicit-key tracking in `ws.py` + auto-A/B when unset in `config.toml`, `loop.live(st)`, and `selfupdate.MARKERS` present (recommended)** | **Yes** | **Yes** (`BoardTeam` is neither Hamstercule nor looping) | **Yes** (external repos lack `hamstercule/hub.py` + `bin/ham`) | **Yes** (activates on the very next issued `do` task once hub self-updates) | Only activates automatically on Hamstercule's own R&D loops; external users opt in via `seed_ab = true` / `codemap_ab = true` in `config.toml` (explicit `false` always wins). |

For **arm assignment**, we compared:
- **2-bit task-number parity (`seed_off = num & 1`, `codemap_off = (num >> 1) & 1`)** (recommended): Backwards-compatible with `tests/test_seed.py:166` (`int(a[1:]) % 2`), sticky across rework retries of the same `item_id`, and verified balanced across this board's actual 53 `do` tasks (`(0,0): 12, (0,1): 13, (1,0): 14, (1,1): 14`; and `3 / 2 / 3 / 3` across the 11 R&D loop `do` tasks).
- **Per-`do`-task counter in `board/state.json`**: Guarantees exact `N/4` balance every 4 `do` tasks, but adds mutable state to `board/state.json` and conflicts with `tests/test_seed.py:166`'s assertion that odd `T001` has `seed_off=True` unless special-cased.

For **delivering `codemap_off` to `instructions.write` without editing `node.py`**:
- **Verified in `hamstercule/node.py:696, 706-707`**: `node.py` creates `wt = self.dir / "wt" / tid`, runs `ws = self.materialise(wt, tar=tar)` (which unpacks `.hamstercule/board/state.json` containing `st["tasks"][tid]`), and immediately calls `instructions.write(wt, ws)`.
- Therefore, `instructions.write(wt, ws, tid=None)` can resolve `task_id = tid or Path(wt).name`, safely read `ws.read_json(ws.p("board", "state.json"))` (guarding with `hasattr` for test stub `WS` objects in `test_codemap.py`/`test_fix_d.py`), and pass `with_map=False` to `section(ws, wt=wt, with_map=False)` whenever `ws.cfg["board"].get("codemap", True)` is `False` or `st["tasks"][task_id].get("codemap_off")` is `True`. **Zero changes to `node.py` or `render.py`.**

---

## Recommendation

Build all three refinements cleanly inside `context-v2`'s declared scope. Leave `hamstercule/render.py` untouched (it already consumes `seed` via `closing(..., seed=...)`).

### 1. `hamstercule/codemap.py`
1. **Single-doc TOC (`_docs`)**: Exclude `SKIP_DOCS = OWN_DOCS | {"plan.md", "PLAN.md", "CHANGELOG.md", "HISTORY.md"}` and cap returned docs to `MAX_DOCS = 1`, prioritizing `INFO.md` first.
2. **Word-boundary `_sanitize_line(text, limit=DOC_LIMIT)`**: When `len(s) > limit`, cut at the last space `>= limit // 2` if one exists, `rstrip(" ,;:-")`, and append `"…"`.
3. **Collision-free AST parsing (`_parse_python`)**:
   - Store `raw_doc` (full unsanitized module docstring string) and `class_methods` (count of public methods per class) in `modules[f]`.
   - Split `defines` into `defines_top` (top-level public defs/classes) and `defines_method` (public class methods), and split bare references into `bare_name` (`ast.Name`) and `bare_attr` (`ast.Attribute` without module alias).
   - `bare_name` matches `defines_top` only. `bare_attr` matches `defines_top` (weight `0.7x`) or `defines_method` with `len(ident) >= 5` (weight `0.5x`) **only when `dst in imported`**. This eliminates cross-class false collisions (`ws.cfg` -> `Hub.cfg`, `Path.unlink` -> `Node.unlink`) while preserving intra-dependency references.
4. **Structural symbol selection (`_symbols`)**:
   - For each top-level `class`, set its score to `max(sym_rank[(f, name)], max_method_rank_of_class) + (0.05 if n_public_methods >= 3 else 0.005)`, so container classes (`class Hub`, `class Node`, `class Workspace`, `class Server`, `class Activity`, `class Stream`) reliably surface ahead of individual methods.
   - Give `main` (`+0.02`) and `cmd_*` (`+0.01`) a small tie-break boost so entry-point modules with zero importers (`cli.py`) surface `main` and subcommand handlers instead of early helper lines.
5. **Docstring representation ladder in `build()`**:
   - Define `DOC_RUNGS = (70, 45, 30, 0)`, `MIN_SYM_SHARE = 0.33`, `MIN_SYM_FLOOR = 80`, `MIN_SYM_FLOOR_BUDGET = 4_500`.
   - Update `render(n, doc_limit=DOC_LIMIT, ...)` to sanitize `m["raw_doc"]` to `doc_limit` when `doc_limit > 0`, else omit the docstring.
   - Iterate `dl` in `DOC_RUNGS`: binary-search max `n` symbols fitting `budget`, compute `sym_chars = len(txt) - len(render(0, doc_limit=dl))`, and accept the first rung where `n >= len(schedule)` OR `dl == 0` OR (`sym_chars >= MIN_SYM_SHARE * budget` AND (`budget < MIN_SYM_FLOOR_BUDGET` OR `n >= min(len(schedule), MIN_SYM_FLOOR)`)).
   - Keep the existing overflow fallback (`ndocs=0`, then `with_tests=False`, then tail-module truncation) strictly preserving `len(result) <= budget`.

### 2. `hamstercule/seed.py`
1. **Priority path mentions (`mentions(text, files)` / helper `_named_priority(title, body, files)`)**:
   - Extract `title_named` (unique path matches in `title`, in order) and all `body` path matches; keep `named` returning the ordered list `title_named + body_only_sorted_by_(-count, first_pos)` (preserving `seed["named"]` compatibility while putting title-named and frequently-named files first).
   - Return `(title_named, named, mentioned)` internally (or keep `mentions(text, files) -> (named, mentioned)` backwards-compatible for any external caller and compute `title_named` inside `rank`).
2. **Cached `<module>` BM25 index (`_indexes(files)`)**:
   - Reuse each file's existing `<module>` / `<top>` / `<file>` symbol terms (already built by `py_symbols`/`md_symbols` with `words(path)*3 + words(mod_doc)*2`, falling back to `words(path)` if absent) to construct one extra `BM25` index `mod_bm` inside `_indexes(files)` — zero extra AST parsing or blob cache changes.
3. **Rivet-style additive path prior + prose-only fallback (`rank`)**:
   - Define `PRIOR_TITLE = 0.25`, `PRIOR_BODY = 0.14`, `PRIOR_DECAY = 0.5`, `PROSE_WEIGHTS = [2.0, 1.0, 1.5, 0.5]`.
   - Compute RRF scores into a dict `scores` (helper `_rrf_scores`):
     - If `named` is non-empty: fuse `(mentioned, by_file, hist)` with `WEIGHTS = [2, 1, 1]`, then for `rk, f in enumerate(named)` add `(PRIOR_TITLE if f in title_set else PRIOR_BODY) / (1.0 + PRIOR_DECAY * rk)`.
     - If `named` is empty (prose-only task): score `mod_bm.scores(q)` -> `by_mod` and fuse `(mentioned, by_file, hist, by_mod)` with `PROSE_WEIGHTS = [2.0, 1.0, 1.5, 0.5]`.
   - Sort `scores` descending (deterministic tie-break by score then insertion order, matching current `rrf()`), and label `why` cleanly (keeping `"named in the task"`, `"a name in the task is defined here"`, `"changed by similar tasks"`, `"word match"` — plus `"module summary match"` when matched via `by_mod` alone).
   - Keep the 1,500-byte cap (`text(seed, cap=1500)`) unchanged (verified max across all 41 replayed tasks remains `<= 1500` bytes).

### 3. Orthogonal 2×2 A/B wiring (`ws.py`, `board.py`, `instructions.py`, `templates/config.toml`)
1. **`hamstercule/ws.py`**:
   - Add to `DEFAULTS["board"]`: `"seed_files": 5, "seed_symbols": 3, "seed_ab": False, "codemap": True, "codemap_ab": False`.
   - In `load_config(path)` / `Workspace.__init__`, record `self.explicit = {sec: set(vals) for sec, vals in user.items() if isinstance(vals, dict)}` (defaulting to `{}` if absent) so callers can distinguish an omitted key from an explicit `false` in `config.toml` without changing `load_config`'s return type (or attach a small helper `ws.explicit_key(section, key) -> bool` backed by reading/storing it on `Workspace`).
2. **`hamstercule/templates/config.toml`**:
   - Document the 5 new `[board]` keys commented-out under `[board]`: `seed_files = 5`, `seed_symbols = 3`, `seed_ab = false`, `codemap = true`, `codemap_ab = false`.
3. **`hamstercule/board.py`**:
   - Add helper `_ab_on(ws, st, key) -> bool`:
     ```python
     def _ab_on(ws, st, key) -> bool:
         if ws.cfg["board"].get(key):
             return True
         if getattr(ws, "explicit_key", lambda *_: False)("board", key):
             return False
         from . import loop, selfupdate
         return loop.live(st) and all((ws.root / p).exists() for p in selfupdate.MARKERS)
     ```
   - In `board.issue` (`board.py:1197-1206`), for `d["kind"] == "do"`:
     - `num = int(re.sub(r"\D", "", item_id) or 0)`
     - `seed_enabled = int(cfg.get("seed_files", 5)) > 0`
     - `map_enabled = bool(cfg.get("codemap", True))`
     - If `seed_enabled` and `_ab_on(ws, st, "seed_ab")` and `(num & 1)`: `rec["seed_off"] = True` (still computing `rec["seed"]` so `seed_scored` scores the counterfactual arm on landing).
     - If `map_enabled` and `_ab_on(ws, st, "codemap_ab")` and `((num >> 1) & 1)`: `rec["codemap_off"] = True`.
     - Emit `arms` on `task_open` (exact schema expected by `metrics.py:88-89, 162-177`):
       ```python
       arms = {"seed": seed_enabled and not bool(rec.get("seed_off")),
               "map": map_enabled and not bool(rec.get("codemap_off"))}
       ws.event("task_open", task=tid, cap=rec["cap"], arms=arms)
       ```
       (Non-`do` tasks continue emitting `ws.event("task_open", task=tid, cap=rec["cap"])` without `arms`.)
4. **`hamstercule/instructions.py`**:
   - Add `with_map: bool = True` to `section(ws, wt=None, with_map: bool = True) -> str`: when `not with_map`, return `trusted` directly without calling `codemap.build`.
   - Add helper `_map_enabled(ws, wt, tid=None) -> bool`:
     - If `isinstance(getattr(ws, "cfg", None), dict)` and not `ws.cfg.get("board", {}).get("codemap", True)`: return `False`.
     - Resolve `task_id = tid or Path(wt).name`.
     - If `hasattr(ws, "read_json") and hasattr(ws, "p")`: safely load `st = ws.read_json(ws.p("board", "state.json")) or {}`; if `(st.get("tasks") or {}).get(task_id, {}).get("codemap_off")`: return `False`.
     - Return `True`.
   - In `write(wt, ws, tid=None) -> list`: call `section(ws, wt=wt, with_map=_map_enabled(ws, wt, tid))`.

### 4. Tests and what to measure (Loop 2 test task)

**Unit tests to add (`tests/test_codemap.py`, `tests/test_seed.py`)**:
- `tests/test_codemap.py`:
  1. Budget ladder test at tight/mid/full budgets verifying `len(out) <= budget`, `>= 80` symbols at `b=5000` and `b=6000` on a synthetic 30-module package (no 5K symbol starvation cliff), word-boundary docstring truncation, and `plan.md` excluded while `INFO.md` is kept.
  2. Bare-attribute isolation + container-class test verifying `ws.cfg` / `Path.unlink` in unimporting files do not outrank `class Hub` or `class Node`, and `cli.py` surfaces `main` and `cmd_*`.
  3. `instructions.write(wt, ws)` A/B test verifying `codemap_off=True` in `.hamstercule/board/state.json` for `Path(wt).name` omits the code map while still writing trusted entries, and `codemap=False` in `ws.cfg["board"]` disables the map globally.
- `tests/test_seed.py`:
  1. Path-named inversion regression test (T061-like: title names `instructions.py`, body names 10 other hub-wide files) asserting `instructions.py` ranks #1.
  2. Prose-only fallback test asserting `<module>` docstring and similar-task history surface the right module when `named == []`.
  3. Orthogonal 2×2 A/B test on `BoardTeam` across 4 consecutive `do` tasks (`T001`–`T004`) asserting all 4 `(seed, map)` cells appear (`seed_on/map_on`, `seed_on/map_off`, `seed_off/map_on`, `seed_off/map_off`), `task_open` records `arms: {"seed": bool, "map": bool}` readable by `metrics.agents`, `instructions.write` respects `codemap_off`, and explicit `seed_ab = false` in `config.toml` overrides loop auto-activation.

**Verification criteria for the Loop 2 `context-v2` test task (on cluster)**:
1. **Codemap regression sweep** (re-running T062's `verify_codemap.py` assertions on HEAD with a staged git bundle):
   - `b=5000`: `len <= 5000`, `>= 100` symbols (target `>= 80`), `100.0%` AST line accuracy, `0` `plan.md` mentions, `class Hub` and `cli.py` `cmd_*`/`main` present, stop-set share `<= 5%`.
   - `b=6000`: `len <= 6000`, `>= 120` symbols (target `>= 80`), `100.0%` AST line accuracy, `19/19` `INFO.md` headings, median latency `<= 500 ms`.
2. **Seed replay regression & drift check** (`python3 -m hamstercule.seed replay` on full HEAD history):
   - Full corpus (`n >= 41`): `R@5 >= 0.68`, `hit@5 >= 0.95`, `MRR >= 0.78`, `max_text_bytes <= 1500`.
   - T066 35-task slice: `R@5 >= 0.65` (up from `0.609`).
   - `T061` `R@5 == 1.0`, `T049` `R@5 == 1.0`, and zero `hit@5` regressions on any previously hit task.
3. **2×2 A/B & metrics integration**:
   - Full test suite pass on `test_codemap`, `test_seed`, `test_metrics`, `test_board`, `test_board_more`, `test_fix_d`, `test_prompts`, `test_skills`.
   - Once `node-update` lands and live Loop 2/3 `do` tasks execute, verify `events.jsonl` contains `task_open` events with `arms: {"seed": ..., "map": ...}` populating all 4 cells in `ham metrics` (`agents.ab`), and verify live `AGENTS.md` files on `map_on` tasks contain the code map while `map_off` tasks contain only trusted entries.

### Verified facts vs inference & limits

- **Verified directly** (code reads + cluster jobs `J0ce1f589e237`, `Jb327c08ae817`, `Jae6942fe10a8` at HEAD `ee51576`):
  - `instructions._trusted(ws)` size on this run (`1,923` chars), all codemap budget-sweep numbers (`b=2000..8000`), AST exactness (`128/128` at 5K, `160/160` at 6K), bare-attribute root cause (`Hub.cfg` = `0.02196` vs `class Hub`), latency (`323.3 ms` median), all seed replay scores across `n=41`, `t066(35)`, `post6(6)`, and `prose(12)`, exact `T015`/`T049`/`T061` failure mechanisms, `do`-task parity counts across all 53 tasks (`12/13/14/14`), `metrics.py:86-91, 156-177` `arms` contract, `node.py:696, 706-707` `materialise -> instructions.write` call order, and `.hamstercule/frozen.json` protection of `config.toml`.
- **Inferred / unverified live**:
  - Whether 30-char vs 45-char docstrings and the +0.062 offline `R@5` lift translate to lower live `first_edit_ms` and `before_edit.read` across Claude, Codex, and agy cannot be known offline; that is precisely what the live 2×2 A/B split will measure once `node-update` deploys worker nodes.
  - The 35% vs 33% symbol-share floor and `PRIOR_TITLE=0.25 / PRIOR_BODY=0.14` constants are validated on this 41-task Python repository; performance on non-Python or much larger repositories (>500 modules) is inferred from the algorithm structure (`codemap.py`'s existing overflow fallback and Rivet's cross-repo results) rather than tested on external repos here.
- **Tool limits**:
  - `rsrc` is not installed in this environment (`which rsrc` returned none), so X, Hacker News, Reddit, and YouTube threads were not directly queried; `ham search --arxiv`, `ham fetch arxiv:ID`, and web search all worked normally.

---

## Sources

### Published papers (all URLs returned by `ham search --arxiv` / `ham fetch`)

1. **Rivet: Utility-Preserving Context Control for Repository-Level Coding Agents** — Ruwei Pan, Linhao Wu, Yakun Zhang, Zixiong Yang, Lu Zhang, Hongyu Zhang (Oct 2026). https://arxiv.org/abs/2610.34967v1 — **Read in full** (via `ham fetch arxiv:2610.34967`). Shared as `K064`.
2. **A Study on the Impact of Fault localization Granularity for Repository-Scale Code Repair Tasks** — Joseph Townsend, Chandresh Pravin, Kwun Ho Ngan, Matthieu Parizy (Mar 2026). https://arxiv.org/abs/2604.00167v1 — **Read in full** (via `ham fetch arxiv:2604.00167`). Shared as `K065`.
3. **Improving BM25 Code Retrieval Under Fixed Generic Tokenization: Adaptive q-Log Odds as a Drop-In BM25 Fix** — Santosh Kumar Radha, Oktay Goktas (May 2026). https://arxiv.org/abs/2605.18561v1 — **Read in full** (via `ham fetch arxiv:2605.18561`). Shared as `K066`.
4. **Agent Retrieval Bench: Evaluating Repository Context Retrieval for Coding Agents** — Qin & Xie (Jul 2026). https://arxiv.org/abs/2607.24882v1 — **Read abstract, introduction, and §8 Tables 4–6 directly** (via `ham fetch arxiv:2607.24882`), cross-checking `K023`/`K029`.
5. **Do Context Files Help Coding Agents? A Two-Agent Ablation Study on Real Repositories** — Prakhar Khatri (Jul 2026). https://arxiv.org/abs/2607.27250v1 — **Read abstract and introduction directly** (via `ham fetch arxiv:2607.27250`), cross-checking `K024`.
6. **Evaluating AGENTS.md: Are Repository-Level Context Files Helpful for Coding Agents?** — Thibaud Gloaguen et al. (Feb/Sep 2026). https://arxiv.org/abs/2602.11988v3 — **Abstract verified via `ham search --arxiv`**; detailed findings referenced via `K022` (provisional).
7. **On the Impact of AGENTS.md Files on the Efficiency of AI Coding Agents** — Lulla et al. (2026). https://arxiv.org/abs/2601.20404v2 — Referenced via `K021` (provisional, URL checked in library entry).
8. **Repository-level Code Search with Neural Retrieval Methods** — Siddharth Gandhi, Luyu Gao, Jamie Callan (Feb 2025). https://arxiv.org/abs/2502.07067v1 — **Abstract verified via `ham search --arxiv`**; commit-history BM25 referenced via `K030`/`K038`.

### Run records, codebase, and supporting files

- **Run records read in full**: `.hamstercule/problem.md`, `.hamstercule/ledger.md`, `.hamstercule/library/INDEX.md`, `.hamstercule/loops/L001/feedback.md`, `.hamstercule/board/T069/brainstorm.json`, `.hamstercule/config.toml`, `.hamstercule/frozen.json`, `.hamstercule/board/T062/files/codemap_6000.md`, `.hamstercule/board/T066/files/out/replay.json`, `.hamstercule/board/T015.json`, `.hamstercule/board/T049.json`, `.hamstercule/board/T061.json`, and library entries `K004`, `K021`–`K024`, `K035`, `K038`, `K042`, `K044`, `K045`, `K053`, `K058`, `K060`.
- **Repository code read in full at `ee51576`**: `hamstercule/codemap.py`, `hamstercule/instructions.py`, `hamstercule/seed.py`, `hamstercule/metrics.py`, `tests/test_codemap.py`, `tests/test_seed.py`; targeted sections read in `hamstercule/ws.py`, `hamstercule/board.py`, `hamstercule/node.py`, `hamstercule/loop.py`, `hamstercule/selfupdate.py`, `hamstercule/render.py`, `hamstercule/templates/config.toml`.
- **Supporting scripts and cluster outputs in `.hamstercule/board/T072/files/`**:
  - `.hamstercule/board/T072/files/proto_eval.py` -> `.hamstercule/board/T072/files/out/results.json`, `codemap_ladder_v2_5000.md`, `codemap_ladder_v2_6000.md` (job `J0ce1f589e237`, `pve2-cpu`).
  - `.hamstercule/board/T072/files/proto_eval2.py` -> `.hamstercule/board/T072/files/out/results_pass2.json`, `codemap_r704530_5000.md`, `codemap_r704530_6000.md`, `codemap_refined_5000.md`, `codemap_refined_6000.md` (job `Jb327c08ae817`, `pve2-cpu`).
  - `.hamstercule/board/T072/files/proto_seed_final.py` -> `.hamstercule/board/T072/files/out/results_seed_final.json` (job `Jae6942fe10a8`, `pve1-gpu`).
