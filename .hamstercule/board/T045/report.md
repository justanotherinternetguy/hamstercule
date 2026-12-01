## What changed

The Board table on the hub's status page (the dashboard) is now short. It shows every task still in play and the
10 tasks that finished most recently, in board order. The older finished tasks (completed, failed, canceled) go
into a collapsed `<details>` section under the table ("24 older finished tasks"). They are listed newest first and
open with one click. Nothing is deleted from the board state, and the JSON API (`status_json`, MCP) still gives
every row.

- `hamstercule/httpd.py`: `FINISHED_SHOWN = 10` and `board_split(items, keep)`. `status_html` uses them for the
  Board table.
- `hamstercule/board.py` `rows()`: each row has a new field, `ended`. For a finished task it holds the time the
  task finished (`done`). Canceled and failed tasks have no `done`, so for them it holds the time they were posted.
  For a task still in play it is `None`. The page uses it to find the most recent finished tasks.

## How it was checked

All runs were on the cluster (`ham compute run --heavy`, pve2-cpu):
- `.hamstercule/board/T045/files/check_split.py` ran on a copy of this run's live board (37 rows). It printed
  "shown in full: 13; folded away: 24": the 3 tasks in play, the 10 most recently finished, and T032, T013 and
  others folded. It also rendered `status_html` with a stubbed status and counted 13 rows in the open table and
  24 rows under the summary "24 older finished tasks". The output is in `files/check_split.out`.
- `tests/run.py -j 8 test_board test_board_more test_team test_compute_cluster test_http` (these cover the status
  page): 118 tests, OK.

## Worth knowing

The number shown is the constant `FINISHED_SHOWN` in `httpd.py`. It is not a config option.
