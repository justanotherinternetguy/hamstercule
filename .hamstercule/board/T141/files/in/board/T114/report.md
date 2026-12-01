# T114: a task in progress blocks only the files it changed under a folder in its scope

## What changed

- `hamstercule/board.py`
  - `busy_scopes` now returns what each in-flight task blocks **now** (`blocking`), not its declared scope.
  - New `blocking(ws, st, item_id, beats)`:
    - **Leased task:** file entries block as declared. Each folder or glob entry is replaced by the files under it
      that the node's last beat for this lease (`local/live.json`) reported. It falls back to the declared scope in
      these cases: no beat yet for this lease, the beat is not marked `reported`, or the list hit the 200-path cap
      and may be cut short.
    - **Checking / review / integrating task:** blocks the files its handed-in commit changes
      (`changed(base, sub)`, cached by commit pair) plus its declared file entries.
  - New `wide(ws, p)` decides whether an entry is a folder or glob: it has a glob character, or it is a directory in
    the hub's checkout, or `git cat-file -t ham/main:<p>` returns `tree` (cached for 60 s). Any other entry, including
    a path that does not exist yet, counts as a file and blocks as declared, which is the safe choice.
  - `rows()` adds a flag to every held or submitted task with a scope: `blocks its scope as declared` or
    `blocks N path(s): scope narrowed to M changed file(s) (…)`. `ham task show` (header line) and `ham status`
    (board table) already print `flags`, so both show it without a change to cli.py (cli.py is outside the scope).
- `hamstercule/hub.py`: `on_beat` sets `reported` on the lease's live entry once a beat brings a `files` list. The
  latest list for each lease was already kept there.
- `hamstercule/node.py`: `beat` sends `files` only when the node could look at the worktree (`scan` gave a digest).
  Before this, an unreadable worktree sent `[]`, which would have freed the task's folder scopes. `scan` already
  reports tracked and new files against the lease's base, skips `.hamstercule/` and the harness-only
  AGENTS.md/CLAUDE.md/GEMINI.md, and caps the list at 200 paths, so no change was needed there.
- `board.conflicts` and the landing path are not changed (requirement 3).
- `tests/test_scope_busy.py` (new) runs the hub's real `Hub.clashes` on a project that has a `tests/` folder:
  - A leased task with scope `tests` holds back `tests/test_b.py` before any report.
  - After a report of `tests/test_a.py`, it no longer holds `tests/test_b.py`, still holds `tests/test_a.py`, and
    its row flag says "narrowed to 1 changed file".
  - A task in `checking` whose commit changes `tests/test_a.py` holds back a task naming that file and not one
    naming `tests/test_b.py`.

## How it was checked

All runs used `ham compute run` on pve2-cpu:
- `python3 tests/run.py -j 8 test_scope_busy test_meet test_board`: 56 tests, OK.
- `python3 tests/run.py -j 12 test_agents test_handoffs test_fix_b test_fix_c test_node_update test_stream
  test_progress test_compute_cluster test_metrics` (every suite that sends beats): 186 tests, OK.

I did not run the full `tests` check (`python3 tests/run.py -j 16`). The hub runs it on the merge.

## Worth knowing

- I chose to keep one existing rule: a task with **no** declared scope blocks nothing, even after it is handed in.
  The clash rule has always said "only tasks that say their scope count". The task text could be read to mean that
  any submitted task blocks its commit's files. That would be a one-line change in `board.blocking` (drop the early
  `return [], None`).
- `local/live.json` exists only on the hub. On a joined node, `ham status` and `ham task show` always say
  `blocks its scope as declared`. The narrowed form shows on the hub.
- Old nodes still send `files: []` when they cannot see the worktree. On the new hub, that empty list frees the
  task's folder entries until the task is submitted. After that, the commit decides what is blocked.
