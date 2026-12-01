Write `plan.md` at the root of the repository: the plan this run works from. Write no application code: the plan
is the whole of this task, and the board builds what it says, milestone by milestone, once it lands.

The goal, as the run was started with it:

{{goal}}

Before you write, read what is in the repository (it may be empty but for a README) and decide how the goal is
best reached. The plan is for people and for the agents that will each take one of its tasks with no other
context, so make every task small enough for one agent to finish and to be checked, and say in the architecture
what every task needs to know: the language, the layout, the interfaces between the parts, how it is tested.

Plan for many agents at once. Anyone may join this run with their own agent, and every task that can start goes
to whoever is free, so a plan that is one long chain leaves all but one of them idle. Fix the interfaces between
the parts in the architecture section first (module and function signatures, file formats, API routes and their
JSON), so that the parts can be built side by side against them: a user interface against the agreed API with
stub data, a server against the agreed engine interface, tests against the agreed formats. Give a task `deps`
only on what it truly cannot start without, and prefer several independent tasks in a milestone to one task
that waits on another. A milestone after the first should normally have at least three tasks that can start
together.

Keep the test suite small and fast: each task's behaviours get one test each, and no task exists only to add more
tests. The check runs on every change from every agent, so a slow suite slows the whole run.

{{compute}}

{{format}}

The checks this run has so far: {{checks}}.

Your plan is checked against that format when you hand it in; what was wrong with an earlier one:

{{errors}}

In your report, say in a few lines what the plan does and the choices you made that a reader might not expect.
