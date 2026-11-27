---
name: idea
description: Propose a direction, a literature note or a candidate fact to a shared Hamstercule run, so that its planners see it in their next digest. Use when the user has an idea for a run they have joined, or asks to suggest, propose or post something to the run.
argument-hint: "<the idea, in the user's words>"
---

# Hamstercule: post an idea

Anyone on a shared run can propose where it should go next. An idea is not a result: it is stored with its
author's name, shown to every planner in the next round's digest, and a planner may adopt it as a direction.
Nothing enters the verified ledger this way.

`ham` is `${CLAUDE_PLUGIN_ROOT}/bin/ham`. Run it from the root of the joined clone.

The idea: `$ARGUMENTS`

## 1. Shape it

Turn what the user said into four short fields. Keep their meaning; do not add claims of your own.

- **title**: a few words.
- **claim**: one sentence saying what would be established, in a form a prover could confirm or refute. "Warm
  starting from the champion reaches a better score than a cold start within the same time", not "try warm starts".
- **why**: the reason to expect it, or what it would unlock.
- **evidence** (optional): a path in the repository, a number with where it came from, or a reference. Leave it
  out if there is none; do not invent one.

Choose the kind:

- `direction` (default): something to establish or build.
- `literature`: a paper, post or prior result the planners should read, with what it says.
- `fact`: something the user believes is true about the problem and wants verified.

Before posting, read `.ham-node/state/.hamstercule/ledger.md` and `directions.json` in the same directory (run
`ham team` first to refresh them). If the ledger already lists the idea as a dead end, or it is already an open
direction, tell the user that instead of posting a duplicate. If the user still wants it posted, their claim must
say what is different this time.

If the idea is too vague to state as a claim, ask the user one question to pin it down.

## 2. Post it

    ham idea --kind <kind> --title '<title>' --claim '<claim>' --why '<why>' --evidence '<evidence>'

Over HTTP the hub answers at once with the idea's id (`I007`). Over the git bus it is recorded on the hub's next
cycle.

## 3. Tell the user

Give the id, and say what happens next: the planner of the next round sees it and may or may not adopt it. If it
is adopted it becomes a direction with `idea:<id>` as its source, visible on the hub's status page and in the
record.
