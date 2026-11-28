# Toy bin packing: final report

## Result
Best verified result: a valid packing of the 60 items into **26 bins** (gate score 26.0; `tools/score.py` prints `bins 26`). The starting point, a next-fit baseline, scores 32. The improvement is 6 bins. Source: ledger E001, attempt R001/P1, selected in `.hamstercule/final/comparison.json`.

- Artifact: `.hamstercule/rounds/R001/P1/candidate.json` (also at `.hamstercule/champion/R001-P1/candidate.json`).
- Re-score: `python3 tools/score.py .hamstercule/rounds/R001/P1/candidate.json` (run from the repo root). The final rescore file `.hamstercule/final/rescore.R001-P1.json` records `ok: true`, score 26.0, stdout `bins 26`.
- Reproduce the artifact: `python3 .hamstercule/rounds/R001/P1/gen.py`. It overwrites `candidate.json`. Per the comparator, a verifier regenerated it byte-for-byte; the script is deterministic (seed 1).
- 26 is **not shown to be optimal**. The optimum is 25 or 26 (E002). Whether 25 is feasible is undecided.
- E001 was checked and verified only by the same owner (`local`). Zero independent checkers have passed it. Treat it as a lead until someone else checks it. (The score itself is cheap to re-run, as above.)

## The problem
Pack the 60 items in `data/items.json` (key `weights`, capacity 100) into as few bins as possible. A candidate is a JSON file `{"assign": [b0, b1, ...]}` giving a non-negative integer bin index per item, in file order. The evaluator exits non-zero if any bin's total weight exceeds 100. Otherwise it prints the number of distinct bins used. Lower is better. Baseline: `baseline.json`, next-fit in file order, score 32.

Resources: one CPU core, standard-library Python only, a few minutes. Rules: do not edit `tools/score.py` or `data/items.json`; no network access.

## How the result works
Best-fit decreasing (BFD), implemented in `.hamstercule/rounds/R001/P1/gen.py`:
1. Sort item indices by descending weight.
2. Place each item into the open bin that has the least remaining slack and still fits it. If none fits, open a new bin.
3. The script then also tries 20000 restarts, each swapping 4 random pairs in the order (seed 1), and keeps the best result. No restart beat plain BFD, so the result is plain BFD's 26 bins.

Ledger entry it depends on, in full:

- **E001** [result, checked]: The 60 items in data/items.json can be packed into 26 bins of capacity 100. The file .hamstercule/rounds/R001/P1/candidate.json (also .hamstercule/rounds/R001/P2/cand26.json) is such a packing: it has 60 assignments, bin ids 0..25, maximum bin load 100, and tools/score.py prints 'bins 26' (the harness reports 26.0). The next-fit baseline scores 32. Conditions: instance data/items.json as frozen in round 1, capacity 100, evaluator tools/score.py. Two verifiers rechecked per-bin loads and the score. One of the two packings came from deterministic BFD; the other (R001/P2) came from a depth-first search for 26 bins that finished after 61 nodes.

## What else was established
- **E002** [fact, reproduced]: The weights sum to 2459 with capacity 100, so any valid packing needs at least ceil(2459/100) = 25 bins. With a known 26-bin packing, the optimum lies in 25..26. This is only the volume bound; it does not say 25 is achievable.
- **E003** [fact, reproduced]: 23 items weigh more than 50 (sum 1328) and 37 weigh at most 50 (sum 1131). The gaps beside the 23 big items (100 minus weight, summed) total 972. The smallest weight is 20.
- **E004** [fact, interpretive, so a lead]: Each bin holds at most one item above 50. A 25-bin packing would leave exactly 2 bins with no big item. Each big-item bin has a gap of at most 48 and every item weighs at least 20, so it holds at most 2 further items. The 2 big-free bins must hold at least 1131 - 972 = 159 of small-item weight. This constrains any 25-bin packing but does not decide if one exists.

All of E002 to E004 were verified by `local` only (no independent checker).

## What was ruled out
Verified dead ends: none. The ledger contains no ruled-out entries.

Attempts that failed without being ruled out (all inconclusive for 25 bins):
- R001/P2 (accepted, gate 26.0): waste-bounded DFS. K=26 solved in 61 nodes. K=25 undecided after about 1.3e8 nodes at a 150 s timeout. The verifier did not rerun this negative result (per comparator).
- R002/P1 (rejected): DFS over the 37 small items into 25 bins with the 23 big items pre-seeded. One run, 200 s, 111.8M nodes, no packing and no proof. Rejected because it repeats R001/P2's approach and left D2 unaddressed.
- R002/P2 (rejected): simulated annealing on total overload, K=25, seeds 1-4, 40 s each, relocate and swap moves. Best overload was 1 in 3 of 4 seeds and 3 in one. Found no 25-bin packing.

None of these show 25 is infeasible; a timeout or failed heuristic proves nothing about feasibility.

## Caveats and open issues
- 26 is not proven optimal; 25 is neither found nor refuted.
- The 26 comes from plain BFD. The 20000 random restarts (one seed) gave no improvement, so that part of the method contributed nothing.
- Minor, open: the draft's "approaches considered" success percentages are unsupported guesses. The draft says "score 26.0" while raw `tools/score.py` prints `bins 26` (cosmetic).
- All ledger entries have 0 independent checkers.
- Unfinished: the exact method (enumerate what each big-item bin takes, 0 to 2 small items, then a subset-sum/matching check) was never run. R002/P2's objection notes it fits in the budget.

## Leads for further work
All unverified.
- Decide 25 bins exactly: each of the 23 big-item bins takes 0 to 2 small items (E004), and the 2 remaining bins must absorb at least 159 of small weight. Enumerate patterns and test with subset-sum or matching. Lead from R002/P2's objection and E004.
- Strengthen the DFS in `.hamstercule/rounds/R001/P2/solve.py` with the big-item counting argument (E004) so K=25 can be settled.
- Local search from the 26-bin packing that tries to empty one bin (suggested in the R001/P1 draft and L001 literature).

## How the run went
Two rounds (R001, R002); four attempts: R001/P1 and R001/P2 accepted (both gate 26.0), R002/P1 and R002/P2 rejected as inconclusive. 2 accepted, 2 rejected. Four ledger entries (E001-E004), all verified by `local` only. The champion moved from the baseline (32) to R001/P1 (26.0) in round 1 and did not change in round 2. The run stopped on request.
