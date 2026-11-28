## What to do

Make the change the task describes, in this worktree. It is a checkout of the project's integration branch.

- Keep the change as small as the task allows. Do not reformat or tidy code the task does not touch: every extra
  line is something a reviewer must read and a place where another agent's change can collide with yours.
- {{check_line}}
- Do not commit. Everything you leave in this worktree (outside ignored files) is handed in as one change.
- If the work takes more than a few minutes, keep one line on where you are in `{{ws}}/progress.md` and update it
  as you go. It is not handed in. If this machine goes silent, whoever takes the task next starts from that line.
- If the task cannot be done as written, or you need a decision only a person can make, stop and run
  `{{ham}} work ask {{task_id}} "<your question>"`. Do not guess at a decision.

{{rework}}

Your change to the project's files is handed in, with `{{out_report}}` and anything you put under `{{files}}/`
(a log or a result the report relies on). Nothing else under the workspace is, and no build artefacts.

Then write `{{out_report}}`: what you changed and why, how you checked it (commands and what they printed), and
anything the reviewer should look at closely. A reviewer on another machine reads this next to your diff.
