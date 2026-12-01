# T121: Loop 3 node-fixes, test

## Results

No code was changed. Both jobs ran via `ham compute run --heavy` on **pve2-cpu** (Python 3.12.3, 20 cores) against the integration branch at **efd3c0f** (T108, with all four build tasks T105 `2d5f86e`, T106 `a316d31`, T107 `6ae93ee`, and T108 `efd3c0f` landed).

### 1. Test suites (`files/suite.sh`, log `files/suite.log`, job `J5d736dd33439`)

- `python3 tests/run.py -j 16`: **551 tests in 44 s on 16 workers, OK** (0 failures; criterion: >=513 tests, 0 failures).
- `python3 tests/run.py -j 4 test_node_update`, run 5 times: **33 tests in 8 s on 4 workers, OK** on all 5 runs (**5/5**).

### 2. End-to-end multi-process scenario (`files/rolling.py`, log `files/rolling-job1.log`, artifacts in `files/scenario/`, job `J752a7c66534f`, 320.5 s)

**Setup.** Extended `T091/files/rolling.py` using `git archive` tarballs of `HEAD` (`efd3c0f`, built as `C1 = 170cad73b7`) and `9e96d04` (`C0 = f7a56b81fe`); both tarballs (`files/in/`) were deleted before hand-in. Hub ran from clean clone `hubcode` (`--every 1`, `Follow` on); worker nodes `a` (`a-70cab7bc`) and `b` (`b-c48e9b96`) shared one code clone `nodecode` (`--parallel 1`). Task `T003` slept **120 s**; all other tasks slept **20 s**.

#### (a) Part 2a — Fix 1: lock-free sibling restart during a 120 s sibling task

`C2 = b99d6436e1` (comment-only edit to `hamstercule/gitio.py`) landed at `t = 0` while `a` (T001) and `b` (T002) were running with 14.8 s remaining.

| measure | value | criterion |
|---|---|---|
| hub offers C2 on `/v1/status` | **+1.7 s** | – |
| `HERE` HEAD reaches C2 / `commit_state(C2) == "ok"` | **+17.41 s** / **+18.92 s** | – |
| `b` (mover) reports C2 and starts T003 (120.01 s sleep) | **+17.91 s** / T003 `+18.48 s → +138.49 s` | b holds `Active` 120 s ✓ |
| `a` (follower) boots C2 / reports C2 on `/v1/status` | **+19.93 s** / **+20.44 s** (**3.03 s** after HEAD=C2, **1.52 s** after `ok`, **3.64 s** after hearing C2; **118 s before T003 ended**) | ≤ 5 s after idle with HEAD=C2 (T091: 24.3 s) ✓ |
| `a` completes T004 while `b` still runs T003 | T004 `+20.93 s → +41.54 s` (97 s before T003 ends) | – |
| `waiting for another ham process` in `a.log` for C2 | **0** after HEAD=C2 (**1** pre-merge line at `+16.81 s`, 0.53 s before `b` moved HEAD from C1 to C2; see note below) | 0 while HEAD=C2 ✓ |
| `moved_head` markers (`a`, `b`) | `a`: **`false`**, `b`: **`true`** (**1 of 2** `true`) | `a` false, 1/2 true ✓ |
| leases to C1 post-offer | **0** (T003 → `b` on C2, T004 → `a` on C2) | 0 ✓ |
| interrupted tasks / trouble events | **0** (`T001`–`T004` all completed) | 0 ✓ |

Timeline note (`files/scenario/a.log`, `files/scenario/b.log`): `a` and `b` handed in T001/T002 at the same 0.01 s (`+15.41 s`) and both heard C2 at `+16.80 s` while `HERE` was still at C1. `b` took `try_exclusive_active` at `+16.80 s` and held it for 0.54 s during `git fetch + trial + merge` (moving HEAD at `+17.34 s`). `a` checked `move()` 0.01 s later (`+16.81 s`) while HEAD was still C1, logged one `waiting for another ham process … to finish its task before updating to b99d6436e1`, and slept 3 s. On its next pass at `+19.88 s`, HEAD was C2 (`state == "ok"`) and `b` was already holding `Active` on its 120 s T003 task; `a` called `selfupdate.join()` lock-free without waiting for T003, logging 0 further wait lines.

#### (b) Part 3 — Fixes 3 & 4: dirty-at-offer gating and hub `ham status`

With `a` and `b` idle on C2, started `legacy-59923b6f` (`C0 = f7a56b81fe`) and `dirty-18b2d183` (`C2` + uncommitted edit to `hamstercule/gitio.py`).

- **Hub `ham status` × 2 and `ham status --json`** (`files/scenario/ham-status-hub-1.txt`, `ham-status-hub-2.txt`, `ham-status-hub.json`, `ham-status-node-a.txt`):
  - Text output (runs 1 and 2 identical, exit 0; joined-clone `ham status` matches):
    ```text
    member legacy-59923b6f: build, plan, prove, research, review, verify, owner owner-c (stale: no code commit reported (pre-update node))
    member dirty-18b2d183: build, plan, prove, research, review, verify, owner owner-d, code b99d6436e1 (stale: uncommitted changes on b99d6436e1) (dirty)
    ```
  - `--json` output (exit 0) matches `/v1/status` (`files/scenario/v1-status-part3.json`): `legacy` has `stale: true, stale_why: "no code commit reported (pre-update node)"`; `dirty` has `stale: true, dirty: true, stale_why: "uncommitted changes on b99d6436e1"`; `a` and `b` have `stale: false, dirty: false`.
  - `node_stale` events in `files/scenario/events.jsonl`: **4 before** → **4 after** (`ham status` × 2 + `ham status --json`) → **0 added** ✓.
- **Dirty-at-offer gating (`events.jsonl`, `results.json`)**:
  - With `a`, `b`, `dirty`, `legacy` all idle (`T005`, `T006` posted): `T005.do → a-70cab7bc`, `T006.do → b-c48e9b96`. **0 tasks to `dirty`** (T091: T005→dirty) and **0 to `legacy`** ✓.
  - Alone (`a` and `b` stopped; `T007`, `T008` posted): `T007.do → legacy-59923b6f` at **+19.9 s**, `T008.do → dirty-18b2d183` at **+19.9 s** (≤ 35 s ✓); both completed ✓.
  - `node_stale` event count for `(dirty-18b2d183, C2, C2)`: **1** ✓ (every `(node, commit, offer)` key across the full run fired exactly once).

#### (c) Canary hazard — Fix 1 health gate (`C3' = 86eb40dcfb`)

Landed `C3'` over C2 with `time.sleep(5); raise RuntimeError(...)` at the top of `Node.serve` (guarded by `if self.keep is not None:`), offered at `+1.57 s`.

- `a` (mover) moved HEAD to C3' at `+16.52 s`, logged `running 86eb40dcfb (moved forward from b99d6436e1), starting` at `+16.62 s`, slept 5 s, raised at `+21.67 s`, wrote `failed` to `ham-selfupdate-commits.json`, reset `HERE` to C2, and restarted onto C2 at `+21.78 s`.
- `b` (non-mover) checked `move()` during the 5 s canary window (`+19.11 s`) and logged:
  `waiting for a sibling process in .../nodecode to finish starting 86eb40dcfb`.
- `b` **never logged `running 86eb40dcfb`** (0 lines) ✓. At `+23.13 s` (1.46 s after `a`'s rollback), `b` read `state == "failed"`, logged `not moving to 86eb40dcfb: another ham process … found 86eb40dcfb broken`, copied `failed.commit == C3'` into its own marker (`files/scenario/results.json`), and returned to work.
- Both processes stayed alive (`exit_codes: {"a": None, "b": None}`), both markers had `failed.commit == C3'`, `HERE` ended at C2, and `a` completed `T009` while `b` completed `T010` ✓.

#### (d) Part 2b — Fix 2: shared failed-commit record (`C3 = 3ada9c4db2`)

Landed `C3` over `C3'` with an immediate `raise RuntimeError(...)` in `Node.serve` (guarded by `if self.keep is not None:`), offered at `+1.50 s`.

- `b` (mover) logged `moving to 3ada9c4db2, the hub's code, and restarting` at `+16.49 s`, logged `running 3ada9c4db2` at `+16.57 s`, failed and rolled back to C2 at `+16.63 s`, and reported `commit=C2, failed=C3` at `+17.22 s`.
- `a` (non-mover) logged `not moving to 3ada9c4db2: another ham process … found 3ada9c4db2 broken` at `+19.03 s` and reported `commit=C2, failed=C3` at `+19.25 s` (**2.03 s** after `b`, well within one poll).
- Exact count of `moving to 3ada9c4db2` across `a.log + b.log`: **1** (`b.log:31` only; T091: 2) ✓ (`running 3ada9c4db2`: **1**, `b` only). *(Note: `scenario/results.json`'s `total_moving_to_c3` helper matched `"not moving to "` as a substring and printed 2; raw logs `a.log:35` and `b.log:31` confirm 1 actual move.)*
- `<git-common>/ham-selfupdate-commits.json` (`files/scenario/ham-selfupdate-commits.json`) contains all three states cleanly: `C2` (`"ok"`), `C3'` (`"failed"`), and `C3` (`"failed"`).
- Both processes stayed alive (`exit_codes: {"a": None, "b": None}`), `HERE` ended at C2, and `b` completed `T011` while `a` completed `T012` ✓.

Logs and artifacts:
- `files/suite.log` (full suite + 5× `test_node_update`)
- `files/rolling-job1.log` and `files/scenario/` (`driver.log`, `a.log`, `b.log`, `hub.log`, `legacy.log`, `dirty.log`, `events.jsonl`, `agents.jsonl`, `status_samples.jsonl`, `ham-selfupdate-commits.json`, `commits-after-{2a,c3p,c3}.json`, `ham-status-hub-{1,2}.txt`, `ham-status-hub.json`, `ham-status-node-a.txt`, `v1-status-part3.json`, `results.json`)
- `files/results.json` (summary metrics)

## Verdict

**works.** All six parts of the blueprint's success criterion pass on live multi-process nodes and the full test suite:

1. **Suites:** 551/551 tests pass (0 failures, ≥513) and `test_node_update` passes 5/5 (33 tests each).
2. **Fix 1 (lock-free sibling restart):** `a` restarted lock-free (`moved_head: false`, 1/2 `moved_head: true`, 0 C1 leases post-offer) and reported C2 **3.03 s** after HEAD=C2 (**1.52 s** after `ok`), 118 s before `b` finished its 120 s T003 task (vs 24.3 s full-task wait in T091), with 0 `waiting for another ham process` lines once HEAD=C2.
3. **Canary safety (`C3'`):** During `a`'s 5 s failing start, `b` waited on `trying` (`waiting for a sibling process … to finish starting`), never ran `C3'`, copied `failed=C3'` into its marker once `a` rolled back, stayed alive, and both nodes finished their next tasks (`T009`, `T010`).
4. **Fix 2 (`C3`):** Exactly 1 `moving to <C3[:10]>` across `a.log + b.log` (vs 2 in T091); `ham-selfupdate-commits.json` recorded `C3` as `failed`; both reported `failed=C3` within 2.03 s of each other and finished their next tasks (`T011`, `T012`).
5. **Fix 3 (dirty-at-offer):** 0 tasks to `dirty` while `a`/`b` were idle (vs T005→dirty in T091); alone, `dirty` took T008 in 19.9 s (≤35 s); `/v1/status` showed `stale: true, dirty: true, stale_why: "uncommitted changes on b99d6436e1"`; exactly 1 `node_stale` event logged for `(dirty, C2, C2)`.
6. **Fix 4 (hub `ham status`):** Text and `--json` on the hub both printed `(stale: no code commit reported (pre-update node))` for `legacy` and `(stale: uncommitted changes on b99d6436e1)` for `dirty`, with **0** `node_stale` events added across 3 CLI invocations.

## What to change

- **Keep** all four fixes as landed (`2d5f86e`, `a316d31`, `6ae93ee`, `efd3c0f`). The `node-fixes` track is complete and ready to close; no follow-on fix loop is needed for these four gaps.
- **Optional minor polish (low priority, not blocking):** When two siblings finish tasks or wake from `idle()` at the exact same millisecond while HEAD is still on the old commit, the loser enters `Node.move()` during the mover's ~0.5 s `keep.take` (`git fetch` + `trial` + `merge`), hits `try_exclusive_active` before HEAD advances, logs `"waiting for another ham process … to finish its task"` (slightly imprecise when the sibling is updating rather than running a task), and waits 3 s before seeing HEAD=new and joining lock-free. Not a correctness or starvation issue, just worth knowing if anyone tightens log wording or retry cadence later.
