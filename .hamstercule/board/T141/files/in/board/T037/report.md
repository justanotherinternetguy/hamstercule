## What changed

- `ham launch` starts R&D loop 1 at brainstorm. `adopt.plan_first` is now `adopt.loop_first`: it turns intake off, writes the goal into problem.md under `## Goal`, and sets `st["loop"]={"n":1,"phase":"brainstorm"}`. `--prompt` is now always required.
- `ham adopt` keeps intake and sets `st["loop"]={"n":1,"phase":"intake"}`. While the loop is at intake:
  - the intake task is titled "Read the project and write its overview";
  - its prompt says to leave `tasks` empty (`{{intake_loop}}` in `board_intake.md`);
  - `check_intake` does not ask for tasks, and `apply_intake` drops any it is given, keeping only the overview and the library entries.
  When the intake settles, the existing `loops()` moves the loop to brainstorm, and the brainstorm body carries the overview.
- `ham loop status|start|stop` (cli.py `cmd_loop`). It works on a hub, in a joined clone (status only), and on a run that nobody serves yet (after `--no-start`).
  - `status` prints the loop number and phase, the limits, each track's stage and verdict, each past loop's feedback entry, and the latest feedback.md path.
  - `start [--tracks K] [--max-loops N]` begins a new loop, numbered after any earlier one, or resumes a stopped one. K and N are kept in `st["loop"]["limits"]`. A new `loop.limit()` reads them first and falls back to `[loop]`. It is used by `check_brainstorm`, `check_blueprint`, the max-loops stop and the stage prompts.
  - `stop` sets `stopped`: `loops()` posts nothing more (`loop.live()` is false), live tasks finish, and triage comes back.
- `ham status` (via `board.text`, also when the board is empty) and the web status page (`httpd.py`: `status_json["loop"]` plus one `<p>`) show one loop line from `loop.line()`. The multi-run index (`hubs.py`) shows the loop instead of the plan phase.
- `ham up --until-done` does not count the run idle while a loop is live. A loop posts each next stage one hub step after the last one settles, so without this a run could end between stages.
- Deleted the plan.md-first flow:
  - in board.py: `plans()`, `plan_text`, `plan_body`, `PLAN_ROLES`, the planning gate in `advance()`, the `plan_role`/`plan_task` descriptor fields, `ctx["plan"]` and the plan line in `board.text`;
  - in hub.py: `plan_errors` and its call in `inspect()`, and the `plan_ready`/`milestone_done`/`plan_completed`/`plan_failed` event texts (replaced by `loop_done`; the Discord colours too);
  - `hamstercule/plan.py`, removed whole: check registration needs nothing from it;
  - the four `prompts/plan_*.md`;
  - the plan display in httpd.py;
  - two plan.md comments in `templates/config.toml`.
- `Hub.plan_checks` stays and now reads only `st["loop"]["pending_checks"]`, which `loops()` fills from a blueprint's `checks[]` after the track's first landing. `register_check` is unchanged. The root `plan.md` document is untouched.
- Tests:
  - deleted `test_a_run_from_a_goal_plans_first_...` (the deleted flow);
  - `test_an_existing_project_is_adopted_and_its_first_work_found_and_done` (test_team.py) now checks the new path end to end: intake hands in its overview and its tasks are left out, the brainstorm body has the overview, and loop 1 runs brainstorm → research → blueprint → build "Add mul(a, b)" → test → feedback → done;
  - `tests/fake_agent.py` got default outputs for brainstormer, architect and analyst, and loop-shaped research and test reports, for that test.

## How it was checked

All runs were on the cluster through `ham compute run --heavy`. The script is `files/check.sh`; the output is in `files/check.log`.
- In a scratch folder:
  - `ham launch <empty dir> --prompt ... --no-start` made the repo and the run; `ham loop status` printed `R&D loop 1: brainstorm`; `ham status` printed `Board: no tasks. R&D loop 1: brainstorm`.
  - `ham adopt --no-start` in a scratch project, then `ham loop status`, printed `R&D loop 1: intake`.
  - `ham loop stop` then `status` printed the stopped line. `ham loop start --tracks 2 --max-loops 1` resumed at intake, and status showed the limits as 2 and 1.
- `python3 tests/run.py -j 16`: 435 tests OK on this worktree.
- The same suite with T044's diff (83ab5f6, which landed on ham/main meanwhile) patched on top: 436 tests OK (`files/merged.sh`).

## Worth knowing

- The declared scope named `web.py`, but the web status page is `httpd.py` (web.py is web search). The task also needed edits outside the declared scope: `hub.py` (plan_errors, plan_checks), `loop.py` (limits, start/stop/live/line, and intake → brainstorm when no intake is due), `httpd.py`, `hubs.py`, `discord.py`, `prompts/`, `templates/config.toml`.
- Not exercised directly: the HTML of the web status page's loop line. It is one `<p>` from `loop.line()`, the same function `ham status` uses.
- INFO.md and README still describe the plan.md flow; per K016 that is task E (docs).
