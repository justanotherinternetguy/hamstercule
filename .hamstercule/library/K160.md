# T143: Loop 4 ab-final, test

## Results

**What ran.** The test from the T128 blueprint, adapted from T120/files/run.sh and T124/files/run.sh. It ran as one heavy job on pve2-cpu (job J13b5e9d2f6e1, Python 3.12.3, 20 cores), with `ham compute run --heavy --output .hamstercule/board/T143/files/out --out . -- bash .hamstercule/board/T143/files/run.sh`. One small follow-up job (J467fe03ad07c, pve2-cpu, `files/run2.sh` → `files/frozen17.py`) checked the "whichever is first" clause. Inputs in `files/`:
- `repo.bundle`: `git bundle create … HEAD` at **e4ef1ce0** (= `ham/main`, T140 landed). The job cloned it, so git history was available.
- `ws/.hamstercule/`: a snapshot of this lease, taken after T143 opened. It holds events.jsonl (3001 lines, sha256 95de8ef0…), board/state.json, all board/T*.json (T143.json carries `loop {n:4, track:ab-final, stage:test}`), config.toml, team.json, state.json, record.md and ledger.md. `measure/baseline.jsonl` is not in this worktree's workspace, so I copied it from T124's snapshot (byte-identical to T120's). It affects only the replay-baseline section of `ham metrics`, not the A/B blocks.

Logs: `files/job.log` and `files/job2.log`. Outputs are in `files/out/`: `suite.txt`, `digests.txt`, `metrics.{0,1,2}.{txt,json}`, `metrics.nogit.txt`, `sha256sums.txt`, `ab_section.txt` (the A/B part of the metrics text), `analysis.{txt,json}` (from `files/analyze.py`) and `frozen17.{txt,json}`.

**Step 1: suite and digests**
- `python3 tests/run.py -j 16`: **exit 0**, `578 tests in 47s on 16 workers … OK`.
- `PREREG_DIGEST AMEND_DIGEST` = **`fa555fc75447 74bdf4b7a253`**. tests/test_metrics.py:304 pins `AMEND_DIGEST` at `74bdf4b7a253`, so the two match. CLASSIFIER 2, RULES_DIGEST 1ae79961fc0320d9.

**Step 2: determinism.** I ran `env -u HAM_ROOT PYTHONHASHSEED=s python3 -m hamstercule -C files/ws metrics` with s = 0, 1, 2, in text and `--json` form.
- Text: all 3 sha256 sums are 8914e818…; JSON: all 3 are 3cfd147d…. Each mode gives **1 distinct sum**, and every run exits 0 with empty stderr.
- `n/as` occurs **0** times across all six outputs. `masked until final` occurs **0** times in the text.

**Step 3: without .git** (`files/out/metrics.nogit.txt`)
```
  A/B pre-registered: PREREG fa555fc75447 (landed in 1f07d9d); primary: seed main effect on log first_edit_ms, ...
  A/B amended: AMEND 74bdf4b7a253 (landed in b7640a62); final_at: per program: n >= 16 settled units ...
```
With .git, git gives `b7640a6` (7 characters). The stamped `AMEND_COMMIT` is `b7640a62` (8 characters), so the git and no-git texts differ by that one character. Neither says `unknown`.

**Step 4: was anything printable before AMEND landed?**
- `git log -S'AMEND = {'` gives `b7640a6 1796167000 T135: …`. T135's `task_completed` is event 2785 (t=1796167051).
- I ran `metrics.agents()` on 42 prefixes: each one ends at a `task_completed` or `task_sent_back` event, from the PREREG window start (event 1787) up to and including event 2785.
- **Result: two prefixes do not read `n too small`. Both are Claude's seed first_edit_ms.**
  - At event 2775 (T130 landed, t=1796167000): ratio computable, on n=5 / off n=6.
  - At event 2785 (T135 landed): ratio computable, on n=5 / off n=7.
  - Every other per-program v2 first_edit_ms effect in every prefix reads `n too small`. The largest splits: claude map 4/6, agy seed 3/5, agy map 4/4.
- So, under the pre-mask code, Claude's pre-registered seed estimate could have been printed for **51 s**: from T130's landing to T135's. Because T130 was a Claude unit with seed on, Claude's seed-on side reached MIN_SIDE before the mask landed.
- T135 was submitted at t=1796166961 (event 2772), before T130 landed. So the AMEND text itself was fixed before any pre-registered estimate existed. Only the mask arrived late.
- I found no `ham metrics` run in those 51 s. But `agent_activity` only samples truncated recent commands, so this cannot be ruled out. The exploratory pooled block also had ratios at that prefix (n=21). That is already disclosed as exposure (ii).

**Step 5: per program at the snapshot.** The window ended at event 2999 (`task_open T143.do`). The text comes from `files/out/ab_section.txt`; the unmasked dicts from `analysis.txt` §C.

| | claude v2 | agy v2 |
|---|---|---|
| units per cell (on/on, on/off, off/on, off/off) | 5 / 5 / 3 / 7, unknown 0 | 1 / 2 / 4 / 2, unknown 0 |
| n | 20 | 9 |
| status line | `status: final by count (n=20; …)` | `status: final by window end (n=9; …)` |
| excluded | arms unknown 1, not handed in 1, **after window 0**, others 0 | attempt > 1 1, not handed in 1, **after window 0**, others 0 |
| SRM line | opened 6/7/7/9 p=0.91, units 5/5/3/7 p=0.69, not settled 0/0/0/0 p=n/a; no flag | opened 6/7/7/9 p=0.91, units 1/2/4/2 p=0.65, not settled 0/0/0/0 p=n/a; no flag |
| by difficulty | easy 1/1/1/2, medium 3/3/2/3, hard 1/1/0/2 | easy 1/1/1/2, medium 0/1/2/0, hard 0/0/1/0 |
| seed guardrail | on 0 of 10, off 1 of 10: ok | on 0 of 3, off 0 of 6: ok |
| map guardrail | on 0 of 8, off 1 of 12: ok | on 0 of 5, off 0 of 4: ok |
| **seed verdict (first edit)** | **not shown** | **n too small** |
| **map verdict (first edit)** | **not shown** | **n too small** |
| sensitivity periods | before 9, after 11 | before 9, after 0 |
| sensitivity verdicts | seed not shown, map not shown | n too small, n too small |

Claude's 10 effect lines. Each is a ratio on/off with its 90% CI and model-based p; the arms follow task-number bits.

| factor | metric | ratio (90% CI), p, n on/off | sensitivity (period × difficulty) |
|---|---|---|---|
| seed | **first_edit_ms (primary)** | **1.15 (0.68–1.90), p=0.660, 10/10** | 1.12 (0.64–1.88), p=0.737, 9/10 |
| seed | elapsed_ms | 1.09 (0.63–1.90), p=0.829 | 1.27 (0.77–2.14), p=0.484 |
| seed | calls | 0.91 (0.65–1.28), p=0.657 | 0.96 (0.73–1.25), p=0.803 |
| seed | before_read | 1.04 (0.70–1.55), p=0.877 | 1.02 (0.64–1.54), p=0.953 |
| seed | before_search | 1.07 (0.69–1.66), p=0.813 | 1.10 (0.65–1.78), p=0.784 |
| map | **first_edit_ms (secondary)** | **1.39 (0.85–2.30), p=0.279, 8/12** | 1.52 (0.89–2.51), p=0.189, 8/11 |
| map | elapsed_ms | 1.86 (1.08–3.12), p=0.066 | 1.73 (1.09–2.80), p=0.059 |
| map | calls | 1.09 (0.76–1.56), p=0.691 | 1.08 (0.80–1.42), p=0.662 |
| map | before_read | 1.02 (0.70–1.53), p=0.929 | 1.01 (0.63–1.57), p=0.968 |
| map | before_search | 1.10 (0.70–1.71), p=0.718 | 1.11 (0.65–1.80), p=0.719 |

In the sensitivity split, strata with only one side drop a unit from each factor, which leaves 9/10 and 8/11. Agy's 10 effect lines all read `n too small` (seed on 3 / off 5, map 4 / 4), and so does its sensitivity split. Agy has no units after 1667ea0.

Other checks:
- **T118 is out of the SRM counts.** A counterfactual removed T118's `task_superseded` event and reran `agents()`. That adds exactly +1 to seed_on/map_off in both `opened` (7 → 8) and `not settled` (0 → 1), for both programs (`analysis.txt` §D). The current counts therefore leave T118 out of both.
- **All v2 per-program blocks are unmasked in `compute()`.** `masked: False` for claude and agy, and the pooled block is unmasked too. Pooled exploratory block: n=29, seed 1.21 (0.81–1.76), map 1.11 (0.74–1.66), both not shown. Codex also has an empty v2 block (n=0, never started 3), `final by window end`.
- **"Whichever is first" read strictly** (`files/out/frozen17.txt`). Claude's count rule first held when T137 landed (event 2923, n=17, cells 4/4/3/6). The block kept adding T138, T139 and T140 until the window ended. On the 17 units frozen at that point:
  - seed first_edit_ms 1.39 (0.75–2.49), p=0.377: **not shown**;
  - map first_edit_ms 1.53 (0.83–2.85), p=0.252: **not shown**;
  - no SRM flag, guardrails ok.
  - The verdicts are the same as at n=20.
- **Heterogeneity between periods** (exploratory, `analysis.txt` §E; heterogeneity only, not the result). Claude after 1667ea0 alone (n=11):
  - seed 0.76 (0.38–1.44), map 0.81 (0.42–1.60), on 5 / off 5 each.
  - The before period (n=9) is under MIN_SIDE for both factors, so no within-period sign flip can be computed.
  - The pooled-over-periods ratios are above 1 and the after-period ratios are below 1. This suggests the before period runs the other way, which is heterogeneity.
  - The period is confounded with the node and the task mix. All 11 after-period units ran on claude-laptop-3dcff640, and most of them are metrics.py/census builds.

**Deviation table** (Willroth & Atherton form: type, reason, timing, impact or exposure). Rows 1–6 are AMEND 74bdf4b7a253 as landed. Rows 7–10 are what this test found.

| # | Type | Reason | Timing | Impact / exposure |
|---|---|---|---|---|
| 1 | sample size / stopping rule (AMEND) | the loop-3 test stage (T120) ended the PREREG window with every pre-registered verdict at n too small; MIN_SIDE not met, no estimate computed, no alpha spent; window extended once, on unit counts only | after the data were accessed, before any pre-registered estimate existed (T135 submitted t=1796166961) | new end rule: per program n>=16 with >=3 per cell, or the first task_open of the loop-4 ab-final test task; Claude closed by count, agy by window end |
| 2 | exposure (i) | the T120 report printed per-unit first-edit times of every window unit by cell | before AMEND | anyone reading T120 could form an informal estimate |
| 3 | exposure (ii) | ham metrics printed the effects of the exploratory pooled block, with status final (n=18) | before AMEND | pooled (not pre-registered) effects were visible |
| 4 | exposure (iii) | T124 saw those pooled numbers in its job output and masked them in what it handed in | before AMEND | one agent saw pooled effects |
| 5 | exposure (iv) | the loop-3 feedback and the loop-4 brainstorm decided the extension because n was too small, not on an effect | before AMEND | decision on counts only |
| 6 | exposure (v) | the latest-runs table of ham metrics prints per-run first-edit times and is not masked | throughout | per-run times stayed visible |
| 7 | **found: mask landed late** | Claude seed first_edit_ms reached MIN_SIDE (5/6) when T130 landed, 51 s before T135 (the mask) landed | t=1796167000 to 1796167051 | a pre-registered estimate was printable by pre-mask code for 51 s; no sampled run of ham metrics was seen, but this cannot be ruled out |
| 8 | **found: count rule not frozen** | AMEND says "whichever is first; one look", but `ab_block` keeps adding units after the count rule first holds | T137 landed (n=17) until T143 opened (n=20) | Claude's block was unmasked from T137 on, so a look at n=17 was possible before the reported n=20 final; both give seed and map `not shown` |
| 9 | **found: SRM opened is run-wide** | `opened` and `not settled` count every program's window items, not the block's own | all blocks | the per-program SRM p on `opened` (0.91) is a run-wide check, not per program |
| 10 | **found: stale nodes and members' machines** | worker nodes do not auto-update on landing (K047); `ham metrics` runs on members' machines leave no event | after T135 | whether pre-mask code printed interim estimates elsewhere **cannot be checked** |

## Verdict

**partly.** Every mechanical check in the success criterion passes:
- the suite exits 0 (578 tests);
- PREREG_DIGEST is fa555fc75447 and AMEND_DIGEST is 74bdf4b7a253, as pinned;
- claude prints `status: final by count` (n=20) and agy prints `status: final by window end` (n=9), with no `masked until final` left;
- T118 is in neither SRM count;
- `n/as` occurs 0 times;
- without .git the header shows `landed in 1f07d9d` and `landed in b7640a62`;
- the six outputs are byte-identical per mode.

**One criterion fails: step 4.** In the prefix up to AMEND's landing, Claude's v2 seed first_edit_ms effect is not `n too small`. It has had a computable ratio since T130 landed, 51 s before T135. The blueprint says the track does not work if any criterion fails, so this cannot be `works`. The exposure was short, and the AMEND text was submitted before the estimate existed, so it does not undo the close. It must still be disclosed as deviation 7.

The pre-registered results are:
- **Claude** (n=20, final by count, no SRM flag, guardrails ok): seed **not shown**, ratio 1.15 (90% CI 0.68–1.90); map **not shown**, 1.39 (0.85–2.30). The sensitivity split and the strict n=17 freeze give the same verdicts. `not shown` means the data do not show the effect. It does not mean there is no effect: the intervals are wide and include a 32% speed-up for the seed.
- **agy** (n=9, final by window end): seed and map **n too small**. No estimate exists.

## What to change

1. **Land the mask before the data can cross MIN_SIDE.** Next time, make the mask (or any blinding) a precondition of the build chain: post it alone, and hold other do tasks until it lands. Do not chain it with tasks that add units in parallel. Better, have `ham metrics` mask every block whose window has not ended, by default, so that a new pre-registration is blind from its first commit.
2. **Freeze the count rule's unit set.** `ab_block`/`agents()` should fix a program's units at the event where `final_by == 'count'` first holds, and exclude later items as `after final`. Otherwise "one look" means two possible looks, as at n=17 and n=20 here. Any fix must be declared as a further amendment. AMEND may not be edited.
3. **Make the AMEND_COMMIT stamp exactly what git prints** (`b7640a6`, 7 characters), or print git's value with the same width, so that git and no-git outputs are byte-identical.
4. **Count SRM `opened` and `not settled` per program**, or label them run-wide in the text.
5. **Do not extend this A/B again.** Agy closed at n=9 with no estimate, and further looks would be optional continuation (Johari et al., Dirty Dozen §5.6). If the run still wants an agy answer, it needs a new, separately pre-registered A/B with its own digest that only assigns agy-taken tasks, and a mask from the first commit.
6. **Keep:** the pinned digests, the deviation-table AMEND record, the window-end clause tied to a loop tag, the T118 exclusion and the determinism check. All of them worked as specified.
7. **Do not read the period split as a result.** The after-period ratios below 1 come from 11 units on one node and one kind of task. A next experiment that wants period × arm effects must pre-register them.
