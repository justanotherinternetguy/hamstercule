Milestone {{milestone}} of `plan.md` is over. How each of its tasks ended, from the hub's records:

{{outcome}}

Bring `plan.md` up to date, and change no other file:

- Tick each task that landed (`[x]`) and put its commit after it in backticks.
- A task that was canceled or failed: if the work is still needed, put it back as a new task in the next
  milestone, said so that it can be done this time; if not, tick nothing and say under Architecture & Key Decisions
  why it was dropped.
- Record under Architecture & Key Decisions any change of design the landed work made: read what landed
  (`git log -p` on `ham/main`) rather than the task titles.
- Make the next milestone ready to work from: split any task that is too big for one agent, add the tasks the
  landed work showed are missing, and name the check that decides each where there is one ({{checks}}).
- Tick a done criterion only when you checked it yourself, and say how in your report.

{{format}}
