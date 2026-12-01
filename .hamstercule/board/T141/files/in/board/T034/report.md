## What changed

Restored the prior implementation of `hamstercule/loop.py` and its board/hub wiring: independent research, blueprint, build and test tracks; repeated brainstorm and feedback stages; bounded loops; idempotent posting and settled-item absorption. Feedback is saved in `loops/L00n/feedback.md`, shared as a library finding, and included in the next brainstorm.

Added the three hub-only kinds, structured-output validators, required report sections, loop defaults and model role names, triage suppression, and blueprint check registration. Existing plan handling remains. The single integration test covers two tracks across two loops and an ordinary research task without loop state.

Addressed the recorded rejection in `Hub.push_mirror`: classify the full, scrubbed Git diagnostic returned by `git_rc` before shortening an unrelated error for display. Previously `git()` kept only the last 400 characters, which cut off `stale info` with the compute runner's long temporary paths. Atomic pushes and the state lease remain unchanged; no test or check was weakened.

## How it was checked

Ran only `ham compute run -- python3 tests/run.py test_board_more.Behaviours.test_two_tracks_repeat_with_feedback_then_stop`, as requested. Job `Jd657f1f3818f` ran on pve2-cpu and passed: one test in five seconds. Output is in `files/loop-test.txt`.

The test exercises eight checked build landings, independent track progress, after-index dependencies, test compute routing, feedback persistence and full carryover, malformed structured hand-ins, idempotence, one loop_done event, and ordinary research without loop state. `git diff HEAD --check` passed.

The mirror diagnosis was checked against the previous attempt's stored check output and the implementation of `git()`/`git_rc`; its separate failing test was not rerun because this task explicitly limits execution to the loop test. The hub will run the full suite on integration.

## Worth knowing

`loop.loop_body(ws, st, stage, track=None)` provides the plain-text hand-over for the prompt task. Checkers and role mappings live in `loop.CHECKERS` and `loop.ROLES`. Test compute comes from blueprint `test.compute`, falling back to top-level `compute`. Rendered feedback is capped at 16000 characters to fit in full beside the goal.

Failed/canceled stages count as settled. Research failure can proceed to a blueprint; blueprint failure proceeds to testing with no builds. Brainstorm or feedback failure ends the loop with an explicit loop_done reason.
