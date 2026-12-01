## What changed

The serving thread reloads the lease after its agent exits. Successful questions and check flags leave a lease-specific hand-back reason, so the thread logs the requested line and skips submit/release. Cleanup recognizes running agent sessions across processes and the serving thread removes the orphaned worktree after the agent ends.

Extended the existing standing-agent test file with a real subprocess agent for both `ham work ask` and `ham work flag`. It checks that the checkout remains usable after the command, then disappears after the agent exits, with one hand-back line and no failure, submit, or release.

## How it was checked

Both compute jobs ran on pve2-cpu via `ham compute run --heavy`; no tests ran locally.

- `python3 tests/run.py test_board.StandingAgent`: 3 tests passed (J8bde2f1b9575).
- `python3 tests/run.py test_stream.Team test_agents.Programs test_agents.NodeSafety test_agents.SeveralProjects test_progress.Progress`: 27 tests passed (Jae3fbe594dab).
- `git diff --check`: clean.

Results are recorded in `files/checks.txt`. The full suite is left to the hub as instructed.
