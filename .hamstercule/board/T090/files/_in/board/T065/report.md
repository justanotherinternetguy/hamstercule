# T065: the hub keeps each run's `measure`; `ham metrics` reports it per program and per run

## What changed

- `hamstercule/hub.py`
  - New `measure(m) -> dict | None`. It checks the shape in the task text field by field. `run` must match `^[0-9a-f]{8,32}$` and `program` must be a non-empty string, otherwise the measure is dropped. A program that is not claude/codex/agy becomes `other`. Counts are ints clamped to 0..10**9, and a bool becomes 0. `v` and `seq` become 0 when they are not ints. `ended` is true only for a real `True`. `status` is cut to 20 characters. `kinds` keeps its seven keys and `contains` its four, with missing keys set to 0. The `first_edit*` fields are an int or None. `before_edit` is None or a dict of calls/read/search/run.
  - `activity()` keeps a valid `measure`. A bad one is dropped and the rest of the activity is kept. An activity that holds only a valid measure is still kept.
  - `Hub.on_beat`: the `agent_activity` event, still capped at `drive.activity_events` per lease, now carries the measure. When `measure.ended` is true and this lease has not yet logged the run id, the hub writes one `agent_measure` event (task, node, measure fields), whatever the cap. The run ids already logged are kept in the task's live.json record under `measured` (the last 10), so a repeated final beat writes nothing. `agent_measure` is not added to `ABOUT_A_TASK`.
- `hamstercule/metrics.py`
  - `compute()` adds `out['agents']` = `{runs, by_program, by_program_other_kinds, legacy}`. Every existing key is unchanged. The sent-back reason classifier is now a shared helper, `sent_back_why`, with the same rules.
  - `runs`: one record per run id, in the order of each run's last measure event. Each event is checked again with `hub.measure`. The snapshot with the highest seq is kept, and `agent_measure` wins a tie. `kind` comes from the task id suffix, and a `.do` task takes its descriptor's kind. `outcome` follows the log line order. After the run's last measure event, it takes the first `submitted`, `lease_released` or `lease_expired` for that task and node. After a `submitted`, it takes the first `task_completed` or `task_sent_back` for the item (or the full task id): `landed`, or `sent_back` with `reason`. With no verdict yet the outcome is `pending`. A release or expiry first, or nothing after the run, gives `not_handed_in`.
  - `by_program` (do tasks) and `by_program_other_kinds`: runs, ended, with_edit, no_edit, landed, sent_back, settled, rework_rate, sent_back_why, pending, not_handed_in, before_edit medians (with n), summed kinds, calls_total and unknown_share. elapsed_ms, first_edit_ms and calls each get {median, p90 (nearest rank), n}. The medians use only ended runs that have the value; a missing value is skipped, never counted as 0. no_edit counts only ended runs with no first edit.
  - `legacy`: `agent_activity` events with no `measure`, as {tasks (distinct), calls (sum)}.
  - `text()`: an "Agents (per run, measured on the node):" block comes before "Not measured here:". It has one line per program in the requested format, then the other kinds of task, then a table of the 20 most recent runs (`task | program | first edit s | elapsed s | calls | R/S/E/X/O/U/M | outcome`), then the legacy counts. The `ham metrics` command was not changed.
- `tests/test_metrics.py` (new):
  - `Hub`: `measure()` and `activity()` drop bad fields, bool counts, unknown keys and bad run ids or programs.
  - `Beats`: a BoardTeam run with `activity_events = 1`. An ended measure that comes after the cap is used up writes exactly one `agent_measure`. A duplicate final beat does not write another one. A second run id on the same lease is logged too.
  - `Compute`: a hand-written events.jsonl gives a landed run, a sent-back (check) run, and a run released before submission. Highest seq wins over out-of-order and tied snapshots. Medians and p90 skip the null first edit. The test also checks the legacy counts and that the per-program line and table row are in `text()`.

## How it was checked

All runs were made with `ham compute run` on pve1-gpu. The logs are in `files/`.
- `python3 tests/run.py -j 16 test_metrics test_stream.Team test_board_more test_board.Board`: 51 tests, OK (`files/tests.log`). This includes the unchanged `test_a_beat_carries_the_agents_activity_to_the_event_log_capped_per_lease` and the existing metrics tests in test_board and test_board_more.
- After a last line-length-only edit to `metrics.text`, I ran `test_metrics` and `test_stream.Team` again: all 8 of those tests passed. The one failure in that log (`files/tests2.log`) is a test name I mistyped (`test_board.Board.test_metrics` does not exist). It is not a failing test.
- The full `tests` check was not run here; the hub runs it.

## Worth knowing

- A run that has not ended shows its elapsed time with a trailing `+` in the table.
- `before_edit` medians in the per-program line read "median N reads, M searches (n=k)". The median of calls before the first edit is in the JSON only.
- The outcome links a run to its task and node in log order only, because the events carry no lease id. If one node holds the same task again later, a run from the earlier lease is still matched to the first hand-in after it, which is the right one. As the T051 research warned, same-second ties are settled by line order.
