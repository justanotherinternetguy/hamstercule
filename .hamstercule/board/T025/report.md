## What changed

Added `ham copy --prompt TEXT` / `--prompt-file FILE`. The node runs copies through the existing agent launcher, retaining the worker's harness, model, effort and flags. Copies share its worktree and remaining deadline; a task-local socket and semaphore enforce `[board] copies` (default 2, 0 disables). The holding worker remains the only task handed in. Worker completion and cancellation stop copies and wait for their process cleanup.

Documented the command and cap in INFO.md, config defaults/template, and two static lines in board_do.md.

## How it was checked

Cluster job J7e78edfe02e2 ran `python3 tests/run.py test_agents.WorkerCopies test_agents.Programs test_prompts -j 4`: 15 tests passed. Fake Codex and agy executables exercised actual `ham copy` CLI calls, streaming launch arguments, model/effort/member flags, returned output, cap refusal, explicit service shutdown, and parent-exit cleanup. These were simulated agent programs, not live provider sessions. Output is in files/checks.txt.

`git diff --check` passed. The full suite was left to the hub as requested.
