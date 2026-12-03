# T162: a run can require one check of every change

## What changed

- **New setting `[board] required_check = "<name>"`** (default `""`, in `hamstercule/ws.py` and the config
  template). It names a check from `[board.checks]`. The hub runs it on every change to tracked files,
  whatever check the task names, including `none`. It runs **as well as** the task's own check, not instead of it.
- **`hamstercule/board.py`**
  - `checks_for(ws, root, d, base, cand)` gives the checks a merged change must pass: the task's own check, then
    `required_check` if the change touches a tracked file outside `.hamstercule/` (`changed()` leaves out the
    workspace). A change with nothing outside `.hamstercule/` gets no required check. Such a change is
    already refused as "changes nothing" by `merge()`.
  - `judge()` (one change at a time) now runs a list of checks in order: own, required, then hot (`hot_check`
    for a hot change, as before). The first check that fails sends the change back with
    `the check `<name>` failed …`, and the change does not land. The check record keeps the extra results
    under `required_check` / `hot_check`, as `hot_check` was kept before. An interrupted check stops the list,
    and the change is judged again later.
  - `batch()` (the merge queue) uses each change's `checks_for` list, not only `d["check"]`. `work()` now also
    queues check-`none` changes when `required_check` is set, so they are batched and checked too.
  - If `required_check` names a check that is not defined, `judge()` returns `blocked` with the reason and
    `batch()` steps aside. Nothing lands until config.toml is fixed. The board fails closed and does not land
    changes unchecked.
  - `post()`: a `do` task posted by `"hub"` with no check gets `required_check` as its check. That covers the R&D
    loop's posts (`loop.py` posts with `by="hub"`), the orchestrator's splits and reframes (`split()` posts as
    `"hub"`), and the champion and upstream merge tasks in `hub.py`. A person's or member's post keeps what it
    said, but the hub still runs the required check on it when it lands.
  - `rules()`: a `do` task's prompt lists "Pass the check `<required>`…" (source
    `board.required_check`) when the task does not already name that check. The agent knows before it hands in.
- **Docs**: INFO.md (task board, next to `board.hot`) and `hamstercule/templates/config.toml` describe the setting.
- **Test** `tests/test_meet.py::Required`, with `required_check = "tests"`:
  - Two check-`none` tasks are handed in. One adds `doc/ab.md`, which the stand-in scope check refuses. The other
    adds `mul` to calc.py.
  - The `doc/ab.md` change is sent back (`open`, "the check `tests` failed"). `doc/ab.md` is not on ham/main.
  - The calc change lands, with check `tests` recorded.
  - A `do` task posted by the hub names `tests`. One posted by a person keeps `None`.
  - Both changes have no check of their own, so they go through the merge-queue (batch/bisect) path.

## How it was checked

RESULT_PLACEHOLDER

## Worth knowing

- The T040 case: with `required_check = "tests"` set on that run, T040's `doc/…` file would have failed the
  `tests` scope test and gone back. This change does not remove a bad file that has already landed. On
  xmas-dav2d, `doc/itx16_avx2_ab_10bit.md` must still be reverted on ham/main by hand.
- The setting stays off by default (`""`), so runs that do not set it behave as before.
