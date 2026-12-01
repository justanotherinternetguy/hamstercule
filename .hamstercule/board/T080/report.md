# T080: loop 2 test of track `measure-v2`

I tested this worktree at `6f24ee7` (ham/main with T074 `4503639`, T075 `c893218`, T076 `6f24ee7`, T077 `ee51576` and T078 `5075789` landed). I followed the test in `.hamstercule/board/T073/blueprint.json` and changed no code.

## Results

**What I ran.** I ran two jobs on **pve2-cpu** (Python 3.12.3):

- **Job 1** (`J6da906fb6f75`): `ham compute run --heavy --include F --output F/out -- sh -c "mkdir -p F/out && sh F/test.sh > F/out/job.log 2>&1"`, with F = `.hamstercule/board/T080/files`. `test.sh` does steps (1), (2) and (5) as the blueprint writes them, and calls `analyze.py` for (0), (3) and the audit sample of (4).
- **Job 2** (`J7035b6b070f3`): `test2.sh`. It compares my hand labels with the key (`audit.py`). It also replays v1 and v2 twice more (and once with `PYTHONHASHSEED=0`) and diffs the lines key by key (`repro.py`), to find why (g) failed.

The job's file copy has no `.git`. The commit is this worktree's HEAD, `6f24ee7`. The job log gives the sha256 of `stream.py` (`d63de5bb…`) and the running `RULES_DIGEST` (`1ae79961fc0320d9`).

**Inputs.**
- I staged the 61 logs of `files/manifest.json` (T067's list) from `/home/thinkies/NewGit/hamstercule-agents/{claude,codex,agy}/.ham-node/logs/`. **All 61 of 61 are present and have the same sha256 as the manifest.** I deleted the 25 MB of staged copies after the jobs; the manifest lists them for re-staging.
- `stream_v1.py` = `git show a92090f:hamstercule/stream.py`.
- `t051_baseline.json` = T051's `baseline.json`, byte-identical to T067's copy.
- `ws/` is a copy of T067's `ws/`.

**Logs.**
- `files/out/job.log`: job 1's console.
- `files/out/replay-v1.jsonl` and `files/out/replay-v2.jsonl`: the replays, with traces.
- `files/out/summary.json`: per-program sums, the census check, (3c), (3d) and the invariant counts.
- `files/out/changes.json`: every call whose label or project-edit status changed from v1 to v2.
- `files/out/first_edits.json`: per log, the call that sets the first edit under v1, under v1 with v2's root, and under v2.
- `files/out/sha.json`: the hash check of each log.
- `files/out/audit_blind.jsonl` and `files/out/audit_key.json`: the audit sample without and with labels. `files/audit_labels.json` and `files/hand_labels.txt` hold my hand labels.
- `files/out2/job2.log` and `files/out2/audit_result.json`: job 2's console and the audit result.
- `files/out/metrics.{txt,json,err}`: the `ham metrics` output.
- `files/results.json`: the numbers below.

### (a) Unknown share, and (b) kinds sums and census

| program | logs | calls (v2) | T051 census | unknown v1 (a92090f) | unknown v2 | v2 unknown by rule |
|---|---:|---:|---:|---:|---:|---|
| claude | 22 | 886 | 886 | 161 (18.2%) | **37 (4.2%)** | substitution 28, control-flow 5, ssh 3, inline-script 1 |
| codex | 26 | 352 | 352 | 8 (2.3%) | **3 (0.9%)** | substitution 2, inline-script 1 |
| agy | 13 | 606 | 606 | 22 (3.6%) | **19 (3.1%)** | parse-error 16 (agy's truncated `CommandLine`, K049), substitution 3 |

- Replay lines: v1 61, v2 61, with 0 errors in each.
- The kinds sum to `calls`, and the trace length equals `calls`, on **61/61** logs, in both v1 and v2.
- On every log, v2's call count equals T051's per-log count.
- My per-call capture gives the same trace as the replay command on every log, with 0 calls left unpaired.
- `root_source`: claude `init` 22/22, codex `path` 21 and `none` 5, agy `path` 13/13.

### (c) First edits of T017 and T046, from the v2 replay without `--root`

| log | T051 | v2 `first_edit_ms` | delta | v2 attempt | v1 (a92090f, no root) |
|---|---:|---:|---:|---:|---:|
| T017.do.1 | 391906 | 393261 | **+1355 ms** | 391421 (-485 ms) | 427769 (+35.9 s) |
| T046.do.1.2 | 114301 | 114436 | **+135 ms** | 114186 (-115 ms) | 227873 (+113.6 s) |

Both runs took `root_source: init`. Both first edits are the Claude `Write`/`Edit` calls, now counted because the root is known.

### (d) Claude `do` logs with a null `first_edit_ms`

- v1 (a92090f): **13**.
- v1 with v2's inferred root: **13**. The root alone recovers none of them.
- v2: **7**: T001, T014, T016, T030, T032, T033, T041.
- **T037: v1 null, v2 116183 ms.** The call is `python3 - <<'EOF' p='hamstercule/board.py' …`, and `hamstercule/board.py` is in T037's landed commit `d94714b`.

v2 gives a first edit to 6 logs that v1 left null: T002, T008, T010, T037, T038 and T045. I checked the remaining 7 by grepping each log's Edit and Write calls and reading its v2 trace:

- **6 are correct nulls**: the run never changed a project file.
  - T014, T016 and T030 only wrote `.hamstercule/board/<id>/decision.json` (answers to questions).
  - T032 and T033 only wrote `.hamstercule/board/…` (a report and a plan).
  - T001 wrote to `/tmp` and `.hamstercule/local`, and has no landed commit.
- **1 is a false null: T041.** It landed `hamstercule/selfupdate.py` and `tests/test_compute_cluster.py` (`7b28732`) with one `cd <root> && python3 - <<'EOF'` script of the form `p='hamstercule/selfupdate.py' … open(p,'w').write(…); p='tests/test_compute_cluster.py' … open(p,'w').write(…)`. Under T075's rule, a name assigned twice is unresolved, so the call is an edit without paths and sets no first edit.

So the count as written is 7, not ≤ 2. Measured against the logs that really edited project files, v2 misses 1 log where v1 missed 7.

### (e) Label changes, and the v1-subset invariant

142 calls change label from v1 to v2 (full list in `job.log` and `changes.json`).
- 137 are `unknown` turned into a label. Most come from `shell.python-inline-edit` inside mixed commands.
- **5 go from a v1 label to `unknown`.** All are Claude `( … )` subshell groups under `shell.control-flow`:
  - T001 #3 (mixed);
  - T001 #22 (run, `uv python find 3.11 || (uv python install …)`);
  - T013.do.1 #50 (read, `git log … && (git show --stat … | head; git show …)`);
  - T013.do.2 #11 (mixed);
  - T020.do.1.2 #57 (read, `(git cat-file -e … || git fetch …); git show …`).

  T076 followed its blueprint ("`( ... )` subshell groups stay unknown"), but v1 labelled these groups, so the invariant is broken. **The invariant fails, with 5 unexpected changes.** None of the 5 invents a kind; each loses one.
- No calls changed under `shell.sort-o` or `shell.uniq-out`.
- 1 call keeps its label but stops being a project edit under the same root, through `cd` tracking. It is T013.do.2 #28: `cd …/T013.do/.hamstercule/board/T013/… && cp/mv …`, which v1 with a root counted as a project edit. The cd-tracked exception allows this change, and it is a correction: it moves T013.do.2's first edit from that bookkeeping copy (227.9 s) to the real edit of `hamstercule/executor.py` (22.0 s).

### (f) Blind audit

The sample has 90 random calls (30 per program, `random.Random(2)`) and all 12 calls that v2 newly labels `edit` (fewer than the cap of 60), 102 in total, shuffled. I labelled each call from `audit_blind.jsonl` alone, before I opened `audit_key.json`. I did see the job's per-rule counts first, but no per-call labels. My conventions are in `audit_labels.json`: the codebook's taxonomy for named programs, and what the call actually did for scripts.

| program | v2 agrees | v1 agrees (same sample) | v2 misses |
|---|---:|---:|---|
| claude | **29/30** | 24/30 | A093 `for f in …; do echo "$f: $(grep -rnw …)"; done`: unknown (substitution), hand: search |
| codex | 29/30 | 29/30 | A096 `ham task show T029`: other, hand: read (a taxonomy difference; the kind is not wrong) |
| agy | 28/30 | 28/30 | A028 and A057: `ham compute run -- …` cut off with `…` → parse-error unknown, hand: run |

- **Precision of the new `edit` labels: 12/12 = 1.00.** By rule: `python-inline-edit` 7, `mkdir+python-inline-edit` 2, `redirect+python-inline-edit` 1, `mkdir+redirect+python-inline-edit` 1, `redirect` 1. Six of the 12 are project edits.
- **False project first edits: 0.** v2 newly sets or moves earlier the first edit of 10 Claude logs. Each first-edit path is in the task's landed commit (`git log --grep <id>`, `git show --stat`):

  | log | path | commit |
  |---|---|---|
  | T002 | `tests/test_fix_e.py` | f660d22 |
  | T008 | `plan.md` | 0165191 |
  | T010 | `hamstercule/render.py` | e37dc67 |
  | T013.do.1 | `hamstercule/compute.py` | 48b69e3 |
  | T013.do.2 | `hamstercule/executor.py` | 48b69e3 |
  | T036 | `hamstercule/loop.py` | b230074 |
  | T037 | `hamstercule/board.py` | d94714b |
  | T038 | `INFO.md` | 235d871 |
  | T045 | `hamstercule/board.py` | 9e96d04 |
  | T048 | `hamstercule/hub.py` | c5798a0 |

### (g) Reproducibility

Two v2 replays in job 1 had sha256 `b1b50ee5284c19a84be5505067d33d2cf0550821e343fdbc643a3aaf91b9f11c` and `0692d8567f7b807ae6f644031de36b269ab3d8a12afe8c87a5020b03b24f55f4`. **They are not byte-identical.**

Job 2 found the cause. On all 61 lines, the only key that differs is `run`: `Activity.begin` sets it with `uuid.uuid4().hex[:12]`, and replay writes it into every line through `measure()`. The same holds for v1 (a92090f). With `run` removed, the two v2 replays, the two v1 replays, job 1's replay against job 2's, and a `PYTHONHASHSEED=0` replay are all identical. The labels, rules, counts and times are deterministic, but the replay as specified is not byte-identical.

### (h) `ham metrics` on the copied workspace

I copied the v2 replay (all 61 lines) to `ws/.hamstercule/measure/baseline.jsonl`. That is the path `ws.p("measure", "baseline.jsonl")` reads; the blueprint's `F/ws/measure/` is not where metrics looks.

- `env -u HAM_ROOT python3 -m hamstercule -C F/ws metrics` and `--json` both exit 0, with empty stderr.
- The text shows `Baseline (.hamstercule/measure/baseline.jsonl: 61 log(s), 0 bad line(s) skipped)` and drift lines per program: runs by version `none`, rules digest same (`1ae79961fc0320d9`), and roots guessed (claude 0/22, codex 26/26, agy 13/13).
- The JSON has the per-program baseline summary. For Claude: v2, 22 logs, median first edit 116183 ms, median unknown share 2.4%, `no_first_edit` 7.
- **No version-split Agents lines and no 2x2 block appear.** `by_program`, `ab` and `ab_pooled` are `{}` because T067's event log has 0 `agent_measure` events (`no measured runs yet`).
- The comparison prints `after - before:` with nothing after it. It prints neither deltas nor "not compared".

So (h) is **partly**: the command runs, and the baseline and drift lines are right. The version split, the 2x2 cells and the "not compared" line could not be seen on this fixture, and the empty-runs case leaves a dangling header.

### Also seen

- Codex and agy logs carry no event timestamps: `elapsed_ms` is null in 26/26 and 13/13 logs. Their first edits are null in v1 and v2 alike, so the before/after table can only time Claude from these logs.
- v1's first edit in T020.do.1.2 is a `mv compute-out/… .hamstercule/…`. The moved-away source under `compute-out/` counts as a project edit. This happened before the track and is unchanged.

## Verdict

**partly.** Criteria (a), (b), (c) and (f) pass, and they show the main claim. Criteria (d), (e) and (g) fail as written, and (h) is partly.

- **Pass (a):** Claude's unknown share falls from 18.2% to 4.2%, and Codex (0.9%) and agy (3.1%) do not rise.
- **Pass (b):** kinds sum to calls on 61/61 logs, and the call counts equal the census.
- **Pass (c):** without `--root`, T017 is +1.36 s and T046 is +0.14 s from T051.
- **Pass (f):** Claude agreement is 29/30 (24/30 for v1 on the same sample). New-edit precision is 1.00, and there are 0 false project first edits among the 10 new or earlier first edits, all checked against the landed commits.
- **Fail (d):** 7 nulls remain, not ≤ 2. 6 of the 7 are runs that never edited the project, so the "7 → ≤ 2" target assumed the wrong starting set. But one real miss remains (T041, a reassigned path name). T037 is fixed.
- **Fail (e):** 5 calls that v1 labelled now become unknown. They are subshell `( … )` groups, which the blueprint wrongly believed v1 left unknown. This is a small loss of coverage, not invented labels.
- **Fail (g):** replays differ only by the random `run` id. The classifier output is deterministic, but the files are not byte-identical.
- **Partly (h):** `ham metrics` runs and shows the baseline and drift lines. The 2x2 block and the version lines cannot appear without measured runs, and the before/after line is empty.

## What to change

1. **Make replay byte-reproducible.** In `stream.replay`, set the run id from the log (for example, the first 12 hex characters of the sha256 of its bytes) or leave `run` out of the replay line. The one-line test is "two replays are byte-identical". Until then, compare replays with `run` removed.
2. **Give `( … )` subshell groups back their v1 labels.** Classify the commands of a group as ordinary stages, as the `for`/`if` bodies are, with `cd` not leaking out. That clears all 5 invariant breaks. Add the 5 commands above to the v1-subset test table, which missed them.
3. **Make the inline-Python name resolution flow-sensitive for straight-line module code.** Resolve each use against the last assignment before it (T041's `p=…; write; p=…; write`), and keep names unresolved only when assigned inside loops, branches or functions. That recovers T041, the one real null left.
4. **The largest remaining Claude unknown is `shell.substitution` (28 of 37).** Most are `$(…)` inside `echo` or a `for` body (A093). Classifying a substitution's inner command and merging it, as `ssh` does, is the next step.
5. **Keep** root inference from `init`, the inline-Python rule, `cd` tracking, `RULES_DIGEST` and the baseline drift lines. All behaved as designed, and the new edit labels were correct on every case I checked.
6. **Metrics:** when no live runs exist, print one "no live runs: not compared" line instead of the empty `after - before:` header. Exercise the 2x2 and version lines on a fixture with `agent_measure` events, because the loop-1 event log has none. The blueprint's path `F/ws/measure/baseline.jsonl` should read `<ws>/.hamstercule/measure/baseline.jsonl`.
7. **Fix the "7 → ≤ 2" criterion.** Count only logs whose task changed project files (landed commit, or project-file edits in the log): v1 has 7 such nulls and v2 has 1.
