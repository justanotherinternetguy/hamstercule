## What changed

- INFO.md: "From a goal: plan first" is now "From a goal: R&D loops": `ham launch` puts the goal in problem.md and starts loop 1. It links to a new "R&D loops" section, placed before "The task board". That section gives the six stages with a table of what each hands in (brainstorm.json, research report.md, blueprint.json, do builds, test report.md, feedback.json), how tracks run side by side (own pace, separate scopes, proposed checks tried after the first landing), how feedback seeds the next brainstorm (loops/L00n/feedback.md, library finding, passed in full), when the loops stop, that triage is off during a loop, the `[loop]` settings and `ham loop status|start|stop`.
- INFO.md, adopt: intake now leaves only an overview, and loop 1's brainstorm starts from it. Intake posts tasks only on a run with no loop.
- INFO.md, board: removed the plan.md milestone sentence, and "the plan's author" is now "a loop's blueprint".
- INFO.md, "Outside sources": now "arXiv, X, Hacker News, Reddit, YouTube", with an arXiv bullet (`ham search --arxiv [--since]`, `ham fetch arxiv:ID`). Fixed the anchor link that points to it.
- README.md: the "A plan before code" feature line is now "R&D loops". The "Start a run" sentence now describes loop 1 and `ham loop`.
- ONBOARDING.md: unchanged. A member's agent does nothing different.

## How it was checked

- Checked the text against the code: hamstercule/loop.py (stages, checkers, limits, loops(), feedback path), cli.py (cmd_launch, cmd_adopt, cmd_loop, cmd_search --arxiv), adopt.py (loop_first, intake phase), board.py (intake gives no tasks during a loop, triage off while looping, report sections), hub.py (plan_checks) and templates/config.toml `[loop]`.
- grep finds no mention of plan.md, plan.json, milestones of a plan, or the architect/sync flow left in INFO.md, README.md or ONBOARDING.md. The remaining "milestone" hits are about `ham progress --milestone`.
- No test reads these files. Only the docs changed.

## Worth knowing

- skills/share/SKILL.md:25 still says to put a `- setup:` line "in plan.md's Compute & Verification Strategy section". That flow is gone, and `[team] setup_cmd` is the only way left. The file is outside this task's scope, so I left it.
- The root plan.md is Hamstercule's own historical development plan, not docs for the old flow. I left it alone.
