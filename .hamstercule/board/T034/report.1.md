## What changed

Added `hamstercule/loop.py`: independent research/blueprint/build/test tracks, repeated brainstorm/feedback stages, bounded loop count, settled-item absorption, and idempotent posting. Feedback is saved under `loops/L00n/feedback.md`, shared as a library finding, and included in full in the next brainstorm.

Wired the three hub-only task kinds, JSON validators, loop report sections, triage suppression, model role names, defaults, and blueprint check registration into the board and hub. Existing plan handling stays in place. Added one integration test in `tests/test_board_more.py`; prompts and entry-point changes remain for their assigned tasks.

## How it was checked

Ran only `test_board_more.Behaviours.test_two_tracks_repeat_with_feedback_then_stop` via `ham compute run -- python3 tests/run.py ...`. Job `J18f2e968dac8` passed on pve2-cpu (one test, five seconds). The test exercises two tracks across two loops, eight real checked build landings, independent progress, after-index dependencies, test compute routing, feedback persistence and carryover, malformed structured hand-ins, one loop_done event, idempotence, and an ordinary research task without loop state. The first run caught an incorrect expected task count in the new test; corrected 26 to the actual 24 and reran successfully.

`git diff --check` passed. The full suite was not run, as requested; the hub runs it on integration. Exact successful test output is in `files/loop-test.txt`.

## Worth knowing

`loop.loop_body(ws, st, stage, track=None)` is the plain-text hand-over for the prompt task to replace. JSON checkers and roles live in `loop.CHECKERS` and `loop.ROLES`; task context carries the descriptor's `loop` object. A test's compute preference comes from blueprint `test.compute` (or top-level `compute`). Feedback is limited to 16000 rendered characters so it fits in full beside the goal in the next brainstorm.

A failed/canceled research stage advances with its missing output identified; a failed/canceled blueprint advances to testing with no builds. Failed/canceled builds and tests count as settled. A brainstorm that produces no accepted tracks or feedback that never succeeds ends the loop with a loop_done reason rather than inventing an agent decision.
