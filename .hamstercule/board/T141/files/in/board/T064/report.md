# T064: each agent run carries a cumulative `measure` in its heartbeats, and a final one before hand-in

## What changed

`hamstercule/stream.py`
- `Activity(root=None, trace=None, clock=time.monotonic)`. The lifetime counters, the failed total and the first-edit fields are now zeroed by `begin(program)`. `begin()` also gives the run a new `run` id (uuid4 hex, 12 chars), sets t0 = clock(), seq 0 and ended False. `__init__` uses the same helper, so an Activity that never began still counts.
- `end(status)` freezes `t_end` and sets `ended` and `status` (at most 20 chars). It is idempotent. `Stream.__init__` calls `activity.begin(kind)` and `Stream.close()` calls `activity.end(self.status)`. `drive.py` is unchanged.
- `started(line, kind, child, timed=True)` now returns the counts before the call: `{calls, read, search, run}`. It sets `first_edit_attempt_ms` when the call is a project edit. `timed=False` is used for a Codex `file_change`, whose start cannot be seen.
- `finished(ok, kind=None, before=None)` sets `first_edit_ms` and `before_edit` on the first successful project edit. If no attempt was recorded, it also sets `first_edit_attempt_ms` to the same moment (the Codex `file_change` case).
- `project_edit(kind)`: 'edit' is in the kinds, and some path resolves inside `root` (normpath, no filesystem access) and not under `.git/`, `.hamstercule/` or `.ham-node/`. With root None, a relative path counts. Paths starting with `~`, `$` or `..` never count, and neither does an edit with no known paths.
- `measure()` returns exactly the 15 keys in the task. `seq` goes up by one on each snapshot, and the first snapshot is 1. `take()` adds `measure` when a run has begun and either the interval has something to say or the run has ended. After the ended snapshot has been taken once, it adds nothing more. The existing interval keys are unchanged.
- The adapters pass the Kind and the counts at the call's start to `finished`. `Stream.pending` entries now have a 6th element, `before`.
  - Claude: success means a `tool_result` without `is_error`. A `permission_denied` call ends as `finished(False)`.
  - agy: success means DONE with no error.
  - Codex: `begun()` was replaced by `codex_call()`, which keeps `before` for calls with an id in `pending` and for calls without an id in `anon`, a list per key. A `file_change` counts on status completed. A `command_execution` edit counts only on status completed with `exit_code == 0`.
- `replay`: each line's `timestamp` (ISO-8601 or epoch seconds) moves a clock that holds the latest timestamp seen so far. t0 is the first timestamped event. Each output line now also carries all the measure keys. A log with no timestamps gives `elapsed_ms`, `first_edit_attempt_ms` and `first_edit_ms` as null.

`hamstercule/node.py`, `Node.headless`: right after `drive.run_task` returns, it calls `self.beat(t["id"])` with `HamError` and `OSError` suppressed. `serve()`'s `work()` calls `submit()` only after `headless` returns, so the final snapshot (ended true) is sent first.

`tests/test_stream.py`
- New `Measure` class with an injected `Clock`. It covers:
  - cumulative counters across takes while the interval `calls` resets
  - kinds summing to calls, and the hub's `measure()` keeping the snapshot unchanged
  - the ended snapshot given exactly once, with elapsed frozen at close
  - a new run id per Stream
  - the Claude first edit: a denied Edit, a Write to `.hamstercule/report.md`, a failed Edit and a Write outside root do not set `first_edit_ms`, and `before_edit` counts the read and search before the edit
  - a Codex failed command edit (an attempt only), a failed `file_change` (nothing) and a completed `file_change` (both fields)
  - replay of a timestamped Claude fixture next to the same fixture without timestamps
- New `Team` test: a headless run under `serve()` with a patched `drive.run_task` that feeds and closes a Stream. A spy on `alice.send` shows exactly one beat with `activity.measure.ended == true`, sent before the `submit` envelope. The hub's `agent_activity` event keeps that measure.
- Two existing assertions in `Parsing.test_antigravity_and_codex_streams` compared the whole `take()` dict. Because `take()` now must carry `measure`, they pop it, check its `calls`, and compare the rest exactly as before.

## How it was checked

All runs went through `ham compute run` on pve2-cpu.
- `python3 tests/run.py -j 16 test_stream`: 26 tests OK. After the last edit (the timestamp guard), `test_stream test_fix_c test_metrics` ran again: 46 tests OK. The log is in `files/test_stream.log`.
- `python3 tests/run.py -j 16 test_stream test_fix_c test_metrics test_team test_board`: 136 tests OK, including the hub-side `measure` validation from T065.
- `python3 -m hamstercule.stream replay claude /dev/null` printed one line with the measure fields, `elapsed_ms: null` and `ended: true`.

## Worth knowing

- `Node.send` drops an undelivered beat for a task from the outbox when a later beat for the same task is queued. If the hub is unreachable and the periodic heartbeat thread beats again before `submit`, the final ended snapshot can be replaced by a beat that has no measure. When the hub is reachable, the final beat is delivered at once and this does not happen. I left it alone because the task says not to add an acknowledgement.
- A Codex `command_execution` reported only on `item.completed` is timed at its completion, because that is the only moment seen.
- A sub-agent's project edit counts as the first edit too, since it changes the project the same way.
