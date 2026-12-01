# T119: Sandbox headless agents by default and bypass permission checks inside the sandbox

## What changed

Built on attempt 1 (`f79e9dfd7d2eaf3233a4c115a5d21122cdba0ed7`) with additional error handling in `WorkerCopies` and `service.env_text` coverage in `tests/test_agents.py`:

- **`hamstercule/drive.py`**:
  - Restored bubblewrap OS sandboxing (`Probe`, `probe_sandbox()`, `need_sandbox()`, `guard_self()`, `confine()`, `sandbox()`, `boxed()`, `installed()`, `task_cache()`, `own_project()`, `hold()`, `scripts_in()`, `mcp_commands()`, `gpu_devices()`) and per-harness sandbox metadata (`state`, `read`, `guarded`, `projects`, `copies`, `passes`) on `HARNESSES`.
  - Scoped each sandboxed agent to its task worktree (`cwd`, writable), `.ham-node/var` (writable for `ham check`/`ham progress`/`ham compute run`), the worker copy socket directory when applicable, read-only system/clone/`HERE`/linked data/toolchains, read-only `.git` worktree pointers (`pins`), private per-task caches (`task_cache`), private config copies (`h.copies`), and filtered environment variables (`agent_env(..., sandboxed=True)`).
  - Kept `trusted()` active inside the sandbox so every harness still receives its non-interactive permission-bypass flags (`--dangerously-skip-permissions`, `--dangerously-bypass-approvals-and-sandbox`, `--force --sandbox disabled`, `--allow-all --no-sandbox`, etc.).
  - Refuses to start with an actionable `HamError` (`need_sandbox()`) whenever sandboxing is requested and bubblewrap/user namespaces are unavailable — never silently runs unsandboxed.
  - Propagated `box` through `WorkerCopies` so worker sub-copies spawned via `ham copy` inherit the parent's sandbox configuration, and caught `HamError` in `WorkerCopies`'s request handler so sandbox errors return a clean JSON error reply on the socket.
- **`hamstercule/node.py`**:
  - Added `Node.box`, `Node.sandboxed(sandbox=None)` (default `True`; respects `--no-sandbox` and persisted `"sandbox": false` in `.ham-node/node.json`), and `Node.ready(sandbox=None, read=())` which validates sandbox availability up front via `drive.need_sandbox()` and builds `self.box`.
  - Passed `box=self.box` from `Node.headless()` to `drive.run_task()`.
  - Extended `join(..., sandbox=True)` to persist `"sandbox": false` in `.ham-node/node.json` when joining with `--no-sandbox`.
- **`hamstercule/cli.py`**:
  - Added `--no-sandbox` and `--bind PATH` (`sandbox_flags`) to `ham agent`, `ham join`, `ham up`, `ham adopt`, and `ham launch`.
  - Wired `sandbox` and `bind` through `cmd_up`, `cmd_join`, `_offer_background`, `cmd_agent`, `_agent_nodes`, and added sandbox availability reporting to `cmd_doctor`.
- **`hamstercule/service.py`**:
  - Extended `agent_args()` and `start()` with `sandbox=True` and `binds=()` so `--no-sandbox` and `--bind` are validated and carried into `HAM_AGENT_FLAGS` (`agent.env`), launchd plists, and background process invocations.
- **`hamstercule/templates/config.toml`** & **`INFO.md`**:
  - Documented default-on bubblewrap sandboxing with permission-bypass flags active inside the sandbox, host requirements, `--bind PATH`, and explicit `--no-sandbox` opt-out (including persistence in `node.json` and background services).
- **`tests/test_agents.py`**:
  - Added `SandboxedAgents` tests covering: (a) default sandboxed launch with harness permission-bypass flags inside it, (b) `--no-sandbox` direct launch + `node.json` opt-out + `service.agent_args`/`service.env_text` propagation, (c) missing/unusable sandbox failing fast with `HamError`, (d) worker sub-copies inheriting the worker's sandbox and mounting the copy socket, and (e) live bubblewrap write-isolation test (skipped when `bwrap` is unavailable on the host).
- **`tests/test_team.py`**:
  - Passed `--no-sandbox` to the three `OneMachine` `ham up` / `ham adopt` invocations so the full suite passes on executors without `bwrap` installed.

## How it was checked

- Probed the `--heavy` cluster executor (`J2f65a35f9fb7`, `J1c368377d7eb`): confirmed `bwrap` is not installed and unprivileged user namespaces are restricted there (`unshare: write failed /proc/self/uid_map: Operation not permitted`), which is why `tests/test_team.py`'s `OneMachine` `ham up`/`ham adopt` tests require `--no-sandbox` on the cluster.
- Ran the new unit tests verbosely on the cluster (`Jd63d65c20f6a`):
  - `ham compute run --heavy -- python3 -m unittest -v tests.test_agents.SandboxedAgents` → `Ran 5 tests in 1.094s — OK (skipped=1)` (4 passed; live `bwrap` test skipped because `bwrap` is not installed on the executor).
- Ran the full test suite on the cluster (`J59c2690a7b0e` on `pve2-cpu`):
  - `ham compute run --heavy -- python3 tests/run.py -j 16` → `556 tests in 44s on 16 workers ... OK` (exit 0).

## Worth knowing

- `tests/test_team.py` is outside the initial declared scope list, but updating the three `OneMachine` CLI invocations to pass `--no-sandbox` is required for `tests/run.py` to pass on cluster executors where `bwrap` is absent (since `ham up`/`ham adopt` now enforce default-on sandboxing and refuse to silently downgrade).
- Attempt 1 failed the hub's `tests` check only due to a transient `BrokenPipeError` in `tests/test_fix_a.py` line 54 (sending a `MAX_BODY + 1` chunked payload after the server closes with 413); the full suite passed cleanly here (`556 tests ... OK`).
