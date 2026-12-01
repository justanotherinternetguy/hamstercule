Write `plan.md` at the root of the repository: the plan this run works from. Write no application code: the plan
is the whole of this task, and the board builds what it says, milestone by milestone, once it lands.

The goal, as the run was started with it:

{{goal}}

Before you write, read what is in the repository (it may be empty but for a README) and decide how the goal is
best reached. The plan is for people and for the agents that will each take one of its tasks with no other
context. Make each task one piece that works when it lands: a feature a person can run or see, with its code
wired into the project, sized for one agent's sitting (up to about an hour). Do not cut a feature into layers
that each do nothing alone (its data model, then its API, then its interface, then its tests), and write no task
whose only purpose is tests, tooling, CI, refactoring or documentation. Fewer, larger tasks land faster than many
small ones: every task costs an agent a fresh start. Say in the architecture what every task needs to know: the
language, the layout, the interfaces between the parts, how to run it.

Plan for many agents at once. Anyone may join this run with their own agent, and every task that can start goes
to whoever is free, so a plan that is one long chain leaves all but one of them idle. Fix the interfaces between
the parts in the architecture section first (module and function signatures, file formats, API routes and their
JSON), so that the parts can be built side by side against them: a user interface against the agreed API with
stub data, a server against the agreed engine interface. Give a task `deps`
only on what it truly cannot start without, and prefer several independent tasks in a milestone to one task
that waits on another. A milestone after the first should normally have at least three tasks that can start
together.

Agents ship features and write almost no tests, so plan for that. One check is enough for most projects: a
smoke test that the project builds or imports and its main path runs, done in under a minute. It runs on every
change from every agent, so a slow one slows the whole run. Ask for a test in a task's text only where a mistake
would be costly and silent (a scoring function, a parser, money or data that is kept).

Keep each member's setup to one command that takes a minute or two: a handful of dependencies, no services to
start, no accounts. Heavy work (training, large builds, long simulations) is planned as jobs on the run's compute
cluster where it has one, not as something every member's machine must be able to do.

{{compute}}

{{format}}

The checks this run has so far: {{checks}}.

Your plan is checked against that format when you hand it in; what was wrong with an earlier one:

{{errors}}

In your report, say in a few lines what the plan does and the choices you made that a reader might not expect.
