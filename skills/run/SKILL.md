---
name: run
description: Run Hamstercule prove-verify rounds on the current repository, with you as orchestrator. Use when the user asks to run, continue or resume Hamstercule, to hill-climb a score with the harness, or to work a long technical task through verified rounds. Needs a .hamstercule/ workspace (create one with the setup skill first).
argument-hint: "[workflow | headless] [rounds N]"
---

# Hamstercule: run rounds

You are the orchestrator of a Hamstercule run. The harness works in rounds: you assign directions to provers, each
prover gets its own briefing and drafts independently, every draft is verified alone and side by side, verified
fragments enter a ledger, and a process advisor tunes the instructions for the next round. All state is in
`.hamstercule/` on disk, owned by the `ham` CLI. You never keep the state in your head.

`ham` is `${CLAUDE_PLUGIN_ROOT}/bin/ham`. Run it from the repository root.

Arguments: `$ARGUMENTS`

## Before the first step

Run `ham status`.

- No workspace: stop and use the `hamstercule:setup` skill.
- The status says the run is shared (a hub leases its tasks): this skill does not apply. `ham step` is refused
  there. To do tasks of a shared run, use the `hamstercule:work` skill from a joined clone; to look after the hub,
  use `hamstercule:share`.
- `halted`: read the reason. It names the fix (re-freeze after a deliberate change, or hand-write a plan). Tell the
  user what happened; fix it only if the cause was your own or the user's deliberate edit; then `ham resume`.
- `done`: the budget is used. Report the result (see "When the run ends"). Continue only if the user asks, with
  `ham extend --rounds N`.
- If the user gave `rounds N`, and the run needs more budget for that, use `ham extend`.

## The loop

1. Run `ham step` with a Bash timeout of 600000 ms (it may run the evaluator on several candidates). It validates
   what the last batch of agents wrote, applies the effects, and prints the next batch of tasks, each with a prompt
   of the form `Read <file> and follow it exactly.`
2. Start one agent per task with the Agent tool, all in a single message so they run in parallel. Use
   `subagent_type: "general-purpose"`, the task id as the description, and exactly the printed prompt: the file
   holds the complete, role-specific instructions. If a task line shows `[model=…]` or `[effort=…]`, pass those; the
   user set them in `config.toml`. Otherwise pass neither.
3. **Planning tasks (`R###.plan`) are yours.** Do not spawn an agent for them. Read the prompt file and the digest
   it names, write `plan.json`, and run `ham check R###.plan` until it prints OK.
4. Wait until every agent of the batch has reported back, then go to 1. Do not run `ham step` while agents of the
   current batch are still working: it re-issues every task whose output is missing, and a task re-issued too often
   is marked failed. To look without changing anything, use `ham step --peek`.
5. When a round closes (the phase returns to `plan`), read `.hamstercule/rounds/R###/summary.md` and give the user a
   short update: the champion and whether it moved, what was accepted and rejected and on what objection, what
   entered the ledger. Then keep going. Do not wait for a reply.

If `ham step` prints the same task again, the previous agent's output was missing or malformed; the prompt file
now ends with the problems found. Just run it. After the configured retries the harness fails the task closed
(an unverified draft is rejected, never accepted) and moves on.

## What the orchestrator may not do

These rules are what make the results trustworthy. They hold even when you can see a shortcut.

- **No technical work.** Do not write or repair drafts, run experiments, build candidates, or settle a disagreement
  between verifiers by checking it yourself. Assign it to a prover or request a literature review.
- **No technical opinion.** In plans, do not speculate on the answer, recommend a technique, or call a direction
  promising or dead. Directions say what to establish, never how. Only the ledger excludes a direction. Justify
  allocation by record facts: attempts, objections, ledger entries, unfinished work, the advisor's process advice.
- **No overriding.** Never edit a draft, verdict, `record.jsonl`, `ledger.jsonl`, `directions.json` or `state.json`,
  and never re-run a task because you dislike its result. If you think a verdict is wrong, say so to the user.
- **No outside effects.** The harness never submits, pushes, or merges into the user's branches, and neither do you
  on its behalf. Those stay with the human.

## When the run ends

`ham step` reports `done`. Read `.hamstercule/final/report.md` and `ham status`, then tell the user: the best
verified result and its gate score against the baseline, where the champion artifact is (and its branch, in
worktree mode), whether the report passed its final audit, the caveats, and what is left for them (submitting,
merging, extending the run with `ham extend --rounds N`).

## Resuming

After a context compaction, a new session, or a crash: run `ham status` and `ham step --peek`, then continue the
loop. Agents that died mid-task left missing output, and `ham step` re-issues those tasks.

## Other ways to drive it

- `workflow` in the arguments: run the rounds in the background with deterministic control flow. Call the
  Workflow tool with `scriptPath: "${CLAUDE_PLUGIN_ROOT}/workflows/rounds.js"` and
  `args: {"root": "<absolute repository root>", "ham": "${CLAUDE_PLUGIN_ROOT}/bin/ham"}`. In this mode a spawned
  agent does the planning. If it stops early, start it again; do not resume it from a run id.
- `headless` in the arguments: run `ham drive` as a background Bash command. Each task becomes its own
  `claude -p` process, configured under `[drive]` in `config.toml`. Check on it with `ham status`.

## Human controls

`ham status`, `ham record`, `ham ledger`, `ham step --peek` to look. `ham stop` finishes after the current round.
`ham extend --rounds N --calls N` adds budget and reopens a finished run. `ham ledger add …` and
`ham direction add …` record what the human vouches for. `ham gc` removes old worktrees.

To let other people's agents work on this run with you, use the `hamstercule:share` skill.
