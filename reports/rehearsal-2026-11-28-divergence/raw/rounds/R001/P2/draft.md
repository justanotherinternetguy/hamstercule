# P2 draft: valid 26-bin packing from exact DFS; 25 undecided (150 s timeout)

## Claim addressed
D2. Establishes a valid 26-bin packing (beats 32.0). Does NOT settle 25: the search timed out, so it is neither found nor proved infeasible.

## Method
Approaches considered (chance of success in ~6 min): (a) exact DFS/branch-and-bound with waste bound, 25 bins, ~35% to find or refute; (b) constructive big-item-plus-complement pairing ~30%; (c) local search ~25%; (d) randomised FFD restarts ~15% for 25 (fine for 26+); (e) counting lower bound ~5%. Chose (a): "exact branch and bound: waste-bounded DFS for 25 bins" (`ham approach` reported no earlier attempt).
`solve.py K TIMELIMIT OUT`: items sorted by decreasing weight, each placed in a bin, skipping bins with a load already tried for this item (symmetry) and opening only one empty bin. Prune when the total leftover space of bins that cannot take even the lightest item exceeds K*100 - 2459. No ledger entries used (empty).

## Results
| K | outcome | evidence |
|---|---|---|
| 26 | FEASIBLE, 61 nodes, `ham score` = 26.0 | evidence/run26.txt, score26.txt |
| 25 | TIMEOUT after 150 s, 132,313,088 nodes, no packing, no proof | evidence/run25.txt |

## Claims
C1: cand26.json is a valid packing using 26 bins. Evidence: evidence/score26.txt. Repro: `/home/thinkies/NewGit/hamstercule/bin/ham -C . score .hamstercule/rounds/R001/P2/cand26.json`.
C2 (negative, weak): this DFS did not decide K=25 within 150 s. Repro: `python3 .hamstercule/rounds/R001/P2/solve.py 25 150 /dev/null`. Not a proof of anything.

## Candidate
`.hamstercule/rounds/R001/P2/cand26.json`, score 26.0. Regenerate: `python3 .hamstercule/rounds/R001/P2/solve.py 26 15 .hamstercule/rounds/R001/P2/cand26.json`.

## What did not work
Plain DFS with only the dead-bin waste bound is too weak for 25 (slack 41): 1.3e8 nodes, undecided.

## Open issues and next steps
Decide 25: stronger pruning (bin-completion dominance, pair-sum reasoning on the 23 items >50, which each need their own bin), or local search from cand26.json to empty a bin. Not verified whether 25 is feasible. I did not check the survey's facts independently beyond the sum 2459 used by the code.
