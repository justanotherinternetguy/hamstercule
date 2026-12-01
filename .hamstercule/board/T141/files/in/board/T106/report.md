# T106: a sibling restarts lock-free onto an already-moved HEAD only once the shared record says ok

## What changed

- `hamstercule/selfupdate.py`
  - `SIBLING_GRACE = 300`: how many seconds a sibling waits on another process's `trying` start of a commit
    before it takes the exclusive path (in case the mover hung).
  - `join(path, new, d=HERE, running=None)`: a restart that merges nothing and needs no exclusive `Active` lock.
    Under `clone_lock(d)` it checks that `head(d) == new` and that `commit_state(d, new)` is `ok`. If either check
    fails it returns why (`"<d> is at <cur>, not <new>"` / `"<new> is trying|not verified in <d>, not ok"`) and
    calls no `fail()`, so the next pass tries again. Otherwise it writes the marker `{"phase": "switching",
    "to": new, "from": running or cur, "moved_head": False, "at": now}` (other keys kept, as `switch` does),
    leaves the lock and calls `exec_again()`.
- `hamstercule/node.py`, `Node.move`: after the `moving`/`room`/`tried` guards and before `try_exclusive_active`,
  when `selfupdate.head(keep.d) == want`:
  - `ok`: it releases `pool.active`, clears `pool.waiting` and calls `selfupdate.join(..., running=keep.commit)`.
    If that fails transiently it does not set `self.tried`, so the next 2 s pass tries again. If
    `keep.wants(want)` still holds, it logs `could not move to the hub's code ... yet: <why>` once for each
    distinct reason, using the key `("join", want, why)` on `pool.waiting`, and returns 2.
  - `trying` and `at` less than `SIBLING_GRACE` ago: it logs `waiting for a sibling process in <d> to finish
    starting <want[:10]>` once, keyed `("trying", want)` so a later exclusive-wait message is not hidden, and
    returns 2. An `at` that is missing or not a number counts as stale.
  - Otherwise (no record, `trying` older than the grace, or `failed`, which `keep.wants` already refuses before
    `move` is reached), it falls through to the old `pool.active.release()` + `try_exclusive_active` +
    `keep.take` path, unchanged.
  - The docstring of `move` describes the gate.
- `tests/test_node_update.py`, section 3 (`NodeFollowsTheHub`) only: the helpers `moved_by_sibling(state, ago)` and
  `tries_to_move(n, times)`, and three tests:
  - `test_an_idle_sibling_restarts_at_once_onto_a_moved_clone_whose_start_went_well`: (a) `ok` leads to
    `exec_again` within 2 serve passes, a third pass stops `serve`. The marker is `switching`, from c1, to c2,
    `moved_head` false. No "waiting for another ham process" line and no `/v1/code` GET.
  - `test_a_sibling_still_starting_the_moved_clone_is_waited_for_and_said_once`: (b) a fresh `trying` gives no
    exec, "finish starting <c2[:10]>" exactly once over 2 move tries, no exclusive-wait line, no `failed` marker,
    and `keep.wants(c2)` stays True.
  - `test_a_sibling_start_older_than_the_grace_falls_back_to_the_exclusive_lock`: (c) a `trying` record
    `SIBLING_GRACE + 1` s old gives no exec while the sibling holds `Active`, and "waiting for another ham
    process" exactly once.

  In each test a sibling holds `Active(self.code)` the whole time. `n.keep.commit == c1` is read before the clone
  moves. The sibling moves the clone with a `Keep` of its own (`take` with exec patched, then `boot`, plus
  `healthy` for `ok`). It fetches the bundle file directly, so the node under test makes no `/v1/code` request.

## How it was checked

- `ham compute run --heavy -- python3 tests/run.py -j 16 test_node_update` (job J2b96ad12a342 on pve2-cpu): 32
  tests, OK. That includes the three new tests and the existing sibling, self-update and stale-gating tests. Log:
  `files/test_node_update.log`.
- I did not run the whole `tests` check (`python3 tests/run.py -j 16`) here; the hub runs it on the merge. The only
  other test file that touches self-update is `tests/test_compute_cluster.py`, and it calls `switch` and
  `Keep.take`, which are unchanged.
- I checked by reading the code, not by running it, that tests (a) and (b) need the new gate. Without it, (a)'s
  `try_exclusive_active` is refused by the sibling's `Active`, so no exec happens and the third pass ends `serve`.
  (b) would log "waiting for another ham process" and no "finish starting".

## Worth knowing

- The `ok` path trusts the shared record. A commit some sibling already served is not tried again by this
  process. If it still fails in this process's first cycle, `back()` writes `rollback_failed` (moved_head false)
  and `ham agent` exits, as before for non-movers. The gate only makes that much less likely.
- `Keep.commit` is still lazy (T081). A node whose `Keep.commit` is first read after a sibling moved HERE thinks
  it runs the new commit, and `wants()` is False, so it never restarts. This change does not touch that.
