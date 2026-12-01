## What changed

A board task's prompt now says each rule once and leaves out what does not apply to its task.

- `hamstercule/prompts/board_frame.md`: 8 rules are now 4 short ones, and the opening says `ham here means <path>` once instead of spelling out the full path about 10 times. Removed here because they are said once elsewhere:
  - "Never edit protected files" and "never push": these are in Must / Must not. The hub adds a push rule there only when the problem statement has none.
  - "Flag a wrong check": now only in prompts that have a check (`do` with a check, and intake).
  - "Look at notes": joined to the closing `ham check` line.

  The task text now starts after about 2 KB instead of 5.5 KB. "This task" is two sentences.
- `board_do.md`: shorter. T025's `ham copy` bullet (landed on ham/main as b1d05ca) merges cleanly into it: I kept the two lines around its insertion point and checked with `git merge-tree --merge-base 845da66 b1d05ca <this change>` (rc 0). The check line comes from `board.prompt`:
  - With a check: it names the check and its command, says how to flag the check, and tells the agent to run its change through `ham compute run` when the run has a cluster.
  - Without a check: one line.
- `board_research.md`: the "only the report and files/ are handed in" rule is no longer repeated (it is in Must not, `checked`). The 1.9 KB X/HN/Reddit/YouTube table is now one line pointing at `rsrc --help`. Scout keeps the full table.
- `render.compute_text(ws, full=True)`: one short paragraph. It keeps the run owner's rule ("No run happens on this machine": every test, lint, build, install and script goes through `ham compute run`), the cluster-unreachable rule, and the queue rule. Board tasks get the machines on one line plus `ham compute status`. Round and plan prompts, and board tasks with `compute = gpu/cpu-heavy`, still get the full machine list with notes.
- `render.must_block` intro and `render.lessons_text` (both sections) are shorter. Every hub-checked rule is still listed under Must / Must not.
- `board_intake.md`: gets the `{{flag}}` sentence that used to come from the shared frame. `test_an_intake_agent_may_flag_its_check_too` relies on it.
- Tests changed to match the new wording:
  - `test_prompts`: the compact machine line.
  - `test_prompts` and `test_handoffs`: the shared-opening check now asserts that everything before `## The task` is identical between two tasks. This replaces the fixed 2000/3000-character minimums, which a halved prompt with the task near the top cannot meet. Nothing task-specific may appear in the opening, as before. The prover test keeps its 2000-character threshold.

## How it was checked

`files/measure.py` builds the three prompts in a throwaway `BoardTeam` run. It uses this run's `cluster.json` and `problem.md`, and T020's own task text (1,850 bytes) as every task's body. Both runs were on the cluster: "before" on the unchanged tree (job Jfdc77eb116c0); "after" on this change with ham/main's T021 and T025 applied, i.e. as it will land (job J25b6b9dab423). Prompts are in `files/before/` and `files/after/`.

| prompt | before | after | after/before | no-path before → after |
|---|---|---|---|---|
| `do` with a check | 11,986 | 6,421 | 54% | 10,719 → 6,235 (58%) |
| `do` without a check | 11,807 | 6,155 | 52% | 10,546 → 5,971 (57%) |
| `research` | 12,863 | 5,491 | 43% | 11,359 → 5,305 (47%) |

The "no-path" column has the executor's long paths replaced by `ham` and `<root>`. Leaving out the task section (1,937 bytes either way), the hub's own text went from about 8.8 KB to 4.3 KB (49%) for a `do` task with a check. About 220 bytes of the `do` prompts is T025's new bullet. With the 1.5 KB task the post used as its example, the `do` prompts are about 6.0 KB.

Tests, on the cluster, on the merged tree: `python3 tests/run.py -j 16 test_prompts test_handoffs test_fix_e test_compute_cluster test_board test_board_more test_agents test_team` gave 205 tests OK. I did not run the whole check.

## Worth knowing

- The `do` prompts are slightly over half of before (52–54%). `research` is under half.
- `hamstercule/prompts/board_do.md` must keep `- Build it first. Your time goes into working code, not into what surrounds it.` and the first `- Tests:` line unchanged, or it conflicts with T025 when merged against base 845da66.
- `messages.py` splits takeover notes on `"\n\nMust / Must not"`. The heading is unchanged.
