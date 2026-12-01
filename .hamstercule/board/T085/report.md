# T085: stale-node gating on the hub

## What changed

- **hamstercule/hub.py**
  - `Hub.code_gate(node, body, now)` is called once at the start of `on_want`. When it returns a reason, the lease loop
    grants nothing new. Held leases are still returned in `leases`, so the node keeps them (the node client unlinks
    any lease that is missing from the reply). The reply's `reason` is the gate reason, and all the other fields stay
    as they are (`status`, `qualified`, `code: {"commit": offer}`, `hub_paths`).
    - Fast path: there is an offer, the want's `code` is a dict with a commit, `node_stale` is true, `unmovable` is
      empty and `failed.commit != offer`. The reason is `updating to the hub's code <offer[:10]>`.
    - Floor: `code_floor()` is set and the node's recorded commit is None or does not descend from the floor. The
      reason is the exact text the task gives.
  - Preference: a stale node (`lagging`) adds one entry to `better`: "an idle node, not stale, eligible for this
    task". The existing `wait` filter also requires that node to be qualified, online within 120 s, holding the role
    and not judged. So a stale node waits only for `spread_seconds`, and only while such a node exists; with none
    around it takes the task.
  - `code_floor()`: reads `local/policy.json` `min_code_commit`; `"hub"` means `code_offer()`. `code_floor_view()`
    feeds the status page. `node_stale` now calls `self.code_floor()` in place of the old
    `getattr(self, "code_floor", None)` placeholder.
  - `ahead_of` now also checks the run's own clone (`self.root`) after `selfupdate.HERE`, so a floor sha that exists
    only in the run's clone still resolves.
  - Module functions `code_policy(ws)` and `set_code_floor(ws, value)`. A sha or other revision is resolved with
    `git rev-parse --verify <x>^{commit}` in the run's clone, and an unknown one is refused with a HamError. The
    file is written with `ws.write_json` (cached by mtime), so the serving hub picks up a change on its next `want`.
- **hamstercule/cli.py**: `ham hub require-code [SHA|hub|off]` is a new `cmd_hub` action. It runs before the Hub
  object is built. With no argument it prints the current floor.
- **hamstercule/httpd.py**: `/v1/status` `code.floor` is `{"set": "hub"|sha, "commit": resolved}`, or null when no
  floor is set. The dashboard header shows one "Code floor …" line when a floor is set.
- **tests/test_node_update.py** section 5: `StaleNodeGating` tests (a) to (d) against the in-process hub (BoardTeam)
  with a stub `follow.offer`.

## How it was checked

`ham compute run` on pve2-cpu: `py_compile` of the 3 modules, then `python3 -m unittest test_node_update -v`. All 19
tests pass, including the 4 new ones (log: `files/test_node_update.log`). I did not run the full `tests` check; the
hub runs it.

## Worth knowing

- One choice I made that goes beyond the task text: the "update first" fast path applies only when the want's `code`
  dict contains the key `unmovable`. Only `selfupdate.Keep.report()` (a `ham agent` that follows the hub) sends that
  key. `ham work` and `ham agent` with self-update off send only `{"commit"}`. These nodes never move, so if the gate
  told them to update they would get no work at all. They fall under the preference and the floor instead. This is
  easy to remove if the hub wants the literal rule.
- The preference goes into `better` right after the twin preference and before the family, hardware and idle
  preferences. Because it is never the last entry when the family preference is present, `better[-1:]` (the
  other-family wait after the spread window) still picks the same entry as before.
