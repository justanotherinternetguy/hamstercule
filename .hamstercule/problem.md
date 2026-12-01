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

## Current R&D focus (from 2026-12-01): bring a new worker agent up to speed fast

Make worker agents on a Hamstercule run reach a correct first change sooner. Every task starts a fresh agent with no
memory of the project, so each one pays again to learn the codebase before it can work.

What we measured on this run (hub events, Claude nodes): on larger tasks the first edit comes 124 to 425 seconds in,
and about half of the sampled tool calls are reads (T017: 903 s total, first edit at 425 s; T046: 432 s, first edit
at 124 s). The code is about 19,500 lines of Python; INFO.md is about 100 KB; a task prompt is 5 to 11 KB. Codex and
agy nodes do not report their calls in a form we classified, so their share is unknown.

Questions for the loop:
- How do other multi-agent and agent-team systems bring a new agent up to speed: shared project maps or memory,
  hand-off notes, code indexes and retrieval, summaries kept up to date, warm or reused sessions, cached prompts,
  narrower task context? Look at published work (arXiv) and open-source systems, and say what holds up.
- Which of these fit Hamstercule, given its tenets: agents of different programs (Claude, Codex, Gemini/agy) on
  other people's machines, the hub runs no model, every task a fresh agent?
- Measure before and after on this run: time to first edit, total time per task, tool calls and reads per task, for
  each agent program. A change counts only if these numbers improve without more tasks sent back.
