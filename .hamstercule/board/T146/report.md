# T146: AMEND-2 in ham metrics

## What changed

I checked the four faults against `hamstercule/metrics.py` at e4ef1ce0 first. All four were still there, and no landed task had fixed any of them. In this worktree, `git log --format=%h` even prints `b7640a62` (8 characters) for AMEND, because git's abbreviation length depends on the repository. That is why the fix cuts every sha to 7 characters instead of trusting `%h`.

All changes are in `hamstercule/metrics.py` and `tests/test_metrics.py`. PREREG and AMEND are not edited: `fa555fc75447` and `74bdf4b7a253` are still pinned and still pass.

- **The AMEND-2 record.** A new dict `AMEND2` (amends `74bdf4b7a253`) with its own pinned digest, **`AMEND2_DIGEST = 6fad69d5f6f6`** (`test_amend2_digest_is_pinned`). `ham metrics` prints `A/B amended: AMEND-2 6fad69d5f6f6 (landed in …); final_at: …; masked: …` after the AMEND line. Its `timing` field discloses the sensitivity reading in "Worth knowing" below.
- **1. Freezing the count rule.** `agents()` now records `settled_at` on each run: the index of the `task_completed` or `task_sent_back` event that settled it. The new `freeze(us)` adds a block's units in the order they settled and stops at the first event where `by_count` holds (n ≥ 16, ≥ 3 in every cell). Units that settle after that event are excluded under a new reason, `after final`. The per-program block, its sensitivity split and the pooled block all use the frozen units. Each block also carries `frozen_at` (`{event, name, task, n}`). The text output adds a line under the status: `frozen (AMEND-2 …): units fixed at n=17, where the count rule first held (event 2923, T137 task_completed); 3 later unit(s) after final`.
- **2. 7-character commits.** `AMEND_COMMIT` is now `b7640a6`. `landed_in()` asks git for `%H` and keeps the first 7 characters (`SHORT`). Output is therefore byte-identical with and without .git, whatever git's own abbreviation. `amend2_commit()` names AMEND-2's commit from git. A commit cannot hold its own hash, so `AMEND2_COMMIT = None` for now: without .git the line says `landed in a commit not stamped yet` (see Worth knowing).
- **3. SRM scope.** I labelled the counts run-wide rather than making them per program. An opened item that no node has run yet has no program, so a per-program `opened` count is not well defined. The text line now ends `…; opened and not settled are run-wide (every program's window items), units are this block's`, and the JSON has `srm.scope = {opened: run-wide, units: block, not_settled: run-wide}`. The counts themselves are unchanged.
- **4. Masking by window.** `mask(a, window=True)` now masks every per-program block until `ab_window_ended`, even a block that is final by count. Such blocks read `MASKED2 = "masked until the A/B window ends (AMEND-2 6fad69d5f6f6)"`. Interim blocks still read AMEND's `MASKED`, and pooled blocks behave as before. `window=False` gives AMEND's mask alone, for analyses. `compute()` uses the default.
- **Tests.** I updated the existing tests that the new rules change:
  - the exclusion dict gains `after final: 0`;
  - the stamp tests now require exactly 7 characters and check AMEND-2 without git;
  - the frozen fixture sets `ab_window_ended` and asserts the open-window mask;
  - the 20-unit sensitivity fixture now expects the freeze at 16 units (periods 10/6, 8/8 a side).

  I also added `test_amend2_freezes_the_count_rule_and_masks_until_the_window_ends`. It checks the freeze event, that the frozen block equals the block computed on the event prefix (T143's strict freeze), that a unit opened before the freeze but settled after it counts as after final, the open-window mask in text and `--json`, the SRM label, and unmasking at window end.

## How it was checked

Everything ran on the cluster: job J596f3c273440 (`files/run.sh`, log `files/job.log`, outputs `files/out/`) and a follow-up job (`files/run2.sh`, `files/job2.log`, `files/out2/`). The input was T143's workspace snapshot of this run, from T143 `files/ws` (events.jsonl with 3001 lines). I copied it in for the job and removed it afterwards, because it is a duplicate. The comparison files were T143's `out/frozen17.json` and `out/analysis.json`, now in `files/in/`.

- **test_metrics:** `python3 tests/run.py -j 8 test_metrics` gives 35 tests, **OK** (`out2/tests.txt`). The first job ran the suite with and without .git. It had one expected failure: the digest placeholder, before I pinned the value.
- **Determinism and .git:** `ham metrics` on the snapshot, text and `--json`, with PYTHONHASHSEED 0, 1 and 2 in a git clone, plus once in the copy without .git. That gives **1 distinct sha256 for text and 1 for json across all four runs**. Exit code was 0 and stderr was empty. Both copies print `AMEND 74bdf4b7a253 (landed in b7640a6)`. (These outputs carry the first digest, 57256f756ee5, because the `timing` text changed afterwards; the second job re-ran with `6fad69d5f6f6`.)
- **The real events against T143's strict freeze** (`files/check.py`, `out/check.json`). Every comparison is **true**:
  - Claude's freeze event is 2923 (T137 `task_completed`), the same as T143's `count_first`;
  - the 17 units, the effects and the verdicts are identical to T143's `agents(ev[:2924])`;
  - `after final` is 3 (T138, T139, T140).
- **Claude:** `status: final by count (n=17)`, cells 4/4/3/6, seed verdict **not shown**, map verdict **not shown**.
- **agy:** `final by window end (n=9)`, seed and map **n too small**. Codex has 0 units.

  So the primary verdicts do not move.
- **Before the window ended** (the prefix before T143's `task_open`): Claude's block is `final, count, n=17`, but `masked=true` with MASKED2. All pooled blocks are masked. **0** lines contain `: ratio ` and **0** `"ratio"` keys are in the blocks.

## Worth knowing

- **The freeze changes one sensitivity verdict.** At the frozen n=17, Claude's AMEND sensitivity split (period × difficulty) for the map reads **harm**: ratio 2.03, 90% CI 1.14–3.28, p=0.058, on 6 / off 9, with strata after/easy and after/hard dropped. T143 reported `not shown` for it at n=20. The primary map verdict stays `not shown` (1.53, 0.83–2.85). The sensitivity split is reported beside the primary result and never replaces it. T143's frozen17 check covered only the primary verdicts, so this was not seen before. I put it in AMEND-2's `timing` field before pinning the digest, so the record discloses it. The window has ended and T143 already published the n=20 numbers, so these figures are not an interim peek (K139).
- **The AMEND-2 stamp needs a follow-up.** `AMEND2_COMMIT` cannot be stamped in the commit that adds it. Until a later task sets `AMEND2_COMMIT` to the 7-character sha that `git log --format=%H -S'AMEND2 = {' -- hamstercule/metrics.py` gives after landing (as T139 did for AMEND), the AMEND-2 line names its commit only where .git exists. Without .git it says `landed in a commit not stamped yet`. The AMEND and PREREG lines are already byte-identical either way.
- **Rule chosen for the freeze.** A unit enters at the event that settled it. Units settled by one event enter together. The freeze applies whenever the count rule first holds, even if the window had already ended, which follows the task text literally. On this run the count held (event 2923) before the window ended (event 2999).
