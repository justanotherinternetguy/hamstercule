# P1 draft: K=25 still undecided; big-items-first DFS timed out (one run, 200 s)

## Claim addressed
D2. Neither a 25-bin packing nor an infeasibility proof was obtained. Result is inconclusive.

## Method
Approaches considered: (a) move-based local search from 26; (b) exact DFS with big items fixed first; (c) re-run R001/P2 DFS with other seeds; (d) subset-sum fill enumeration; (e) constructive pairing. I chose (b), a variation of "exact branch and bound: waste-bounded DFS for 25 bins". Change: the 23 items >50 are put one per bin (forced, since no two fit together; counted from data/items.json by sorting), so only the 37 items <=50 are searched, decreasing order, over 25 bins (2 empty). Same dead-space bound as R001/P2 (slack 25*100-2459=41), identical-load bins skipped per item. Script: `solve2.py`.
Time budget was about 6 minutes, so only one run was made.

## Results
| K | seed | limit | result | nodes |
|---|---|---|---|---|
| 25 | none (deterministic) | 200 s | timeout, undecided | 111,800,000 |

Raw output: `evidence/run25.txt`. No candidate was produced.

## Claims
C1: `solve2.py 25 200` does not finish within 200 s (111.8M nodes) on this machine. Inconclusive: one run, one limit. Repro: `python3 .hamstercule/rounds/R002/P1/solve2.py 25 200 .hamstercule/rounds/R002/P1/work_cand25.json`

## Candidate
none

## What did not work
Fixing the big items first, with the same dead-space bound, did not make the search finish in 200 s. Not shown to be infeasible.

## Open issues and next steps
Add stronger pruning (pair-sum reasoning on gaps, bin-completion dominance), or run longer with nohup. Local search (a) is untried.
