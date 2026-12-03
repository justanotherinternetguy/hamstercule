# T161: a `do` task can be finished as "no change"

## What changed

This builds on attempt 1 (`0eefb0a1`) and keeps its design. It fixes the test that failed the `tests` check.

- `hamstercule/board.py`
  - `says_no_change()`: true when the handed-in `report.md` has a heading that starts with `No change`.
  - `merge()`: when the submission is empty and the report says no change, it returns `why="unchanged"`. When the
    submission is empty and the report does not say so, the send-back is the same as before. Its message still
    starts with "the submission changes nothing outside the workspace" and now also tells the agent about the
    `## No change` section.
  - `unmerged()`: `unchanged` gives `{"state": "completed", "unchanged": True}`. Nothing lands and no check runs.
  - `record()`: a completed `unchanged` result sets `item["outcome"] = "no change"` and posts a `no-change` note.
    It also writes `task_completed` with `outcome: "no change"` and no commit, and keeps the report in the library
    with `keep_answer` (tags `answer`, `no-change`; summary "No change for Txxx. …"). The lessons the agent was given
    count as help. It counts no bounce, so no `input-required` and no "Decide for" task follow.
  - `advance()` clears an earlier `outcome` when a new attempt is handed in.
  - `rows()`/`text()`: `ham task list` shows `[completed: no change]`, and rows carry `outcome`.
- `hamstercule/hub.py` `log_line`, `hamstercule/node.py` `describe`: "Txxx completed with no change".
- `hamstercule/prompts/board_do.md`: one line that tells `do` agents how to hand in no change.
- `INFO.md`: the rule, under "What the hub enforces for the board".
- `tests/test_board.py`: `Repairs.test_a_change_done_as_no_change_completes_with_its_report_and_an_empty_one_without_is_sent_back`
  covers both cases the task asks for.

**Why attempt 1 failed.** The code was correct. The test fixture was wrong. `board_project` commits `.hamstercule/`
in the project's first commit, so the test's `base` tracked the workspace. `strip_workspace` then made the "empty"
submission into a commit that deletes `.hamstercule/`. That was not equal to `base`, so it merged, passed `check.py`
and landed as a normal change: `('completed', None, 0)`. A real hub's `ham/main` holds code only (`git ls-tree
9f9b2a39` has no `.hamstercule`). The test now uses a code-only base: `strip_workspace(head)`, moved to `ham/main`.
The empty submission is built on that base and strips back to `base` exactly. Nothing that the checks run was
changed.

## How it was checked

**I could not run anything.** `ham compute run` was tried three times (one test, then `tests/run.py -j 8 test_board
test_prompts test_team` twice). Each time the hub refused the upload:
`justanotherinternetguy@github's attachments would take more than team.blob_quota_mb (500 MB) on the hub`
(`files/test_board.log`). `ham compute status` showed all four machines online and idle. Nothing was run on this
laptop.

What I checked by reading the code:
- I found the cause of the earlier failure, above. `('completed', None, 0)` with no bounce can only come from the
  normal landing path, and the tracked workspace in the fixture's base leads there.
- I traced the fixed test through `work` → `batch` → `chain` → `merge` → `unmerged` → `record`.
  - Both items have check `tests` and are not hot, so they go to `batch`. `chain` gets problems for both, so it
    merges none and returns `out`. `run()` is never called, so `hub.runs == []`.
  - `strip_workspace(empty, base)` returns `base`, because the trees are equal. `says_no_change` sees the
    `## No change` heading through `engine.HEADING`.
  - `library.share` writes `<id>.md` when there is text. `ws.event` writes to `events.jsonl`. `max_rework` defaults
    to 3, so b's one bounce leaves it `open`.
  - `rows`/`text` show `T… [completed: no change]`.

The hub's `tests` check on the merged change will be the first run of this code.

## Worth knowing

- The signal is a report heading (`## No change`), not a `ham submit --no-change` flag. The node always submits the
  report with the commit, and the heading separates a decided no-change from an agent that forgot its edits. No
  node, MCP or CLI changes were needed.
- `metrics.py` reads every `task_completed` as landed, so a no-change completion counts there as landed (with no
  commit). If the A/B metrics must tell them apart, `task_completed.outcome` is there to read.
- A test that drives `board.work` on an empty submission needs a base without `.hamstercule/`. Otherwise
  `strip_workspace` turns it into a change that deletes the workspace.
