# T141: loop 4 pack-select test (simtask on E)

## Results

**What ran.** One compute job, `J867a9f3658fe` on **pve2-cpu** (Python 3.12.3, git 2.43.0), 2026-12-01 23:25–23:27 UTC:
`ham compute run --output files/out -- sh .hamstercule/board/T141/files/job.sh`.
Code under test: this worktree at `a680712` (T134; T133 `f0b6199` below it), `PYTHONPATH=$PWD`, no project code changed.
The job cloned a bundle of HEAD (`files/in/repo.bundle`, deleted after the run to keep the hand-in small; rebuild with
`git bundle create files/in/repo.bundle a680712`) and checked out `1667ea0` for the evaluation repo, as the blueprint says.
Board inputs: `files/in/board/` (every `T*.json` and `Tnnn/report.md`), `files/in/t099_units.jsonl` (from T126),
`files/in/t125_claude_logs.jsonl` (T125's census, for fresh read units).

Commands (in `files/job.sh`):
- `PYTHONHASHSEED=$S python3 -m hamstercule.seed replay --repo $TMP/r --board files/in/board --pack $B --after 85058f3 --select simtask --out files/out/simtask.$B.h$S.json` for B in 4500, 6000 and S in 1, 2;
- `... replay --pack 4500 --out files/out/plain.4500.json` (no new flags);
- `files/readunits.py` (imports `hamstercule.seed`, rebuilds ctx as `replay` does, packs at 4500 B with `seed["order"]` and with `SELECTORS["simtask"](ctx)`, counts a read unit answered when ≥ half its lines are shown, as T126 `pilot.py score`) on T099's units and on T125's pre-edit project reads (targets module/tests, with line ranges) of tasks landed after 85058f3;
- optional step 5: `replay --repo <bundle HEAD> --pack 4500 --after 1667ea0 --select simtask`.

Each replay took 10–11 s. Summary of all numbers: `files/out/summary.txt`; env and exit codes: `files/out/env.txt`.

**Validity checks — all hold.**
- `eval_ids` = `T107 T115 T110 T111 T116 T106 T102 T093 T103 T108 T119` (= E, in that order), at both budgets.
- Base on E at 4500 B: 44/198 = 0.222, hit@1 5/11, hit@3 7/11, max_pack_bytes 4497 (frozen baseline exactly). At 6000 B: 47/198 = 0.237, hit@1 5, hit@3 7.
- `cmp simtask.$B.h1.json simtask.$B.h2.json`: identical at 4500 and 6000 (deterministic under PYTHONHASHSEED 1 vs 2).
- Flag-off check (extra): `plain.4500.json` has no new keys (`n fused named max_text_bytes tasks pack`; pack: `budget all held_out post_t089`), and every task's `pack` there equals the base `pack` (minus `cand`) of the simtask run, 70/70 tasks.

**simtask on E, 4500 B (judged)** — `files/out/simtask.4500.h1.json`

| | covered/198 | pooled | hit@1 | hit@3 | max bytes |
|---|---|---|---|---|---|
| base (today) | 44 | 0.222 | 5/11 | 7/11 | 4497 |
| simtask | 40 | 0.202 | 6/11 | 7/11 | 4485 |

`pack.paired.eval`: up 3, down 2, **net_hunks −4**, largest_gain_task T115, **net_without_largest_gain −5**, largest_task T119,
**net_without_largest_task −4**, pooled without T119 0.347 → 0.315.

Per task (hunks: base → cand covered): T107 15: 6→6; T115 9: 0→1; T110 15: 3→4; T111 24: 15→15; **T116 13: 2→0**
(top-3 changes to `board.py:rules, busy_scopes, step`, hit@3 1→0); T106 5: 3→3; T102 5: 0→0; T093 8: 3→3;
**T103 18: 6→1** (top-3 becomes `cli.py:_invite, _offer_background, service.py:stop`; hit@1/hit@3 0→1, yet 5 fewer hunks);
T108 12: 5→6; T119 74: 1→1. The loss is concentrated in T103 (−5) and T116 (−2); gains are +1 each on T115, T110, T108.

**6000 B (reported, not judged)** — `files/out/simtask.6000.h1.json`: base 47/198 = 0.237 → simtask 43/198 = 0.217;
up 2, down 2, net −4, net without largest gain −8, without T119 −4; hit@1 5→6, hit@3 7→7; max 5999 B.

**All 70 landed tasks (development + E, for context only; simtask's design was piloted on the development part):**
4500 B net +8 (up 8, down 4; without largest gain T012: +2); 6000 B net +4 (without largest gain: −1).

**Read units (reported, not judged)** — `files/out/reads_t099.json`, `files/out/reads_t125_fresh.json`
- T099's 37 pre-edit code read units: base answered **2/37** (as expected), simtask **2/37**; touched 14 vs 13.
- T125's fresh pre-edit project reads with line ranges, tasks landed after 85058f3: only T107 (2) and T102 (12) qualify, 14 units: base 0/14 answered, simtask 0/14 (touched 1 each). Too few to say anything.

**Optional step 5** (`files/out/simtask.head.after1667ea0.4500.json`): no task landed after T134's commit `a680712` (it is HEAD), so I ran
`--after 1667ea0` instead on the bundle HEAD: tasks T133, T135, T134, 29 hunks; base 0/29, simtask 1/29 (up 1, down 0, net +1).
Three tasks, not judged.

## Verdict

**fails** — the test is valid (base reproduces the frozen baseline exactly, eval_ids = E, h1/h2 identical), and simtask does
not pass the pre-registered rule at 4500 B on E. Of six conditions it meets three (up 3 > down 2; hit@3 7/11 ≥ 7; max 4485 ≤ 4500)
and misses three: net_hunks −4 (needs ≥ +6), net_without_largest_gain −5 (needs > 0), net_without_largest_task −4 (needs > 0).
Pooled coverage falls from 0.222 to 0.202. The 6000 B result points the same way (−4), and read units do not move (2/37 both).
This is the null the blueprint expected. Per the rule: close the track, keep T113's order, and name loop 5's ready candidate as
today's pack at 4500 B, scored 0.222 (44/198) on E.

## What to change

- Close `pack-select`; do not tune simtask on E (E is now spent for this candidate). Keep `--after`/`--select` and the paired summary: they work, are deterministic and leave flag-off output identical, so they are the right harness for any later candidate.
- The development-set gain (+8 at 4500 B, +2 without T012) did not carry to fresh tasks; history-similar tasks' changed functions mostly displace useful BM25 bodies (T103: hit@1 gained, 5 hunks lost). A future reorder should be judged by hunks lost, not only by hit@k, since simtask raised hit@1 (5→6) while covering fewer hunks.
- Read units are the weakest lever: base and candidate both answer ≈0 of fresh reads; packs at 4.5 KB do not reach where agents read (T102: 12 reads, 0 touched). If loop 5 keeps a pack arm, pair it with the read-census (T125) evidence rather than more reordering.
- E is small and dominated by T119 (74/198, covered 1 by both). Before another pack track, wait for more post-T134 tasks to land and score on that fresh slice (`--after a680712`).
