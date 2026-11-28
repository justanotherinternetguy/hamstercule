# Rehearsal: two rounds, with rework, rejecting reviews and notes

2026-11-27, `main` at `b88291f`. Raw logs and the reviews are in `raw/`.

## Setup

- Project `examples/binpack`, two rounds, two provers, Sonnet. Three members (alice, bob, carol), each a standing
  agent started with `ham agent --parallel 2 --sandbox`, on the shipped `[drive]` flags.
- A fourth member, mallory, with the roles `research` and `build` only. I did her work by hand, wrongly on purpose.
- Five board tasks:
  - T001 (research), planted: mallory's answer says 26 items weigh more than 50 and that this proves 26 bins
    optimal. The true count is 23.
  - T002 (change), planted: mallory's `tools/big.py` counts `>= 50` (24) and her test asserts 24, so the hub's
    check passes.
  - T003 and T004 (changes): each appends a section at the end of `README.md`, to collide.
  - T005 (research, long): search for a 25-bin packing. A watcher sent it two notes while it was being worked on:
    one from the poster on the hub, one from mallory's node.

## Result

- Both rounds done 27 min 54 s after the agents started. 32 → 26 bins in round 1; round 2 did not improve.
  3 ledger entries. 4 of 5 board tasks completed; I cancelled T005.
- 49 agent runs, 347 turns, 60 agent-minutes, $6.78, 0 refused calls, 0 leases ran out.

## What the run was for

| Aim | What happened |
|---|---|
| A rejecting review | Both planted submissions were rejected, 17 s and 15 s after a reviewer took them. alice recomputed 23, not 26. bob found the `>=` and that the test hard-codes the wrong value. |
| Rework after a rejection | Each task reopened with the objection in its prompt, was redone by a real agent, reviewed by another owner and accepted. T002 landed; T001's answer became library finding K001. |
| Rework after a conflict | T004 landed first. T003, already accepted by its reviewer, was sent back ("conflicts in README.md"), redone on top and landed 26 s later. |
| Notes to a working agent | Both notes reached carol's agent through the hook, 2 min 45 s and 2 min 15 s after they were sent: at the end of the 170 s command it was running. It handed in 14 s later with the line the poster asked for ("Seed: none"). |
| A second round | Round 2 planned a new direction, one draft was abandoned, one accepted without beating the champion; the unaccepted draft's ref was removed; the stall counter went to 1. `ham/main` holds the champion's `tools/ffd.py` and the board's `tools/big.py`. |

## Issues found

### 1. A research task cannot hand in anything but its answer

T005's worker saved its search script in the task directory and said so. A research task's submission carries
`report.md` only, so the reviewer never received the script. Five workers in turn wrote "search.py is in the
task directory" (true in their own worktree), and five reviews rejected for the missing file. I cancelled the
task on its sixth attempt.

### 2. Nothing bounds rework after rejections

A check failure, a conflict or a rejection reopens the task without counting toward `board.retries`. T005 went
round five times in 19 minutes and would have gone on. It consumed 11 of the 49 agent runs.

### 3. A build artefact landed

`tools/__pycache__/big.cpython-314.pyc` is on `ham/main`: the worker ran its test, the project has no
`.gitignore`, the node commits everything outside the workspace, and the reviewer accepted.

### 4. A note waits for the end of the running command

The hook runs after a tool call. An agent inside a three-minute command hears nothing until it returns.

### 5. A review can be spent on a change that will not land

T003 was reviewed while T004 was landing. The review was accepted, then the merge failed and the review was
wasted. Small here; on a busy branch it repeats.

## Not exercised

A champion that conflicts with the branch, a selection that differs from the champion, triage, lease expiry, a
crashed node or hub, nodes on different machines, agents under an allow-list.
