# T066: loop 1 test of track `task-seed`

## Results

**What I ran.** The worktree is at HEAD `d5c80e3` (T060 landed; T059 `a0e6879` and T061 `49a0e4e` are below it). I put the whole test in one
script, `files/test.sh`, with the live check in `files/live.py`, and sent it as one `ham compute run` job. It ran on
**pve1-cpu** (Python 3.12.3). It ran twice: the first job was Jb77ddad9fafe. I deleted its copied-back outputs by mistake
before saving them, so I ran it again as job Jf1e70e1a5095, which gave the same numbers. The job ran these steps:

1. Offline replay: `python3 -m hamstercule.seed replay --repo files/_in/repo.bundle --board files/_in/board --out files/out/replay.json`.
   The inputs were a git bundle of HEAD, copies of every `board/T*.json`, and every `board/T*/report.md` in its `Tnnn/report.md` layout.
2. Live check: `files/live.py` reads copies of `.hamstercule/events.jsonl` and `.hamstercule/prompts/*.do.md`. For each task
   opened after T060's `task_completed` event, it checks for `## Where to start` and measures the section in bytes. It also
   collects the `seed_scored` events.
3. `python3 tests/run.py -j 16 test_seed`.

The inputs were staged in `files/_in` (about 4.4 MB) and removed after the run. To rebuild them, follow the blueprint's step (1) and also copy
`events.jsonl` and `prompts/*.do.md` into `files/_in/`.

**(1) Offline replay** (`files/out/replay.json` has a row for each task; the summary is in `files/out/job2.log`):

| ranking | n | R@5 | hit@5 | P@5 | MRR |
|---|---|---|---|---|---|
| fused seed | 35 | **0.609** | **0.914** | 0.371 | 0.713 |
| paths named in the task (baseline) | 35 | 0.437 | 0.686 | 0.246 | 0.574 |

- The fused seed's R@5 is 0.172 above the baseline. The largest replayed seed section was **1460 bytes**, under the 1500-byte cap.
- On the 32 tasks before T053 the fused seed scores R@5 0.630 and hit@5 0.938, the same numbers T059 reported. So the
  instrument reproduces. The three newest tasks pull the mean down: T057 0.5, T060 0.667, and **T061 0.0**.
- The fused ranking is better than the baseline on 15 tasks and worse on 1, T061. T061's text names
  `hamstercule/instructions.py` first, which is the only file it changed. But the text also names 13 other files, and the
  fusion put hub-wide files above it: `board.py`, `cli.py`, `hub.py`, `INFO.md` and `ws.py`. The baseline scores 1.0 on T061.
- The seed gets no file right (hit@5 = 0) on T015, T049 and T061. T015 and T049 name no files, and both changed
  `httpd.py`/`hubs.py`, files the text describes only in prose.

**(2) Live** (`files/out/live.json`). T060 landed at t=1796146597. Since then only one task has opened: T066 itself, which
has kind `research`, not `do`, so it gets no seed by design. Its prompt has no `## Where to start` section, as expected. There are **0 live
`do` prompts** to check and **0 `seed_scored` events**, so there is no seeded or off count, no mean recall5 and no mean hit.
Nothing in the workspace shows whether the hub process is running the T060 code.
`config.toml` sets no `seed_*` keys, so the defaults apply: seed on, A/B split off.

**(3) test_seed**: `7 tests in 1s on 16 workers ... OK` (exit 0) on both jobs.

## Verdict

**partly.** Measured against the blueprint's success criteria:

1. Met, narrowly. n = 35 ≥ 31, fused R@5 0.609 ≥ 0.60, hit@5 0.914 ≥ 0.90, and the gain over the baseline is +0.172 ≥ 0.10.
   The R@5 margin is only 0.009. It was 0.030 at 32 tasks and fell as tasks landed, so a few more tasks like T061 would
   drop it below the bar.
2. Met for the replay: the largest section is 1460 bytes ≤ 1500. The live half could not be tested, because no `do` task has been
   issued since the wiring landed.
3. Met: test_seed passes, 7/7.
4. No verdict: there are 0 `seed_scored` events, fewer than the 5 the criterion needs.

The offline instrument works and reproduces T059. The wiring itself, meaning the seed in real do prompts and the
`seed_scored` logging on landing, has evidence only from its unit tests, not from the live run. That is why this is not `works`.
`files/results.json` says `"passed": false` for the same reason.

## What to change

- **Keep files the text names by path at the top.** On T061 the fusion lost the one named file to hub-wide files that
  all three lists rank high. Two options: list path-named files before the RRF result (up to 2 of them), or give a
  path mention more weight than an identifier mention. Re-run the replay and check that T061 recovers without
  costing others. T053 found that the paths-named list alone gives R@5 0.41.
- **Watch for the margin shrinking.** Fused R@5 went from 0.630 to 0.609 with three new tasks. The `measure` track should
  record replay R@5 at each loop. If it drops below 0.60, look at the history signal first, because new tasks change
  files that the history has not seen.
- **Prose-only tasks miss** (T015, T049: HTTP or several hubs, described without file names). A small table mapping
  words to modules, built from module docstrings, might help. The codemap's one-line module descriptions are an
  obvious source. Try it in the replay before wiring it in.
- **Re-run part (2) once several `do` tasks have landed after T060.** Confirm the prompts carry the section and that
  `seed_scored` events appear. If `seed_ab` is wanted for the `measure` track, turn it on in `config.toml`; it is off now.
- Leave the 1500-byte cap where it is. The largest seed is 1460 bytes, so `text()` already trims notes at that size.
