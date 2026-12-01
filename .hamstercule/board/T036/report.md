## What changed

- Five stage prompts in `hamstercule/prompts/`, each wrapped in `board_frame.md`:
  - `loop_brainstorm.md`: a quick overview search (web and `ham search --arxiv`). It reads the inline feedback and proposes up to K tracks with distinct, non-overlapping scopes. It may repeat a dropped track only if its `why` says what is different.
  - `loop_research.md`: deep research on one track: web search, `{{sources}}` (rsrc for X/HN/Reddit/YouTube plus the arXiv rows), `ham search --arxiv` / `ham fetch arxiv:ID` (or say so if they are missing), papers read in full, a comparison and one recommendation. It cites only URLs a tool returned and shares each paper relied on with `ham share --kind paper --title … --link URL`. Report sections: Short answer / Prior art / Approaches compared / Recommendation / Sources.
  - `loop_blueprint.md`: build tasks of one working piece each, at most `max_build`. No task is only tests, tooling, setup or docs (the rule from `plan_architect.md`). Order comes from `after` indexes; tasks stay inside the track's scope. It asks for a concrete `test{what,how,success,compute}` and proposed `checks`.
  - `loop_test.md`: run the test as one job via `ham compute run` (and `ham score` if the run has an evaluator), measure, change no code. Sections: Results / Verdict (works, partly or fails) / What to change, plus an optional `files/results.json`.
  - `loop_feedback.md`: compare the tracks on evidence only, keep or drop each, lessons, next directions, and `continue` (false when the goal is met or no direction is worth another loop). The whole stays under 16000 characters.
- `board.prompt()` picks `loop_<stage>.md` from the kind (brainstorm, blueprint, feedback) or from `d["loop"]["stage"]` (research, test). A loop's build tasks keep `board_do.md`. It passes `loop_n`, `loop_tracks`, `max_loops` and `max_build`. Blueprint and test get the full machine list.
- `loop.loop_body()` was rewritten to hand over material only (the output formats moved to the prompts). Each part is capped, and a cut names the path of the whole file:
  - brainstorm: goal (2000 chars), intake overview from a completed intake's `intake.json` (loop 1 only, 4000), paths to older feedback files, and the previous `feedback.md` in full;
  - research: the track (question, why, builds_on, hints, scope), the brainstorm overview, and the other tracks' titles;
  - blueprint: the track, plus the research report's Short answer and Recommendation (4000 each) and the report's path;
  - test: the track, the approach, the blueprint's `test` section, and for each build: state, landed commit, check name and pass/fail, and the last 600 chars of its latest `check.N.json` tail;
  - feedback: for every track: question, approach, test Results / Verdict / What to change (cap shared across tracks), test state if it did not complete, and how many builds landed.
- New helpers in `loop.py`: `section()` (it also replaces the inline Verdict regex in `loops()`), `capped()`, `check_tail()` and `STAGES`.
- `tests/test_board_more.py` (the loop test from T034, extended as the task allows): each stage's rendered prompt has no unfilled `{{…}}` and shows its own text: the research prompt has the arXiv sources rows, blueprint has the research Recommendation, test has the blueprint's test and "landed commit:", and feedback has the test Verdict. The existing check that L2's brainstorm contains L1's full feedback still passes.

## How it was checked

On the cluster (`ham compute run --heavy`, pve2-cpu): `python3 tests/run.py test_board_more test_prompts test_board -j 16` → 64 tests, OK. Earlier in the same job, `files/render_stages.py` ran the loop test and saved each stage's rendered prompt. I read them; five are kept in `files/rendered/`: L2 brainstorm (carries L1's feedback in full), and the L1 research, blueprint, test and feedback prompts for track a. The first run failed one assertion of mine ("Propose at most 2 tracks"). The test sets `tracks=2` only on its in-memory config, and the hub renders from its own config (3), so the assertion now uses a number-free phrase. I did not run the whole suite; the hub does.

## Worth knowing

- The research checker (`board.check_report`) still requires only Short answer / Approaches compared / Recommendation / Sources. The prompt also asks for Prior art, which the checker does not enforce.
- `tests/test_board_more.py` is outside the declared scope; the task text allows extending the loop test there.
