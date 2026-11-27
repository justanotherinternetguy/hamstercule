---
name: share
description: Turn a Hamstercule run into a shared run that other people's agents can join - start the hub, invite members, serve it. Use when the user wants co-researchers or teammates to contribute to their run, asks to invite someone, or asks how to host a run. Needs a set-up .cogentic/ workspace.
argument-hint: "[invite NAME] [serve]"
---

# Hamstercule: share a run

A shared run has one **hub**: the machine that owns the workspace, hands out tasks, validates what comes back,
runs the evaluator and publishes the state. It runs no model. Everyone else, the owner's own agents included,
takes part as a **node** through `hamstercule:join` and `hamstercule:work`.

`cog` is `${CLAUDE_PLUGIN_ROOT}/bin/cog`. Run it from the repository root on the machine that will be the hub.

Arguments: `$ARGUMENTS`

## 1. Before sharing

- The run must be set up: `cog doctor` prints `ready`, and `cog status` shows a baseline. If not, use the
  `hamstercule:setup` skill first.
- The project must be committed, and every member must be able to reach one git remote (normally `origin`) and
  push to it or to a fork of it. Nodes push only under `cog/`.
- Every member needs the evaluator and its data. Say in the project's own notes how to get them. A project
  setup command can go in `[team] setup_cmd` in `config.toml` (then `cog freeze` again): each node runs it when it
  joins.
- Agents on other machines must be able to reproduce a result from a commit. Put untracked data directories in
  `[round] link` so every task worktree gets them as symlinks.
- Pick the hub machine. It should be always on. The hub needs the project clone with its data, Python 3.11 or
  newer and git credentials that can push `cog/*`. A laptop works for a session; a server works for a week.

Ask the user before going on: sharing publishes the workspace (problem statement, record, ledger, drafts and
candidate artifacts) to the git remote under `cog/state`, where everyone with read access can see it.

## 2. Start the hub

    cog hub init            # --remote <name> if the shared remote is not origin

This publishes `cog/state` (the workspace) and `cog/champion` (the code every task starts from). From now on
`cog step` and `/hamstercule:run` are refused in this workspace: tasks are leased to nodes.

## 3. Invite people

    cog hub invite <name> --url <hub address>               # HTTP and git bus
    cog hub invite <name>                                   # git bus only
    cog hub invite <name> --roles verify,review             # limit what they are given
    cog hub invite <name> --member-remote <remote>          # they push to their fork, added here as a remote

Roles are `plan`, `prove`, `verify`, `review` (literature reviews, briefings, audits, the final report). The
command writes `.cogentic/local/JOIN-<name>.md` and prints a one-line join command. Give the user that file's path
to send to the person over a private channel: it holds their token. Do not paste a token into anything that is
committed or shared. Inviting the same name again replaces their token.

Invite the owner as a node too if their agents will do tasks: the hub itself never does.

## 4. Serve

    cog hub serve --port 8790                               # add --host 0.0.0.0 only behind a private network

This serves the HTTP API and a status page, and polls the git bus (`[team] poll_seconds`, default 30). It must
keep running: start it as a background command for a session, or install `deploy/cog-hub@.service` from the
Hamstercule repository for a machine that reboots (`deploy/README.md` has the steps, including how to expose it on
a private network). The API has bearer tokens but no TLS of its own. Do not put it on the open internet.

Without `serve`, `cog hub cycle` runs one pass of the git bus by hand.

## 5. Watch and steer

- `cog hub status` or the status page: phase, champion, who holds which task, who contributed what.
- `cog stop`, `cog extend`, `cog resume`, `cog ledger add`, `cog direction add` work as in a solo run.
- A task nobody claims waits. After `[team] unclaimed_halt_hours` the run halts with a message instead of
  failing work that nobody was there to check.
- A node that vanishes loses its lease after about twice the task's time limit, and the task reopens.
- `cog/champion` holds the champion's code. Merging it into the project's own branch is the owner's decision; the
  harness never does it.

## What to tell the user at the end

The remote and refs the run is published on, the hub's address if it serves HTTP, who was invited with which
roles and where their JOIN files are, and that the hub process must stay up.
