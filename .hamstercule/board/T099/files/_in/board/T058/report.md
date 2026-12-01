# T058: Stop node on harness auth failure or hub HTTP 401

## What changed

- `hamstercule/drive.py`:
  - Expanded `LOGIN` patterns and added structured auth-error recognition (`AUTH_ERRORS`, `_has_auth_error`, `_is_api_error`, `_failed`, `_event_texts`) in `login_needed(out, err, code, evs=None)`.
  - `login_needed` now recognizes failed runs even when a harness exits 0 with structured error events (`is_error`, `turn.failed`, `error`, `status="error"/"failed"`, `is_api_error_message` / `isApiErrorMessage`, or `authentication_failed` / `authentication_error`), extracts clean redacted text from error/result events (excluding tool outputs and successful runs so normal tasks discussing auth do not false-positive), and matches expired OAuth / authentication failures such as Claude's `'Failed to authenticate: OAuth session expired'` and `authentication_failed` / `is_api_error_message` (while ignoring non-auth API errors such as HTTP 529 overloaded).
  - Updated `run_task` to pass already-parsed `evs` to `login_needed` and avoid labeling a login/usage-limited exit-0 run as `ok`.
- `hamstercule/node.py`:
  - Added `Unauthorized(Refused)` and raised it in `Node.http()` when the hub answers HTTP 401.
  - Propagated `Unauthorized` through `_send`, `renew`, `wait_published`, `idle`, `ask`, and `ready` instead of swallowing it or retrying as an unreachable hub.
  - In `Node.serve()`:
    - On harness `login` failure, call `stop.set()` before releasing the task so the main loop cannot re-take work, and include the detected auth failure reason in the `release(..., why=...)` message (`this node is stopping: <harness> is not logged in (<login>)`).
    - On `Unauthorized` (in the main loop or in a worker thread), stop the node cleanly without retrying, print a clear message telling the user that the hub rejected the node's token and to rejoin with `ham join`, and never log `hub out of reach` / `trying again`.
  - In `Node.watch()`: treat `Unauthorized` as fatal, print the rejoin message, and break out of the loop instead of retrying indefinitely.
- `tests/test_agents.py`:
  - Added `test_harness_auth_failures_release_with_reason_and_stop_the_node` covering `drive.login_needed` across Claude `authentication_failed` / `is_api_error_message` / `isApiErrorMessage` (exit 1, exit 0, large `result`), Codex `turn.failed`, negative cases (529 overloaded, successful run, tool output), plus an end-to-end `BoardTeam` run with a fake Claude binary verifying the task is leased once, released with the auth failure reason, and the node stops cleanly.
  - Added `test_hub_401_is_fatal_and_stops_the_node_with_rejoin_message` covering revoked tokens on a real `BoardTeam` hub (`http`, `idle`, `serve`, `watch`) and mid-work 401 on `submit`, verifying fatal stop with `ham join` guidance and no `out of reach` / `trying again` output.

## How it was checked

- Ran the test suites covering agents, streaming, security, progress, fixes, team, and board on the compute cluster via:
  `ham compute run -- python3 tests/run.py -j 8 test_agents test_stream test_security test_progress test_fix_c test_team test_board`
  Result (job `J9eea184dfe16` on `pve2-cpu`): `201 tests in 53s on 8 workers`, `OK` (log saved in `files/tests.log`).
- Checked `ham notes T058.do` and `ham check T058.do`.
