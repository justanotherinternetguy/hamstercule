# T067: loop 1 test of track `measure`

Tested from this worktree at `a92090f` (ham/main with T063 `5a5c680`, T065 `c6163bd` and T064 `a92090f` all landed). I changed no code.

## Results

**What I ran.** I put the whole test in one script, `files/test.sh` (it calls `files/analyze.py` and `files/audit.py`), and ran it as one job:
`ham compute run --heavy --include F --output F/... -- sh -c "sh F/test.sh > F/job.log 2>&1"`.
The final run was job `Ja6ec217eefbe` on **pve2-cpu** (Python 3.12.3). An earlier job, `Jad7e07d5c856`, ran the same script without the audit step and gave the same numbers. Step (A) uses the blueprint's command exactly as written: `for p in claude codex agy; do python3 -m hamstercule.stream replay $p F/raw/$p/*.json --calls; done > F/replay.jsonl`.
The job's file copy has no `.git`, so `job.log` shows `commit n/a`. The commit is this worktree's HEAD, `a92090f`.

Logs and outputs:
- `files/job.log`: the whole console output.
- `files/replay.jsonl`: one line per log, with its trace.
- `files/summary.json`: sums per program and per log, (B), and the second replay with the worktree root.
- `files/sha.json`: the hash check of every log.
- `files/audit_sample.jsonl`, `files/audit_labels.json` and `files/audit_result.json`: the hand audit.
- `files/metrics_landed.{json,txt}`: the landed `ham metrics`.
- `files/ws/`: the copy of the event log that the metrics ran on.

I copied the 61 staged logs (`F/raw/`, 25.6 MB) from `/home/thinkies/NewGit/hamstercule-agents/{claude,codex,agy}/.ham-node/logs/` and deleted them after the job, to keep the hand-in small. `files/manifest.json` lists them, so they can be staged again.

### (A) Replay with the production classifier (CLASSIFIER = 1)

- **Hashes:** all 61 of 61 logs have the same sha256 as T051's manifest.
- **Sums:** all 61 lines replayed with 0 errors. On every line, the kinds add up exactly to `calls`, and the trace length equals `calls`.
- **Second replay:** my second replay (it keeps full arguments for the audit) gives the same trace as the blueprint's command on every log.

| program | logs | calls (replay) | T051 census | gap | unknown only | T051 research unknown | mixed | R / S / E / X / O / U / M |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| claude | 22 | 886 | 886 | 0.0% | **18.2%** | 25% | 29.8% | 172 / 160 / 98 / 18 / 13 / 161 / 264 |
| codex | 26 | 352 | 352 | 0.0% | **2.3%** | 8% | 38.1% | 69 / 22 / 60 / 23 / 36 / 8 / 134 |
| agy | 13 | 606 | 606 | 0.0% | **3.6%** | 4% | 2.3% | 321 / 118 / 106 / 5 / 20 / 22 / 14 |

The call count of each log also equals T051's count for that log.

Where the `unknown` labels come from, by rule:
- **claude:** `shell.inline-script` 103, `shell.substitution` 28, `shell.control-flow` 19, `shell.unrecognised:ssh` 6, `shell.too-long` 5.
- **codex:** inline-script 6, substitution 2.
- **agy:** `shell.parse-error` 16, substitution 3, control-flow 3.

**Hand audit.** For each program I drew 30 calls with `random.Random(56)`: first 10 shell commands, then 20 from the remaining calls. The 30 calls hold 28 shell commands for claude, 27 for codex and 16 for agy. I labelled each call from its full arguments in two ways:
- **codebook:** the label the rules in `stream.py` give when I apply them by hand. Under these rules, an inline script, a substitution or a loop is `unknown`.
- **actual:** what the call really did.

| program | agreement with the codebook | agreement with what the call did | calls given a wrong kind |
|---|---:|---:|---:|
| claude | 30/30 (100%) | 21/30 (70%) | 0/30 |
| codex | 30/30 (100%) | 28/30 (93%) | 0/30 |
| agy | 30/30 (100%) | 29/30 (97%) | 0/30 |

Every disagreement on "actual" is a call the classifier left as `unknown`. Most of the Claude ones are `python3 - <<EOF` scripts that edit project files (claude-15, -22, -26).

Limits of this audit: I am a Claude agent, which is the same model family as the classifier's author. I also saw the classifier's label while I labelled, so the audit was not blind.

### (B) First edit for T017 and T046 (claude)

| log | target (T051) | `replay` as shipped (no root) | replay with the task's worktree as root |
|---|---:|---:|---:|
| T017.do.1.json | 391906 | 427551 (**+35.6 s**) | 391421 (−0.49 s), success 393261 |
| T046.do.1.2.json | 114301 | 227604 (**+113.3 s**) | 114186 (−0.12 s), success 114436 |

`stream.replay()` builds `Activity()` and `Stream()` with no `root`. Then `Activity.project_edit` skips every absolute path. Claude's `Write` and `Edit` calls always give absolute paths, so the replay CLI never counts them as project edits, and it lands on a later edit with a relative path.

In the second replay I gave the worktree root found in the log, which is what the node passes (`node.py:1079`, `stream.Activity(ws.root)`). There, the first edit is `Write: hamstercule/selfupdate.py` (call 23) for T017 and `Edit: hamstercule/httpd.py` (call 13) for T046. Both are within 2 s of T051's numbers.

Across all 22 Claude logs, the rooted replay matches T051 to within 1 s on T013.1, T017, T020.1, T036, T046.1, T046.1.2 and T048. It differs on these logs:
- **T001, T002, T013.2, T020.1.2, T032, T033:** T051 counted edits outside the project (in `/tmp/...` or `.hamstercule/board/...`). The landed rule leaves these out on purpose.
- **Seven Claude do logs with no first edit at all:** T002, T008, T010, T037, T038, T041 and T045. I checked T037 in full. It landed `d94714b`, which changes 18 files, and every one of its edits was a `python3 - <<'EOF' ... open(p).write(...)` script, labelled `unknown`. So `first_edit_ms` is null for a task that landed code. For the other six I only counted lines with inline Python writes (1 to 7 each); I did not check what they wrote to.

Codex and agy logs have no `timestamp`. So the replay cannot time them: `elapsed_ms` is null on all 39 of these logs, the same as in T051. A live node times them with its monotonic clock, but no live run has been measured yet (see C).

### (C) Measured runs at the hub after landing

This part could not be measured. I checked:
- **The installed `ham` is old.** It is `/home/thinkies/NewGit/hamstercule` at `9e96d04` (T045), and its `ham metrics --json` has no `agents` section.
- **The worker nodes run that old code.** All three (claude, codex, agy) started at 11:51:55 today with `PYTHONPATH=/home/thinkies/NewGit/hamstercule`, the T045 checkout. `stream.py` and `node.py` there contain no `measure`, so no heartbeat carries one.
- **No measures are in the event log.** This lease's copy of the hub's `events.jsonl` (1325 lines, up to my lease at t=1796147886) has 0 `agent_measure` events and 0 `agent_activity` events with a `measure`.
- **The landed `metrics.py` shows nothing to measure.** Run on that copy, it prints `Agents (per run, measured on the node): no measured runs yet`, with 58 older tasks and 2171 calls that have no measure.

I did not wait 24 h for 6 do tasks. As long as the nodes run T045, every new task would also have no measure, and the nodes do not update themselves (K047). This was a small choice and can be undone: run C again once the nodes restart.

Measured result: 0 handed-in do tasks after landing have an ended measure, and there is no per-program row to show.

As a stand-in for C's consistency checks, I checked the final measure of each of the 61 replayed runs:
- Every run is `ended`, and kinds always add up to calls.
- `first_edit_ms` is never greater than `elapsed_ms`.
- 39 runs fail `elapsed_ms > 0` only because those logs have no timestamps.

**Medians beside the sent-back numbers.** `ham metrics` has no per-program medians to show yet. For reference, the whole board: 50 tasks completed, 8 sent back (rework rate 14%: conflict 3, check 4, other 1). The baseline from the production classifier's replay for claude (22 logs, with root):
- calls: median 33.5
- elapsed: median 266 s
- first edit: median 176 s (n=9 runs with an edit)

T051's own table is in `.hamstercule/board/T051/files/baseline-tables.md`. Its census per program (886 / 352 / 606 calls) and its unknown shares (25% / 8% / 4%) are in the table under (A).

## Verdict

**partly**

- **(A) passes.** Kinds add up exactly on all 61 logs, calls match the census with a 0.0% gap on logs with identical hashes, unknown-only is 18.2% / 2.3% / 3.6% (all ≤ 20%), and audit agreement with the codebook is 100% for each program. Two caveats: the audit was not blind, and Claude's agreement on what calls really did is only 70%, all of it from calls left as `unknown`.
- **(B) fails as the replay command ships.** It is off by +35.6 s and +113.3 s, and the earlier calls it misses are real project edits (`Write: hamstercule/selfupdate.py`, `Edit: hamstercule/httpd.py`). They are skipped only because `replay` passes no root. With the root that the live node passes, both are within 0.5 s. So the timing logic is right, and the replay CLI is wrong for Claude.
- **(C) fails.** No run after landing has a measure at the hub (0% against the ≥ 90% needed), and `ham metrics` shows no per-program row. This is because the worker nodes still run T045 code. I found no fault in the landed code here, but nothing measured end to end.

A separate problem with the track's goal: Claude's time to first edit is null when its only edits are inline Python scripts. On the archived logs this hits 7 Claude do logs, including T037, which landed code.

## What to change

1. **Restart the worker nodes on the landed ham/main before the next measurement**, then run (C) again. Better: make worker nodes update themselves, or have the hub reject or flag heartbeats from nodes too old to measure. Until then, the track gives no live numbers.
2. **Fix `python3 -m hamstercule.stream replay`:** give it a `--root` option, or infer the root from the log (Claude's `system/init` `cwd`, or the `.ham-node/wt/<task>` prefix). Without it, Claude's first edit is wrong on every log that edits with absolute paths.
3. **Count inline-script edits for the first edit.** Recognise the common pattern `python3 - <<EOF` with `open(p,'w')`, `write_text` or `Path(p)` on a literal relative path, as an edit attempt with that path (a new rule and a new CLASSIFIER version). Or fall back to the files the node sees changed, for example `git status` at each beat, to time the first change. Without this, Claude's medians are biased: they leave out the runs that edit in this way.
4. **Keep:** the classifier itself, which gave 0 wrong kinds in 90 calls and matched the census exactly; the separate `unknown` and `mixed` labels; and the rule that a project edit leaves out `.hamstercule/` and `/tmp`, which explains every other difference from T051.
5. **To lower Claude's 18% unknown share:** treat `ham` called in a `for` loop as read (19 control-flow calls), and treat `ssh host 'cmd'` as the kinds of its inner command (6 calls).
6. **For the next audit:** have it done blind by an agent of another model family.
