## What changed

- `hamstercule/hub.py`:
  - Initialized `self._tell_stale = True` beside `self._stale_told` in `Hub.__init__`.
  - Added optional keyword `tell=None` to `Hub.node_stale` and `Hub.code_view`, forwarding `tell=tell` from `code_view` to `node_stale`.
  - Gated the `node_stale` event logging block in `Hub.node_stale` on `(self._tell_stale if tell is None else tell)` so read-only callers (including `httpd.status_json` on a hub with `_tell_stale = False` and explicit `code_view(..., tell=False)`) never append `node_stale` events, with no changes to `hamstercule/httpd.py`.
- `hamstercule/cli.py`:
  - Added `_status_hub(ws)` returning a read-only `Hub` with `h._tell_stale = False` and `h.follow = selfupdate.Follow(h, out=lambda *_: None)`.
  - Updated `cmd_status` to pass `_status_hub(ws)` to `httpd.status_json(...)` for `--json`, and to compute hub-side member code views via `h.code_view(k, seen, now, tell=False)` for text output instead of reading `local/node_code.json` directly.
  - Updated `_code_mark(c)` to render `(stale: <stale_why>)` when `stale` and `stale_why` are present (falling back to `(stale)` otherwise), keeping `(draining)`, `(dirty)`, and `(update failed)` unchanged.
- `tests/test_node_update.py`:
  - Added `DIRTY_AT` and `StaleNodeGating.test_h_hub_status_uses_code_view_shows_stale_why_and_never_logs_node_stale`, verifying text output, `--json` output, and zero `node_stale` event appends across repeated hub `ham status` and `ham status --json` invocations for a legacy pre-update member (`dave`) and a dirty-at-offer member (`carol`) with a code floor active and both members online.

## How it was checked

- Ran `ham compute run -- python3 -m unittest tests.test_node_update` (job `Jd4589985e297` on `pve2-cpu`): 33 tests ran in 28.323s, `OK`.
- Verified `git status` shows only `hamstercule/cli.py`, `hamstercule/hub.py`, and `tests/test_node_update.py` modified (no edits to `hamstercule/httpd.py`).
- Ran `ham check T108.do` and `ham notes T108.do`.
