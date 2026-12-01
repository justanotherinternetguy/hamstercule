# T093: `ham hub new` never replaces a `tailscale serve` mapping that serves another port

## What changed

- **`hamstercule/hubs.py`**:
  - Added `serve_status()` to read `tailscale serve status --json`, `_served_at()` to look up the current handler target at a given path on the HTTPS port, `_proxies_port()` to test whether a handler proxies to `127.0.0.1`/`localhost`/`::1` on the expected port, and `_check_serve_path()` to raise `HamError` when a path on that HTTPS port already serves something else.
  - For `/` (the runs index), the `HamError` names what is currently served there and gives the steps to move that run to `/<run>`, point its executors and members at the new address, and remove the `/` mapping before running `ham hub new`. For `/<run>`, it names the existing target and suggests picking another `--run-name` or moving/removing the existing mapping first.
  - Wired `_check_serve_path()` into `ensure_index()` (before writing `index.env`, installing the service, or calling `serve_path()`) and into `new()` both before `clone()` (preflight for `/` when `index.env` does not yet exist, and for `/<name>`) and again right before `serve_path(f"/{name}", port, https)`.
- **`tests/test_agents.py`**:
  - Added `SeveralRuns.test_hub_new_never_replaces_a_tailscale_serve_mapping_for_another_port` covering: `/` already proxying to `http://127.0.0.1:8790` causes `hubs.new()` to fail with `HamError` before cloning and without modifying `tailscale serve`; `ensure_index()` directly refusing the same conflict; `/<run>` already proxying to another port refusing before cloning; and `/` already pointing to the index's own port succeeding.

## How it was checked

- Ran `SeveralRuns` on the compute cluster (`Jfca5bc39cd11` on `pve1-gpu`):
  ```
  ham compute run -- env -u HAM_ROOT PYTHONPATH=.:tests python3 -m unittest -v test_agents.SeveralRuns
  ```
  Result: 3 tests ran in 1.343s, all `OK`.
- Verified `git status` shows only `hamstercule/hubs.py` and `tests/test_agents.py` modified (within declared scope), and ran `ham check T093.do`.
