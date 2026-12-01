# T097: loop 3 live-ab research

I changed no code. My evidence is the run's own data, read at the T097 lease (events.jsonl, 1877 lines, last line t=1796155312). I ran one analysis script on the cluster (`ham compute run`, job J7bf1cefaa8c5 on pve2-gpu, Python 3.12, from this worktree at 53bc0b3): `.hamstercule/board/T097/files/analysis.py`. Its output is `.hamstercule/board/T097/files/analysis_out.txt`. Its inputs are in `files/in/`: a copy of the live workspace (events, config, board descriptors and state) and T080's v2 replay without traces. `files/landed_diff.txt` is `git diff --shortstat main_at..landed` for each landed item. I made it on the laptop with git (a read). The script is seeded, so a second run gives the same output.

## Short answer

Build one estimator into `metrics.py`, pre-registered before the window's data is read:

- **Unit:** the first settled attempt of each `do` item. Units are counted per program and per classifier version. Settled means landed or sent back.
- **Primary metric:** first edit, analysed as log(ms).
- **Estimator:** each factor's main effect is the difficulty-stratified difference in means (on minus off). Each factor pools the 2 cells of the other.
- **Report:** the ratio of the two sides, with a two-sided randomization p and a 90% interval. Both come from exact relabellings within strata, and the interval comes from inverting the test.
- **Guardrail:** sent-back counts on each side, with no test.
- **Before/after:** a second, historical comparison against the frozen v2 replay. Keep only the `do` logs of that replay, and label the comparison as confounded with time.

The fixes that have to land first:

- K077 is real. On the live log, a T092.do run reads `map: unknown` instead of `on`.
- The baseline mixes task kinds. Its Claude calls median of 33.5 becomes 41.5 with `do` only, and its elapsed median of 266 s becomes 430 s.
- `ended` runs that never started enter the denominators.
- Codex and agy have no live runs, and the report shows no line for them.

What the numbers can show by the test stage: little. On the run's own history, difficulty explains about half of the variance in log first edit (Spearman +0.70), which supports the stratum. Even with it, a simulation at n=16 detects a halving of first edit only 56–62% of the time and a one-third cut only 30–32% of the time. At n=24 the figures are 79–84% and about 42%. An A/A check on the frozen baseline with the same task-number bits gives 90% intervals of 0.24–2.37 and 0.31–6.02 at n=12. The success criteria below are therefore written as estimation with a pre-stated "not shown" outcome, not as a promise of significance.

The arms follow the task-number bits, which is alternation by posting order and not randomization. So the p-values and intervals are model-based, and balance and A/A lines must sit beside them. A seeded hash assignment would fix this, but it means changing board.py, which this track's scope does not allow, so I propose it for loop 4.

## Prior art

**What the run has (read in the repo and the workspace):**

- **Arms.** `board.issue` (board.py:1213-1229) assigns arms by the task number's low bits: bit 0 hides the seed, bit 1 hides the code map. It emits `task_open` with `arms` for `do` tasks only (f42b17f, K076). The arms are the same on every attempt of an item. So far: T092.do seed+map (hard), T093.do map only (easy), T095.do neither (medium).
- **K077, checked on the live log.** `hub.py:1156` emits `leased` without `arms`, and `metrics.py:88-89` appends it to `opened`. My job appended a finished T092.do run after the real `leased` at line 1793:
  - Landed code gives `{'seed': 'on', 'map': 'unknown'}`, with the seed taken from `seed_scored` only.
  - With arms-less `leased` ignored, it gives `{'seed': 'on', 'map': 'on'}`.

  The test fixture `Arms.run_` (tests/test_metrics.py:162) emits no `leased`, which is why the test suite missed this.
- **K060.** The seed arm cannot be recovered after a task ends, except from `seed_scored`, which exists for landed tasks only. So the arm must come from `task_open`.
- **K079.** `stream replay` lines carry `uuid4` run ids (stream.py:944), so replays differ. `replay()` is not in `_rules_digest` (stream.py:890-911), so a deterministic id there does not change `RULES_DIGEST` and needs no re-pin (K061).
- **Loop 2 (T080, K078).** The frozen v2 replay of 61 logs gives a Claude median first edit of 116183 ms over 22 logs. Loop 2 feedback (K091) lists live measurement as its first next step. It also lists the empty `after - before:` header (T080 h) and asks for a definition of denominators from landed work.
- **T090 part (4).** It found 0 `do` tasks with arms at test time. Its `files/track_test.py` part (4) is the check to run again.
- **Library papers.** K022 (Gloaguen 2602.11988), K024 (Khatri 2607.27250), K023/K029 (Agent Retrieval Bench), K064 (Rivet). The ledger is empty: no entry has passed verification.

**What the live data is today (analysis part 1):**

| run | kind | program | ended | calls | first edit s | elapsed s | outcome |
|---|---|---|---|---:|---:|---:|---|
| T084.do | do | claude | yes | 32 | 83 | 382 | landed |
| T092.do | do | claude | **no** (running) | 37 | 226 | 1145+ | not handed in |
| T091.do | research | claude | yes | 68 | – | 1290 | landed |
| T094.do | feedback | agy | yes, `ERROR` | **0** | – | 3.5 | not handed in |
| T094.do | feedback | codex | yes, `failed` | **0** | – | 3.5 | not handed in |
| T094.do | feedback | claude | yes | 15 | – | 236 | landed |
| T096.do | brainstorm | claude | yes | 19 | – | 199 | landed |

- T084 was opened before f42b17f, so it has no `task_open` arms. Its seed arm comes from `seed_scored` (on), and its map arm is unknown.
- No A/B cell has a settled task yet.
- The two runs with 0 calls are accounts that were out of usage. They are `ended`, so today they would enter a `do` cell's `ended` denominators and elapsed medians, with an elapsed time of 3.5 s each.

**The frozen baseline, split by the descriptor's kind (part 2).** Of the 22 Claude logs, 6 are not `do`: T001 intake, T014/T016/T030 steer, T032 research and T033 triage.

| Claude baseline | first edit median | calls median | elapsed median | reads before edit |
|---|---:|---:|---:|---:|
| all 22 logs (what `metrics.baseline` reads today) | 116183 ms (n=15) | 33.5 | 266 s | 10 |
| 16 `do` logs | 116183 ms (n=15) | **41.5** | **430 s** | 10 |

Today's report says "calls -1.5 (32 vs 33.5)" for T084. Against the `do`-only baseline the gap is -9.5. The first-edit median is unchanged only because every non-`do` log has a null first edit. Codex and agy have no first edit or elapsed time in the replay (T080: their logs have no timestamps), so their per-program "before" can come only from the in-period control cell.

**Task size against outcome (part 3).** Unit: Claude `do` items, first log of each, with T084 live added.

| outcome ~ size | difficulty label | scope length | landed diff lines |
|---|---|---|---|
| first edit | ρ +0.70, p=0.020 (n=11) | +0.08, p=0.86 (n=9) | +0.69, p=0.013 (n=13) |
| elapsed | +0.76, p=0.005 (n=12) | +0.14 (n=10) | +0.74, p=0.006 (n=14) |
| calls | +0.70, p=0.015 (n=12) | +0.33 (n=10) | +0.72, p=0.005 (n=14) |

First edit by difficulty:
- easy: 49 s median (n=3)
- medium: 134 s (n=5)
- hard: 194 s (n=3)

The SD of log first edit is 0.84. Within difficulty strata it is 0.62, so the strata remove 46% of the variance. Scope length carries no signal and should not be used.

## Approaches compared

The power figures come from part 4 of the analysis:
- Draws come from the 13 Claude first edits, with a multiplicative seed effect and small run noise added.
- There were 400 experiments per cell and 300 permutations per test.
- Alpha is 0.10, two-sided.
- Each cell gives power with bits-like random assignment, then with blocked assignment.

| n | effect | median permutation (metrics today) | stratified mean-of-log permutation |
|---:|---|---|---|
| 12 | none (size) | 0.10 / 0.06 | 0.09 / 0.10 |
| 12 | ×0.5 | 0.37 / 0.34 | 0.47 / 0.57 |
| 16 | ×0.67 | 0.25 / 0.19 | 0.32 / 0.30 |
| 16 | ×0.5 | 0.42 / 0.43 | 0.56 / 0.62 |
| 24 | ×0.67 | 0.29 / 0.27 | 0.42 / 0.43 |
| 24 | ×0.5 | 0.62 / 0.64 | 0.79 / 0.84 |

Both tests hold their size near 0.10.

**A. Fix K077 and keep `ab_block` as it is.** This means an unstratified two-sided permutation test of the difference in medians, shown when each side has 5 runs.
- Cost: one line in metrics.py and a `leased` event in the fixture.
- Fails because:
  - Its unit is every `ended` run, so runs that never started, later attempts and runs still pending all count.
  - It cannot use the size signal, which loses 10–17 points of power in the table above.
  - Its baseline comparison mixes task kinds.
  - It has no pre-registration, no balance check and no "not compared" line.
- It is necessary but not enough.

**B. A pre-registered, difficulty-stratified randomization analysis on first settled attempts (recommended).**
- **Evidence.** Stratified permutation is what Gloaguen et al. use on steps and cost (2602.11988, Table 6). Khatri (2607.27250, §3.6) permutes within task and reports a task-clustered bootstrap. On this run's data, the difficulty stratum removes 46% of the variance and adds 10–17 points of power at the same size.
- **Cost here.** About 120 lines in metrics.py and the stdlib only. The prototype `effect()` in `files/analysis.py` (part 6) covers relabelling, the estimate and the interval. It runs in milliseconds at these sizes, because exact enumeration needs at most 20000 relabellings.
- **Fails when:**
  - A stratum has only one side. That stratum then drops out, and the report must say so.
  - The task-number bits are not as-if random with respect to size. The A/A line and the balance line show this but cannot fix it.
  - n stays small. The interval is then wide, and the honest result is "not shown".

**C. Covariate adjustment (CUPED or regression) on landed diff lines.**
- Diff lines track outcome as well as difficulty does (ρ +0.69).
- Fails because diff lines are post-treatment: the arm can change how much an agent writes. CUPED's authors say "never use covariates that could be affected by the treatment" (Deng et al. 2013, with an example where such a covariate reverses the sign of an effect). Diff lines also do not exist for sent-back tasks, so adjusting on them drops exactly the guardrail cases. Keep them as a printed descriptive column only.
- Adjusting on the pre-treatment difficulty label is the alternative to B's strata. Zhang (2401.11352) shows that stratifying on a factor and the best adjustment for it are equivalent asymptotically, and that adjusting again for the same factor gains nothing.
- At n=12–24, a regression with the interactions that Zhang et al. (2606.18750) and Cytrynbaum (2302.03687) recommend has about as many parameters as units. Their guidance comes from n≥200, and none of these papers covers n≈20. That inference is mine. So strata it is.

**D. A hierarchical or Bayesian model, such as a mixed model with program and task effects.**
- At n=12–24 with one program, the prior decides the answer.
- It would need numpy or scipy, which metrics.py does not use, and it is harder to pre-register in a form a reader can check.
- Not worth it in this loop.

**E. Paired shadow runs.** Re-run a sample of landed tasks at their base commit with the opposite arm, never landing the copy.
- This is the design the literature uses: Khatri and Gloaguen pair by task. It removes the between-task variance, which is most of the 0.84.
- Costs:
  - Hub and board changes, which are outside this track's scope (metrics.py, stream.py, tests).
  - About twice the Claude usage, at a time when usage is the run's throughput limit (loop 2 lesson).
  - A replayed task is not a fresh first contact with the code.
- Recommended for loop 4 only if B's intervals come back spanning 1. Not for this loop.

**Assignment.** The task-number bits are a systematic assignment, not a random one.
- Consecutive numbers cycle through the four cells in posting order. Reynolds (JSM 2019) shows that alternation and grouping by order give no basis for a randomization test: a trend in the units collapses the reference distribution. So B's p and interval are **model-based**. They assume the bits are as-if random with respect to task size, and the report must label them that way.
- The balance line and the A/A line are the checks on that assumption. The historical bits split 8/4 on both factors at n=12, with hard tasks 3/0 on the map bit (part 6). This loop's build tasks are posted track by track, so a track's first and often largest task can share a bit class.
- In the simulation, blocked assignment within difficulty helps only a little in power, for example 0.62 against 0.56 at n=16 for a halving. What it would really buy is a design-based test.
- Changing `board.issue` is out of this track's scope, and changing it mid-window would split the sample. So keep the bits for loop 3.
- For loop 4, if the run keeps measuring, I propose a deterministic pseudo-random assignment: `sha256(run_salt + item_id)`, in shuffled blocks of 4 within each difficulty level, logged on `task_open`. It stays reproducible from ids but no longer follows posting order.

## Recommendation

**Pre-register first.** Land a `PREREG` constant in `metrics.py`, and render it in the A/B header with the commit it landed in. It must land before the test stage reads data. This loop's own build tasks are part of the sample, so the treatment and the analysis must not change during the window.

```
PREREG = {
  "window": "do tasks whose first task_open carries arms, from T092 (t=1796153477) to the loop-3 test stage",
  "unit": "first settled attempt of each do item (landed or sent back), per program and classifier version",
  "exclude": ["kind != do", "classifier v != CLASSIFIER", "calls == 0 (never started)", "not handed in",
              "pending", "attempt > 1", "arms unknown"],          # each counted and printed, never silently dropped
  "primary": "seed main effect on log first_edit_ms, difficulty-stratified, two-sided, alpha 0.10",
  "secondary": ["map main effect on log first_edit_ms", "both factors on log elapsed_ms, log1p calls,
                log1p before_edit.read, log1p before_edit.search"],
  "strata": "descriptor difficulty (easy/medium/hard/unlabelled)",
  "final_at": "n >= 16 settled units with >= 3 in every cell, or the test stage, whichever is first; one look",
  "success": "ratio on/off <= 0.80 and the 90% interval's upper end < 1.00",
  "harm": "the 90% interval's lower end > 1.00 on the primary metric",
  "guardrail": "sent back (on side) - sent back (off side) <= 1 task, and the on side's rate <= 25%",
  "otherwise": "'not shown': report the estimate and interval, and claim no effect",
}
```

The map gets no success claim beyond the same rule. Gloaguen (K022) and Khatri (K024) both found that general context files do not cut exploration, so a null map effect is the expected result and not a failure.

**Changes in `hamstercule/metrics.py`:**

1. **K077.** In `agents()`, append to `opened` only `task_open` events, or `leased` events whose `arms` is a dict. An arms-less `task_open` still resets the arms to unknown. In `tests/test_metrics.py`, add a `leased` event without arms to `Arms.run_` after `task_open`, and assert that the arms survive it. Today that assertion fails, and the fix makes it pass.
2. **Attempt and stratum on each run.** Set `r["attempt"]` to the number of `task_open` events of its task at or before the run's first measure. Set `r["difficulty"]` to `board.descriptor(...).get("difficulty") or "unlabelled"`. Set `r["started"]` to `calls > 0`.
3. **`units(runs, program, v)`.** Apply PREREG's exclusions and return `(units, Counter of exclusions by reason)`. Within one item, take the run whose outcome is landed or sent back. Print the exclusions on one line under the A/B block, for example `excluded: never started 2, pending 1, attempt>1 0, arms unknown 0`.
4. **`effect(y, on, strata)`.** Port it from `files/analysis.py` part 6:
   - The estimate is the stratified difference in means, weighted by stratum size and using strata that have both sides.
   - p comes from exact enumeration when there are at most 20000 relabellings, and otherwise from 10000 draws of `random.Random(0)`.
   - The 90% interval comes from inverting the test over a fixed grid of shifts with a 0.02 log step.

   Give the ratio `exp(est)` with its interval, the n on each side, and the strata dropped for lacking a side. It replaces `side`, `permutation_p` and the `delta` dict in `ab_block`. Keep `MIN_SIDE`, but apply it to units.
5. **Report lines in `ab_block` and `agent_lines`, per program and version:**
   - `PREREG` and its commit.
   - `interim` or `final`.
   - The cell counts, with a difficulty × cell table.
   - A sample-ratio line. It shows the opened `do` items per cell, the settled units per cell, and the units still not settled per cell (attrition by arm), each against equal shares. Use an exact multinomial p (stdlib: enumerate the compositions), because chi-square is unreliable at these counts.
     - Flag it when p < 0.05, or when a cell has 0 units once n ≥ 8.
     - The SRM guidance (Microsoft ExP; Dmitriev et al. 2017) is not to trust effects while an SRM is undiagnosed.
     - Runs that never started (0 calls: an account out of usage before any call) are excluded as runs, not as items. The item is re-leased, and its unit is the run that handed in. So they cannot be caused by the arm.
   - For each factor and metric: `ratio x.xx (90% CI a–b), p=… (model-based: the arms follow task-number bits), on n / off n`.
   - The sent-back count and rate on each side, with the guardrail verdict.
6. **`baseline()` and `before_after()`:**
   - Keep only rows whose log's item has a descriptor of kind `do`, and print `baseline: N do logs (M other kinds skipped: steer 3, ...)`.
   - Add medians by difficulty.
   - Compare live units with the baseline using the same `effect()`, with strata = difficulty and "on" = live. Do it twice: once for the in-period control cell (seed off, map off) and once for all units. Label both "historical, confounded with time".
   - Loop over the union of live and baseline programs. A program with no live units prints `<prog>: no live runs: not compared`. When there are no live runs at all, print `no live runs: not compared` instead of a bare `after - before:` header (T080 h).
   - Rework stays beside loop 1's 14–16%, but count it on units, not on `ended` runs.
7. **A/A line.** Apply the same bit rule to the baseline's `do` items and print the ratio and interval for each factor, labelled `A/A (no treatment ran)`. Today they are seed 0.82 (0.24–2.37) and map 1.26 (0.31–6.02). If an interval excludes 1, the bits track size, and the effect lines must say so.
8. **Determinism.** Sort units by item id. Seed every RNG with a constant. Test that `json.dumps(agents(...), sort_keys=True)` is identical twice (part 5 shows that it is today) and identical under a shuffled `PYTHONHASHSEED`.

**Change in `hamstercule/stream.py`.** In `replay()`, overwrite `said["run"]` with `hashlib.sha256(data).hexdigest()[:12]` (K079). Two replays are then byte-identical. Leave the classifier alone. CLASSIFIER stays 2 and RULES_DIGEST stays `1ae79961fc0320d9` for the window. Loop 2's label fixes go only into an offline replay version. Test: replay the same log twice and compare the bytes, and assert that `RULES_DIGEST` is unchanged in `tests/test_stream.py`.

**Tests in `tests/test_metrics.py`:**
- the K077 fixture;
- a unit that never started (calls 0) is excluded and counted;
- attempt 2 is excluded;
- a pending run is excluded;
- the stratified effect on a fixture with a known ×0.5 shift recovers its ratio within the interval;
- a stratum with one side is dropped and reported;
- the baseline drops steer and research logs;
- `no live runs: not compared` appears;
- the output is deterministic.

**What to measure at the test stage:**

- **Instrument:**
  - Every `do` task opened after the K077 fix has known arms: 0 unknown.
  - T090 part (4) passes: the prompt's "Where to start" section and AGENTS.md's code map match `arms`.
  - The balance p.
  - The A/A intervals include 1.
- **Answer:** for Claude v2, the seed and map ratios with 90% intervals on first edit, elapsed time, calls and reads/searches before the first edit, plus sent-back counts per side. Then the before/after against the `do`-only baseline, for the control cell and for all units. Codex and agy will most likely print "n too small" or "no live runs: not compared". That outcome is expected, and the report must not hide it.
- **What I expect it to show (inference, not a result):**
  - About 10–16 settled Claude units: this loop's builds plus T092, T093 and T095.
  - Intervals about 0.3–3× wide.
  - "Not shown" for the map, unless the effect is at least about 2×.
  - The seed has a better prior (K023/K029: retrieval seeding cuts exploration). Even so, a real 30% cut would be missed about 70% of the time at this n.
  - The before/after line will be numeric but confounded. T084's 83 s against a 116 s baseline is one medium task.

**Reading the result.** Read the main effect when the report says `final`, and not before (peeking; Dmitriev §5.6). A "success" at this n overstates the true size, because of the winner's curse (Dmitriev §5.4). Before loop 4 builds on it, repeat it on the next batch of tasks.

**What I could not find out:**
- The within-task, run-to-run spread of first edit for Claude. It decides how much a paired design (E) would gain. The only pairs are attempts 1 and 2 of T013, T020 and T046, and a second attempt is not a repeat.
- Whether the bit assignment tracks how track tasks are posted in this loop. The balance and A/A lines are the only check.

## Sources

**Run data and code (read in full):**
- `hamstercule/metrics.py` (agents, arms_of, ab_block, baseline, before_after, text)
- `hamstercule/board.py:1151-1229,1400-1411`
- `hamstercule/hub.py:1153-1156`
- `hamstercule/stream.py:890-911,941-944,1336-1386`
- `tests/test_metrics.py:154-200,244-293`
- `.hamstercule/events.jsonl`
- `.hamstercule/board/T080/report.md` and `T080/files/out/replay-v2.jsonl`
- `.hamstercule/board/T090/report.md`
- `.hamstercule/loops/L002/feedback.md`
- Library K060, K061, K077, K079

**Papers:**
- Khatri, "Do Context Files Help Coding Agents? A Two-Agent Ablation Study on Real Repositories", https://arxiv.org/abs/2607.27250v1. Read in full by a subagent I sent, which reported §3.1–3.6 and §4.2–4.5 with numbers. Already in the library as K024.
- Gloaguen et al., "Evaluating AGENTS.md", https://arxiv.org/abs/2602.11988v3. Read in full by the same subagent. One run per task per condition; stratified permutation tests on steps and cost (Table 6); steps to the first gold-patch file are "not meaningfully" reduced. Already in the library as K022.
- de la Rubia & Pafka, "Identical Runs, Different Results", https://arxiv.org/abs/2609.33812v1. Read in full by the same subagent. Shared as K096. Stats sources shared as K100 (Zhang 2401.11352), K101 (CUPED), K102 (Dirty Dozen), K103 (Reynolds).
- arXiv search results that I saw only as abstracts and did not rely on: 2606.00920 (variance ceiling for repeated runs), 2608.24038, 2410.09027, 2312.02935 (CUPED variants), 2312.01266, 2601.14498.

**Statistics sources.** A second subagent I sent read these. I rely only on the points quoted in the sections above.
- Zhang, "A Connection Between Covariate Adjustment and Stratified Randomization in Randomized Clinical Trials", https://arxiv.org/abs/2401.11352v3. Full text; proofs skimmed.
- Zhang et al., "Ensuring Trustworthy Online A/B Testing: Addressing Five Key Questions on CUPED", https://arxiv.org/abs/2606.18750v1. Sections 1–8; appendix not read.
- Cytrynbaum, "Covariate Adjustment in Stratified Experiments", https://arxiv.org/abs/2302.03687v4. Skimmed: introduction, §5 and §7.
- Deng, Xu, Kohavi, Walker, "Improving the Sensitivity of Online Controlled Experiments by Utilizing Pre-Experiment Data" (CUPED, WSDM 2013), https://www.exp-platform.com/Documents/2013-02-CUPED-ImprovingSensitivityOfControlledExperiments.pdf. Full.
- Dmitriev et al., "A Dirty Dozen: Twelve Common Metric Interpretation Pitfalls in Online Controlled Experiments" (KDD 2017), https://www.microsoft.com/en-us/research/uploads/prod/2020/08/2017-08-KDDMetricInterpretationPitfalls.pdf. Full. It covers the log transform against interpretability (§5.9), peeking (§5.6), the winner's curse at low power and CI width over p (§5.4), and the classes of guardrail metric (§4).
- Microsoft ExP, "Diagnosing Sample Ratio Mismatch in A/B Testing", https://www.microsoft.com/en-us/research/articles/diagnosing-sample-ratio-mismatch-in-a-b-testing/. Full, through a summarizer.
- Reynolds, "Is it 'random' or 'haphazard'?" (JSM 2019 proceedings), https://ww2.amstat.org/meetings/proceedings/2019/data/assets/pdf/1199662.pdf. Full.
- Kohavi, Tang, Xu, *Trustworthy Online Controlled Experiments*, ch. 21 (SRM and trust guardrails), https://www.cambridge.org/core/books/trustworthy-online-controlled-experiments/sample-ratio-mismatch-and-other-trustrelated-guardrail-metrics/8DBB0F59AC7729D7BC6B94690DB9CCD5. **Search-result summary only.** The chapter text would not open (HTTP 500 and 404), so I take the book's pre-registration and A/A advice only through Deng 2013 and Dmitriev 2017, whose authors overlap with the book's.
- SAS NPAR1WAY Hodges-Lehmann documentation, https://support.sas.com/documentation/cdl/en/statug/63962/HTML/default/statug_npar1way_a0000000201.htm, and R `coin` LocationTests, https://search.r-project.org/CRAN/refmans/coin/html/LocationTests.html. Doc pages, used for the stratified permutation and the CI by test inversion.

**Tools:** `rsrc` is not installed here (`which rsrc`: not found), so I read no X, Hacker News, Reddit or YouTube posts. `ham search --arxiv` and `ham fetch` worked.
