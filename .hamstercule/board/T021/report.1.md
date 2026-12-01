## What changed

- Added a default `[models].orchestrator` entry to `DEFAULTS` in `hamstercule/ws.py`: `{"model": "sonnet", "codex_model": "gpt-5.4-mini", "agy_model": "flash", "effort": "low"}`. Because `load_config` starts from `DEFAULTS` and updates each section with user values, existing runs get this default automatically for steer tasks (role `orchestrator`), an explicit `[models].orchestrator` entry in `config.toml` overrides it, and the `worker`, `steward`, `intake`, and `scout` roles are untouched.
- Added the commented-out `orchestrator` default under `[models]` in `hamstercule/templates/config.toml`.
- Added `test_steer_tasks_default_to_a_fast_model_at_low_effort_and_config_overrides_it` to `tests/test_board.py` covering default steer task model/effort resolution for `claude`, `codex`, and `agy`, unchanged worker tasks, and `[models].orchestrator` override in `config.toml`.

## How it was checked

- Ran on the compute cluster (`pve2-cpu`, job `J9fe586d2a2e8`): `ham compute run --heavy -- python3 tests/run.py test_board.Board.test_steer_tasks_default_to_a_fast_model_at_low_effort_and_config_overrides_it test_fix_f.Template test_agents.Programs.test_a_task_asks_each_program_for_a_model_it_has` — 4 tests passed (`OK`).
