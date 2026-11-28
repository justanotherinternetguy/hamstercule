# Rehearsal: the research recommendations, with real agents

2026-11-28, branch `divergence`. Two runs of `ham up --agents 3 --sandbox` on `examples/binpack`, Sonnet, one
owner. Raw logs and outputs of the first run are in `raw/`.

## Setup

- Run A: commit `cebaefa`. Two provers, round budget 3, stopped by `ham stop` during round 2, so two rounds and
  the final stage. One internal survey.
- Run B: commit `8cd2573` (after the fix below). Two provers, one round, no survey.

## Result

| | Run A | Run B |
|---|---|---|
| Agent runs | 28 | 15 |
| Turns | 177 | 90 |
| Cost | $4.01 | $1.87 |
| Wall clock | 14 min 30 s | 3 min 53 s |
| Tasks handed in at the first attempt | 28 of 28 | 15 of 15 |
| Refused tool calls | 0 | 0 |
| Champion | 32 → 26 (R001/P1) | 32 → 26 (R001/P1) |

## What each change did in run A

| Change | What happened |
|---|---|
| Slots start in different places | Round 1: P1 refined the baseline, P2 explored from nothing. Round 2: P1 refined the champion R001/P1, P2 explored from R001/P2, the archive entry that was not the champion. |
| The explorer is briefed without the champion | Its 84-line briefing and its prompt do not mention the champion's draft, artifact or method. |
| List approaches, then choose | Every prover listed five approaches before choosing: with odds in round 1, without them in round 2 (see the issue below). Two wrote that `ham approach` reported no earlier attempt. |
| Approach labels | Four attempts, three method families: greedy construction, exact branch and bound, local search. The round-2 explorer took the third. |
| A repeated approach says how it differs | R002/P1 reused R001/P2's label word for word and gave a `differs` line. The record marks it as repeating R001/P2, and the advisor's log lists it as repeated work. |
| The verifier reads the claim first | Round 1: `yes` for P1, `partly` for P2. Round 2: `no` for both drafts (neither found a 25-bin packing nor a proof), and both were rejected. |
| Standing instructions | The advisor added four instructions in round 1 and four in round 2 and retired none. The round-1 wording is unchanged after round 2. |
| The gate chooses the result | Both finalists were evaluated again (26.0 each). The comparator chose between the two equals and wrote five caveats. |
| Counters | `ham metrics`: 3 method families (2 per round), 1 of 4 attempts repeated an approach, 2 started away from the champion, 0 of 1 champions came that way. |
| Independent checkers | All four ledger entries say 0, because one owner did everything. `ledger.md` marks each as a lead. |

## Issue found, and fixed

**Checkers objected to the odds the prover prompt asks for.** The prompt told provers to open the draft's
Method section with their list of approaches and rough odds. In run A the solo verifier and the panel each
raised a minor objection ("the 'approaches considered' percentages are unsupported guesses"), the comparator
repeated it as a caveat, and the advisor added a standing instruction: "Leave out probability estimates …". The
harness was asking for something and then instructing against it.

Fix (`8cd2573`): the list goes into `claim.json` as `considered` (required, at least three entries). Verifiers,
the panel and the advisor are told that it is planning and claims nothing. In run B both provers filled
`considered` with odds, no draft contained odds, no checker mentioned the list, and the advisor's two new
instructions were about other things.

## Other observations

- A refining slot is not held to its starting point's method. R002/P1 started from the greedy champion and ran
  an exact search, because its direction asked for 25 bins. The near-duplicate check caught that it repeated
  R001/P2.
- A prover registered one label with `ham approach` and then did something else ("label says tabu, the run is
  plain annealing"). The prompt now says the label names what was done in the end.
- In round 2 the solo verifiers rejected both drafts and the panel accepted both with minor notes. The panel had
  no step that asks whether the draft answers its claim; it now has one.
- A test failed once on an invitation token that began with `-`, which breaks the printed `ham join --token …`
  line. It is a bug from before this work, about one invitation in 64. Fixed in `cb46e80`.

## Not exercised

A stall beyond one round (the second explorer, the combining slot, the retirement of a starting point), the last
third of a budget, a noisy evaluator with `eval.confirm`, `eval.final_cmd`, the control runs, a second model
family, a prover that starts from a draft which changed the project's code. Scripted tests cover each of these.
No run compared the new rounds with the old ones or with the controls, so nothing here says the changes improve
results: bin packing reaches 26 with any sorted greedy method.
