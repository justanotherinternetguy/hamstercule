# T117: Loop 3 evidence-pack, test

## Results

**What ran.** No project code was changed. Two jobs ran on the cluster, and nothing ran on this machine.

- **Job `Jece45775b05e`: the blueprint's test, run as one job.**
  - Machine: pve2-cpu, 20 cores, Python 3.12.3, git 2.43.0.
  - Command: `ham compute run --heavy --ram 12 --output .hamstercule/board/T117/files/out -- sh .hamstercule/board/T117/files/job.sh`.
  - Code: the worktree at **85058f3**, where T113 landed.
  - `job.sh` runs `python3 tests/run.py -j 16`, then `files/verify_pack.py`, with `PYTHONPATH=$PWD` (K114).
  - `verify_pack.py` clones a `git bundle` of HEAD twice: `r_base` at **53bc0b3** (T099's slice) and `r_head` at **85058f3**.
  - It runs `python3 -m hamstercule.seed replay` with `--pack` 0, 4500, 6000 and 9000 on both clones.
  - It also runs the same replay without `--pack` using 53bc0b3's own package, on both clones.
  - It then checks byte identity, `choose()` and AST exactness in-process.
- **Job `J7452b1e05427`: a diagnostic added after the test.** It ran `files/diag_hunks.py` on pve1-gpu as a CPU job. It sorts every hunk the 6000-byte pack missed by where the hunk lies.

**(1) Full suite.** `531 tests in 44s on 16 workers ... OK`, exit 0 (`files/out/suite.txt`).

**(2) Acceptance on 53bc0b3, held-out tasks > T072, `replay --pack 6000`** (`files/out/base_6000.json`):

| Measure | Result | Bar |
|---|---|---|
| Tasks | 13 | 13 |
| Pooled hunk coverage | **0.329** (84/255) | ≥ 0.30 (T099: 0.314–0.329) |
| Mean pack bytes | 5,978.7 | ≤ 6,000 |
| Max pack bytes | 6,000 | ≤ 6,000 |
| Function hit@1 | **8/13** | ≥ 8/13 |
| Function hit@3 | 12/13 | none set |

Over all 52 tasks: 0.189 coverage (159/841), hit@1 25/52, hit@3 36/52, max 6,000 B. This matches T113's own replay exactly.

**(3) AST exactness on 53bc0b3, all 53 landed tasks.** I recomputed every pack in-process. Each body or signature entry was checked four ways:
- its `:start-end` header equals the entry's line and end;
- that span is an `ast` def, async def or class of that name, in the file read with `git show <parent>:<path>`;
- a body is byte-equal to those lines of the file;
- a signature's first line is the def or class line.

| Budget | Entries checked (body + signature) | Exact | Test lines | Largest pack |
|---|---|---|---|---|
| 6000 | 444 (174 + 270) | **444, 0 mismatches** | 103 | 6,000 B (0 over budget) |
| 4500 | 423 | 423 | 103 | 4,500 B |
| 9000 | 581 | 581 | 103 | 9,000 B |

For each of the 52 tasks with gold, the replay's pack bytes and covered-hunk count equal my in-process numbers at every budget.

**(4) With the flag off, today's seed is unchanged.**
- **Text and rank.** On all 53 landed tasks at 53bc0b3, `old.text(sd) == new.text(sd)` holds 53/53. `old.rank(...)` equals `new.rank(...)` minus `order` 53/53. No seed has a `pack` key. The largest text is **1,485 B**, and none is over 1,500.
  - The same holds for all 60 landed tasks at 85058f3: 60/60.
  - "Old" means `files/_in/seed_53bc0b3.py`.
- **Replay without `--pack`.** The new code's result equals 53bc0b3's own code row for row, at both commits:
  - at 53bc0b3: fused R@5 0.761, hit@5 0.981, MRR 0.823; named R@5 0.587;
  - at 85058f3: fused R@5 0.775, hit@5 0.983; named R@5 0.610.
  - The non-pack fields of every `--pack` replay also equal the plain replay.
- **`choose()`.** I passed every task's title and body to the new `choose()` with six settings: `ws` without `cfg`, `{}`, `{"board": {}}`, `seed_pack` 0, `False` and `"0"`.
  - For all six, the result dict and the text equal 53bc0b3's `choose()` (53/53), and none has a `pack` key.
  - With `seed_pack = 6000`, 53/53 get a pack. Today's section is the exact prefix of the text, the header appears once, and the largest pack is 6,000 B.
- **Live prompts.** I read the files in the worktree; nothing was run.
  - `.hamstercule/config.toml` has no `seed_pack`.
  - None of the 114 `.hamstercule/prompts/*.do.md` files has a line that starts with `## Code to start from`. The string appears only inside quoted task text (T112, T113, T117).
  - T113 landed at 20:56:16Z (`task_completed`). The last do tasks opened before it, T110 and T111, at 20:55:25Z. The only task opened since is T117.do, a research task with no seed. So no do prompt has been issued with the new code yet. This check passes with zero tasks to check.

**(5) Budget curve, and the first look at fresh tasks.** "Per 1000 B" is the pooled coverage divided by the mean pack in thousands of bytes. Function hit@k does not depend on the budget.

| Budget | Held out > T072 @ 53bc0b3 (n=13) | per 1000 B | All @ 53bc0b3 (n=52) | per 1000 B | **Fresh > T089 @ 85058f3 (n=7)** | per 1000 B |
|---|---|---|---|---|---|---|
| 4500 | 0.255 (65/255) | **0.0571** | 0.138 (116/841) | 0.0309 | 0.097 (14/144) | **0.0217** |
| 6000 | **0.329** (84/255) | 0.0550 | 0.189 (159/841) | **0.0316** | 0.097 (14/144) | 0.0162 |
| 9000 | 0.353 (90/255) | 0.0394 | 0.221 (186/841) | 0.0246 | 0.146 (21/144) | 0.0162 |

- On the held-out tasks, coverage per byte is flat from 4500 to 6000 and falls at 9000.
- Going from 6000 to 9000 buys 6 more held-out hunks for 3 KB. Going from 4500 to 6000 buys 19 for 1.5 KB.
- On the fresh tasks, function hit@1 is 4/7 and hit@3 is 6/7.

At 85058f3 the post-T089 slice has 7 tasks. Per task at 6000 B (`files/out/head_6000.json`):

| Task | Hunks covered | Hit@1 | Hit@3 | Top function in the pack |
|---|---|---|---|---|
| T105 | 0/9 | 0 | 0 | `selfupdate.py:git_common` |
| T095 | 0/10 | 1 | 1 | `drive.py:run_task` |
| T101 | 0/14 | 0 | 1 | `cli.py:cmd_hub` |
| T092 | 1/54 | 0 | 1 | `engine.py:slots` |
| T114 | 2/9 | 1 | 1 | `board.py:busy_scopes` |
| T109 | 5/32 | 1 | 1 | `metrics.py:ab_block` |
| T113 | 6/16 | 1 | 1 | `seed.py:text` |

- Four of the 7 fall below the lowest held-out task (T085, 0.071), and six fall below the held-out median of 0.333.
- The mean per task is 0.110, against 0.330 for the held-out tasks.
- Without T092: 13/90 = 0.144.

**Where the missed hunks lie, at 6000 B** (`files/out/diag_hunks.json`). Each hunk is counted once, in the first class that fits:

| Where the hunk lies | Held out @ 53bc0b3 (255) | Fresh @ 85058f3 (144) |
|---|---|---|
| Covered by the pack | 84 (0.329) | 14 (0.097) |
| A function of ≤ 80 lines in a seeded file, not packed | 74 (0.290) | **56 (0.389)** |
| A function given only its signature | 38 (0.149) | 27 (0.188) |
| Module level | 39 (0.153) | 17 (0.118) |
| A file not among the seed's 5 | 3 (0.012) | 17 (0.118), 14 of them T092 |
| A function of > 80 lines, not packed | 7 (0.027) | 8 (0.056) |
| A class body, outside any method | 10 (0.039) | 4 (0.028) |
| A function packed whole, the hunk running past its end | 0 | 1 |

**Pre-edit reads.** This is an extra check, not in the blueprint. I scored T099's 37 pre-edit read units (saved logs of T057, T060, T061, T074, T077 and T084) against T113's actual pack at each task's parent. A unit counts as answered when at least half of its lines are packed, which is T099's rule:

| Budget | Answered | Touched at all |
|---|---|---|
| 4500 | 2/37 | 14 |
| 6000 | 2/37 | 11 |
| 9000 | 6/37 | 16 |

I did not re-score the searches.

**Logs** (all under `files/`):
- `job.log`: the whole job output.
- `out/env.txt`: the machine and the exit codes. Suite 0 in 45 s, verify 0 in 49 s.
- `out/suite.txt`.
- `out/summary.txt`: the criteria, tables and per-task rows.
- `out/verify.json`: every count, plus the mismatch lists, which are empty.
- `out/{base,head}_{0,4500,6000,9000}.json` and `out/old_{base,head}_0.json`: the full replays.
- `out/diag_hunks.json` and `diag.log`.
- Scripts: `verify_pack.py`, `diag_hunks.py`, `job.sh`.
- Inputs: `_in/seed_53bc0b3.py` and `_in/t099_units.jsonl`.
  - I deleted the 2.9 MB `_in/repo.bundle` and the 1.8 MB `_in/board/` copy after the jobs.
  - To rebuild them: `git bundle create files/_in/repo.bundle 85058f3`, and copy `.hamstercule/board/T*.json` and `T*/report.md` into `_in/board/`.

## Verdict

**works**: success criteria (1) to (4) hold, and (5) is reported.

- **(1)** 531 tests pass.
- **(2)** On held-out tasks at 53bc0b3 and 6000 B: coverage 0.329 (bar ≥ 0.30), mean pack 5,979 B, max pack 6,000 B, function hit@1 8/13 (bar ≥ 8).
- **(3)** 444 of 444 `:start-end` headers match the AST, with 0 packs over budget. The same is true at 4500 and 9000.
- **(4)** With the flag off:
  - today's seed text is byte-identical on 53/53 tasks at 53bc0b3 and 60/60 at 85058f3, with a maximum of 1,485 B;
  - replay without `--pack` equals 53bc0b3's;
  - `choose()` equals 53bc0b3's under six off settings;
  - no live prompt has the section (no do task has been issued since the landing, so that check had nothing to check).
- **(5)** The curve and the fresh slice are reported above.

There is a limit to what "works" covers. The 0.329 is in-sample. T099 designed the pack (the named-first order and the 6 KB budget) on these same held-out tasks, and the build reproduces its number exactly. On the first 7 tasks that landed after that design, pooled coverage is **0.097**, a third of the prediction. The criterion explicitly does not fail on post-T089 variance, and 7 tasks is a small sample. The function ranking held up (hit@1 4/7, hit@3 6/7); what fell is how much of what the agents changed fits in 6 KB.

## What to change

- **Keep the pack off by default as it landed.** It is safe to leave in: every off path is byte-identical, it reads no blobs when off, and its replay scoring is exact.
- **Before loop 4 switches it on, change the prediction, not the code.**
  - Carry the fresh-slice number (about 0.10 coverage at 6 KB, n=7) alongside the in-sample 0.33.
  - Re-run `python3 -m hamstercule.seed replay --repo <HEAD clone> --board <board> --pack 6000` as tasks land, and grow the `post_t089` slice. Do not tune on it.
  - Measured against what agents actually read, the pack answers 2 of 37 pre-edit read units at 6 KB. That makes T099's live bar (a median drop of ≥ 3 pre-edit reads and searches per task) unlikely to be met.
  - Pre-register a smaller effect, or treat the arm as a test of whether agents read less, with no effect expected.
- **Budget: 4500–6000, not more.**
  - Coverage per byte is flat or best at 4.5–6 KB on every slice.
  - 9000 buys 6 held-out hunks for 3 KB.
  - On fresh tasks, 6000 covers no more than 4500.
  - If loop 4 wants the cheaper arm, 4500 loses 19 of 84 held-out hunks but nothing on fresh tasks.
- **The misses are about which functions are picked, not how they are shown.**
  - Most missed hunks sit in short functions of the files the seed already picked, which the pack never reached: 29% of held-out hunks and 39% of fresh hunks.
  - Files outside the seed account for 1% and 12%.
  - A next loop could try ordering functions by co-change with the named symbols, or same-file neighbours of the top hit, before more bytes. This is untested.
  - Do not try callers or outlines; T099 found no gain in either.
- **The ladder is not monotone in budget.** A larger budget fits more whole bodies early and then has room for fewer signatures later: 282 signatures at 4500, 270 at 6000. Read units touched fell from 14 to 11 between 4500 and 6000. Hunk coverage still rose. If a budget sweep matters, a two-pass ladder would make each budget's pack a superset of the smaller one: signatures for the ranked list first, then upgrade the top ones to bodies. This is untested.
- **Diagnosis tools.** `files/diag_hunks.py` sorts missed hunks by where they lie, and `files/verify_pack.py` rechecks exactness and identity. Both run against any bundle.
