# T090: Loop 2 context-v2 track test

## Results

**What ran.** I ran one job, `ham compute run --heavy -- python3 .hamstercule/board/T090/files/track_test.py` (job `Jed061829ce02`). It ran on **pve2-cpu** (20 CPUs, Python 3.12.3). The script cloned `files/_in/repo.bundle` (`git bundle create … HEAD` of ham/main **f42b17f**, which holds T087, T088 and T089, with the full history of 218 commits) into a temp directory. It imported `hamstercule` from that clean clone and ran all four parts there. I made the inputs locally first, per K039: the bundle, a copy of `.hamstercule/board/T*.json` and `T*/report.md` in `_in/board/`, T066's `replay.json`, and the hub's `events.jsonl` as materialised at T090's lease. Logs: `files/job.log` (full stdout), `files/out/results_full.json` (every measure), `files/out/codemap_{3000,4500,5000,6000,8000}.md`, `files/out/replay.json`, `files/out/suite.log`, `files/ham_metrics.{txt,json}`.

### (1) Code map: `codemap.build(clone, b)` on the real tree

| b | len | symbols (`name:line`) | AST-exact | plan.md | class Hub / Node | cli.py main / cmd_* | STOP share | INFO.md H2 listed | docstrings |
|---|---|---|---|---|---|---|---|---|---|
| 3000 | 2995 | 50 | 50/50 (100%) | no | yes / yes | yes / 1 | 0.0% | 19/19 | none |
| 4500 | 4499 | **159** | 159/159 | no | yes / yes | yes / 5 | 1.89% | 19/19 | none |
| 5000 | 4988 | **126** | 126/126 (100%) | no | yes / yes | yes / 3 | 2.38% | 19/19 | 34 modules, ≤ 29 chars |
| 6000 | 5998 | **159** | 159/159 (100%) | no | yes / yes | yes / 5 | 1.89% | 19/19, exact lines | 34 modules, ≤ 44 chars |
| 8000 | 7584 | 217 | 217/217 | no | yes / yes | yes / 7 | 2.30% | 19/19 | 34 modules, ≤ 69 chars |

- The AST check compares each emitted line with the `ast` def/class line of that label in that file (top-level defs, `class X`, `X.method`). There are no mismatches at any budget. The module line counts also matched.
- The INFO.md check covers the 19 H2 headings outside code fences. Each one appears in the TOC as `<sanitized title> (:<line>)` with its exact line. INFO.md is the only doc listed.
- The STOP hits are `instructions.py:write`, `metrics.py:text` and `service.py:start` (plus `seed.py:text` and `discord.py:start` at 8000). All are real top-level functions.
- Latency at b=6000 over 10 builds: **median 329.6 ms, p95 371.8 ms** (max 371.8).
- The top of `codemap_5000.md` now shows `class Hub:346`, `class Node:181`, `class Workspace:258` and `cli.py` `cmd_init, cmd_compute, cmd_cluster, main:2138`. Loop 1 showed `Hub.cfg` and `Node.unlink` there.

### (2) Seed replay: `python3 -m hamstercule.seed replay --repo _in/repo.bundle --board _in/board`

| slice | n | R@5 | hit@5 | MRR | named-only R@5 |
|---|---|---|---|---|---|
| all landed tasks | **49** | **0.752** | **0.980** | **0.813** | 0.573 |
| ids ≤ T060 | 35 | **0.658** | 0.971 | 0.771 | |
| T066's exact 35 ids | 35 | 0.667 (T066: **0.609**) | 0.971 (0.914) | 0.771 (0.713) | |
| ids > T060 | 14 | 0.986 | 1.000 | 0.917 | |
| ids > T072 (outside T072's tuning set) | 10 | 0.980 | 1.000 | 0.883 | 0.980 |

- `max_text_bytes` is 1485. The replay took 5 s.
- T061: R@5 is 0 → **1.0**. `instructions.py` is now rank 1.
- T049: R@5 is 0 → **1.0**. `httpd.py` is now rank 5 (MRR 0.2).
- Compared row by row with T066's `replay.json`, no task lost hit@5. T049 and T061 gained it.
- R@5 changes per task: T017 0.22→0.44, T020 0.50→0.63, T034 0.60→0.80, T049 0→1, T061 0→1, and **T045 1.0→0.5** (still a hit, but `httpd.py` fell out of the top 5).
- The only remaining hit@5 = 0 task is T015 (gold `httpd.py`, `hubs.py`, `tests/test_http.py`).
- Note: "ids ≤ T060" is not quite T066's slice. T066 had T061 and not T058. Both views are above.

### (3) Full suite: `python3 tests/run.py -j 16` in the clean clone

`493 tests in 41s on 16 workers … OK`, exit 0. Log: `files/out/suite.log`.

### (4) Live 2x2 arms

- In `events.jsonl`, T089 (the A/B task) has `task_completed` at t=1796151938, commit f42b17f. **No `do` task has been opened since.** The only `task_open` after it is `T090.do` (`cap: research`, a test task). `board.issue` gives arms to `kind == "do"` tasks only, so this one carries none, as designed.
- So **0 do tasks** were issued after the A/B task landed, with 0 cells seen and no parity check possible. No event in the file carries `arms` yet.
- `ham metrics`, run from this laptop, prints **no 2x2 block**. The `ham` it runs (`/home/thinkies/NewGit/hamstercule`) is checked out at 9e96d04 (T045), so it has no `ab_block` code at all. Its output is in `files/ham_metrics.txt` and `.json`.
- The AGENTS.md "## Code map" vs `arms.map` check had no task to check.

## Verdict

**works**, by the test's own success criterion. The live A/B part (4) has not been tested yet: it has no failure, but also no evidence.

- (1) passes. At b=5000: len 4988 ≤ 5000, 126 symbols (≥ 80), 100% AST-exact, no plan.md, class Hub/Node and cli.py main/cmd_* present, STOP share 2.38% (≤ 5%). At b=6000: len 5998, 159 symbols (≥ 120), 100% exact, all 19 INFO.md H2 headings with exact lines. Every budget is within its limit. The median build is 330 ms (≤ 500).
- (2) passes:

  | measure | need | got |
  |---|---|---|
  | n | ≥ 41 | 49 |
  | R@5 | ≥ 0.68 | 0.752 |
  | hit@5 | ≥ 0.95 | 0.980 |
  | MRR | ≥ 0.78 | 0.813 |
  | max_text_bytes | ≤ 1500 | 1485 |
  | ≤ T060 slice R@5 | ≥ 0.65 | 0.658 (0.667 on T066's exact ids) |
  | T061, T049 R@5 | 1.0 | 1.0 |
  | hit regressions vs T066 | none | none |

  The margins are thin on the slice (0.658 vs 0.65) and on max_text_bytes (1485 vs 1500).
- (3) passes: 493 tests OK.
- (4): fewer than 4 qualifying tasks exist (there are 0). The criterion says this then does not fail the test. Whether the hub emits correct arms live, and whether nodes drop the map, is still unknown.

Two caveats about how much the seed numbers show:
- The prior and weights were tuned (T072) on the same history that most of this replay covers.
- On the 10 tasks after T072, fused R@5 (0.98) equals the named-only baseline (0.98). Those tasks name their files, so they do not show what the fusion adds.

## What to change

1. **Check (4) again once real `do` tasks flow.** Re-run part (4) of `files/track_test.py` against the hub's `events.jsonl` after at least 4 do tasks (ideally one per cell) have been opened. Also check each node's checkout first (K047). Update the laptop's `ham` checkout (it is at T045) before relying on `ham metrics`: as it stands, it cannot show the 2x2 block.
2. **The code map's ladder is not monotonic.** b=4500 shows 159 symbols with no docstrings, but b=5000 shows only 126, because the 30-char docstring rung passes the 33%/80-symbol test. At 30 chars the docstrings are mostly stubs ("The hub: the single…"). Try one of these:
   - require the chosen rung to keep at least the symbol count of the next rung down, minus a small margin;
   - raise `MIN_SYM_FLOOR` at 5000 (e.g. scale it with budget);
   - drop the 30-char rung.
3. **Keep** the seed's additive path prior and the prose-only module list. They fixed T061 and T049 with no hit regressions. Look at T045 (R@5 1.0→0.5: `config.toml` and `hub.py` displaced `httpd.py`) and T015 (still a miss) before tuning further.
4. **Measure the seed on held-out tasks.** The ≤ T060 margin is small (0.658), and the late tasks are easy (named = fused). Evaluate the next changes only on tasks landed after the tuning set.
5. **Watch `seed.text` size.** It is at 1485 of 1500 bytes.
