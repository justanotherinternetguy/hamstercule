# Loop 3 `live-ab` test report (T120)

## Results

### Environment, commit, and freeze check (step 0)

- **Commit under test**: `0b10234c699b3cd3110be75794ee919cc0cd15f4` (`0b10234`, HEAD with all three track builds landed: T109 `1f07d9d`, T110 `f020c0d`, T111 `0b10234`).
- **PREREG freeze check** (git reads in worktree, zero code edits):
  - `git log --format='%H %h %ai %s' -S'PREREG = {' -- hamstercule/metrics.py` returned exactly one commit:
    `1f07d9d8bb0de06488000d5ee152afd045b43c05` (`1f07d9d`, `2026-12-01 20:54:39 +0000`, T109).
  - `git log --format='%h %s' 1f07d9d..HEAD -- hamstercule/metrics.py` listed T110 (`f020c0d`) and T111 (`0b10234`), and `git diff 1f07d9d HEAD -- hamstercule/metrics.py` shows **zero changes to `PREREG` or `PREREG_DIGEST`** since T109 landed. (Note: `git log -L '/^PREREG = {/,/^}/:hamstercule/metrics.py'` also prints the earlier pre-PREREG commit `ee51576` because git's `-L` traces an all-insertion hunk's boundary to the commit that added the adjacent `MIN_SIDE`/`SHUFFLES` lines; no commit after `1f07d9d` touches `PREREG`.)
  - `PREREG_DIGEST`: `fa555fc75447` (pinned in `tests/test_metrics.py:289`).
  - `stream.CLASSIFIER`: `2`, `stream.RULES_DIGEST`: `1ae79961fc0320d9` (unchanged).
- **Compute job**: ran once on `pve2-cpu` (20 CPUs, Linux 6.8.0-151-generic, Python 3.12.3), job `J1ab514c69fff`, via:
  ```bash
  ham compute run --output .hamstercule/board/T120/files/out --out . -- bash .hamstercule/board/T120/files/run.sh
  ```
- **Staging notes**:
  - Staged live workspace into `files/ws/.hamstercule/` (`events.jsonl`, `config.toml`, `team.json`, `state.json`, `record.md`, `ledger.md`, `board/state.json`, all 120 `board/T*.json` descriptors) and copied `.hamstercule/board/T080/files/out/replay-v2.jsonl` to `files/ws/.hamstercule/measure/baseline.jsonl`.
  - Shipped `files/repo.bundle` (3.0 MB bundle of `HEAD`) so `run.sh` could run the suite and `ham metrics` inside a real git clone at `0b10234` (because `ham compute run` excludes `.git` from job tarballs; see diagnostic note below).
  - **Saved logs reachability**: `/home/thinkies/NewGit/hamstercule-agents/claude/.ham-node/logs/` is not reachable on this machine (as K111 documents, those 61 logs live on the hub owner's machine), so the three T067 manifest logs could not be fetched from that path. To still verify `stream replay` byte-identity and `run == sha256(bytes)[:12]` on real saved Claude `do` logs, three in-repo Claude `do` logs from `.hamstercule/board/T075/files/corpus/` (`T057.do.1.json`, `T060.do.1.json`, `T061.do.1.json`) were staged in `files/saved/`.
- **Artifacts / logs**:
  - Job log: `files/job.log`
  - Driver & checker scripts: `files/run.sh`, `files/check.py`
  - Test suite output: `files/out/suite.txt`
  - Metrics outputs (seeds 0, 1, 2): `files/out/metrics.{0,1,2}.txt`, `files/out/metrics.{0,1,2}.json`
  - Replay outputs: `files/out/replay.{a,b}.jsonl`
  - Verification summary & hashes: `files/out/check.json`, `files/out/sha256sums.txt`, `files/results.json`

### Instrument checks (criteria a–h)

| Check | Result | Evidence |
|---|---|---|
| (a) Full test suite | **PASS** | `python3 tests/run.py -j 16`: **544 tests in 43s on 16 workers — OK** (`files/out/suite.txt`). |
| (b) Byte-identical determinism | **PASS*** | `metrics.{0,1,2}.txt` all sha256 `0bdbccb43cce16593dd54edab86fa715ef69fcebfe2002aaf13a3edba1a538d5`; `metrics.{0,1,2}.json` all sha256 `bfefeb0430a7c42fee79cb1699ea9c9581d835e4e8e77665f79308be98700d95`; `replay.{a,b}.jsonl` both sha256 `ffc1972f3ada46680fcff53c9a6ca2fa72b743e2850b3c10f2cb2b58d89579a0` (*replayed on T075 corpus `T057`/`T060`/`T061` because `/home/thinkies/...` is unreachable here; `run` IDs `0bdbc290766f`, `90d37eb2cf3c`, `eeb7248f237c` each match `sha256(bytes)[:12]`). |
| (c) Window arms & K077 fix | **PASS** | All **18/18** `do` items opened from T092 (`t=1796153477`) onward carry boolean `arms` on their first `task_open` matching `seed = not (n & 1)`, `map = not ((n >> 1) & 1)`. **0** window `do` runs read `unknown` for either arm. The sole `unknown`-arm `do` run is pre-window `T084.do` (claude v2, `first_open_t=1796151574`, `arms: {seed: on, map: unknown}`). |
| (d) Claude v2 accounting & sample size | **FAIL (n < 10)** | Accounting is exact for every block: `claude v2` `6 units + 2 excluded = 8 do runs`; `agy v2` `5 + 1 = 6`; `codex v2` `0 + 2 = 2`; `all programs v2` `11 + 5 = 16`. **However, Claude v2 has only 6 settled units (< 10 required)** — the window was too short for per-program A/B effects. |
| (e) PREREG header & freeze | **PASS** | Header from cloned repo prints `A/B pre-registered: PREREG fa555fc75447 (landed in 1f07d9d); primary: seed main effect on log first_edit_ms, difficulty-stratified, two-sided, alpha 0.10`, matching step (0). (Diagnostic note: outside a `.git` clone—e.g. in an unpacked compute tarball—`prereg_commit()` falls back to `unknown`.) |
| (f) Sample ratio (SRM) | **PASS** | Not flagged (`flag: false`) on any block: `opened` `3/5/5/5` (`p=0.90`), `not_settled` `2/3/1/1` (`p=0.85`), `claude v2` units `1/1/1/3` (`p=0.74`), `agy v2` units `0/1/3/1` (`p=0.41`), `all programs v2` units `1/2/4/4` (`p=0.54`). |
| (g) Baseline A/A check | **PASS** | Both Claude baseline A/A 90% CIs include 1: `seed` ratio `0.82` (90% CI `0.24–2.37`, `p=0.667`, `n_on=5 / n_off=4`, dropped `easy`), `map` ratio `1.26` (90% CI `0.31–6.02`, `p=0.625`, `n_on=5 / n_off=4`, dropped `hard`). |
| (h) Do-only baseline & program lines | **PASS** | Header: `52 do logs, 9 other kinds skipped: steer 6, intake 1, research 1, triage 1; 0 bad line(s) skipped`. Claude has **16 do logs** with **6 other kinds skipped** (`steer 3, intake 1, research 1, triage 1`) and 13 baseline units. `agy v2` shows full numbers (`12 logs before, 5 settled units after`); `codex` shows `codex: no live units in the A/B window` and `codex: no live runs: not compared`. No empty headers or missing lines. |

---

### Live A/B and Before/After Report (from `files/out/metrics.0.txt` and `files/out/metrics.0.json`)

Header:
```text
A/B pre-registered: PREREG fa555fc75447 (landed in 1f07d9d); primary: seed main effect on log first_edit_ms, difficulty-stratified, two-sided, alpha 0.10
```

Loop-3 build tasks in the window are marked below (`[L3 live-ab build]` for T109/T110/T111; `[L3 node-fixes build]` for T105/T107; `[L3 evidence-pack build]` for T113). Of the 18 opened window `do` items, 11 settled (`6 claude v2`, `5 agy v2`), 1 was canceled (`T118`, superseded by `T119`), and 6 remained `open` at snapshot (`T093`, `T102` [claude running], `T106` [agy running], `T108`, `T116`, `T119`).

#### 1. `claude v2` (pre-registered)

- **Units per cell (n=6 settled)**:
  - `seed_on/map_on` (1): `T092` (hard, landed, first edit 226s, elapsed 4764s, calls 59, before edit 10 reads / 10 searches)
  - `seed_on/map_off` (1): `T114` (medium, landed, first edit 127s, elapsed 298s, calls 37, before edit 13 reads / 15 searches)
  - `seed_off/map_on` (1): `T113` **[L3 `evidence-pack` build]** (medium, landed, first edit 217s, elapsed 770s, calls 46, before edit 10 reads / 9 searches)
  - `seed_off/map_off` (3): `T095` (medium, landed, first edit 60s, elapsed 263s, calls 20, before edit 4 reads / 4 searches), `T107` **[L3 `node-fixes` build]** (easy, landed, first edit 16s, elapsed 206s, calls 17, before edit 2 reads / 1 search), `T111` **[L3 `live-ab` build]** (hard, landed, first edit 119s, elapsed 360s, calls 34, before edit 11 reads / 12 searches)
  - `unknown` (0)
- **Excluded (2 of 8 do runs)**: `never started 0, arms unknown 1 (T084), attempt > 1 0, not handed in 1 (T102), pending 0, duplicate 0`
- **Status**: `interim (n=6; final at n>=16 with >=3 in every cell, or at the loop-3 test stage; one look)`
- **Unit medians**: first edit `123s`, elapsed `329s`, calls `35.5`, before first edit `10` reads / `9.5` searches; sent back `0 of 6 (0%)`
- **Sample ratio** (`seed_on/map_on, seed_on/map_off, seed_off/map_on, seed_off/map_off`): `opened 3/5/5/5 p=0.90, units 1/1/1/3 p=0.74, not settled 2/3/1/1 p=0.85` — **flag: `false`**
- **Difficulty × cell balance**:

| Difficulty | `seed_on/map_on` | `seed_on/map_off` | `seed_off/map_on` | `seed_off/map_off` |
|---|---:|---:|---:|---:|
| `easy` | 0 | 0 | 0 | 1 |
| `medium` | 0 | 1 | 1 | 1 |
| `hard` | 1 | 0 | 0 | 1 |
| `unlabelled` | 0 | 0 | 0 | 0 |

- **Main effects, guardrails, and verdicts**:

| Factor | Metric | Ratio | 90% CI | Model-based p | On / Off n (two-sided strata) | Status |
|---|---|---:|---:|---:|---:|---|
| `seed` | `first_edit_ms` (primary) | — | — | — | `2 / 3` | `n too small` |
| `seed` | `elapsed_ms` | — | — | — | `2 / 3` | `n too small` |
| `seed` | `calls` | — | — | — | `2 / 3` | `n too small` |
| `seed` | `before_read` | — | — | — | `2 / 3` | `n too small` |
| `seed` | `before_search` | — | — | — | `2 / 3` | `n too small` |
| `map` | `first_edit_ms` | — | — | — | `2 / 3` | `n too small` |
| `map` | `elapsed_ms` | — | — | — | `2 / 3` | `n too small` |
| `map` | `calls` | — | — | — | `2 / 3` | `n too small` |
| `map` | `before_read` | — | — | — | `2 / 3` | `n too small` |
| `map` | `before_search` | — | — | — | `2 / 3` | `n too small` |

  - `seed guardrail`: sent back on `0 of 2 (0%)`, off `0 of 4 (0%)`: **ok**
  - `seed verdict (first edit)`: **`n too small`**
  - `map guardrail`: sent back on `0 of 2 (0%)`, off `0 of 4 (0%)`: **ok**
  - `map verdict (first edit)`: **`n too small`**

- **Before/after vs frozen v2 replay baseline** (`16` do logs / `13` baseline units before; `7` settled units after via `need_arms=False`, which includes pre-window `T084`):
  - Raw medians (after − before): first edit `+2s` (`119s` vs `116s`), reads before edit `0` (`10` vs `10`), calls `-7.5` (`34` vs `41.5`), unknown share `-1.2` points (`1%` vs `2%`); sent back `0%` (loop 1 board `14%` to `16%`).
  - Difficulty-stratified `historical, confounded with time` (all drop `unlabelled`):

| Slice | Metric | Ratio | 90% CI | p | Live / Baseline n |
|---|---|---:|---:|---:|---:|
| Control cell (`seed_off/map_off`, n=3 vs 13) | `first_edit_ms` | `0.45` | `0.21–0.97` | `0.100` | `3 / 10` |
| Control cell | `elapsed_ms` | `0.96` | `0.47–2.14` | `0.920` | `3 / 11` |
| Control cell | `calls` | `0.72` | `0.40–1.26` | `0.360` | `3 / 11` |
| Control cell | `before_read` | `0.50` | `0.30–0.79` | `0.025` | `3 / 10` |
| Control cell | `before_search` | `0.51` | `0.35–0.77` | `0.025` | `3 / 10` |
| All units (n=7 vs 13) | `first_edit_ms` | `0.64` | `0.37–1.10` | `0.190` | `7 / 10` |
| All units | `elapsed_ms` | `1.41` | `0.73–2.68` | `0.382` | `7 / 11` |
| All units | `calls` | `0.83` | `0.57–1.21` | `0.423` | `7 / 11` |
| All units | `before_read` | `0.63` | `0.45–0.86` | `0.023` | `7 / 10` |
| All units | `before_search` | `0.67` | `0.49–0.95` | `0.070` | `7 / 10` |

  - **A/A (no treatment ran)** on Claude baseline (`n=12` with first edit):
    - `seed`: ratio `0.82` (90% CI `0.24–2.37`, `p=0.667`, `n_on=5 / n_off=4`, dropped `easy`) — **includes 1**
    - `map`: ratio `1.26` (90% CI `0.31–6.02`, `p=0.625`, `n_on=5 / n_off=4`, dropped `hard`) — **includes 1**

#### 2. `agy v2` (pre-registered)

- **Units per cell (n=5 settled)**:
  - `seed_on/map_on` (0): none
  - `seed_on/map_off` (1): `T110` **[L3 `live-ab` build]** (medium, landed, first edit 424s, elapsed 574s, calls 23, before edit 8 reads / 3 searches)
  - `seed_off/map_on` (3): `T101` (medium, landed, first edit 450s, elapsed 617s, calls 53, before edit 23 reads / 10 searches), `T105` **[L3 `node-fixes` build]** (medium, landed, first edit 138s, elapsed 265s, calls 15, before edit 5 reads / 0 searches), `T109` **[L3 `live-ab` build]** (hard, landed, first edit 307s, elapsed 736s, calls 39, before edit 13 reads / 2 searches)
  - `seed_off/map_off` (1): `T115` (easy, landed, first edit 200s, elapsed 428s, calls 53, before edit 15 reads / 17 searches)
  - `unknown` (0)
- **Excluded (1 of 6 do runs)**: `never started 0, arms unknown 0, attempt > 1 0, not handed in 1 (T106), pending 0, duplicate 0`
- **Status**: `interim (n=5; final at n>=16 with >=3 in every cell, or at the loop-3 test stage; one look)`
- **Unit medians**: first edit `307s`, elapsed `574s`, calls `39`, before first edit `13` reads / `3` searches; sent back `0 of 5 (0%)`
- **Sample ratio**: `opened 3/5/5/5 p=0.90, units 0/1/3/1 p=0.41, not settled 2/3/1/1 p=0.85` — **flag: `false`** (`n=5 < 8`, so the empty `seed_on/map_on` cell does not trigger the `n >= 8` zero-cell flag)
- **Difficulty × cell balance**:

| Difficulty | `seed_on/map_on` | `seed_on/map_off` | `seed_off/map_on` | `seed_off/map_off` |
|---|---:|---:|---:|---:|
| `easy` | 0 | 0 | 0 | 1 |
| `medium` | 0 | 1 | 2 | 0 |
| `hard` | 0 | 0 | 1 | 0 |
| `unlabelled` | 0 | 0 | 0 | 0 |

- **Main effects, guardrails, and verdicts**:
  - `seed` (all 5 metrics): `n too small (on n=1, off n=2)`
  - `map` (all 5 metrics): `n too small (on n=2, off n=1)`
  - `seed guardrail`: sent back on `0 of 1 (0%)`, off `0 of 4 (0%)`: **ok**; `seed verdict (first edit)`: **`n too small`**
  - `map guardrail`: sent back on `0 of 3 (0%)`, off `0 of 2 (0%)`: **ok**; `map verdict (first edit)`: **`n too small`**
- **Before/after vs frozen v2 replay baseline** (`12` do logs / `12` baseline units before; `5` settled units after):
  - Raw medians (after − before): first edit `n/a` (`307s` vs `n/a`), reads before edit `-12` (`13` vs `25`), calls `-1.5` (`39` vs `40.5`), unknown share `+1.9` points (`3%` vs `1%`); sent back `0%` (loop 1 board `14%` to `16%`).
  - Difficulty-stratified `historical, confounded with time`:

| Slice | Metric | Ratio | 90% CI | p | Live / Baseline n |
|---|---|---:|---:|---:|---:|
| Control cell (`seed_off/map_off`, n=1 vs 12) | `first_edit_ms`, `elapsed_ms` | — | — | — | `no baseline values` |
| Control cell | `calls` | `1.87` | `0.09–37.57` | `0.286` | `1 / 6` |
| Control cell | `before_read` | `0.99` | `0.05–19.98` | `1.000` | `1 / 3` |
| Control cell | `before_search` | `2.18` | `0.11–43.86` | `0.500` | `1 / 3` |
| All units (n=5 vs 12) | `first_edit_ms`, `elapsed_ms` | — | — | — | `no baseline values` |
| All units | `calls` | `0.80` | `0.39–1.62` | `0.561` | `5 / 10` |
| All units | `before_read` | `0.44` | `0.23–0.81` | `0.063` | `5 / 7` |
| All units | `before_search` | `0.48` | `0.19–1.41` | `0.219` | `5 / 7` |

  - **A/A (no treatment ran)**: `agy A/A (no treatment ran): no baseline first edits`

#### 3. `codex v2` (pre-registered)

- **Header line**: `codex: no live units in the A/B window`
- **Units per cell (n=0)**: `0 / 0 / 0 / 0`, `unknown 0`
- **Excluded (2 of 2 do runs)**: `never started 2 (T095, T101 — both exited in 4s with 0 calls), arms unknown 0, attempt > 1 0, not handed in 0, pending 0, duplicate 0`
- **Status**: `interim (n=0; ...)`; **Sample ratio**: `opened 3/5/5/5 p=0.90, units 0/0/0/0 p=n/a, not settled 2/3/1/1 p=0.85` (`flag: false`)
- **Difficulty × cell balance**: all zeros
- **Main effects, guardrails, verdicts**: all 10 effects `n too small (on n=0, off n=0)`; both guardrails `0 of 0 (n/a): ok`; both verdicts **`n too small`**
- **Before/after & A/A**: `codex: no live runs: not compared`; `codex A/A (no treatment ran): no baseline first edits` (`24` baseline do logs, `2` steer skipped, `18` baseline units)

#### 4. `all programs v2 (exploratory)` (stratified by `program/difficulty`)

- **Units per cell (n=11)**:
  - `seed_on/map_on` (1): `T092` (claude)
  - `seed_on/map_off` (2): `T110` **[L3 `live-ab` build]** (agy), `T114` (claude)
  - `seed_off/map_on` (4): `T101` (agy), `T105` **[L3 `node-fixes` build]** (agy), `T109` **[L3 `live-ab` build]** (agy), `T113` **[L3 `evidence-pack` build]** (claude)
  - `seed_off/map_off` (4): `T095` (claude), `T107` **[L3 `node-fixes` build]** (claude), `T111` **[L3 `live-ab` build]** (claude), `T115` (agy)
- **Excluded (5 of 16 do runs)**: `never started 2, arms unknown 1, attempt > 1 0, not handed in 2, pending 0, duplicate 0`
- **Status**: `interim (n=11)`; **Unit medians**: first edit `200s`, elapsed `428s`, calls `37`, before edit `10` reads / `9` searches; sent back `0 of 11 (0%)`
- **Sample ratio**: `opened 3/5/5/5 p=0.90, units 1/2/4/4 p=0.54, not settled 2/3/1/1 p=0.85` (`flag: false`)
- **Difficulty × cell balance**: `easy 0/0/0/2`, `medium 0/2/3/1`, `hard 1/0/1/1`, `unlabelled 0/0/0/0`
- **Main effects, guardrails, verdicts**:
  - `seed` (all 5 metrics): `n too small (on n=3, off n=5)`
  - `map` (all 5 metrics): `n too small (on n=4, off n=4)`
  - `seed guardrail`: `0 of 3 (0%)` vs `0 of 8 (0%)`: **ok**; `seed verdict (first edit)`: **`n too small`**
  - `map guardrail`: `0 of 5 (0%)` vs `0 of 6 (0%)`: **ok**; `map verdict (first edit)`: **`n too small`**

---

## Verdict

**partly** — the measurement instrument, pre-registration freeze, arms attribution fix (K077), exclusion accounting, trust checks, do-only baseline, historical before/after, A/A check, and deterministic replay all pass, **but criterion (d)'s minimum sample size (`>= 10` Claude v2 units) was not met (`n=6`), leaving every per-program (and pooled) A/B main effect at `n too small`**.

Specifically against the blueprint's criteria (a)–(h):
- **Passed**: (a) 544/544 tests pass; (b) `metrics.{0,1,2}.{txt,json}` and `replay.{a,b}.jsonl` are byte-identical (replay verified on T075 corpus Claude logs since `/home/thinkies/...` is unreachable here); (c) 18/18 window `do` items match the bit rule with 0 unknown-arm window runs (only pre-window T084 reads `map unknown`); (d) exact accounting (`claude v2` `6 + 2 = 8`); (e) `PREREG` (`fa555fc75447`) frozen since `1f07d9d` and printed in the header; (f) no SRM flag on any block; (g) both Claude baseline A/A 90% CIs include 1; (h) baseline counts do-only (`16` Claude do logs, `6` other kinds skipped; `agy` compared; `codex` prints `no live runs: not compared`).
- **Not met**: (d) requires at least 10 Claude v2 units, whereas only **6** Claude v2 units (and **5** agy v2 units, **0** codex v2 units; **11** pooled) settled before T120 ran. Because each side needs `MIN_SIDE = 5` units in two-sided strata, no A/B ratio, CI, or p-value was produced (`claude v2` had `on n=2 / off n=3` for both seed and map; verdicts for both seed and map on first edit are `n too small`).
- **Key substantive finding from historical before/after**: even in the `seed_off/map_off` control cell (`n=3` vs baseline `n=13`), Claude v2 is already faster to first edit (ratio `0.45`, 90% CI `0.21–0.97`, `p=0.10`) with half as many pre-edit reads (`0.50`, `p=0.025`) and searches (`0.51`, `p=0.025`) as loop 1—stronger than the `all units` (`n=7`) shift (`0.64` first edit, `0.63` reads, `0.67` searches). That confirms a large secular time/task-mix confound and validates the decision to keep historical before/after strictly labelled `historical, confounded with time` rather than attributing it to seed or codemap.

---

## What to change

1. **Keep the A/B window open into loop 4 without changing `CLASSIFIER`, `PREREG`, or the bit rule until `n >= 16` per program (with `>= 3` per cell)**. The instrument is working; the only missing piece is live settled `do` volume (6 more open window items—including `T093`, `T102`, `T106`, `T108`, `T116`, `T119`—are already on the board and will lift `claude v2` + `agy v2` quickly). Do **not** switch on the `evidence-pack` seed flag or bump `CLASSIFIER` until the loop-3/4 continuation reaches `final` (`n >= 16`, `>= 3`/cell) on `claude v2` (and ideally `agy v2`).
2. **Exclude `canceled` items from SRM `opened` and `not_settled` counts** (or report `canceled` separately). `T118` was canceled before any run (superseded by `T119`), yet it is counted in `opened` and `not_settled` for `seed_on/map_off`. At larger `n`, canceled items can create false attrition signals in SRM.
3. **Fix `codex` startup failures (`never started`, 4 s / 0 calls)** if `codex` A/B numbers are wanted; both window `codex` runs (`T095`, `T101`) died immediately without making a single call.
4. **Keep `prereg_commit()` fallback in mind (or stamp a build constant) for git-less environments**: `ham compute run` excludes `.git`, so running `ham metrics` directly inside a compute job prints `(landed in unknown)` unless run from a git clone.
5. **Minor cosmetic fix in `metrics.py` `agent_lines()`**: `line()` and `baseline_lines()` format `f"{sec(ms)}s"` when `sec(None) == "n/a"`, producing `"n/as"` (lines 24, 26, 28, 134 of `metrics.0.txt`). Switch those to `sec_s` so missing times print `"n/a"`.
6. **Keep loop 2's offline classifier fixes strictly offline** until the live window closes, as planned, so `claude v2` and `agy v2` do not split across classifier versions.
