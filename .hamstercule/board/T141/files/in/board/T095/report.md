# T095: end a worker session that is kept up only by what it left running

## What changed

- `hamstercule/ws.py`: a new `[drive] result_grace` key, default 300 (seconds). Set 0 to turn it off.
- `hamstercule/drive.py`, `run_task`: the grace period starts when the reader first sees a result and the input
  is closed. This happens only for a program fed on stdin (Claude Code). Codex and agy are not piped, so they work
  as before. After that point the loop reads each new stream line with the new `progress()`. Any JSON event except
  `keep_alive`, `system` and `rate_limit_event` counts as progress: an assistant message or tool use, a tool result,
  another result, a `stream_event`. Progress starts the grace period again. When the grace period runs out with no
  progress:
  - the node prints one line, for example
    `T091.do: ended 300 s after its result; it had left running: sh -c tail -F x | grep y`.
    `left_running()` reads `/proc` for each process in the agent's process group except the leader. Each command
    line is cut to 100 characters, and a command that another listed one contains is dropped (so `tail` under its
    `sh -c` is not listed twice). At most 5 are named.
  - the run then takes the normal "process ended" path (`note = ""`). The existing `finally` kills the group. The
    outcome comes from the stream's last result and not from the SIGKILL exit code: `success` counts as exit 0 and
    any other subtype as 1. So the task is handed in as `ok, N turns, $…`, never as `timed out` or `exit -9`.
- `tests/test_stream.py`: one test, `Running.test_a_session_kept_up_by_what_it_left_running_is_ended_after_its_result`.
  The fake Claude starts `sh -c 'sleep 600 | cat'` in its group and prints a result. Then it prints only
  `keep_alive` lines, except for three real events (tool use at 1 s, tool result at 2 s, a second result at 3.3 s).
  After that it prints `keep_alive` lines forever. With `result_grace=2`, the test checks that:
  - `run_task` returns within 15 s
  - the outcome is `T1.do ok, 2 turns`, so the second turn started during the grace period is kept (3.3 s is more
    than the 2 s grace, so the grace period must start again on progress)
  - the log line names `sh -c sleep 600 | cat`
  - the fake's process group is gone afterwards.

## How it was checked

- `ham compute run -- python3 -m unittest tests.test_stream -v` (pve2-cpu, again on pve1-gpu): all 32 tests pass, the new one included.
  Log: `files/test_stream.txt`.
- The new test, 8 copies run in parallel in one job to look for timing flakiness: 8/8 OK.
- I did not run the full `tests` check (`python3 tests/run.py -j 16`). The hub runs it.

## Worth knowing

- The grace period starts on the first result even when the agent later starts a second turn. That turn is kept only
  if it shows progress at least once every `result_grace` seconds. With 300 s that is easy, but one tool call that
  runs more than 5 min silently in a second turn (no events until it ends) would be cut off. Its earlier result
  still counts.
- Under a `system` event type, Claude Code puts both notices and task notifications. None of them restart the grace
  period. The next real turn produces assistant/user events, and those do restart it.
- `left_running` reads Linux `/proc`. On other systems the line says `nothing`, and the program is still ended.
