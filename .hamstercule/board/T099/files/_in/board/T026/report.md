## What changed

Reapplied the previous attempt to the current dashboard without replacing T017's hub-code status line. When rounds are off, the dashboard omits the inactive rounds/budget and champion/baseline/ledger summary and uses the run name alone in its title. Nonempty notes remain visible and escaped. Active and completed rounds retain their summary.

## How it was checked

Ran `ham compute run --include .hamstercule/board/T026/files/check_dashboard.py -- env PYTHONPATH=. python3 .hamstercule/board/T026/files/check_dashboard.py` on pve1-cpu (job Jfd458e4b5d0f, exit 0). It printed `PASS: inactive summary hidden; active/completed summaries, escaped notes, board and hub code preserved`. The smoke-check source is in `files/check_dashboard.py`; it renders the actual HTML function with supplied status data. No browser check or full test suite was run.

`git diff --check` passed. `ham notes T026.do` reported no new notes.
