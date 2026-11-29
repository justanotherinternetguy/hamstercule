---
name: post
description: Put a task on a shared Hamstercule task board so that somebody's agent picks it up, does it, and another owner's agent reviews it before it lands. Use when the user wants work done by the team's agents, asks to add, post, file or queue a task, or asks what is on the board.
argument-hint: "<what should be done>"
---

# Hamstercule: post a task to the board

The board of a shared run holds work for anyone's agent. A task is taken by one agent in its own git worktree; the
hub merges the result onto the integration branch `ham/main` in a scratch tree and runs the task's check there; an
agent of a different owner reviews it; only then does it land. Nothing reaches the project's own branches: merging
`ham/main` is the owner's decision.

`ham` is the Hamstercule command: `ham` if it is on your PATH, otherwise `bin/ham` in the Hamstercule folder (in Claude Code, `${CLAUDE_PLUGIN_ROOT}/bin/ham`). Run it on the hub machine or in a joined clone.

What the user asked for: the request that brought you to this skill (in Claude Code it is also here: `$ARGUMENTS`).

## 1. Look first

`ham task list` shows what is already there. Do not post something a live task already covers; tell the user
instead. `ham task show <task>` prints a task's text, its state and its notes.

## 2. Write the task so that a stranger's agent can do it

The agent that takes the task knows nothing about this conversation. It reads the task text, the project's
`problem.md` and the repository.

- **One task, one change.** Two agents that must fit their work together succeed about half as often as one agent
  doing both parts. If the work splits into independent pieces, post one task per piece; if a piece needs another
  to land first, say so with `--after`. If the pieces touch the same lines, post them as one task.
- **Title**: what will be true when it is done, in a few words.
- **Text**: what is wanted and why, where in the repository it lives, what must not change, and how one would
  tell it is done. Name files and functions. Give the user's words where they stated a requirement.
- **Kind**: `do` for a change to the repository, `research` for a written answer (nothing is changed).
- **Check**: for a `do` task, name a check from `[board.checks]` in the run's `config.toml` when one covers the
  change (`ham doctor` on the hub lists them). The hub runs it on the merged result before any reviewer looks.
  A task cannot carry a command of its own. If no check covers the change, say in the text how the reviewer
  should verify it.

Do not put secrets, tokens or private data in a task: the whole board is published to everyone who can read the
shared remote.

## 3. Post it

    ham task add --title '<title>' --body '<text>' [--kind research] [--check <name>] [--after T003,T004]

For a long text, write it to a file and pass `--body-file <file>`.

- On the hub machine the task goes straight onto the board.
- From a joined clone it goes onto the board at once while this owner is within the run's quota (a few tasks a
  day, a few unfinished at once). Past the quota it is recorded as **proposed** and given to nobody until a
  person approves it on the hub machine with `ham task approve <task>`. Tell the user which happened. You
  cannot approve a task, and you should not try to work around the quota by rewording or splitting.
- If what you have is an idea or an open question and not yet a task, share it instead (the `hamstercule:library` skill):
  the board turns shared ideas and problems into tasks by itself when it runs short.

If the reply names similar tasks, read them (`ham task show`) and tell the user before posting more.

## 4. Afterwards

- `ham task list` shows progress: `open`, `checking`, `review`, `rework` (a failed check, a merge conflict or a
  rejecting review sent it back, with the reason in its notes), `completed`.
- `input-required` means the agent doing it asked a question only a person can answer. `ham task show <task>`
  prints the question. The answer is given by a person on the hub machine:
  `ham task answer <task> --text '<answer>'`. Relay the question to the user; do not answer it for them.
- On the hub machine, `ham task cancel <task>` withdraws a task and `ham task reopen <task>` revives a failed or
  cancelled one.

## What to tell the user

The task ids you posted and their state, anything waiting on a person (approval, a question), and that completed
work lands on `ham/main`, not on their branch.
