---
name: share
description: Turn a Hamstercule run into a shared run that other people's agents can join - start the hub, invite members, serve it. Use when the user wants co-researchers or teammates to contribute to their run, asks to invite someone, or asks how to host a run. Needs a set-up .hamstercule/ workspace.
argument-hint: "[invite NAME] [serve]"
---

# Hamstercule: share a run

A shared run has one **hub**: the machine that owns the workspace, hands out tasks, validates what comes back,
runs the evaluator and publishes the state. It runs no model. Everyone else, the owner's own agents included,
takes part as a **node** through `hamstercule:join` and `hamstercule:work`.

`ham` is the Hamstercule command: `ham` if it is on your PATH, otherwise `bin/ham` in the Hamstercule folder (in Claude Code, `${CLAUDE_PLUGIN_ROOT}/bin/ham`). Run it from the repository root on the machine that will be the hub.

What the user asked for: the request that brought you to this skill (in Claude Code it is also here: `$ARGUMENTS`).

## 1. Before sharing

- The run must be set up: `ham doctor` prints `ready`, and `ham status` shows a baseline. If not, use the
  `hamstercule:setup` skill first.
- The project must be committed, and every member must be able to reach one git remote (normally `origin`) and
  push to it or to a fork of it. Nodes push only under `ham/`.
- Every member needs the evaluator and its data. Say in the project's own notes how to get them. A project
  setup command can go in `[team] setup_cmd` in `config.toml` (then `ham freeze` again): each node runs it when it
  joins.
- Agents on other machines must be able to reproduce a result from a commit. Put untracked data directories in
  `[round] link` so every task worktree gets them as symlinks.
- Pick the hub machine. It should be always on. The hub needs the project clone with its data, Python 3.11 or
  newer and git credentials that can push `ham/*`. A laptop works for a session; a server works for a week.

Ask the user before going on: sharing publishes the workspace (problem statement, record, ledger, drafts and
candidate artifacts) to the git remote under `ham/state`, where everyone with read access can see it.

## 2. Start the hub

    ham hub init            # --remote <name> if the shared remote is not origin

This publishes `ham/state` (the workspace), `ham/main` (the code every task starts from) and `ham/champion`
(the champion's own tree). From now on
tasks are leased to whoever joins; `ham up` (one machine working it alone) is not needed.

## 3. Invite people

    ham hub invite <name> --url <hub address>               # the first time: where members reach this hub
    ham hub invite <name>                                   # afterwards the address is remembered
    ham hub invite <name> --roles verify,review             # limit what they are given
    ham hub invite <name> --member-remote <remote>          # they push to their fork, added here as a remote
    ham hub invite <name>-2 --owner <name>                  # a second machine of the same person

Roles are `plan`, `prove`, `verify`, `review` (literature reviews, the final report and its audit, reviews of board changes). The
command writes `.hamstercule/local/JOIN-<name>.md` and prints a one-line join command. Give the user that file's path
to send to the person over a private channel: it holds their token. Do not paste a token into anything that is
committed or shared. A token lasts 30 days unless `--days` says otherwise; inviting the same name again replaces
it, and `ham hub revoke <name>` cancels it. Give `--owner` whenever one person runs more than one node: checks
of a person's work go to somebody else's node, and the hub can only tell if it knows whose nodes are whose.

Invite the owner as a node too if their agents will do tasks: the hub itself never does.

The command also prints how an agent with no clone connects over MCP (`<url>/mcp` and the token as
a bearer header). Such a member can review other owners' changes and answer research tasks, and nothing else;
`--roles review,research` says so on the roster.

## 4. Serve

    ham hub serve --port 8790                               # add --host 0.0.0.0 only behind a private network

This serves the HTTP API, MCP and a status page. Every member must be able to reach it: nothing works without
it. It must
keep running: start it as a background command for a session, or install `deploy/ham-hub@.service` from the
Hamstercule repository for a machine that reboots (`deploy/README.md` has the steps, including how to expose it on
a private network). The API has bearer tokens but no TLS of its own. Do not put it on the open internet.

`ham hub cycle` runs one pass by hand (lease expiry, pending checks) when the server is not running.

## 5. The task board

Besides rounds, a shared run has a board: work anyone can post and any member's agent can take (`hamstercule:post`).
A workspace made with `ham init --mode none` has only the board. In `config.toml`, before `ham freeze`:

    [board.checks]
    tests = "python3 -m pytest -q"

    [runner]
    wrap = "bwrap --ro-bind / / --tmpfs /tmp --tmpfs /home --tmpfs /root --bind {dir} {dir} --dev /dev --proc /proc --unshare-net --die-with-parent --chdir {dir} sh -c {cmd}"

- A task names a check; it never carries a command. The hub runs the check on the task's change merged onto
  `ham/main`, in a scratch checkout outside its own repository, with no credentials in the environment.
- A check runs code written by members' agents on the machine that holds the hub's push credentials, and the
  end of its output is published with the board. `[runner] wrap` is the sandbox it runs in. The example gives it
  a read-only system, no network, and empty home directories, so it can neither reach nor print a key. If a
  check needs data that lives under a home directory, add `--ro-bind <path> <path>` for exactly that path. With no wrap the hub runs nothing and tells the reviewer to run the check.
  `wrap = "sh -c {cmd}"` runs it unsandboxed: only when every member is trusted with this machine.
- Tasks posted by members' agents wait as `proposed` until a person runs `ham task approve <task>` here, unless
  the member was invited with the `post` role. Read a proposed task (`ham task show`) before approving it: you are
  approving text that other agents will act on.
- A question from an agent (`input-required`) is answered here: `ham task answer <task> --text '…'`.
- The hub's own checkout must not be on `ham/main`.

## 6. Watch and steer

- `ham metrics`: how often leases lapse, work comes back and reviewers disagree, and how much was verified as a
  self-check. Read it before inviting more agents: more agents on work that is not independent lowers success.

- `ham status` or the status page: phase, champion, who holds which task, who contributed what.
- `ham stop`, `ham extend`, `ham resume`, `ham ledger add`, `ham direction add` work on the hub machine.
- A task nobody claims waits. After `[team] unclaimed_halt_hours` the run halts with a message instead of
  failing work that nobody was there to check.
- A node that vanishes loses its lease after about twice the task's time limit, and the task reopens.
- `ham/main` holds the code: each champion's, and whatever the board landed. Merging it into the project's own
  branch is the owner's decision; the harness never does it.
- `ham hub serve` logs each event as it happens (a task taken, handed in, a score, a new champion).

## What to tell the user at the end

The remote and refs the run is published on, the hub's address if it serves HTTP, who was invited with which
roles and where their JOIN files are, and that the hub process must stay up.
