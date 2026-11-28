# Toy bin packing: final report

## Result
Verified result: the 60 items in `data/items.json` can be packed into **26 bins** of capacity 100. The frozen scorer reports 26 (gate score 26.0) for the selected draft R001/P2. The next-fit baseline uses 32 bins, so the gain is 6 bins (E001). 26 is not shown optimal: the proven lower bound is 25 (E002).

- Artifact: `.hamstercule/rounds/R001/P2/cand26.json`. The search script that made it is `.hamstercule/rounds/R001/P2/solve.py`.
- Re-score the artifact: `python3 tools/score.py .hamstercule/rounds/R001/P2/cand26.json` (expected output `bins 26`).
- Regenerate and re-score: `python3 -I .hamstercule/rounds/R001/P2/solve.py 26 /tmp/out26.json && python3 tools/score.py /tmp/out26.json`. The verifier ran this and got 26 bins in 61 DFS nodes.
- Champion on record: R001/P1, also 26.0, at `.hamstercule/champion/R001-P1/candidate.json`. It comes from first-fit decreasing. P2 was selected because its method script is saved with the draft (see `.hamstercule/final/comparison.json`).

## The problem
Pack 60 items (`data/items.json`, keys `capacity` = 100 and `weights`) into as few bins of capacity 100 as possible; fewer is better. A candidate is `{"assign": [b0, b1, ...]}`, one non-negative bin index per item in file order. `ham score <file>` exits non-zero if any bin's total exceeds 100, and otherwise prints the number of distinct bins used. Start: `baseline.json`, next-fit in file order, 32 bins. Resources: one CPU core, standard-library Python only, a few minutes. Rules: do not edit `tools/score.py` or `data/items.json`; no network.

## How the result works
`solve.py K [out]` is a depth-first search (as stated in the R001/P2 draft). Items are taken in decreasing weight. Each item is tried in every bin whose residual capacity is distinct (symmetry skip). A branch is pruned when the sum of the residuals that are smaller than the smallest item exceeds the total slack K*100 − 2459. For K=26 the slack is 141 and the search finds a packing after 61 nodes.

Ledger entries it rests on:
- **E001** [result, checked]: The 60 items can be packed into 26 bins; the frozen scorer reports 26 (the baseline uses 32). It does not establish whether 25 is feasible. Verified on two independent candidate files (one from FFD, one from DFS).
- **E002** [fact, reproduced]: The weights sum to 2459, so at least ceil(2459/100)=25 bins are needed. 23 items weigh more than 50, so no two share a bin and at least 23 bins are needed. The sum bound is stronger, so the lower bound is 25. Neither bound proves 26 optimal.

## What else was established
Only E001 and E002 are in the ledger. Facts outside the ledger:
- Board task T002 (add `tools/lower_bound.py` and `tools/test_lower_bound.py`) is marked completed on the board with an accepting review by carol. The report says the tool prints `volume 25` and `big 23`, and `sh check.sh` passes. This is a board result, not a ledger entry, and I did not rerun it.
- Board task T001 (best provable lower bound) is still open. The unverified survey L001 suggests the Martello-Toth L2 bound also gives 25.

## What was ruled out
No verified dead ends are in the ledger.

Failed without being ruled out: the P2 DFS for K=25 (waste bound only) gave no answer within a 200 s timeout. The verifier did not rerun this. It is not evidence that 25 bins is infeasible.

## Caveats and open issues
- Open gap: lower bound 25, best found 26. No 25-bin packing was found or refuted. The record lists direction D2 as open.
- The P2 verifier's one objection was minor: D2 is unsettled, so 26 is not shown optimal.
- The comparator did not rescore the candidates itself; its choice rests on gate.json, the verdict files and the audit.
- The audit reported that P1's repro script `tools/ffd.py` was not saved in P1's deliverable. A `tools/ffd.py` is present in this worktree; I did not check it against P1's draft. P1's candidate file can still be re-scored.
- Each draft had one deterministic run and one verifier verdict.

## Leads for further work
Unverified, from the P2 draft, the advisor and survey L001:
- Settle 25 bins with a stronger exact search: bin completion (fill each big-item bin with the best subset of small items), subset-sum reachability for dead space instead of the smallest-item rule, dominance rules.
- Try randomized or local search for a 25-bin packing. Total slack at 25 bins is only 41 (average fill 98.4).
- The 23 items over 50 take 23 separate bins; two bins hold none. The item of weight exactly 50 pairs only with an item of weight 50 or less (draft note).
- The advisor suggests giving provers distinct assignments next round and requiring saved scripts with each draft.

## How the run went
One round (budget 1). Two attempts: R001/P1 (FFD, direction D1) and R001/P2 (DFS, direction D2). Both were accepted and gate-scored 26.0 against the baseline 32. The champion improved from 32 to 26. The ledger holds two entries (E001, E002). No attempts were rejected.
