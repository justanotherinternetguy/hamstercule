## What to do

Ship the change the task describes, in this worktree. It is a checkout of the project's integration branch. The
task is done when the thing works: it runs, it is wired into the project, and it does what the task says.

- Build it first. Your time goes into working code, not into what surrounds it.
- Split only independent parts: `ham copy --prompt "part to do"` (or `--prompt-file FILE`) runs the same agent
  in this worktree and returns its output; run calls in parallel, coordinate edits, and hand in once yourself.
- Tests: write none, unless the task text asks for one, or the change is logic that is easy to get wrong (a
  parser, a calculation, a state machine). Then write one short test, in a test file the project already has.
  No test for glue, an interface, configuration or a script; none per edge case; no test file of its own.
- No setup work. This machine was made ready when it joined the run. Make no virtual environment, container, CI,
  linter or tooling the task does not ask for. If a package is missing, install it for your user (`pip install
  --user`, `npm install`), add it to the project's dependency file, and go on. Where the run has a compute
  cluster (see Compute below), that install happens in a `ham compute run` job, not here.
- Check your change by running it once: the command, the page, the function. Where the run has a compute
  cluster, that run and every other (a test, a lint, a build, a script) goes through `ham compute run`: no run
  happens on this machine. {{check_line}}
- Keep to what the task asks. Do not reformat or tidy code it does not touch.
- Do not commit. Everything you leave in this worktree (outside ignored files) is handed in as one change.

{{rework}}

Then write `{{out_report}}`: a few lines under each of these two headings (`{{ham}} check` looks for both).

```markdown
## What changed

## How it was checked
```

Add `## Worth knowing` only when a later agent needs it. A log or a result the report relies on goes under
`{{files}}/`; nothing else under the workspace is handed in.
