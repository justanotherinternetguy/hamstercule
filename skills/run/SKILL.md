---
name: run
description: Run Hamstercule prove-verify rounds on the current repository from this session, on this machine. Use when the user asks to run, continue or resume Hamstercule, to hill-climb a score with the harness, or to work a long technical task through verified rounds. Needs a .hamstercule/ workspace (create one with the setup skill first).
argument-hint: "[headless] [rounds N]"
---

# Hamstercule: run rounds on this machine

A run is always the same thing: a hub issues tasks and leases them to nodes. On one machine, `ham up` serves the
hub on 127.0.0.1 and joins one local node, whose clone is in `.hamstercule/local/node`. You are the dispatcher
for that node, exactly as in the `hamstercule:work` skill. All state is on disk, owned by the `ham` CLI.

`ham` is `${CLAUDE_PLUGIN_ROOT}/bin/ham`. Run it from the repository root.

Arguments: `$ARGUMENTS`

## Before the first step

Run `ham status`.

- No workspace: stop and use the `hamstercule:setup` skill.
- The run is already shared with other people (it has members other than `local`): use `hamstercule:work` from a
  joined clone, or `hamstercule:share` to look after the hub.
- `halted`: read the reason. It names the fix (re-freeze after a deliberate change, or hand-write a plan). Tell the
  user what happened; fix it only if the cause was your own or the user's deliberate edit; then `ham resume`.
- `done`: the budget is used. Report the result (see "When the run ends"). Continue only if the user asks, with
  `ham extend --rounds N`.
- If the user gave `rounds N`, and the run needs more budget for that, use `ham extend`.

## The loop

1. Start the hub: `ham up --agents 0` as a background Bash command. It prints the hub's address (with a token:
   the status page) and the local node's directory, and serves until stopped. Leave it running.
2. Follow the `hamstercule:work` skill, with every `ham` command given the node's directory:
   `ham -C .hamstercule/local/node work next --json -n 2 --wait 9`, one subagent per task with exactly the task's
   prompt, then `ham -C .hamstercule/local/node work submit <task>`. Planning, proving, verifying and the final
   report are all tasks you dispatch; you do none of them yourself, and the rules of that skill apply.
3. After each round, give the user one or two lines: the champion, what was accepted, what the ledger gained
   (`ham status`, `ham record`).
4. Stop when `ham status` says `done` or `halted`, then stop the background hub.

With `headless` in the arguments, do not dispatch: run `ham up --sandbox` as a background Bash command and report
its output when it finishes. Each task then runs as its own `claude -p` process inside a sandbox that can write
only to that task's worktree; say that to the user first, and that those agents still have the network. Without
bubblewrap, `ham up` runs them with the flags under `[drive]` in `config.toml`, which as shipped refuse every
command.

## When the run ends

Read `.hamstercule/final/report.md` and `ham status`, then tell the user: the best verified result and its gate
score against the baseline, where the artifact is, whether the report passed its final audit, the caveats, and
what is left for them (submitting, merging `ham/main`). With one owner, every verification was a fresh-context
self-check: say so.

## After an interruption

After a context compaction, a new session, or a crash: run `ham status`, start the hub again if it is not
running, and continue the loop. A task whose agent died is handed out again when its lease runs out, or at once
after `ham -C .hamstercule/local/node work release <task>`.

## Useful commands

`ham status`, `ham record`, `ham ledger`, `ham task list` to look. `ham stop` finishes after the current round.
`ham ledger add …` and `ham direction …` record what the human vouches for.
