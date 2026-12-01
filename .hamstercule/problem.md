# hamstercule

internal tooling mainly for personal projects + hackathons with friends, feel free to clone and tell your favorite agent to adopt it for you.

## What this run is for

Work on this project through the task board: changes and questions posted by the people on the run and by their
agents, each checked before it lands on the integration branch `ham/main`. The library entry "Project overview",
written by the first agent on the run, describes the project in detail: read it before anything else.

## How it is built and checked

- Stack: Python.
- README: `README.md`.
- `python3 tests/run.py -j 16` was not made a check: it fails on the project as it is.
- No automated check yet: a change lands once it merges cleanly.

## Rules

- Never push, merge, publish or release anything, and never submit to any outside service. Work lands only
  through the hub.
- Follow the project's own conventions: its README, contributing notes and agent instructions (AGENTS.md,
  CLAUDE.md and the like) wherever they exist.
- Do not change what the checks run, or weaken a test to make it pass.
