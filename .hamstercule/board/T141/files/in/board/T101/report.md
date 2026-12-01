# T101: `ham join` auto-detects the running agent program and chooses the project folder

## What changed

- **`hamstercule/integrations.py`**: Added `AGENT_ENV`, `_exe_names`, `_proc_info`, and `calling_program(env=None, parent=None, start_pid=None)` to detect the coding agent running `ham join`:
  - Checks runtime session environment variables first (documented in comments with their provenance, excluding persistent user-config variables): `CLAUDECODE` / `CLAUDE_CODE_ENTRYPOINT` (`claude`), `CODEX_THREAD_ID` / `CODEX_SESSION_ID` / `CODEX_SANDBOX` / `CODEX_CI` (`codex`), `ANTIGRAVITY_AGENT` / `ANTIGRAVITY_CONVERSATION_ID` (`agy`), `GEMINI_CLI` (`gemini`), and `CURSOR_AGENT` (`cursor`).
  - Falls back to walking parent processes (`/proc/<pid>/{status,comm,cmdline}` on Linux, `ps` elsewhere) matching known binary names in `drive.HARNESSES` (including script-runtime invocations like `node /usr/local/bin/gemini` without matching shell command arguments).
- **`hamstercule/cli.py`**:
  - Added `_choose_harness` and wired it into `cmd_join`: when `--harness` is omitted and an agent program is detected, prints one line (e.g. `agent program: agy (found from the parent process)`) and uses it; when `--harness` is given and differs from the detected running program, prints one line naming both and uses the detected one; when nothing is detected, preserves existing behaviour (`--harness` wins, or `node.join`'s default).
  - Added `_join_dir` and wired it into `cmd_join`: never uses `selfupdate.HERE` as the project clone (leaving it alone if invoked inside `HERE`, rejecting `--dir` pointing to `HERE`, and skipping `<base>/<project>` when it equals `HERE` or already exists in favour of `<project>-<harness>`, `<project>-<harness>-2`, `-3`, ...). Leaves an already-joined clone of a different harness alone so a second agent program gets its own folder, while still reusing an unjoined clone of the project outside `HERE`.
  - Updated `_invite` ("paste this into your coding agent") and `JOIN_MD` to drop `--harness <program>` and only instruct adding `--background`.
- **`tests/test_join_choice.py`**: Added the four requested unit tests covering environment-variable detection, parent-process detection (with a fake process tree), mismatched `--harness` override with printed notice, and default-folder selection avoiding `selfupdate.HERE` and falling back to `<project>-<harness>` (`-2`, `-3`, ...).

## How it was checked

- Ran the full test suite on the compute cluster via `ham compute run -- python3 tests/run.py -j 16` (job `Jecb11dd1c352` on `pve2-cpu`): `510 tests in 45s on 16 workers`, `OK` (exit 0).
- Verified `git status` touches only `hamstercule/cli.py`, `hamstercule/integrations.py`, and `tests/test_join_choice.py`, and ran `ham check T101.do`.
