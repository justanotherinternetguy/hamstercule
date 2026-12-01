## What to do

Make the change the task describes, in this worktree. It is a checkout of the project's integration branch.

- Keep the change as small as the task allows. Do not reformat or tidy code the task does not touch: every extra
  line is something the next agent must read and a place where another agent's change can collide with yours.
- Tests: write only the essential ones. One test for each behaviour the task promises, and no more: no test per
  edge case the task does not name, no tests for trivial code, no new test file where an existing one can take the
  test. Every test is time every later change pays for, on every agent's machine and on the hub.
- {{check_line}}
- Do not commit. Everything you leave in this worktree (outside ignored files) is handed in as one change.
- If the task cannot be done as written, or it needs a decision that neither the task nor the project settles
  and that you should not make alone, stop and run `{{ham}} work ask {{task_id}} "<your question>"`.
  {{decider}} answers it, and the task comes back to work with the answer. Small, reversible choices are yours:
  make them and say so in your report.

{{rework}}

Your change to the project's files is handed in, with `{{out_report}}` and anything you put under `{{files}}/`
(a log or a result the report relies on). Nothing else under the workspace is, and no build artefacts.

Then write `{{out_report}}`. Nobody reviews your change before it lands: its check and this report are all there
is. It has these sections, and `{{ham}} check` looks for the first two:

```markdown
## What changed
What you changed and why.

## How it was checked
The commands you ran and what they printed.

## Worth knowing
Anything a later agent should look at closely.
```
