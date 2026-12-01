# T084: Node.prepare keeps the hub-rendered prompt of a board task

## What changed

`hamstercule/node.py`:

- `localize_prompt(text, hub_paths, root, ham)` is a new pure function. It splits the text on `<task-text>…</task-text>` with the regex the task gives. Outside the task text, it changes `shlex.quote(hub root)` to `shlex.quote(local root)` and `shlex.quote(hub ham)` to `shlex.quote(local ham)`. When a quoted form differs from the raw path, it also changes the raw path, but only where the path stands whole. `/hub root/x/other` and `/hub root/xy` are left alone. When no quotes are needed, the quoted form is the raw path, so the same whole-path rule applies to it. The task text is never changed.
- `prepare(self, lease, held=False, tar=None, hub_paths=None)`. In `ask()`, only the `self.prepare(...)` line changed: it now passes `hub_paths=reply.get("hub_paths")`. `ask()` is the only caller of `prepare` in node.py. For a fresh worktree of a board task (`"item" in rec`), `prepare` keeps the hub's prompt file and localizes it, rather than calling `self.prompt(...)`. It needs three things:
  - `hub_paths` has non-empty `root` and `ham` strings;
  - the hub's prompt file exists as a plain file;
  - the quoted hub root appears in that file outside `<task-text>` (`Node.hub_prompt`). This is the check that the prompt names the hub root.

  When any one is missing, and for every round task, `prepare` renders the prompt locally as before. `self.notes(tid)`, the output directories and the slot directories are unchanged.
- `Node.localized(tid, rec, change)` keeps a record in `host/hub_paths.json` (agents cannot write there) for each task whose prompt was localized: `{lease, root, ham}`. A local render removes the record. Records of leases the node no longer holds are dropped.
- `reprompt()`: when the record's lease is the lease the node holds now, `retried(text, errors)` changes the existing file. It removes any `## This is a retry` section after the closing `</task-text>`. Then it appends the same text that `board.prompt` writes. Otherwise `reprompt()` renders the prompt as before.
- `with_notes(text, thread)` (not in the task text, but needed): the hub renders its copy when it issues the task. Notes added after that are not in it: takeover notes, answers, and messages left before a node took the task. Three existing tests failed without this (`test_board…heartbeat…`, `test_board…a_note_reaches_an_agent…`, `test_handoffs…takeover_note…`). So after localizing, the `## Notes on this task` block that follows `</task-text>` is replaced with `messages.render(ws, item)` from the published state, or inserted there when the hub's copy has none. The new notes are added after localization, so the node never changes paths in other people's notes.

`tests/test_node_update.py`, section 4 only: class `PromptLocalization` with tests (a), (b) and (c) as the task describes. (b) and (c) patch `Node.materialise` so that the hub's prompt in the new worktree gets an extra `## Future Hub Section`.

## How it was checked

All runs went through `ham compute run`:
- `python3 tests/run.py -j 16` (full suite): 506 tests, OK. Log: `files/tests_full.txt`.
- `python3 -m unittest -v test_node_update.PromptLocalization`: the three new tests ran and pass. Log: `files/prompt_localization.txt`.
- Before `with_notes` was added, the run of the board, team, handoffs, prompts and node_update modules failed with the 3 note tests named above. After the fix, those 140 tests pass.

## Worth knowing

- On a node, every board task now goes through the localize path. The current hub sends `hub_paths`, so the existing board and team tests exercise it as well as the new ones.
- Parts of the hub's copy other than the notes block stay as they were at issue time. These include the `## Must / Must not` rules and the rework section. The local render recomputed them. No test showed a difference, but a rule changed after issue would now appear only after the task is issued again.
- In `reprompt`, the retry section is always added. `board.prompt` adds it only when `try > 1`, so before this change a local validation failure on a first try left the prompt without one.
