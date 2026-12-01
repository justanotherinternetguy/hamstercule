# T116: wide folder scopes are refused unless --wide-scope

## What changed

- `hamstercule/board.py`: `WIDE_FILES = 15`, `tracked_files(ws)` (files from `git ls-files` in the checkout and from `ls-tree ham/main`), `too_wide(ws, scope)` returning `(entry, n)` for each folder or glob that covers more than 15 tracked files, and `wide_text()` for the refusal message (it gives the count and says to name the files, because a whole folder holds back every task that touches it). `post()` takes a new `wide_scope=None` argument:
  - `False` refuses a too-wide entry with `HamError`.
  - `True` or `None` keeps the entry and logs one `wide_scope` event (`task`, `by`, `entries=[{path, files}]`).
  - Posts the hub makes itself (loop builds through `proposed`, triage, intake, steer `split`, round `adopt`) do not pass the argument, so they get `None`: they are never refused, only logged.
- `hamstercule/cli.py`: `ham task add --wide-scope`. On the hub machine it passes `wide_scope=` to `board.post`. From a joined clone with `--wide-scope`, it sends the `post` envelope itself with `"wide_scope": true`, because `Node.post` in node.py is outside the task's scope. The `--scope` help now says to name files, that a whole folder holds back every task that touches it, and that a folder covering more than 15 tracked files is refused without `--wide-scope`.
- `hamstercule/httpd.py`: a `post` envelope at `/v1/envelope` whose body does not set `wide_scope` is refused with `{"ok": false, "error": <count and advice>}` before it reaches `hub.handle`. This is how the rule reaches the hub's API without changing hub.py, which is outside the scope.
- `skills/post/SKILL.md`: the Scope bullet says to name files (a new test file by its path, not `tests`), that a whole folder holds back every task that touches it, and explains the 15-file refusal and `--wide-scope`.
- `hamstercule/prompts/loop_blueprint.md`: the planner is told to give each build task the files it will change, and to name a new test file by its own path, never `tests/`. The example scope is now a list of files.
- `tests/test_wide_scope.py`: a repository with 20 committed files in `tests/`:
  - `--scope tests` is refused with "covers 20 tracked files", both on the hub machine and from a joined clone through the HTTP API.
  - With `--wide-scope` it is posted in both places.
  - `--scope tests/test_x.py` is posted.
  - A hub-made post with `scope=["tests"]` is kept and logs exactly one `wide_scope` event.

## How it was checked

- `ham compute run -- python3 tests/run.py -j 16 test_wide_scope test_task_scope test_board_more test_board test_http test_mcp`: 72 tests OK. An earlier run found a name clash with the existing `board.tracked(root, rel)`, which is now fixed by renaming mine to `tracked_files`.
- `ham compute run -- python3 tests/run.py -j 16`: 545 tests OK. The log is in `files/tests.log`.

## Worth knowing

- **MCP posts are not covered.** `mcp.tool_task_post` calls `hub.handle` directly, so it skips the httpd check, and `hub.on_post` does not pass `wide_scope`. Covering them would mean having `on_post` pass `wide_scope=bool(body.get("wide_scope"))` (and the same field in mcp's tool schema). Both files are outside this task's scope. Doing that would also let the httpd check be dropped.
- **Board-level posts from in-process nodes are not refused.** A node that is not behind httpd (the in-process test transports) reaches `on_post` → `board.post(wide_scope=None)`, so its post is logged, not refused.
- **Untracked files don't count.** Only files in the checkout's index or on ham/main are counted. A folder with no tracked files is never refused.
