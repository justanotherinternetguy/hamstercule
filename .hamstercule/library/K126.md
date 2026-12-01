# Loop 3 feedback

Loop 3 ran three tracks, and all 8 planned builds landed on ham/main. live-ab: T109 1f07d9d, T110 f020c0d, T111 0b10234. node-fixes: T105 2d5f86e, T106 a316d31, T107 6ae93ee, T108 efd3c0f. evidence-pack: T113 85058f3. The tests give node-fixes 'works' (T121) and evidence-pack 'works' offline by its own criteria (T117). For evidence-pack, the only held-out score is in-sample: coverage 0.329 on the tasks it was designed on, but 0.097 on 7 fresh tasks, and it answers 2 of 37 real pre-edit read units. live-ab is 'partly' (T120). The instrument passes every trust check: frozen PREREG fa555fc75447, 18/18 window arms correct, exact exclusion accounting, no SRM flag, A/A CIs include 1, byte-identical reruns. But only 6 Claude v2 and 5 agy v2 units had settled, so every A/B main effect reads 'n too small'. The only numbers are historical before/after. The Claude seed_off/map_off control cell (n=3) has first edit 0.45x the loop-1 baseline (90% CI 0.21-0.97) and pre-edit reads 0.50x (p=0.025). All units (n=7) give 0.64x first edit (CI 0.37-1.10). Both are confounded with time and task mix: the control cell, which got no treatment, moved more than the pooled units. So the goal is still not met. The run has per-program before/after numbers, but no attributable effect of seed or map and too few units for one. Since T120 ran, about 7 more window do items have finished, all with v2 agent_measure events in events.jsonl (counted by grep, not by ham metrics): claude T106, T116, T119 (attempt 1); agy T093, T102, T103, T108. That puts the window at about 9 Claude and 9 agy units. Both are short of the n>=16, >=3-per-cell final.

## live-ab

Verdict: partly: the pre-registered instrument works and can be trusted, but n=6 Claude / 5 agy / 0 codex settled units gave no A/B effect (all 'n too small'); historical before/after exists but is time-confounded.

Evidence: T120/report.md, job J1ab514c69fff on pve2-cpu at 0b10234, outputs in T120/files/out/. (a) 544/544 tests. (b) metrics.{0,1,2}.txt sha 0bdbccb4..., json bfefeb04..., replay.{a,b}.jsonl identical. (c) 18/18 window do items match the bit rule, 0 unknown-arm window runs. Only pre-window T084 is unknown (K077 fixed). (e) PREREG fa555fc75447 unchanged since 1f07d9d. (f) no SRM flag. (g) Claude A/A: seed 0.82 (CI 0.24-2.37), map 1.26 (CI 0.31-6.02). (d) failed: claude v2 units per cell 1/1/1/3; seed and map on/off n=2/3, below MIN_SIDE=5. Historical, Claude control cell vs baseline: first edit 0.45 (0.21-0.97, p=0.10), reads 0.50 (p=0.025), searches 0.51 (p=0.025), elapsed 0.96. All 7 units: first edit 0.64 (0.37-1.10), elapsed 1.41 (0.73-2.68). Sent back 0 of 6 Claude, 0 of 5 agy (loop 1: 14-16%). Codex: 2 never-started runs (T095, T101: 4 s, 0 calls). Since T120, events.jsonl has v2 measures for claude T106 (seed on/map off), T116 (on/on), T119 attempt 1 (off/off), and agy T093, T102, T103, T108. Not yet run through ham metrics.

Keep: ["The frozen PREREG estimator and report in hamstercule/metrics.py (1f07d9d, f020c0d, 0b10234): first settled attempt per do item, difficulty-stratified main effects with randomization p and test-inverted 90% CI, exclusion counts, SRM, A/A, guardrail, interim/final status", "The bit-rule arms (seed = not n&1, map = not n>>1&1) and stream CLASSIFIER 2 / RULES_DIGEST 1ae79961fc0320d9, unchanged until the window reaches final", "T120/files/run.sh + check.py + the repo.bundle staging, as the way to rerun the report on the cluster: a git clone is needed so prereg_commit() resolves", "The in-period seed_off/map_off cell as the only valid control; historical before/after is shown only with the 'confounded with time' label"]

Drop: ["Reading the historical before/after (control cell 0.45x first edit) as an effect of seed or codemap: the untreated cell improved most, so it measures time and task mix", "Counting canceled items (T118) in SRM opened/not_settled", "Any change to PREREG, CLASSIFIER or the bit rule before the window reaches final: it would split claude v2/agy v2 and reset n"]

## node-fixes

Verdict: works: all four node-update gaps from T091 are closed and shown on live multi-process nodes; the track is complete.

Evidence: T121/report.md, jobs J5d736dd33439 and J752a7c66534f on pve2-cpu at efd3c0f. 551/551 tests, test_node_update 5/5. Fix 1: sibling a reported C2 3.03 s after HEAD=C2 (T091: 24.3 s idle), moved_head a=false b=true, 0 C1 leases. Canary C3': b waited on 'trying', never ran it, copied failed=C3'. Fix 2: 1 'moving to C3' across both logs (T091: 2), and ham-selfupdate-commits.json holds ok/failed/failed. Fix 3: 0 tasks to the dirty node while clean a/b idled (T091: T005 went to it), and alone it took T008 in 19.9 s. Fix 4: hub ham status text and --json print stale_why for the legacy and dirty nodes, adding 0 node_stale events. Artifacts in T121/files/scenario/.

Keep: ["Per-clone commit record ham-selfupdate-commits.json (trying/ok/failed) in the git common dir (2d5f86e)", "Lock-free sibling join onto an already-moved HEAD, gated on commit_state ok, waiting on a fresh 'trying' (a316d31)", "Dirty clone on the offer commit counts as stale (6ae93ee); hub ham status through Hub.code_view with stale_why (efd3c0f)", "T121/files/rolling.py (extends T091's) as the regression scenario for any node/hub change"]

Drop: ["A further node-update track: nothing left blocks live sampling. The one leftover is the log wording 'waiting for another ham process ... to finish its task', which also appears during a sibling's 0.5 s update. It costs 3 s and is cosmetic."]

## evidence-pack

Verdict: works offline by its build criteria (exact, byte-identical when off, within budget), but its predictive value is weak: fresh-task coverage 0.097 vs 0.329 in-sample, and 2/37 real pre-edit reads answered; not switched on live.

Evidence: T117/report.md, jobs Jece45775b05e and J7452b1e05427, at 53bc0b3 and 85058f3. 531 tests. Held-out >T072 at 6000 B: coverage 0.329 (84/255) and hit@1 8/13. Both are in-sample, because T099 designed the pack on these tasks. Fresh >T089 (n=7): coverage 0.097 (14/144), hit@1 4/7, hit@3 6/7. 444/444 :start-end headers AST-exact, 0 over budget. Flag off: text byte-identical on 53/53 and 60/60 tasks, choose() identical under 6 off settings, and config.toml has no seed_pack. Budget curve: per-KB coverage is flat from 4.5 to 6 KB and falls at 9 KB; on fresh tasks 6000 covers nothing more than 4500. Missed hunks (files/out/diag_hunks.json): 39% of fresh hunks sit in short unpacked functions of already-seeded files, 12% in unseeded files. Pre-edit read units answered: 2/37 at 6 KB, 6/37 at 9 KB.

Keep: ["The off-by-default pack and `python3 -m hamstercule.seed replay --pack BUDGET` scoring (85058f3): exact and safe to leave in", "T117/files/verify_pack.py and diag_hunks.py as reusable checks against any bundle", "The post-T089 fresh slice as the only honest score, grown as tasks land and never tuned on", "Budget 4500-6000 if the pack is ever switched on"]

Drop: ["Switching the pack on during the open A/B window: it would add a third arm to the seed-on cells and break the frozen comparison", "T099's live bar (median drop of >=3 pre-edit reads+searches): with 2/37 read units answered it is unlikely to be met", "Budgets above 6000, callers and outlines (T099 found no gain in either)", "Quoting 0.33 coverage without the fresh 0.10 beside it"]

## Lessons

[
  "A trustworthy instrument is not a result. Loop 3 built and verified the A/B report, but do volume set the pace: about 18 window do items over 2-3 hours, split across 3 programs and 4 cells, reached n=6 Claude units by test time.",
  "Task mix and time move first edit more than any treatment. The untreated control cell sped up 2.2x against the loop-1 baseline, so only the in-period A/B can attribute an effect.",
  "With difficulty strata and n of about 5 per side, the A/A 90% CI already spans 0.24-2.37. Even a 'final' at n=16 will detect only about a 2x effect, so pre-register that a null is the likely outcome for small effects.",
  "Score an offline proxy on tasks after its design set. The evidence-pack held 0.33 in-sample and fell to 0.10 on the first 7 fresh tasks. Its function ranking (hit@3 6/7) held; the share of the diff that fits in 6 KB did not.",
  "Agents read things the pack never contains. Only 2 of 37 real pre-edit read units fell inside the 6 KB pack, so hunk coverage is a weak proxy for fewer reads.",
  "Multi-process scenario tests (rolling.py) closed node-fixes in one loop with every gap measured. Keep that pattern for any concurrency change.",
  "Codex adds no live units: 2 window runs never started (4 s, 0 calls), and T119 was released by codex for 'hub answered 502'. Per-program numbers will be Claude and agy only unless that is fixed.",
  "Claude v2 runs report many 'mixed' calls (T116: 18 of 28, T119: 26 of 76 in events.jsonl) because Claude batches reads into one Bash call (K110). Per-call reads-before-edit undercount Claude reads relative to agy. Compare programs on the 'contains' counts or within program only."
]

## Next

[
  "Close the live A/B window to 'final' in loop 4, with no change to PREREG, CLASSIFIER or the bit rule. Post enough real do tasks for claude v2 and agy v2 to each reach n>=16 with >=3 per cell, then rerun the T120 job (files/run.sh on a repo.bundle clone) and report the pre-registered seed and map verdicts per program. Evidence: the instrument passed (a)-(h) except n (T120). About 9 Claude and 9 agy units exist now (T106, T116, T119, T093, T102, T103, T108 since T120, per events.jsonl), so about 7 more per program are needed. Balance task numbers across the 4 bit cells; Claude is 1/1/1/3 at T120.",
  "Small metrics.py fixes that leave PREREG_DIGEST fa555fc75447 and the estimator untouched: exclude canceled items from SRM opened/not_settled (T118 is counted, T120 point 2); print 'n/a' rather than 'n/as' (sec vs sec_s, T120 point 5); stamp the PREREG commit where .git is missing (T120 point 4). Pin the digest test so it proves the estimator did not change.",
  "Make codex a live program, or drop it from the per-program goal explicitly. Evidence: T095 and T101 codex runs never started (4 s, 0 calls), T119 was released with 'cannot reach the hub ... 502', and codex v2 has 0 units (T120). One build to find why headless codex exits at once, tested with a fake task on the cluster.",
  "Evidence-pack stays off until the window is final. If the window closes in loop 4 and the seed shows no effect, loop 5 could test the pack as a pre-registered seed-on sub-arm, with the small effect stated in advance. Before that, one offline build could change function selection rather than bytes: same-file neighbours of the top hit, or co-change with named symbols. Score it only on tasks after T113 against the frozen 0.097 fresh baseline. Evidence: 39% of fresh missed hunks lie in short unpacked functions of seeded files (T117 diag_hunks.json), and hit@3 is 6/7.",
  "Report reads before the first edit from 'contains' counts as well as call kinds, so batched Claude reads (mixed calls, K110) are not undercounted. Do this offline in replay only, behind a new metric name, so CLASSIFIER and the window stay frozen."
]

Continue: true

The goal is not met. It asks for per-program before/after numbers on first edit, time, calls and reads, with improvements attributable and no more tasks sent back. The run has a verified, frozen instrument, but every A/B effect is 'n too small', and the only before/after is confounded with time. One direction has a real chance of moving the goal: run the open window to its pre-registered final in loop 4. It needs volume only, not new code; about 7 more settled units per program for Claude and agy, and the units since T120 show the pace. Node updates are done. The evidence-pack is ready but should wait. Loop 5, the last, can then act on a final verdict.
