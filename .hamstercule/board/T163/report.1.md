# T163: agy could not run commands in the sandbox; blocked answers were taken as done

## What changed

**1. Antigravity gets a writable helper directory in the sandbox** (`hamstercule/drive.py`).
The cause, read from the code: `sandbox()` mounts `~/.gemini` writable, but it then mounts every script or
executable found in it read-only (`scripts_in`, so that a later session outside the sandbox cannot run what an
agent planted). `~/.gemini/antigravity-cli/bin/agentapi` is such an executable. Antigravity rewrites it before
every command, so each `run_command` failed with `read-only file system`.
- New `Harness.scratch` field: directories where a program writes a helper and then runs it. `agy` has
  `~/.gemini/antigravity-cli/bin`.
- In the sandbox, each agent gets a **private copy** of that directory, mounted writable over it
  (`private_copy`, under the node's `host/` dir, deleted when the run ends). The agent's commands can run, and
  nothing it writes there reaches the host's copy. So the read-only guard still holds outside the sandbox.
  `run_task`, `boxed` and `sandbox` pass it through.
- Other harnesses: only `agy` was seen failing. Claude and Codex already run commands in the sandbox. I found no
  other program that rewrites an executable in its state directory, but I could not run them all to check.

**2. Start-up check** (`drive.probe_commands`, `Node.check_commands`, called from `Node.ready`, so `ham agent`,
`ham up` and the background agent all run it).
- For a sandboxed node, the node asks its agent program once to run one shell command in the same sandbox:
  `printf %s <random word> > <file>`. It uses the same command line and bypass flags as a task. The check
  passes only if the file then holds that word.
- If the check fails, the node raises `HamError` and takes no task. The message includes the end of what the
  program said (for agy, that is the `agentapi: read-only file system` line) and the fixes: make the program's
  directories writable, or use `--no-sandbox`.
- The account is out of usage: the node prints that the check could not be made and goes on.
- A passed check is kept for a day in `.ham-node/host/probe.json`. Its key covers the program, its executable
  file and `drive.py`, so a self-update restart does not ask the model again unless the sandbox code changed.
- The check is skipped for `--agent-cmd` commands, with `HAM_PROBE=0`, and when the node runs with no sandbox.

**3. Blocked runs are handed back, not handed in.**
- Node (`Node.blocked`, in `serve` before submit): the run counts as blocked when the agent made 3 or more
  calls and every one failed (from its stream `Activity`). A research answer also counts when it says it could
  not run commands (`board.cannot_run`). The node releases the task with `blocked=True` and a reason, and does
  not submit it.
- Hub (`on_release`): a `blocked` release counts toward `max_expiries`, like `refused`. Other nodes may take the
  task at once. The node that released it waits `BLOCKED_WAIT` (30 min) before it can take that task again. The
  `lease_released` event carries `blocked`. After too many, the task fails with "its agents could run no command
  too many times" instead of being completed.
- Hub-side check (`board.check_report`, research answers): such an answer is a problem, so the hub does not take
  it as completed. It re-issues the task. This also covers nodes on older code and `ham work` sessions.
- `cannot_run` is kept narrow, so that an answer *about* agents that cannot run commands is not refused. It
  matches only:
  - a first line (after the title and headings) that opens with `Blocked:`
  - "no command could run" or the agy error string in the first 800 characters
  - the agent saying "I could not run any (shell) command…" anywhere

**Docs:** INFO.md, "The agents' sandbox", now describes the private helper directory, the start-up check and the
hand-back.

**Tests:**
- `tests/test_agents.py`:
  - the probe passes with a fake program that runs the command, and fails with one that prints agy's error
  - `ready()` refuses, saying why
  - a passed check is not asked again, and there is no check with no sandbox
  - the agy helper dir is a private writable copy while its other scripts stay read-only
  - the existing `ready()` test now stubs the probe and asserts that it was given the box
- `tests/test_stream.py` (Team):
  - a run whose calls all failed is released `blocked`: it is not submitted, alice is held back, and bob takes
    it at once
  - a research answer that opens "Blocked: no command could run" is refused by the submit check, released
    `blocked` by the node, not completed, and taken by the other node
  - which texts count and which do not

## How it was checked

**Not run.** Both `ham compute run` attempts were refused before any job started:
`the hub did not take the upload: … attachments would take more than team.blob_quota_mb (500 MB) on the hub`.
This laptop may not run anything, so no test, lint or import of the change has run. I checked the change only by
reading it:
- the call sites of `sandbox`, `boxed` and `release`
- the existing tests that call `Node.ready()` with a sandbox (only `tests/test_agents.py:181`, now stubbed)
- that `Hub.eligible` honours `not_before_node` and `node_not_before`, as the new tests expect
- that `board.check_report` runs both in the node's submit and in the hub's board step (`board.py`, submitted
  branch)

The hub's `tests` check is the first real run of these tests.

## Worth knowing

- The cause is from reading `scripts_in` and the error text. agy is not set up on this laptop (`/usr/bin/agy`
  exists, `~/.gemini` does not), so I could not see the real `bin/` contents. If `bin/` also holds large
  binaries, every task copies them. A copy failing (disk) raises in `sandbox()` like any other start failure.
- Two `compute-out/J…/probe.log` folders were already in this worktree before I started. They are not mine and
  are gitignored, so I left them.
