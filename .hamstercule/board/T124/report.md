# Loop 4 `ab-final`: research (T124)

All counts below come from `ham metrics` and `metrics.units` run on a snapshot of this lease's `events.jsonl`, at 1667ea0 on pve2-cpu (job Je83c57c1ac50, `files/run.sh`, `files/analyze.py`). Output is in `files/out/analysis.txt`, `files/out/analysis.json`, `files/out/metrics.txt` and `files/job.log`. Sections that are inference are labelled **(inference)**.

## Short answer

Build the extension as **one declared amendment** that lands first in a chain of small `metrics.py` builds. Leave PREREG, CLASSIFIER 2 and the bit rule as they are.

1. **`AMEND` dict and `AMEND_DIGEST`, beside `PREREG`.** It states the new end rule: per program, n>=16 with >=3 in every cell, or the opening of the loop-4 `ab-final` test task, whichever comes first, with one look. It also states a sensitivity split at 1667ea0, and it **masks every interim effect and verdict** (pre-registered and pooled blocks) until status is final. The masking is urgent. `ham metrics` already prints interim effect estimates for the exploratory pooled block, and that block reads `status: final (n=18)`. Claude's seed factor is one seed-on unit away from printing a pre-registered estimate (two-sided n on/off = 4/5, MIN_SIDE = 5).
2. **Why one extension is honest here.** The T120 look could not reject anything: every pre-registered block read `n too small` because MIN_SIDE was not met, so that look spent no alpha. The extension depends only on unit counts per cell, never on outcome values. That is stricter than blinded sample-size re-estimation, which is the accepted no-penalty case (it uses the pooled variance; K132). The literature's warning, "extending the experiment" (Dirty Dozen §5.6) and continuous monitoring (Johari et al.), is about continuing *because of* what the outcome showed. The remaining risk is that some outcome information was already visible: T120 printed per-unit times, and the pooled block printed estimates. The amendment must disclose this in a deviation record (K131).
3. **Units needed.** Exact counts now: Claude 9 units (cells 2/2/1/4), agy 9 (1/2/4/2). The brainstorm's agy count of 10 is wrong: agy's T119 run is attempt 2 and is excluded. So agy also needs 1 seed_off/map_off unit. Remaining deficits: Claude +7 (>=1 seed_on/map_on, >=1 seed_on/map_off, >=2 seed_off/map_on); agy +7 (>=2 seed_on/map_on, >=1 seed_on/map_off, >=1 seed_off/map_off). Posters cannot choose numbers or programs inside a blueprint, so post do tasks in **contiguous blocks**: any 4 consecutive numbers cover all four cells once. Monte Carlo with 2 Claude nodes and 1 working agy node: Claude reaches final with P≈0.64-0.86 at 12-16 window do tasks. agy reaches final with P<0.25 even at 18. Plan for Claude to finish by count and agy by the test-stage clause, with about 13 units.
4. **The three T120 fixes** are each a few lines and are pinned below. In the job, the canceled T118 is the only thing in `not settled`, and `n/as` appears on 4 lines.

## Prior art

**What the run has (verified by reading the code and the events):**
- PREREG `fa555fc75447` landed in 1f07d9d (T109) and is pinned in `tests/test_metrics.py:289`. My job recomputed the digest and got `fa555fc75447`. With `.git` present, `prereg_commit()` gives `1f07d9d`. In a copy without `.git` it prints `landed in unknown` (job log, last line). PREREG's `final_at` reads "n >= 16 settled units with >= 3 in every cell, or the test stage, whichever is first; one look". The `status` line at `metrics.py:583` implements only the count clause. The text printed at `metrics.py:1024-1025` says "or at the loop-3 test stage".
- The bit rule is `board.issue` (`board.py:1386-1401`): seed is off when n&1, map is off when (n>>1)&1. So n≡0 gives seed_on/map_on, 1 gives seed_off/map_on, 2 gives seed_on/map_off, and 3 gives seed_off/map_off. All 19 window `task_open` arms in `events.jsonl` match this rule.
- The program is chosen by the hub, not the poster. `Hub.on_want` (`hub.py:1085-1166`) gives the oldest open task to whichever qualified node asks. The waits it applies are short (`spread_seconds` = 15) and depend on hardware, twins or a descriptor's `avoid_family`. `avoid_family` is set only for steward-made research tasks (`board.py:1350, 1428`). Blueprint tasks go through `board.proposed` (`board.py:815-819`), which does not pass it on. A blueprint's tasks are posted together when the blueprint settles (`loop.py:417-423`), so their numbers are consecutive, but the starting number is not known when the blueprint is written.
- Canceling goes through two events. `task_canceled` comes from `board.py:683` and `1033`. A supersede or split goes through `replace`, which sets item state `canceled` and logs `task_superseded` (`board.py:385-388`; split at 1161). T118 has only `task_superseded`. A fix that reads only `task_canceled` would miss it.
- `max_build` is 6 per track (`ws.py:62`), so at most 18 builds in loop 4 across 3 tracks.

**Earlier tasks and library entries:** T109/T110/T111 built the instrument. T120 tested it: everything passed except n (`partly`). K126 is the loop-3 feedback; its "Next" items 1-2 are this track. K102 is Dirty Dozen, which I re-read in full here and which agrees with K102. K103 says alternation is not randomization, so p is model-based. K100 supports difficulty as an analysis stratum. K101 says never to adjust on post-treatment covariates. K077 was the arms-shadowing bug, now fixed (T120 c). K118 and K090 do not apply here. New entries from this task: K130 (Johari et al.), K131 (Willroth & Atherton), K132 (Glimm & Läuter).

**Exact window state at this lease** (`files/out/analysis.txt` §1-2):

| program | seed_on/map_on (n≡0) | seed_on/map_off (≡2) | seed_off/map_on (≡1) | seed_off/map_off (≡3) | n | excluded |
|---|---|---|---|---|---|---|
| claude | T092, T116 | T106, T114 | T113 | T095, T107, T111, T119 (sent back) | 9 | arms unknown 1 (T084), not handed in 1 |
| agy | T108 | T102, T110 | T093, T101, T105, T109 | T103, T115 | 9 | attempt>1 1 (T119), not handed in 1 |
| codex | – | – | – | – | 0 | never started 2 |

- Deficits to n>=16 with >=3 per cell: Claude needs 1/1/2/0 by cell, 7 in total. agy needs 2/1/0/1, 7 in total. The brainstorm counted agy at 10 with seed_off/map_off 3. That double-counted T119, which `units()` excludes as `attempt > 1` because Claude's attempt 1 was sent back.
- Two-sided-strata n for the first-edit effect: Claude seed 4/5, map 3/6; agy seed 3/5, map 4/4. No pre-registered block has ever had an estimate.
- Every current unit's lease is earlier than the T119 landing (t=1796163266, commit 1667ea0). The 1667ea0 split therefore separates the old units exactly from the extension's units.
- Since 1667ea0 landed, leases by node: claude-laptop 4, CrippledJevil-fe6bf337 (claude) 1, agy-laptop 1, codex 1. The brainstorm reports that agy-laptop is not logged in, so CrippledJevil-59c78958 is the only agy node that can work. Over the window so far, 9 items gave a Claude unit and 9 gave an agy unit, out of 19 opened. That was with two agy nodes working.

## Approaches compared

### (a) How to extend the window

| Approach | Evidence | Cost here | How it fails |
|---|---|---|---|
| **A1. Wait without saying anything** (status stays "interim" until the count rule is met) | – | none | PREREG's own text ended the window at the loop-3 test stage, so a quiet extension is an unreported deviation (K131: editors rate unreported deviations as significantly negative, M=1.3/5). The rule also never ends for agy. |
| **A2. Edit PREREG's `final_at`** | – | 1 line | Changes the digest from fa555fc75447 and breaks the pin. Willroth & Atherton: "Once results are known, preregistrations should not be updated." |
| **A3. Separate `AMEND` record and digest beside PREREG, with interim effects masked** (recommended) | Willroth & Atherton's deviation table; blinded-SSR logic; Dirty Dozen §5.6 "decide only at the pre-defined time point" | ~40 lines and tests | Fails only if the amendment lands after someone acts on a peek. The mask closes that path from the moment it lands. |
| **A4. Switch to always-valid inference (mSPRT) and monitor continuously** | Johari et al.: valid at any stopping time; tuned mixing costs <5% power per order of magnitude of misspecification | new estimator | Changes PREREG's estimator and verdict rule, which is a bigger deviation than A3. The theory is asymptotic (Gaussian, or CLT for binary data). Their Sec. 6.1 says moderate α stops before the asymptotics hold, and here n is about 16. Not a fit. |
| **A5. Group-sequential correction** (Pocock or alpha spending across the T120 look and the final) | Lakens 2014: 2 uncorrected extra looks give 10.7% type I; Pocock α=.0221 per look restores 4.9% | small | Unneeded: the T120 look had probability 0 of rejecting, because no estimate is computed below MIN_SIDE. Splitting α would throw away power for nothing. |

**What the literature says about one extension decided without seeing effect estimates:**
- *Johari, Pekelis, Walsh (read through §6.1).* The failure they describe is users who "continuously monitor the p-values … in order to set the sample size of an experiment dynamically", that is, data-dependent stopping. Their numbers: "Type I error can easily increase fivefold" even at 10,000 samples. They do not discuss a rule that depends only on counts. **(Inference)** Such a rule is a stopping time that does not depend on the outcome values. Under the sharp null, which includes no effect on hand-in or settling, the randomization test given the final unit set is still valid, so no correction is needed.
- *Dirty Dozen §5.6 (read in full).* Their Example 2 is the warning case: extending an Xbox test beyond two weeks *because* no change was seen inflates type I, and "stopping early or extending the experiment are both very common mistakes". Their remedy is to decide "only at the pre-defined time point". The amendment follows this by fixing a new pre-defined point and printing nothing until then.
- *Blinded sample-size re-estimation (Glimm & Läuter, pp. 1-5 read).* If the change "depends on the data only via the total variance", type I error is controlled asymptotically. Small-sample borderline violations exist because the pooled variance correlates with the test statistic. Our rule uses unit counts per cell, which never touch the outcome values, so it is one step more blinded. **(Inference)** One residual channel remains: counts include `sent_back` outcomes, and hand-in could depend on the arm. The guardrail already reports this.
- *Sagarin et al. 2014 ("p-augmented"):* found only as an abstract. It argues that disclosed post-hoc augmentation is ethical. I could not read the full text or check its procedure.
- *Etsy WSDM 2019 (Ju, Hu, Henderson, Hong) and Etsy's "How Etsy Handles Peeking" post:* **not read**. The PDF host redirected off-site, the ACM PDF returned 403, and the blog returned 403. The search snippets say only that Etsy combines UI changes that discourage peeking with a sequential procedure (an imputed Girshick test). I make no claim about their content beyond that.
- *Willroth & Atherton (pp. 1-12 read).* Report every deviation in a table: No., Type (here: sample size), Reason, Timing (before data / after data accessed / after results known), Original wording, Deviation description, Reader impact. Report the preregistered analysis and the deviated one side by side. For big changes, file "a supplemental registration … including when during the research process these changes were implemented".

**Disclosed exposures, which the amendment must list:**
- (i) The T120 report printed per-unit first-edit times for every window unit, by cell. Anyone could have compared the cells informally.
- (ii) `ham metrics` prints the exploratory pooled block's effects once it passes MIN_SIDE. At this lease it does, and it reads `status: final (n=18)` because the count rule applies to the pooled cells.
- (iii) This task (T124) saw those pooled numbers in its own job output. I masked them in the handed-in `files/out/metrics.txt` (unmasked sha256 `09f33979…266f`; the effect lines and the two pooled verdict lines replaced). They are not in this report. The end rule recommended here is the one fixed in the task text before my job ran, and I did not change it.
- (iv) The decision to extend was made by the loop-3 feedback and the brainstorm. Their stated reason was `n too small`, not the size of an effect (K126 "Next").

### (b) Posting tasks so the cells fill

| Approach | Cost | How it fails |
|---|---|---|
| **B1. Post a contiguous block of 4k do tasks** (blueprint or by hand) | none | Who takes which task is random. Covers each cell k times whatever the offset. |
| **B2. Spacing by hand:** whoever posts one at a time sees the next number. If the next number would land in a cell nobody needs (≡3 once agy has its 1 seed_off/map_off unit), post a useful research or question task first, then the next queued do task. | needs a person or the orchestrator to post | Choosing *which content* goes to which cell would bias the comparison. Only the queue head may be posted, and the queue order is fixed before posting. |
| **B3. Steer programs with `avoid_family`** | needs `board.proposed` to pass it on, which is outside this track's scope | Soft: waits only 15 s. It also mixes program assignment with arm, although the analysis is per program anyway. |
| **B4. Volume only** | – | This is how Claude ended at 1/1/1/3 at T120. |

**Monte Carlo** (`analyze.py` §3; 20,000 draws, random start mod 4, each task taken by agy with probability p_agy and settled as a first attempt with probability p_unit). Values are P(final by count): Claude / agy / both.

| window do tasks k | p_agy 0.25, p_unit 0.9 | p_agy 0.33, p_unit 0.9 | p_agy 0.33, p_unit 1.0 | p_agy 0.5, p_unit 0.9 |
|---|---|---|---|---|
| 8 | 0.17 / 0.00 / 0.00 | 0.08 / 0.00 / 0.00 | 0.16 / 0.00 / 0.00 | 0.01 / 0.01 / 0.00 |
| 12 | 0.65 / 0.01 / 0.00 | 0.48 / 0.03 / 0.00 | 0.64 / 0.04 / 0.00 | 0.17 / 0.17 / 0.00 |
| 16 | 0.87 / 0.03 / 0.02 | 0.77 / 0.10 / 0.05 | 0.86 / 0.16 / 0.12 | 0.43 / 0.42 / 0.11 |
| 18 | 0.91 / 0.05 / 0.04 | 0.83 / 0.16 / 0.11 | 0.91 / 0.23 / 0.20 | 0.54 / 0.54 / 0.24 |
| 24 | 0.98 / 0.16 / 0.15 | 0.95 / 0.38 / 0.36 | 0.98 / 0.49 / 0.48 | 0.78 / 0.79 / 0.61 |

**(Inference)** With one agy node beside two Claude nodes, p_agy is about 0.25-0.33. Loop 4 can put at most about 18 builds into the window. Claude probably closes by count. agy closes by the test-stage clause with about 9 + 16·0.33·0.9 ≈ 13-14 units. That final is still valid: the original PREREG also allowed a small-n final at the test stage. To maximise units:
- The `ab-final` blueprint should post its **6 builds** (the `max_build` limit) as do tasks, **chained** with `after: [previous]`. The chain makes the masking amendment land before any other build runs `ham metrics`. It also keeps the `metrics.py` edits from conflicting, and it stretches this track so that its test stage opens after the other tracks' builds have settled.
- Other tracks' do builds count too. Recommend in the loop's shared notes that they come in multiples of 4.

### (c) The three T120 fixes

| Fix | Where | Evidence it is needed |
|---|---|---|
| Canceled items out of SRM | `agents()` `opened_items` loop (`metrics.py:~142-153`): skip items in `{e['task'] for e in ev if e['event'] in ('task_canceled','task_superseded')}` (or item state `canceled` from `board/state.json`). Not-settled then follows automatically. Keep `task_failed` items in: they are real attrition. | Job: opened 3/5/5/6 becomes 3/4/5/6; not settled 0/1/0/0 becomes 0/0/0/0. T118 (superseded, never ran) was the only not-settled item. |
| `n/a` not `n/as` | `agent_lines.line()` (`metrics.py:992-993`): use `sec_s` for the four `sec(...)s`. `baseline_lines` before/after line (`metrics.py:1150`): `sign(d, sec)` + `s` and two `sec(...)s`. Add a local `sec_s` there and a signed variant that returns `n/a` with no unit. | `files/out/metrics.txt` lines 24, 26, 28, 134 contain `n/as`. |
| PREREG commit without `.git` | Add `PREREG_COMMIT = "1f07d9d"`. `prereg_commit()` returns git's answer when it is not `unknown`, else the constant. Test: the constant is 7 hex digits; when the test runs in a git checkout, the two agree (skip otherwise). Stamp `AMEND_COMMIT` in a *later* chained build, because a commit cannot contain its own hash. | Job: `(landed in unknown)` without `.git`, `1f07d9d` with it. |

The **frozen-fixture test** pins `PREREG_DIGEST == "fa555fc75447"` (already at :289; keep it) and `AMEND_DIGEST` (new). It also pins the estimator on an inline 20-unit fixture: 5 per cell, easy/medium/hard, first edit = base·0.7 if seed on·1.1 if map on·(1+0.13·((k·7) mod 5)). The exact fixture is `files/out/fixture.json`, generated by `analyze.py` §6. Through `metrics.ab_block` at 1667ea0 it gives seed ratio 0.7, CI [0.6208, 0.7892], p 0.0004, `success`; map ratio 1.1, CI [0.9188, 1.3169], p 0.3818, `not shown`; status `final`. The builder should paste the fixture inline (scope allows only `tests/test_metrics.py`) and assert these numbers exactly.

### (d) The verdicts

These cannot be produced now, and they must not be estimated before final. Procedure at the test stage:
1. Reuse T120's `files/run.sh` and `check.py`.
2. Stage `events.jsonl`, `board/state.json`, `board/T*.json`, the config files and `measure/baseline.jsonl` into `files/ws/`.
3. Make a `git bundle create … HEAD` and run on the cluster through a clone, so that `prereg_commit()` resolves.
4. Report the masked-then-unmasked blocks per program, plus the sensitivity split.

**(Inference)** Power is very low. The six Claude first edits in T120 have a log-SD of about 1.0 pooled over arms. With 8 units a side, a 90% CI upper end below 1 needs a ratio of about 0.5 or less. `not shown` is the likely verdict and must not be read as "no effect".

## Recommendation

Build the `ab-final` track as **six chained do tasks** (each `after` the previous), all scoped to `hamstercule/metrics.py` and `tests/test_metrics.py`:

1. **Amendment and mask (first, before anything else runs `ham metrics`).** Add `AMEND = {...}` and `AMEND_DIGEST = sha256(json.dumps(AMEND, sort_keys=True))[:12]` right after `PREREG_DIGEST`, leaving PREREG byte-identical. Fields, following Willroth & Atherton:
   - `amends: "fa555fc75447"`
   - `type: "sample size / stopping rule"`
   - `reason`: the loop-3 test stage (T120) ended the window with every pre-registered verdict at `n too small`; MIN_SIDE was unmet, so no estimate could be computed and no alpha was spent.
   - `timing`: after the data were accessed, before any pre-registered estimate existed. Disclose exposures (i)-(iv) from this report.
   - `final_at`: per program, n >= 16 settled units with >= 3 in every cell, or the first task_open of the loop-4 ab-final test task, whichever is first; one look.
   - `window_end`: do items whose first task_open precedes that event. Units still pending at the snapshot are excluded as `pending`.
   - `masked`: while a block is interim, its effects, ratios, CIs, p and verdicts are not printed, for the pre-registered and the pooled blocks.
   - `sensitivity`: the primary and secondary effects again with strata period × difficulty, period = item's first lease before or after t 1796163266 (T119 / 1667ea0 landed). Reported beside the primary result and never replacing it.
   - `unchanged`: PREREG, CLASSIFIER 2, RULES_DIGEST, the bit rule, MIN_SIDE, the estimator and the verdict rule.

   The prototype wording in `analyze.py` §5 has digest `7f2f0cb4e530`, for reference only. In code:
   - `ab_block` takes a `masked` flag. `agent_lines.block` prints `masked until final (AMEND <digest>)` in place of `effect_line` and the verdicts.
   - The status text names the amended rule rather than "loop-3 test stage". The pooled block's status reads `exploratory`, never `final`.
   - `window_end_t(ws, ev)` reads the descriptor `loop == {"n": 4, "track": "ab-final", "stage": "test"}`. Once that task is open, status is final for every pre-registered block.
   - The header line adds `amended: AMEND <digest> (landed in <git or AMEND_COMMIT>)`.
   - The JSON keeps all numbers (`--json` is the analyst's file) but carries `masked: true`. **(Inference)** If the JSON should be masked too, mask it in the same build.

   Tests: AMEND_DIGEST is pinned; an interim block prints no `ratio`; a block with the ab-final test task open is `final`; PREREG_DIGEST is still fa555fc75447.
2. **SRM without canceled or superseded items**, with a test where a superseded item drops out of `opened` and `not settled`.
3. **`n/a` formatting**, with a test asserting `"n/as" not in text(...)` for a program with no first edits.
4. **`PREREG_COMMIT` fallback and `AMEND_COMMIT` stamp** (the hash of build 1's landing, from its `task_completed` event), with tests.
5. **Sensitivity split block** (masked until final). Reuse `ab_block(us, strata_of=lambda r: f"{period(r)}/{r['difficulty']}")`, labelled `sensitivity (AMEND)`.
6. **Frozen-fixture estimator pin**: the 20-unit fixture and exact numbers above, plus the PREREG/AMEND digests.

Then, outside this track's scope but needed for (b): the orchestrator or a member posts any extra useful do tasks one at a time, following B2, until both programs meet their cells or the ab-final test opens.

**What to measure at the test stage** (pass/fail):
- (1) The full suite passes, and PREREG_DIGEST is still fa555fc75447.
- (2) `git log -S'AMEND = {'` shows a commit earlier than the first window unit that settled after the amendment. **(Inference)** The amendment's timing cannot be checked against who ran `ham metrics` locally; state that.
- (3) Per program: units per cell, n, and which clause made it final. Claude is expected to be final by count. agy by window end.
- (4) Opened and not-settled SRM computed without T118.
- (5) The pre-registered seed and map verdicts per program on log first edit, with the secondaries, guardrail and SRM, then the sensitivity split. Any sign flip between periods is reported as heterogeneity, not as the result.
- (6) Byte-identical reruns over PYTHONHASHSEED 0/1/2, as in T120 (b).
- (7) A deviation table in the test report, listing the amendment and exposures (i)-(iv).

## Sources

- Johari, Pekelis, Walsh, "Always Valid Inference: Bringing Sequential Analysis to A/B Testing", https://arxiv.org/abs/1512.04922. Read through §6.1 via https://ar5iv.arxiv.org/html/1512.04922 by a subagent. §6.2-8 and the appendices were not read. `ham search --arxiv` and `ham fetch arxiv:` both failed with "arXiv answered HTTP 403". Shared as K130.
- Dmitriev, Gupta, Kim, Vaz, "A Dirty Dozen" (KDD 2017), https://www.microsoft.com/en-us/research/uploads/prod/2020/08/2017-08-KDDMetricInterpretationPitfalls.pdf. **Read in full** (pp. 1-10). Already in the library as K102.
- Willroth & Atherton, "Best Laid Plans: A Guide to Reporting Preregistration Deviations" (AMPPS 2024), https://uopsych.github.io/psy611/readings/willroth_atherton_2024.pdf. Read pp. 1-12 of 14 (body, Tables 1-3, the update-vs-deviate section). Shared as K131.
- Glimm & Läuter, "Some Notes on Blinded Sample Size Re-Estimation", https://arxiv.org/pdf/1301.4167. Read pp. 1-5 (introduction and §2 scenario). The remedies in §3-5 were not read. Shared as K132.
- Lakens, "Data peeking without p-hacking" (2014), https://daniellakens.blogspot.com/2014/06/data-peeking-without-p-hacking.html. Read in full by a subagent. Gives the 10.7% / 4.9% numbers.
- Sagarin, Ambler, Lee, "An Ethical Approach to Peeking at Data" (2014), https://www.psychologicalscience.org/journals/perspectives/1745691614528214/. **Search summary only.**
- Ju, Hu, Henderson, Hong, "A Sequential Test for Selecting the Better Variant" (WSDM 2019), https://dsml.etsy.com/s/2019_wsdm_phyllis.pdf and https://nianqiaoju.github.io/publications/2019etsy/. **Not read** (redirect off-host; ACM PDF 403). Citation only.
- Etsy Code as Craft, "How Etsy Handles Peeking in A/B Testing", via https://hacklines.com/en/editions/55106/click. **Not read** (403). Search snippet only.
- Run material, read: `hamstercule/metrics.py`, `board.py` (issue, proposed, replace), `hub.py` (on_want, eligible), `loop.py` (loops), `tests/test_metrics.py`; `.hamstercule/board/T120/report.md` and `files/run.sh`; `.hamstercule/loops/L003/feedback.md`; library K077, K100-K103, K126; `events.jsonl`.
- `rsrc` is not installed here, so no X, HN, Reddit or YouTube posts were read.

Files: `files/run.sh` (job driver), `files/analyze.py` (analysis), `files/ws/` (workspace snapshot), `files/repo.bundle` (1667ea0), `files/out/analysis.{txt,json}`, `files/out/fixture.json`, `files/out/metrics.txt` (pooled interim estimates masked, see (a) exposures), `files/job.log`.
