# Loop 1 `codemap` Test Report (T062)

## Results

### What was run
- **Landed commit tested**: `49a0e4e4cd4a16cfeb5d8774a236d3f5c018f466` (`T061: Build stdlib tiered code map and wire it into AGENTS.md via instructions.py`, touching `hamstercule/codemap.py`, `hamstercule/instructions.py`, `tests/test_codemap.py`).
- **Machine & job**: `pve2-cpu` (Python 3.12.3), compute job `J501d56746a80` (`--heavy`).
- **Note on git history in compute jobs**: `ham compute run` archives tracked files without `.git/`, so before submitting `J501d56746a80` a temporary `git bundle` of `HEAD` (`49a0e4e`) plus snapshots of `.hamstercule/events.jsonl` and `.hamstercule/team.json` were staged into `.hamstercule/board/T062/files/_inputs/` (and removed afterward) so `verify_codemap.py` tested `codemap._tracked_files`, `codemap._git_churn`, `git log`, and `git clone` against an authentic full-history clone of `49a0e4e` (as well as measuring the no-`.git` fallback on the cluster root).
- **Command**:
  ```sh
  ham compute run --heavy --out . \
    --output .hamstercule/board/T062/files/test_output.txt \
    --output .hamstercule/board/T062/files/results.json \
    --output .hamstercule/board/T062/files/codemap_6000.md \
    -- sh -c '(env -u HAM_ROOT python3 tests/run.py -j 8 test_codemap test_skills test_fix_d test_prompts && python3 .hamstercule/board/T062/files/verify_codemap.py) > .hamstercule/board/T062/files/test_output.txt 2>&1; rc=$?; cat .hamstercule/board/T062/files/test_output.txt; exit $rc'
  ```
- **Logs & artifacts**:
  - Full run log: `files/test_output.txt`
  - Machine-readable metrics & criteria: `files/results.json`
  - Verification script: `files/verify_codemap.py`
  - Rendered 6,000-char code map inspected: `files/codemap_6000.md`

### Quantitative results

| Criterion (`blueprint.json`) | Target | Measured (`pve2-cpu`, `49a0e4e`) | Status |
| --- | --- | --- | --- |
| Unit tests (`test_codemap`, `test_skills`, `test_fix_d`, `test_prompts`) | 0 failures | **39 tests in 11s on 8 workers, OK** | PASS |
| Budget sweep `b in (3000, 5000, 6000, 8000)` | `len <= b` | `3000`: 2,990 ch / 79L; `5000`: 4,999 ch / 53L; `6000`: 5,998 ch / 79L; `8000`: 7,970 ch / 79L | PASS |
| `b=6000` size & line count | `<= 6000` ch, `<= 90` lines | **5,998 chars, 79 lines** | PASS |
| Package module coverage (`hamstercule/*.py`) | 100% | **35/35 (100.0%)** | PASS |
| Symbols & module breadth at `b=6000` | `>= 80` symbols across `>= 25` modules | **78 symbols** across **33 modules** | **FAIL** (-2 symbols) |
| Symbol line-number accuracy (AST check) | 100.0% exact | **78/78 (100.0%)**; 0 file line-count mismatches | PASS |
| `INFO.md` H2 TOC accuracy & fenced-block filter | 100.0% exact, 0 fenced | **19/19 (100.0%)**, **0** fenced headings | PASS |
| Historical `T001`–`T049` edited production `.py` coverage | 100.0% | **17/17 (100.0%)** existing prod `.py` files across 32 commits (`hamstercule/plan.py` was later deleted); **20/20 (100.0%)** across all 35 `Tnnn:` commits | PASS |
| Entry-point ranking (`cli.py`, `httpd.py`) | Both in top 10 | `cli.py` **#4**, `httpd.py` **#6** (no-`.git` fallback: #6, #10) | PASS |
| Generic stop-set symbol share | `<= 5%` | **0/78 (0.0%)** | PASS |
| `codemap.build(., 6000)` latency (10 runs, `pve2-cpu`) | median `<= 500 ms`, P95 `<= 750 ms` | **median 293.15 ms**, **P95 323.35 ms**, max 333.46 ms | PASS |
| Worktree / commit isolation & `instructions.py` | Clean `unchanged`/`keep_out`, tiny repo empty, trusted priority `<= 12000` | All checks passed (`empty`: 5,998 ch; `heavy_ledger`: 12,000 ch with trusted before map; `full_ledger`: 11,725 ch with map dropped; `tiny`: `""` and `[]`; `unchanged` & `keep_out` clean) | PASS |
| Harness marker leakage (`<!-- hamstercule`) | 0 leaks | 0 leaks | PASS |
| Live post-codemap task telemetry (`events.jsonl`) | No rework regression | `live_post_codemap_tasks = 0` (deferred to loop 2) | N/A (0 post-landing tasks) |

### Output excerpts

Top 15 ranked modules at `b=6000` (`files/codemap_6000.md`):
1. `hamstercule/ws.py` (518L) — `class HamError:71, Workspace.p:255, Workspace.read_json:315`
2. `hamstercule/hub.py` (2399L) — `Events.tail:110, Hub.cfg:387, Hub.seen:740`
3. `hamstercule/board.py` (2287L) — `descriptor:90, task:1126, tail:1771`
4. `hamstercule/cli.py` (2450L) — `mcp_lines:45, locked:81, main:2118`
5. `hamstercule/node.py` (1616L) — `Node.unlink:820, Node.beat:1114, Node.notes:1224`
6. `hamstercule/httpd.py` (1173L) — `class TooBig:152, section:352, class Server:1031`
7. `hamstercule/render.py` (919L)
8. `hamstercule/compute.py` (597L)
9. `hamstercule/library.py` (721L)
10. `hamstercule/engine.py` (1686L)
11. `hamstercule/drive.py` (812L)
12. `hamstercule/executor.py` (443L)
13. `hamstercule/loop.py` (462L)
14. `hamstercule/hubs.py` (494L)
15. `hamstercule/adopt.py` (268L)

Latency runs on `pve2-cpu` (ms): `[310.99, 290.01, 293.54, 303.81, 293.94, 291.5, 291.85, 333.46, 288.68, 292.76]`.

Pre-codemap baseline telemetry from `.hamstercule/events.jsonl` (1,194 events, 42 completed tasks up to `T061` at `t=1796146290`) and `ham metrics`:
- Run-wide board rework rate (`ham metrics`): **16%** (8 sent back of 50 attempts: 3 conflicts, 4 check failures, 1 other). Note: `task_sent_back` events in `events.jsonl` do not carry a `node`/`by` field, so `verify_codemap.py`'s per-agent `sent_back` field shows `0` and must be joined against `submitted` events for per-program rework breakdowns.
- Pre-codemap `agent_activity` median time-to-first-edit & observed read calls before first edit (leases with an observed edit):
  - `claude`: 18 completed, 10 leases with observed edit, median TTFE **212.0s**, median observed reads before edit **10.5**
  - `codex`: 15 completed, 14 leases with observed edit, median TTFE **73.0s**, median observed reads before edit **0.0** (Codex activity events often report shell/patch calls differently)
  - `agy`: 9 completed, 13 leases with observed edit, median TTFE **344.0s**, median observed reads before edit **18.0**
- Post-codemap completed tasks: **`live_post_codemap_tasks = 0`**. Moreover, `T062.do`'s own `AGENTS.md` (created after `T061` landed on `ham/main`) contained only `K018`, `K037`, `K039` and **no code map**, because worker nodes (`ham agent`) run from their locally installed `ham` checkout and do not auto-update like the hub and executors (`selfupdate.py`).

## Verdict

partly — 15 of 16 automated checks and all 39 unit tests pass cleanly with 100.0% AST symbol-line accuracy (78/78), 100.0% `INFO.md` H2 accuracy (19/19, 0 fenced), 100.0% package and `T001`–`T049` historical coverage, strong entry-point ranking (`cli.py` #4, `httpd.py` #6), 0.0% stop-set noise, fast latency (293 ms median / 323 ms P95 on `pve2-cpu`), and spotless `AGENTS.md`/`CLAUDE.md`/`GEMINI.md` commit isolation. However, the build failed one explicit blueprint criterion: at `b=6000` it emitted **78 symbols** (just below the `>= 80` target), caused by new modules (`seed.py`, `codemap.py`), a 161-char `### plan.md sections` block, and unshrunk 75-char docstrings consuming ~4,750 of the 6,000-char budget. That same all-or-nothing docstring policy also creates a severe symbol-starvation cliff at `b=5000` (only 53 lines, keeping all docstrings and starving symbols). Finally, `live_post_codemap_tasks == 0` (and worker nodes did not yet pick up the landed `instructions.py`), so live multi-agent read reduction across `claude`, `codex`, and `agy` remains unmeasured until loop 2.

## What to change

1. **Fix symbol starvation under 5,000–6,000 char budgets (highest priority)**:
   - Right now `codemap.py` only drops docstrings once `render(0, with_doc=True) > budget`, so at `b=5000` (what happens as soon as trusted ledger/library entries occupy ~7,000 chars of `BUDGET = 12_000`) it renders 34 full 75-char docstrings and leaves almost no room for `symbol:line` pointers (53 lines vs 79 lines at `b=3000`!). Even at `b=6000`, core 2,300-line modules (`hub.py`, `board.py`, `cli.py`) only get 3 symbols each and total symbols sit at 78 (< 80).
   - Add an intermediate degradation tier or tighten `DOC_LIMIT` (e.g. `45–50` chars, or require a minimum symbol budget such as `>= 30%` of `budget` / `>= 2` symbols per non-trivial module before keeping full docstrings, dropping to shorter docstrings or no docstrings when headroom is tight).
2. **Do not spend code-map budget on legacy/secondary root `.md` docs like `plan.md`**:
   - `_docs()` emitted `### plan.md sections` (161 chars, ~10 symbols worth of space) because `plan.md` is 26 KB (`> BIG_DOC`). Keep `INFO.md` (or restrict to `INFO.md` / cap to 1 doc TOC) so stale or secondary root Markdown files do not crowd out code symbols.
3. **Improve symbol selection inside giant entry-point modules**:
   - In `files/codemap_6000.md`, `hamstercule/cli.py` (2,450L) surfaced `mcp_lines:45, locked:81, main:2118` and `hamstercule/hub.py` (2,399L) surfaced `Events.tail:110, Hub.cfg:387, Hub.seen:740`, missing `class Hub:306` and key `cmd_*` handlers. Giving top-level `class` definitions slightly higher tie-break/boost over small utility methods and increasing symbol room (via #1 and #2) will surface `class Hub`, `class Board`, `class Node`, and primary handlers.
4. **Ensure worker nodes actually deploy the landed `instructions.py` + `codemap.py` for loop 2 A/B measurement**:
   - Because worker nodes (`ham agent`) do not self-update like the hub/executors, `T062.do` (leased after `T061` landed) did not receive a code map in `AGENTS.md`. Before measuring loop 2 live A/B speed/reads-before-first-edit across `claude`, `codex`, and `agy` (and adding an odd/even or toggleable A/B flag if desired), ensure worker nodes are restarted on the updated `ham` checkout (and join `task_sent_back` with `submitted` events in the telemetry script so per-agent rework rates are accurately attributed).
5. **Keep what worked well**:
   - Keep the pure-stdlib AST + module-qualified reference PageRank + git-churn + size ranking (both `cli.py` #4 and `httpd.py` #6 landed solidly in top 10 with 0% stop-set noise), round-robin per-module allocation (33/35 modules received symbols), strict marker/docstring sanitization, per-worktree regeneration (~293 ms median), and `instructions.py` priority/isolation semantics.
