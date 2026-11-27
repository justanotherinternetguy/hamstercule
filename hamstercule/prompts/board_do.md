## What to do

Make the change the task describes, in this worktree. It is a checkout of the project's integration branch.

- Keep the change as small as the task allows. Do not reformat or tidy code the task does not touch: every extra
  line is something a reviewer must read and a place where another agent's change can collide with yours.
- {{check_line}}
- Do not commit. Everything you leave in this worktree (outside ignored files) is handed in as one change.
- If the task cannot be done as written, or you need a decision only a person can make, stop and run
  `{{ham}} work ask {{task_id}} "<your question>"`. Do not guess at a decision.

{{rework}}

Then write `{{out_report}}`: what you changed and why, how you checked it (commands and what they printed), and
anything the reviewer should look at closely. A reviewer on another machine reads this next to your diff.
