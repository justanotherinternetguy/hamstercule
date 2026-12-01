# Loop 4 feedback

Loop 4 ran three tracks. All 11 planned builds landed on ham/main. ab-final: T135 b7640a6, T136 53779a2, T137 58b005d, T138 8cccd08, T139 007cd47, T140 e4ef1ce. read-census: T130 813016a, T131 d02b6bf, T132 8b88075. pack-select: T133 f0b6199, T134 a680712. ab-final closed the frozen seed x code-map A/B (PREREG fa555fc75447, AMEND 74bdf4b7a253) at its pre-registered final. T143 rated it 'partly': every mechanical check passed, but the mask landed 51 s after Claude's seed estimate became computable. Claude ended final by count at n=20, cells 5/5/3/7. Seed on first edit is 1.15 (90% CI 0.68-1.90, p=0.66) and the map is 1.39 (0.85-2.30, p=0.28). Both read 'not shown', and the n=17 strict freeze and the sensitivity split give the same verdicts. agy ended final by window end at n=9 (1/2/4/2), so every verdict reads n too small and agy has no estimate. Codex has 0 units. read-census ported T125's prototype into hamstercule/census.py. Where T142 could check it (9/9 replay, unit-for-unit on the T125 logs held here, exact summary/LIGHT figures from T125's rows), the port is faithful. T142 still rated it 'partly' for three reasons: the 36-log end-to-end run could not be done because the logs sit only on the hub owner's disk, no agy log exists, and the hand audit scored 35/40 against a criterion of 38, all 5 misses being $VAR-built paths. The census confirms that pre-edit reads go to project modules (58.6%) and tests (21.0%). Only 27 of 409 calls could be answered by a light prompt addition. pack-select (simtask reorder) failed its pre-registered rule on the fresh set E: net hunks -4 and pooled coverage 0.222 to 0.202, with read units unchanged at 2/37. Taken together, in-period evidence now finds no measurable speed-up from either hub-side prompt lever (seed, map) for Claude, gives no estimate for agy or codex, and offline proxies suggest the remaining prompt levers cannot reach what agents read.

## ab-final

Verdict: partly. It closed honestly to final with one declared amendment and every mechanical check passed. It cannot be rated works because the blinding mask landed 51 s after Claude's seed estimate became computable (deviation 7). The result is a null: Claude seed and map are 'not shown', and agy is n too small.

Evidence: T143 report.md and files/out/ (ab_section.txt, analysis.txt, frozen17.txt, metrics.{0,1,2}.*, digests.txt). The suite exits 0 (578 tests). Digests are fa555fc75447/74bdf4b7a253 as pinned. Text and json output are byte-identical across PYTHONHASHSEED 0/1/2, n/as appears 0 times, and T118 is out of the SRM counts. Claude n=20: seed 1.15 (0.68-1.90), map 1.39 (0.85-2.30), map elapsed_ms 1.86 (1.08-3.12, p=0.066; exploratory secondary, one of 10 lines, uncorrected). agy n=9: no estimate. Step 4 finds the prefix at event 2775 with Claude seed on 5 / off 6 before T135 landed at event 2785. Deviations 8-10: the count rule is not frozen (looks possible at n=17 and n=20), SRM opened is run-wide, and runs on stale nodes or members' machines cannot be audited. The AMEND_COMMIT stamp is 8 characters (b7640a62) where git prints 7.

Keep: ["The final verdicts as the run's answer: Claude seed and map not shown at n=20 with wide CIs (the seed CI admits up to a 32% speed-up); agy and codex have no estimate", "The pinned PREREG/AMEND digest pattern and the Willroth & Atherton deviation table (metrics.py, tests/test_metrics.py:304)", "The window end tied to a loop-tagged task_open (T136), the SRM exclusion of canceled and superseded items (T137), the no-.git commit stamp (T139) and the sensitivity split (T140)", "The prefix-replay audit in T143 files/analyze.py, which checks whether any estimate was printable before a mask landed"]

Drop: ["Any further extension of this A/B. agy at n=9 would need optional continuation, which Johari et al. and Dirty Dozen §5.6 warn against (T143 change 5)", "Reading the period split (after-1667ea0 ratios 0.76/0.81, n=11) as a result: those 11 units all ran on one node and are mostly metrics/census builds", "Chaining a blinding mask in parallel with builds that add units, which is how deviation 7 happened"]

## read-census

Verdict: partly. The module is a faithful, deterministic port wherever it could be checked, but its 36-log end-to-end run was not possible because the logs sit only on the hub owner's machine. It has no real agy-log test, and it misclassifies $VAR paths (audit 35/40, criterion 38).

Evidence: T142 report.md and files/out/compare.txt, census.jsonl and audit_judged.txt. Runs give rc=0 and byte-identical output, and replay agrees 9/9 (5/5 in T130's rows). Unit-for-unit matches with the prototype, apart from two documented parser fixes (T060 heredoc +2, T102 $H +1). summary() over T125's rows reproduces the median of 29 units (IQR 15.75-38.25), the median of 11 pre-edit calls, the shares (module 58.6, tests 21.0, git 4.5, board 4.2), LIGHT 27/409 calls and 174.8/1022 units, and 88/41 seed-named. T131's job log ran the module on 40 of the owner's logs with 40/40 replay. --events gives claude n=21 (pre-edit read+search median 17) and agy n=10 (median 18.5; pre-edit calls median 20, range 5-42).

Keep: ["hamstercule/census.py with tests/test_census.py: the replay trust check, per-segment units (K110) and the summary/LIGHT bound", "The finding that pre-edit reads are mostly project modules (58.6%) and tests (21%), which no 1.5-6 KB prompt addition answers (LIGHT 27/409 calls, K134)", "The finding that seed-named files are still read (88 file-named and 41 symbol-named module reads in seeded tasks): naming a file does not stop agents opening it", "T142 files/job.sh and compare.py, for a rerun where the logs are"]

Drop: ["Proposing hub-side prompt additions to cut pre-edit reads without scoring them per call on the census first (K134 already says this, and T142 confirms it)", "An audit sample drawn without stratifying per log: one log (T066) decided 18 of the 40 units"]

## pack-select

Verdict: fails. simtask reorder misses 3 of 6 pre-registered conditions on fresh set E at 4500 B (net hunks -4, -5 without the largest gain, -4 without the largest task). The test itself was valid.

Evidence: T141 report.md and files/out/summary.txt, simtask.4500.h1.json and simtask.6000.h1.json. The base reproduces the frozen 44/198=0.222 exactly, and the PYTHONHASHSEED 1/2 runs are identical. Flag-off output equals base on 70/70 tasks. simtask scores 40/198=0.202 (hit@1 5 to 6, hit@3 7/11); at 6000 B the net is also -4. Read units: 2/37 for both base and simtask (T099), and 0/14 fresh (T125). The development-set gain (+8, or +2 without T012) did not carry over to E.

Keep: ["seed replay --after SHA / --select NAME and the paired per-task summary (T133 f0b6199): deterministic, with byte-identical flag-off output. It is the harness for any later candidate", "Judging a reorder by hunks lost as well as hit@k (T103: hit@1 gained, 5 hunks lost)"]

Drop: ["simtask and any further tuning on E (E is now spent)", "Same-file neighbours, function co-change and churn (null in T126's pilot; 221 commits are too few)", "Reordering the evidence pack as a way to cut reads: at 4.5-6 KB both orders answer about 0 fresh reads"]

## Lessons

[
  "A blinding mask must land alone, before any build that adds units. Chained in parallel, it lost the race to MIN_SIDE by 51 s (T143 step 4).",
  "'Whichever is first; one look' needs code that freezes the unit set when the rule first holds. Otherwise the block stays readable from n=17 to n=20, which allows two looks (T143 deviation 8).",
  "Two loops of do volume gave Claude n=20 and agy n=9. At this run's pace, a 2x effect is the smallest one an in-period A/B can see, and one loop cannot finish a new A/B.",
  "The seed and the code map, the run's two hub-side prompt levers, show no measurable effect on Claude's first edit (seed 1.15, map 1.39; both CIs include 1 and lean slower).",
  "Agents read modules and tests before editing even when the seed names them, so a prompt that points at code does not replace reading it (census 58.6% + 21%, 88/41 seed-named reads).",
  "Offline proxies tuned on development tasks keep failing on fresh ones: the evidence-pack went from 0.33 to 0.10 in loop 3 and simtask from +8 to -4 in loop 4. Fix the fresh set before tuning, as pack-select did, and expect a null.",
  "A test that needs one member's private files cannot run elsewhere. The census inputs live only on the hub owner's disk (T142), and K039/K152 limit what a job can ship.",
  "Shell variables in agent commands ($H/..., $F/...) defeat path classification unless the assignment is substituted (T142 audit: 5/5 misses)."
]

## Next

[
  "If any later run returns to this goal, do not test more hub-side prompt content (seed, map, pack) with live A/Bs on this volume. Evidence: Claude's final A/B is null at n=20 for both levers (T143). The census bounds what prompt additions can answer at 27/409 calls (T142, K134), and pack reorders answer 0-2 of 37 reads (T141).",
  "Close-out maintenance, landed as declared AMEND-2 and not as edits to AMEND: freeze a program's units at the first final_by=='count' event; stamp AMEND_COMMIT at git's 7-character width; label SRM opened/not settled as run-wide or count them per program; mask every block whose window has not ended by default. Evidence: T143 deviations 7-9 and What to change 1-4. These fix the instrument but do not move the goal.",
  "Census follow-ups: substitute simple NAME=value assignments into paths (test: H=.hamstercule; grep x $H/events.jsonl gives board), and keep stripped tool-call copies of the census logs in a board folder so any member can rerun T142's job.sh/compare.py over the 36 logs. Evidence: T142 audit 35/40, all misses $VAR; the end-to-end run was blocked by where the logs are stored.",
  "Levers that were never tested and would need their own pre-registered A/B with a mask from the first commit: warm or reused sessions, and narrower task text that names the files to change (T116 already makes blueprints name files). Evidence: reads are about module and test content the agent must open anyway (T142), so only fewer files per task, or context carried between tasks, could cut them. A single loop does not have the volume for this (T143: 2 loops for n=20)."
]

Continue: false

The goal (worker agents reach a correct first change sooner, with per-program before/after improvements attributable and no more tasks sent back) is not met. Of the levers built, the seed and the code map showed no measurable effect on Claude's first edit at the pre-registered final (T143). agy and codex have no estimate. The census shows that pre-edit reads go to module and test content that a hub prompt cannot carry (T142), and the pack reorder failed on fresh tasks (T141). Loop 5 would be the last, and one loop is too short for a new A/B to reach even Claude's n=16 (two loops were needed here). Offline proxies have twice failed to carry over to fresh tasks. The remaining items (AMEND-2 fixes, census $VAR expansion, log storage) improve the instruments, not the goal. So no direction has a real chance of moving the goal within the run, and it should stop with the null result reported as its answer.
