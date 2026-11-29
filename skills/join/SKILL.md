---
name: join
description: Join a shared Hamstercule run that someone else hosts, from your clone of the project. Use when the user pastes a `ham join` line or a JOIN file, or asks to join, connect to or contribute to a teammate's Hamstercule run.
argument-hint: "<the ham join line you were sent>"
---

# Hamstercule: join a shared run

A shared run has one hub (someone's always-on machine) and several nodes. This machine is about to become a node:
it takes tasks from the hub, does them in local git worktrees, and sends the results back as git commits. Joining
checks that this clone scores things exactly as the hub does, then registers it.

`ham` is the Hamstercule command: `ham` if it is on your PATH, otherwise `bin/ham` in the Hamstercule folder (in Claude Code, `${CLAUDE_PLUGIN_ROOT}/bin/ham`).

What the user asked for: the request that brought you to this skill (in Claude Code it is also here: `$ARGUMENTS`).

## 1. Check the ground

- You must be inside a git clone of the project the run is about. `git remote -v` must show the remote the hub
  uses (normally `origin`). If the user has no clone yet, ask where to put it; do not guess a location.
- `git ls-remote --heads <remote> 'ham/*'` must list `ham/state`. If it lists nothing, the hub has not shared
  the run yet or this account cannot read the repository: say so and stop.
- This account needs push access to that remote, or to a fork of it (then pass `--push <fork remote>`). Nodes
  push only under `ham/`; they never push to the project's own branches.
- The project's data and builds must be in place, the same as on the hub. Follow the project's own setup notes.
  If they are missing, the next step tells you which files differ.

## 2. Join

Run the line the user was sent, from the root of the clone. It looks like one of:

    ham join --name <name> --hub <url> --token <token>

The token is a secret that identifies this person to the hub. Pass it to `ham join` and nowhere else: do not copy
it into a file, a commit or a message. `ham` keeps it in `.ham-node/node.json`, readable only by the user and
excluded from git.

Read the result:

- `joined as <name>; roles: …` — done.
- `NOT QUALIFIED` with a list of files — those protected files (the evaluator, its data) differ from the hub's
  or are missing here. Bring them in line with the hub (fetch the data again, check out the right commit), then
  run the same join line again. Never edit an evaluator or its data to make the hashes match some other way.
- A warning that the champion scores differently here — the files match, so the environment differs (Python,
  library versions). Tell the user; scores computed on this machine cannot be trusted until that is resolved. The
  hub's own gate still decides every score.
- `cannot reach the hub at …` — the hub's address did not answer from this machine: it is down, or this machine
  is not on the network the hub is served on (a tailnet, a VPN). Nothing works without it; tell the user.

## 3. Make the work loop smooth

Every task agent runs `ham check`, `ham score` and project commands inside `.ham-node/wt/`. If this session asks
for approval of each shell command, suggest that the user allow `ham` (and the project's own build and run
commands) in their agent program's settings for this repository before starting work. `ham skills install` puts
these Hamstercule skills where the user's other agent programs find them, and `ham hooks install` lets Codex and
Gemini CLI hand a working agent the notes left on its task, as Claude Code's plugin does.

## 4. Hand over

Tell the user: the name and roles this node has, which transport it uses, and what comes next:

- the `hamstercule:work` skill to start taking tasks from a session, or `ham agent --sandbox` to work the run
  unattended, each task as its own headless agent of the program this clone joined with (`ham join --help` lists
  them; `--harness` on `ham agent` switches);
- the `hamstercule:library` skill (an entry of kind `idea`) to propose a direction to the run's planners;
- `ham status` to see the run: phase, champion, who holds which task.
