# T161: a `do` task can be finished as "no change", with a report

## What changed

An agent finishes a `do` task as "no change" this way: it changes no file outside the workspace, and its report has
a `## No change` section that says why (with the numbers). Every agent program can write this. The node needs no
new command, because every submission already carries the report.

- `hamstercule/board.py`
  - `says_no_change(ws, item_id)` looks for a `## No change` heading in the report the hub received. It uses the
    same heading regex as `engine.sections`.
  - `merge()`: if the stripped submission equals `item["base"]` and the report says no change, it returns
    why=`unchanged`. If the report does not say so, the send-back stays (why=`nothing`), and the message now names
    the section: "the submission changes nothing outside the workspace (if no change is the right outcome, say why
    in a report section "## No change")".
  - `unmerged()`: why=`unchanged` → `{"state": "completed", "unchanged": True}`. Nothing lands, no check runs, and
    no `ham/try` ref is written. This works on both paths: one at a time (`judge`) and the merge queue (`batch` →
    `chain`).
  - `record()`: a completed `unchanged` result sets `item["outcome"] = "no change"`, puts a `no-change` note on the
    task's thread, and sends `task_completed` with `outcome: "no change"` and no commit. `keep_answer` puts the
    report in the library as a finding tagged `answer`, `no-change` ("No change for T…"). The lessons the agent was
    given count as help, as for an accepted answer. It is not a send-back: no `bounce`, no pitfall, no
    input-required, so the orchestrator does not make a "Decide for" task.
  - `advance()` clears an old `outcome` when a new attempt is handed in (for a task that was reopened).
  - `rows()` gives `outcome`. `ham task list` (`board.text`) shows `[completed: no change]`.
  - `keep_answer()` takes an optional `lead`/`tags`. The research-answer defaults do not change.
- `hamstercule/hub.py` `log_line` and `hamstercule/node.py` `describe`: a completed event with an outcome reads
  "T… completed with no change".
- `hamstercule/prompts/board_do.md`: one line that tells `do` agents how to finish with no change, and that an
  empty change without the section is sent back.
- `INFO.md` (the task board section): a paragraph "No change can be the answer".
- `tests/test_board.py` (`Repairs`): one test for both cases from the task. Two `do` tasks hand in the same empty
  commit through `board.work`:
  - The task whose report has `## No change` ends `completed`, with outcome `no change` and 0 bounces. No check
    runs (`hub.runs == []`). Its report text is in the library finding. `ham task list` shows
    `[completed: no change]`. Its `task_completed` event carries `outcome`. No `steer` (Decide) item exists.
  - The task whose report has no such section is `open` again with `bounces == 1` and the message "the submission
    changes nothing outside the workspace".

## How it was checked

Not run. `ham compute run` was tried twice, and both times the hub refused the upload:
`{"error": "justanotherinternetguy@github's attachments would take more than team.blob_quota_mb (500 MB) on the hub; attachments no entry uses are removed after a day"}`.
`ham compute status` showed the CPU machines online and idle, so the hub's attachment quota is the blocker, not the
cluster. `pve-run` is not installed on this machine. As the rules say, nothing was run locally.

What I did instead:
- I read the change against every caller. `merge` is called from `judge` and from `batch.chain`. Both send
  non-empty `problems` to `unmerged`, and `chain` sends only `there`/`conflict` past that. `record` reads
  `res["landed"]` only through `.get` on the new path.
- I checked the test against the fixture code: `Hub.check_runner` records runs. `changes()` with no files sets
  `ham/main` to HEAD. Message kinds are free-form. `library.share` writes the body to `<id>.md`. `post` raises
  `Duplicate` only when `duplicates=` is given.
- I searched the tests for strings this change touches. "Answer to T…" (`tests/test_team.py:345`) keeps its default.
  No test pins the exact "changes nothing" message or `board_do.md`.

The hub's `tests` check on the merged change is the first run of this code.

## Worth knowing

- The signal is a report heading, not a `ham submit --no-change` flag. The node always submits the report with the
  commit, so "an empty diff that carries a report" means every empty diff. An explicit section separates a decided
  no-change from an agent that forgot to save its edits. Claude, Codex and agy agents can all write it, and the
  node, MCP and CLI need no changes.
- A non-empty change whose report also has `## No change` is judged as a normal change: the diff decides.
- `compute-out/J0aa738d7a21d/probe.log` and `compute-out/Jf63de1400ddb/probe.log` are tracked in the base commit,
  from an earlier landing (see T159). This change does not touch them.
