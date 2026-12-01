# T142: Loop 4 read-census test

## Results

**What could not run as written.** The blueprint's main input is the 37 saved Claude logs in
`~/NewGit/hamstercule-agents/claude/.ham-node/logs`. They are on the hub owner's machine, not this one. A probe job
(J19e85fb20e34, pve1-gpu, user `ham`) found no `/home/*/NewGit` on the compute machines either. No saved agy log
exists on this node or in the board. So the end-to-end run of the landed module on T125's 36 logs could not be done,
and neither could `--program agy` on real agy logs. Below is what could be run, plus three substitutes:
- the module on the 6 T125-set logs held here, against T125's original per-log rows;
- T125's prototype re-run on the same inputs;
- the landed `census.summary()` over T125's 36 original per-log rows.

**What ran.** Worktree at `8b88075` (integration head; T130 813016a, T131 d02b6bf and T132 8b88075 all landed).
Inputs are listed in `files/inputs.txt`. They were deleted after the job.
- `files/job.sh` ran as one job: J5c4b3433bdd1 on pve1-gpu (the scheduler's pick), Python 3.13.5. Log: `files/job.log`.
  - `test_census`: 10 tests OK.
  - `python3 -m hamstercule.census in/streams/*.json --prompts --repo in/repo.bundle --state --events`, run twice:
    `rc=0` both times, and `cmp` says **byte-identical** (`out/census.jsonl`, `out/census2.jsonl`).
  - The same command on only the T125-set logs (`out/census_t125set.jsonl`).
  - A bare run with no inputs (`out/bare.jsonl`): rc=0, 9/9 replay, every seed/map field unknown.
  - `--program agy` on a Claude log, as a shape check only: rc=0, and the log is skipped as "no project edit".
  - T125's `census.py` on the same 6 logs and inputs (`out/proto_summary.json`, `out/proto_rows.jsonl`).
  - `files/compare.py` (`out/compare.txt`).
- `files/audit_cmds.py` (J62d0d4795766, pve2-cpu) printed the 40 audit units with each call's full command
  (`out/audit_full.txt`). My judgement of each unit is in `out/audit_judged.txt`.

**Every log given (15 of this node's logs).**
- 9 counted, and replay agreed on **9 of 9**: T057 T060 T061 T066 T071 T074 T075 T077 T081.
- 6 skipped as "no project edit": T038 T046 T047 (no tool calls), and T073 T079 T141 (question tasks).
- None of these is a window task, so `splits.window` here is empty.

**Per log, landed module vs T125's original row vs T125's prototype re-run** (`compare.txt`):

| log | module pre/units | T125 row | prototype re-run | per-class units | difference, and why |
|---|---|---|---|---|---|
| T057 | 6 / 14 | 6 / 14 | 6 / 14 | identical | unit-for-unit identical |
| T060 | 6 / 22 | 6 / 20 | 6 / 20 | module 15 vs 13 | +2 greps. Call 5 is `python3 - <<'EOF' … EOF` followed by two greps (`grep "^WS\b…" board.py`, `grep "^from\|^import" render.py`). T130 changed parsing to keep the commands after a heredoc's end line; the prototype dropped everything after `<<`. The module is right here. |
| T061 | 6 / 16 | 6 / 16 | 6 / 16 | identical | identical |
| T074 | 6 / 14 | 6 / 14 | 6 / 14 | identical | identical |
| T077 | 6 / 11 | 6 / 11 | 6 / 11 | identical | identical |
| T081 | 8 / 17 | 9 / 19 | 8 / 17 | — | Not a census difference. This node's T081 log is a different run from the one T125 used (the hub owner's). The prototype on this log gives 8 / 17, the same as the module. |

- Module-read naming matches the prototype on every log: seed_file, seed_sym and map_file per log, and over the 6 logs
  `module_reads_seeded_tasks` is 16 / 14 / 6 in both.
- Read bytes differ by 0 to 10 bytes on T057, T061, T074 and T077. On T081 they differ by 106 of 57.5K. I did not trace these to a unit.
- Distinct module bytes, median over the 6 logs: 19668.0 (module) vs 19668.5 (prototype). Tests: 9923.5 vs 9924.0.
- Summary on the 6 logs, module vs prototype:
  - pre_calls: identical.
  - units: identical except max 22 vs 20 (T060).
  - pooled shares: within 1.1 points (module 47.3 vs 46.2, tests 39.9 vs 40.8; again T060).
  - LIGHT bound: 1 of 38 calls and 17 of 94 units, vs 1 of 37 and 17 of 92.

**T130's rows (the hub owner's logs, core module) vs T125's rows** for the window tasks T102, T107 and T114
(`compare.txt`):
- T107 and T114 are unit-for-unit identical (pre 2 / 3 units; pre 20 / 38 units).
- T102 has the same pre count (12) and one extra unit: `$H notes` → ham. This is T130's documented change: an
  assignment-only segment is remembered so `$H …` counts as ham.

**The landed `census.summary()` over T125's 36 original per-log rows** (the prototype's units; this tests the
summary and LIGHT port, not unit extraction):

| figure | module summary() | T125 | criterion |
|---|---|---|---|
| units median, IQR, range | 29, 15.75–38.25, 3–68 | same | ✓ |
| pre_calls median | 11 | 11 | ✓ |
| pooled_share | module 58.6, tests 21.0, git 4.5, board 4.2, repo-wide 2.4, docs 2.3, ham 2.1, other-project 1.8, outside 1.6, instructions 1.5 | same to 0.1 pt | ✓ |
| LIGHT bound | 27 of 409 calls, 174.83 of 1022 units | 27 / 409, 174.8 / 1022 | ✓ |
| module_reads_seeded_tasks | 122: 88 file, 41 symbol | 122: 88, 41 | ✓ |
| window (T092 T095 T102 T107 T114) | 1 of 53 calls | 1 of 53 | ✓ |

- Distinct module bytes cannot be checked this way, because T125's rows carry no read spans.
- Supporting evidence I did not rerun: T131's job log (`board/T131/files/job.log`, J5383e7bef614) ran the module end
  to end on 40 of the hub owner's logs, a superset of T125's set without T046. It reports:
  - replay 40 of 40;
  - module_reads_seeded_tasks 122 / 87 / 42 (within ±2 of 88 / 41);
  - distinct module median 31.5 KB over 38 tasks at base (T125: 31.2 KB over 36).

**`--events` (`census.jsonl` last line):**
- `measures_before_edit`:
  - **claude n=21** (16 in the window): calls median 13, read+search median 17;
  - **agy n=10**, all 10 window runs: calls median 20 (5–42), read+search median 18.5.
- `heartbeats` (lower bound only):
  - agy: 10 runs, 229 pre-edit calls, 123 of them visible, 56 reads with no path;
  - claude: 21 runs, 305 calls, 213 visible.

**Hand audit (40 units, random.Random(127), from census.jsonl):** **35 of 40** are classed as intended
(`out/audit_judged.txt`).
- All 5 misses are in one log, T066, and have one cause. The paths are built from a shell variable:
  - `H=.hamstercule; grep … $H/events.jsonl` and `$H/config.toml` should be board;
  - `$H/prompts/T066.do.md` should be instructions;
  - `F=.hamstercule/board/T066/files; du $F/_in` should be board.
- The census puts all five in `other-project`. It remembers an assignment only to spot `$H` as ham, and never puts the
  value into paths.
- On the 20 sampled units from T125-set logs, 20 of 20 are right.
- T066 and T071 are not in T125's set, and they make up 18 of the 40 units drawn.

## Verdict

partly.

**What holds:**
- rc=0, and the two runs are byte-identical.
- Replay agrees on every log given: 9 of 9 here, and 5 of 5 in T130's rows.
- On the T125 logs it can be checked against (5 identical files, plus T102, T107 and T114 through T130's rows), the
  module reproduces the prototype unit for unit. The exceptions are two documented, correct parser changes:
  - T060 +2 units after a heredoc;
  - T102 +1 `$H notes` ham unit.
- Seed and map naming and distinct bytes match the prototype on the same inputs.
- The summary/LIGHT port reproduces every T125 summary figure from T125's own rows: 29 / 15.75–38.25 / 3–68, 11,
  all ten shares, 27 of 409 and 174.8 of 1022, 88 and 41, window 1 of 53.
- `--events` gives both claude and agy rows, with agy n = 10 window runs.

**What fails or is unverified:**
- The criterion's core run (the module itself over all 36 logs, compared with `summary.json`) could not be done here,
  because the logs are not reachable from this node or the compute machines. The 36-log figures from the module's own
  unit extraction are therefore unverified by this test.
- On this corpus, the T060 heredoc change and T102's `$H` unit mean the module would not give exactly T125's units on
  the full 36 logs. The blueprint expects module units to match T125's to ±0.5 points per class; a few extra units in
  1022 should stay inside that, but I could not measure it.
- The hand audit gives 35 of 40, below the criterion's 38 of 40. The misses are real misclassifications of
  `$VAR/...` paths.
- No agy saved log exists, so the agy log path is tested only by unit tests.

## What to change

- **Expand simple shell assignments into paths.** For `NAME=value` with no command substitution, earlier in the same
  call, substitute `$NAME` / `${NAME}` before resolving paths. `_bash` already remembers assignments for the `$H`
  ham case. Without this, every `H=.hamstercule` style call moves board and instruction reads into `other-project`.
  Add a test with `H=.hamstercule; grep x $H/events.jsonl` → board.
- **Rerun this test where the logs live.** Do it on the hub owner's machine, or from a job that ships the 36 logs
  (T046 is large; K152's 20 MB cap). Use `files/job.sh` and `files/compare.py` with in/streams swapped, and give the
  test task to the member that holds `~/NewGit/hamstercule-agents`. Expect small per-log differences from T130's
  heredoc and `$H` changes, and explain them with the unit-level diff `compare.py` prints.
- **Keep the census's input logs where every member can reach them.** For example, keep stripped copies (tool calls
  only) in a board folder. Otherwise every census test depends on one member's disk.
- **Keep:** the replay trust check, which agreed everywhere; byte-identical output; and the summary/LIGHT port, which
  is exact.
- **Draw a fairer audit sample.** Draw the next audit from the T125 set, or stratify per log. One unusual log (T066)
  decided this audit.
