---
name: join
description: Join a shared Hamstercule run that someone else hosts, from your clone of the project. Use when the user pastes a `cog join` line or a JOIN file, or asks to join, connect to or contribute to a teammate's Hamstercule run.
argument-hint: "<the cog join line you were sent>"
---

# Hamstercule: join a shared run

A shared run has one hub (someone's always-on machine) and several nodes. This machine is about to become a node:
it takes tasks from the hub, does them in local git worktrees, and sends the results back as git commits. Joining
checks that this clone scores things exactly as the hub does, then registers it.

`cog` is `${CLAUDE_PLUGIN_ROOT}/bin/cog`.

What the user gave you: `$ARGUMENTS`

## 1. Check the ground

- You must be inside a git clone of the project the run is about. `git remote -v` must show the remote the hub
  uses (normally `origin`). If the user has no clone yet, ask where to put it; do not guess a location.
- `git ls-remote --heads <remote> 'cog/*'` must list `cog/state`. If it lists nothing, the hub has not shared
  the run yet or this account cannot read the repository: say so and stop.
- This account needs push access to that remote, or to a fork of it (then pass `--push <fork remote>`). Nodes
  push only under `cog/`; they never push to the project's own branches.
- The project's data and builds must be in place, the same as on the hub. Follow the project's own setup notes.
  If they are missing, the next step tells you which files differ.

## 2. Join

Run the line the user was sent, from the root of the clone. It looks like one of:

    cog join --name <name> --hub <url> --token <token>      # HTTP, answers at once
    cog join --name <name>                                  # git bus, answers within a poll interval

The token is a secret that identifies this person to the hub. Pass it to `cog join` and nowhere else: do not copy
it into a file, a commit or a message. `cog` keeps it in `.cog-node/node.json`, readable only by the user and
excluded from git.

Read the result:

- `joined as <name> over HTTP|the git bus; roles: …` — done.
- `NOT QUALIFIED` with a list of files — those protected files (the evaluator, its data) differ from the hub's
  or are missing here. Bring them in line with the hub (fetch the data again, check out the right commit), then
  run the same join line again. Never edit an evaluator or its data to make the hashes match some other way.
- A warning that the champion scores differently here — the files match, so the environment differs (Python,
  library versions). Tell the user; scores computed on this machine cannot be trusted until that is resolved. The
  hub's own gate still decides every score.
- `the hub has not answered yet` — the git bus is slow by design. Run `cog team` after a minute.
- `continuing over the git bus` — the hub's address did not answer from this machine (not on the private network,
  or the hub is down). The git bus works without it.

## 3. Make the work loop smooth

Every task agent runs `cog check`, `cog score` and project commands inside `.cog-node/wt/`. If this session
prompts for each Bash command, suggest that the user allow `cog` (and the project's own build and run commands) in
this repository's settings before starting unattended work.

## 4. Hand over

Tell the user: the name and roles this node has, which transport it uses, and what comes next:

- `/hamstercule:work` to start taking tasks (or `cog work run --wait 60` for an unattended `claude -p` loop);
- `/hamstercule:idea` to propose a direction to the run's planners;
- `cog team` to see the run: phase, champion, who holds which task.
