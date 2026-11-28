# Rehearsal: one round and two board tasks on the single lease table

2026-11-27, `main` at `ae13e00`. Raw logs are in `raw/`.

## Setup

- Project: `examples/binpack` (60 items, capacity 100, baseline 32 bins, volume lower bound 25).
- One hub (`ham hub serve`), three nodes with three different owners (alice, bob, carol), each a standing agent:
  `ham agent --parallel 2`. Every task ran as its own `claude -p` process on Sonnet.
- Round config: 1 round, 2 provers, 1 internal survey, prover 8 min, verifier 5 min.
- Board: one research task (T001, lower bounds) and one change task (T002, add `tools/lower_bound.py`, check
  `sh check.sh` in the bwrap sandbox). Triage off.
- Agent permissions: `acceptEdits` plus an allow-list of 26 tools and command prefixes, and `--plugin-dir` so the
  notes hook was loaded. Full config: `raw/config.toml`.

## Result

- Round: done 586 s after the agents started. 16 round tasks, champion 32 → 26 bins, 2 ledger entries, audited report.
- Board: T002 landed on `ham/main` 50 s after start (do 27 s, check, review 23 s). T001 completed at 686 s.
- 20 leases, 0 ran out, 0 tasks re-issued, 0 submissions refused by the hub.
- Every task that opened while agents were up was leased in the same second.

## Timeline (seconds after the agents started)

| Opened | Task | Node | Work (s) | Note |
|---:|---|---|---:|---|
| -40 | R001.survey.L001 | alice | 49 | |
| -8 | T001.do | alice | 656 | research; ran exhaustive searches with timeouts |
| -8 | T002.do | bob | 27 | |
| 27 | T002.review | carol | 23 | other owner; landed at 50 |
| 49 | R001.plan | bob | 21 | two directions: 26 bins, and 25 or infeasible |
| 70 | R001.brief.P1, .P2 | carol | 35, 41 | one node took both |
| 111 | R001.prove.P1 | alice | 42 | FFD; added `tools/ffd.py` |
| 111 | R001.prove.P2 | bob | 253 | DFS; kept its script in its own directory |
| 153 | R001.verify.P1 | bob | 41 | opened while P2 was still being written |
| 364 | R001.verify.P2 | alice | 33 | |
| 364 | R001.panel | carol | 35 | wrote neither draft |
| 399 | R001.audit | alice | 25 | champion promoted to P1 (26.0) in the same second |
| 424 | R001.lverify.A1, .A2 | carol | 31, 20 | one node took both |
| 455 | R001.advise | bob | 29 | |
| 484 | F.compare | alice | 25 | selected P2, not the champion P1 |
| 509 | F.write | carol | 38 | |
| 547 | F.audit | carol | 39 | same node that wrote the report |
| 656 | T001.review | bob | 30 | accepted |

Work per node: alice 6 tasks, bob 6, carol 8. 25 agent-minutes in 11.4 minutes of wall clock, with 6 slots
available. The round is a chain of ten phases; one prover (253 s) was 43% of it.

## What worked

- No waiting on the hub: open-to-leased was 0 s for all 17 tasks opened during the run.
- A round's tasks and the board's were taken through one request by the same agents; the table was empty at the end.
- P1 was verified while P2 was still being written.
- Verification, the panel and ledger verification each went to an owner who had not written the work.
- `ham check` on the node caught one malformed review before it was submitted; the agent fixed it.
- The board check ran in the sandbox and passed; the change landed with compare-and-swap.
- The notes hook ran in every agent (a `hook.<task>` file per task). Nothing was sent, so delivery was not exercised.

## Issues

### 1. Unattended agents cannot run commands with the shipped defaults

- `[drive] args` ships as `--permission-mode acceptEdits`. Tested after the run: with that alone, a headless agent
  was refused both `python3 tools/score.py baseline.json` and `ham status`.
- With my allow-list the run completed, but 61 of the agents' tool calls were refused (about 3 per task), plus 7
  ordinary failures. Refused shapes: here-documents writing files, shell variables, redirects, loops, `python3 -c`,
  compound commands. Agents retried in a simpler form every time.
- Per-reason counts: variable 16, brace with quote 13, quoted text 12, multiple operations 7, parser 4, other 9.

### 2. The panel cannot see a prover's code

- P1 added `tools/ffd.py`. Its verifier started from P1's commit and reproduced it byte for byte.
- The panel's worktree started from the champion as it stood before the round (`1f40770`), which has no
  `tools/ffd.py`. The panel reported "the stated repro fails: tools/ffd.py does not exist".
- That false objection then travelled: into `results.json`, into the advisor's patterns, into a standing instruction
  for all future provers ("save every script inside your own prover directory"), into the comparator's reason for
  selecting P2, and into the final report.

### 3. The final tasks have no independence rule

- `policy()` gives `F.compare`, `F.write` and `F.audit` no `judges`. carol wrote the report and audited it.
  alice, who wrote P1, did the comparison.

### 4. The report and the champion name different results

- `ham/champion` is P1. The report presents P2 (same score, selected for issue 2's reason). A reader of the
  report and a node starting from the champion get different code.

### 5. One table, but the round and the board still do not share code or knowledge

- `ham/champion` has `tools/ffd.py` and not `tools/lower_bound.py`; `ham/main` has the reverse.
- T001's answer (L2 and dual-feasible-function bounds all give 25) and ledger entry E002 (volume bound 25, 23 big
  items) were worked out separately. Neither side saw the other.
- A research answer is hard to find afterwards: `ham task show T001` does not print it or say where it is
  (`board/T001/report.md`), `ham recall Fekete Schepers` finds nothing, and it is not in the library or the ledger.

### 6. Observability

- Each agent's `claude -p` log (cost, turns, refusals, its last message) is written inside the task's worktree and
  deleted with it at hand-in. I recovered tool calls from Claude Code's own session transcripts; cost is not known.
- `ham hub serve` printed nothing during the run. Its one line at the end is a board row
  (`T002 [completed] …`) instead of the "Finished" line: it takes the last line of the status text, which now ends
  with the board. This is a regression from the one-table change.
- No event records a board check running or a draft's gate score (only `champion`).
- `ham metrics` credits carol with "reviews 1"; she did 8 of the 20 tasks.

### 7. Wording of the board listing

- "R001 [round] 6 of 7 tasks of this phase done" counted the round's tasks from every phase so far.
- "T001 [open] … (held by alice)": an item being worked on reads as open.

### 8. Leftovers

- Hub: 20 `refs/ham/in/<node>/<task>.<n>` refs. Remote: 2 `ham/draft/*` refs after the run was done.
- Nodes: one `hook.<task>` file per task in `.ham-node/`.

### 9. One node can take both tasks of a pair

- The first node to ask takes up to its `--parallel`. carol took both briefs, both ledger verifications, and the
  report plus its audit.

## Not exercised

Lease expiry and heartbeats under failure, rework or a rejecting review, notes reaching a working agent, triage,
a second round, a crashed node or hub, a remote over a network, nodes on different machines. One run, one model,
a toy problem.

## After the fixes: second run, same setup

Branch `rehearsal-fixes` (`b88291f`). Same project, same two board tasks, three owners, Sonnet. Differences: the
shipped `[drive]` flags, and agents started with `ham agent --parallel 2 --sandbox`. Raw logs: `raw-after-fixes/`.

- Round done 9 min 42 s after the agents started; 21 round tasks (one more ledger entry, and the report was
  rewritten once after its audit rejected it), 2 board tasks completed. 32 → 26 bins.
- 23 agent runs, 156 turns, $3.35, **0 refused calls** (first run: 61 refused, cost unknown). All 23 logs kept.
- Issue 2: P1 added `tools/pack.py`. The panel: "pack.py from the P1 tree gave 26". No false objection.
- Issue 3: the comparison went to bob (drafts by alice and carol); the report by alice was audited by carol,
  its rewrite by bob was audited by alice.
- Issue 4: selected result and champion are both R001/P1.
- Issue 5: `ham/main` and `ham/champion` hold the same tree, with the board's `tools/lower_bound.py` and the
  champion's `tools/pack.py`. T001's answer is library finding K001; `ham task show T001` prints it.
- Issue 6: the hub log has a line per event and ends with the "Finished" line; metrics credit 9, 10 and 4 tasks.
- Issue 8: no hook files and no extra worktrees on the nodes; 3 intake refs on the hub (each node's last
  hand-in, removed at its next one). Both drafts were accepted, so both draft refs stay.
- Issue 9: the two briefings and the two drafts each went to two owners. All three ledger verifications went
  to bob: he was the only owner who had neither audited nor written a source.

Covered by scripted tests only, not by this run: a champion that conflicts with the branch, a selection that
differs from the champion, the wait before a twin may be taken, and agents under an allow-list.
