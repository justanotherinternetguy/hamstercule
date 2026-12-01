# T119: Headless agents sandboxed by default, with their bypass flags inside the sandbox

## What changed

- `hamstercule/drive.py`
  - Brought back the bubblewrap sandbox from `56bd294~1`: `probe_sandbox`, `confine`, `sandbox`, `installed`, `hold`, `own_project`, `task_cache`, the sandboxed `agent_env` and `mcp_commands`. Each `Harness` gets its `state`, `read`, `guarded`, `projects`, `copies` and `passes` fields back, with the old values.
  - The difference from the old code: `trusted()` still applies to every agent. Inside the sandbox each program keeps its own bypass flag (`--dangerously-skip-permissions`, `--dangerously-bypass-approvals-and-sandbox`, `--force --sandbox disabled`, `--allow-all --no-sandbox`, ...), so agents never stop at a permission prompt.
  - `run_task(..., box=None)`: when given a `box`, the command is prefixed with `boxed()`, which calls `sandbox()`. The agent can write its worktree, the node's `var/` and its program's state; it can read the clone, the Hamstercule code, the run's linked data and `--bind` paths. Everything else under `/home`, plus `/tmp` and `/run`, is empty inside.
  - `need_sandbox()`: if no sandbox can be made, it raises a `HamError` with install steps and the `--no-sandbox` opt-out (`HOW_TO_SANDBOX`).
  - `WorkerCopies` takes the worker's `box` and passes it to every copy's `run_task`, so `ham copy` children run in the same sandbox, or in none. The copy-socket directory is bound into the worker's sandbox so `ham copy` can still reach it.
- `hamstercule/node.py`
  - `Node.sandboxed()` is on unless `--no-sandbox` is given now, or `node.json` has `"sandbox": false`.
  - `Node.ready(sandbox=None, read=())` checks for bwrap before anything else and fails fast through `need_sandbox()`, then builds `self.box`.
  - `headless()` passes `box=self.box`.
  - `join(..., sandbox=True)` writes `"sandbox": false` only for an opt-out. Agents cannot write `node.json`.
- `hamstercule/cli.py`
  - `--no-sandbox` and `--bind PATH` on `ham agent`, `ham up`, `ham join`, `ham adopt` and `ham launch`.
  - `ham agent` and `ham up` print whether agents run sandboxed (`_in_sandbox`).
  - `ham agent --background` refuses up front when no sandbox can be made.
  - `ham join --background` prints that refusal as a WARNING and still starts the service. The service's agent then refuses at `ready()`, so it never runs unsandboxed.
  - `ham doctor` reports whether a sandbox can be made.
- `hamstercule/service.py`: `agent_args`/`start(..., sandbox=True, binds=())` write `--no-sandbox` and `--bind` into the service's flags (`agent.env`, plist, process), so a restart keeps the same setting.
- `hamstercule/templates/config.toml` and `INFO.md`: describe the default sandbox, the bypass flags inside it, what the agent can read and write, how to install bwrap, `--bind`, and `--no-sandbox` (including how `ham join --no-sandbox` is remembered). The sandbox is the member's choice: a run's config cannot turn it off.
- `tests/test_agents.py`: new `SandboxedAgents` class covering:
  - (a) the default puts the program inside `bwrap` with its bypass flags;
  - (b) `--no-sandbox` and `"sandbox": false` run it directly, and the service args carry `--no-sandbox`;
  - (c) worker copies go through the same sandbox wrapper as their worker;
  - (d) with no bwrap, `ready()` and `run_task` raise a `HamError` naming the fix and `--no-sandbox`;
  - (e) with real bwrap, an agent writes its worktree and is blocked from a read-only path, a sibling directory and `$HOME`. This test skips where no bwrap works.
- **Outside the declared scope:** `tests/test_team.py`. Its three `OneMachine` tests (`ham up` and `ham adopt` with `--until-done`) now pass `--no-sandbox`. The cluster that runs the `tests` check has no bwrap, so with sandboxing on by default `ham up` would refuse there and these tests would fail. They test the run flow, not the sandbox (requirement 5). The same three tests were also run *with* the sandbox (below), and pass.

## How it was checked

All runs used `ham compute run --heavy` on pve1-gpu (Debian 13, no bwrap installed). Logs are in `files/`.

- **Full suite as the check runs it** (`python3 tests/run.py -j 16`, no bwrap): 556 tests OK (`files/full_run2.log`).
  - An earlier full run (`files/full_run.log`) had one failure: `test_fix_a._a_chunked_request_that_is_not_a_push_is_read_whole`, a BrokenPipe between the hub's 413 reply and the client's write. Run alone it passed 5 times out of 5, and the next full run passed, so it is a race in code this task does not touch.
- **With a real bubblewrap:** bwrap 0.12.0 from Debian's package, unpacked for the job's user only (`apt-get download` + `dpkg -x`); user namespaces are allowed on that machine.
  - `probe_sandbox()` → level `full`.
  - `SandboxedAgents`: 5/5 OK, including (e) (`files/bwrap_run.log`).
  - `test_agents`, `test_join_summary`, `test_join_choice`, `test_fix_f`, `test_stream`: 123 tests OK.
  - The three `test_team.OneMachine` tests with `--no-sandbox` removed: 3/3 OK (`files/full_run.log`). In these, real `ham up` / `ham adopt` runs had their agents inside bwrap, running `ham` commands and finishing the run.
  - Smoke script (`files/smoke.py`): `bin/ham --help` runs inside the sandbox; a write to `$HOME` inside lands in the sandbox's empty home and does not appear on the host.

## Worth knowing

- **Live nodes need bwrap once this lands.** Every `ham agent` / `ham up` node that follows the hub's code will refuse to start without bubblewrap, and with no clear error except in its log for background services. The cluster machines have no bwrap. This laptop has `/usr/bin/bwrap`. Members without it must install it or restart with `--no-sandbox`. Because `ready()` raises, a self-update onto this commit on a machine without bwrap fails its first cycle, so self-update should roll it back rather than run unsandboxed.
- Inside the sandbox the clone's `.git` is read-only: agents can read git (`status`, `diff`, `log`) but cannot `git add` or commit. That was also true of the old sandbox, and agents are told not to commit.
- Not checked live: real Claude Code, Codex or agy sessions inside the sandbox. The end-to-end runs used the test suite's fake agent. Each program's state, guarded and copies lists are the ones from `56bd294~1`.
