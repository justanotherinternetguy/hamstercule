# T082: the hub offers its code to every member and shows stale nodes

## What changed

hamstercule/hub.py
- `Hub.code_offer()` gives `follow.offer`, or None when `hub.follow` is missing or makes no offer. `Hub.code_reply()` gives `{"code": {"commit": offer}}`, or `{}` when there is no offer.
- These replies now carry `code` when the hub has an offer: `on_register`, `on_want`, `on_beat` (also its "no such lease" error reply) and `on_ping`. `on_want` always carries `hub_paths: {"root": str(ws.root), "ham": str(render.HAM)}`.
- Each of these handlers calls `heard_code(node, body, now)` first. When `body["code"]` is a dict, it calls `record_code(node, code, body.get("draining"), now)`. Then it calls `node_stale(node)`. `on_beat` records the code before its lease check, so a node with an old lease still reports its code.
- `record_code` checks each field. `commit` must be 40 hex, else it is None. `unmovable` is a str cut to 300 characters, else None. `failed` is a dict with `why` cut to 600 characters, `commit` as 40 hex or None, `at` a number or None, and `rollback_failed` only when the node sent it. `draining` is True only for a JSON `true`. The records are in memory under a lock of their own (`_code_guard`). They are also in `.hamstercule/local/node_code.json`, loaded the first time they are needed. The file is written only when `(commit, draining, unmovable, failed)` changes, or at most once every `CODE_FLUSH` = 60 s for `t`. `live.json` is not touched.
- `node_stale(node, seen=None, now=None)` gives `(False, '')` with no offer and no floor. It gives `(True, "no code commit reported (pre-update node)")` when the node has no record or its commit is None. It gives `(False, '')` when the node's commit is the offer, or the offer is an ancestor of it in `selfupdate.HERE` (`cat-file -e`, then `selfupdate.follows`, cached per pair). Otherwise it gives `(True, "running <10>, hub runs <10>")`. A node seen in the last `CODE_ONLINE` = 600 s that is stale logs one `node_stale` event (`node, commit, offer, why`) for each `(node, commit, offer)`. The check against repeats is in memory. `log_line` has a `node_stale` entry.
- `code_view(node, seen, now)` gives `{commit, short, draining, unmovable, failed, stale, stale_why}`.

hamstercule/httpd.py
- `GET /v1/code` accepts any member token. With no offer it answers 404 `{"error": "this hub gives no code"}`. Otherwise it streams `hub.follow.bundle_path()` with `Content-Length` through `shutil.copyfileobj`, like `/v1/blob/`. `GET /v1/tasks` carries `code` when the hub has an offer.
- `status_json()`: each `members[n]` entry and each entry of `agents` now has `code` (`hub.code_view`).
- `status_html()`:
  - The Members table has a `code` column (`member_code`). It shows the short sha or `unknown` in `class=id`, as the compute cluster table does. It adds `p-warn` pills for `stale`, `draining`, `dirty: <why>` and `update failed <sha>: <why>`, each cut to 80 characters, with the full text in the pill's title.
  - `agent_card` shows a `stale code` / `draining code` / `update failed code` badge.
  - A line under `code_line(...)` names the online members that run stale code, with the reason for each.

hamstercule/cli.py
- `cmd_status`: each `member NAME` line ends with `, code <short>` and `(stale)`, `(draining)`, `(dirty)` or `(update failed)` when they are known.
  - In a joined clone, the values come from the hub's `/v1/status` (`Node.http`). If the hub cannot be reached, or the hub is old, nothing is added.
  - On the hub machine, the values come from `local/node_code.json`. There is no offer there, so no stale mark is shown.

tests/test_node_update.py: section 2 has one new class, `HubCodeOffer`. It uses `test_team.Team` (an in-process hub over HTTP) and a stub `hub.follow` with a fixed `offer`, a temp-file `bundle_path()` and `status()`. Five tests:
- A `want` with `code` gets `code.commit` and `hub_paths`. A `ping` gets `code` too.
- A `want` without `code` is accepted. `/v1/status` marks the member stale with the pre-update reason, one event is logged, and the HTML page shows the `unknown` cell, the stale pill and the warning line.
- Four beats with an old commit log exactly one `node_stale` event, and a later `/v1/status` does not log a second one.
- `GET /v1/code` with a plain member token gives the bundle bytes. `/v1/tasks` carries `code`. With no offer, `/v1/code` gives 404 and neither `/v1/tasks` nor `want` carries `code`.
- After beats, `ham/state` has not moved and `local/node_code.json` holds the record. `record_code` checks the fields: a bad sha becomes None, 900-character strings are cut to 300 and 600, and a `draining` that is not a bool becomes False.

## How it was checked

All runs went through `ham compute run`. The logs are in `files/`.
- `run1.log`: `python3 tests/run.py -j 16 test_node_update test_http test_compute_cluster test_team.Shared test_team.CommandLine`. 60 tests ran. 57 passed. 3 of the new tests failed because the stub `follow` had no `status()`, which `selfupdate.status(hub)` calls for `/v1/status`.
- `run2.log`: after `status()` was added to the stub, `python3 tests/run.py -j 8 test_node_update test_http` passed all 15 tests.
- I did not run the full `tests` check (`python3 tests/run.py -j 16`). The hub runs it.
- I did not run `ham status`. The `cmd_status` change was only read, not tested.

## Worth knowing

- `node_stale` compares against `getattr(self, "code_floor", None)` when there is no offer. Nothing sets `code_floor` yet. It is the "floor" the task names, ready for the stale-node gating task.
- The first `node_stale` event for a node goes on the event log, which is published. So that one beat causes one ham/state commit. Later beats with the same `(commit, offer)` cause none. The test for "no commit from beats" uses a node whose commit is the offer.
- A hub restart clears the in-memory record of events already logged, so a node that is still stale gets one new `node_stale` event after the restart.
