# Toy bin packing: final report

## Result

Best verified result: a valid packing of the 60 items in `data/items.json` into **26 bins** (gate score 26.0, from R001/P1). The next-fit baseline scores 32, so the improvement is 6 bins. Whether 25 bins is possible is **not settled**: the lower bound is 25 and nothing found or refuted it (E001, E002, E003).

- Artifact: `.hamstercule/champion/R001-P1/candidate.json` (the draft's copy is `.hamstercule/rounds/R001/P1/candidate.json`).
- Re-score (from the repository root):
  `python3 tools/score.py .hamstercule/champion/R001-P1/candidate.json`
  The gate scored the draft's copy (`python3 tools/score.py .hamstercule/rounds/R001/P1/candidate.json`, score 26.0, stdout `bins 26`; `.hamstercule/rounds/R001/P1/gate.json`). The champion copy is the same file by `cmp` (checked by the v1 auditor), and E002 lists the champion path as evidence.
  The harness form is `ham -C . score .hamstercule/champion/R001-P1/candidate.json` (`ham` is the harness binary).
- Regenerate (E003: about 1 s, output byte-identical to the draft's `candidate.json`):
  `python3 tools/pack.py data/items.json /tmp/cand.json` (prints `best bins 26`).

## The problem

Pack the 60 items in `data/items.json` into as few bins of capacity 100 as possible; fewer is better.

- Candidate: a JSON file `{"assign": [b0, b1, ...]}`, one non-negative integer bin index per item, in file order.
- Metric: `ham score <file>` exits non-zero if any bin's total weight exceeds 100. Otherwise it prints the number of distinct bins used.
- Start: `baseline.json`, a next-fit packing in file order, scores 32.
- Resources: one CPU core, standard-library Python only, a few minutes at most.
- Rules: do not edit `tools/score.py` or `data/items.json`; standard-library Python only; no network access.

## How the result works

Method (R001/P1, script `tools/pack.py`, in the worktree as committed):

1. Sort items by weight, largest first. Place each item in the open bin that has the highest current load and still fits it (best-fit decreasing, BFD). Open a new bin if none fits. BFD alone gives 26 bins (E002).
2. Then run up to 20000 restarts. In each, multiply every weight by a random factor in [0.8, 1.2] (`random.Random(1)`, one seed), sort by the perturbed weights, and run the same best-fit placement with the true weights. Keep the packing with the fewest bins. The loop stops early only if it reaches 25 bins. None of the restarts beat 26 (E003).
3. Write the best packing as `{"assign": [...]}`.

Ledger entries it depends on:

- **E001** [fact, reproduced]: In data/items.json (60 items, bin capacity 100) the total weight is 2459 and 23 items weigh more than 50, so the volume lower bound is ceil(2459/100) = 25 bins; a 25-bin packing would have slack 25*100-2459 = 41. Conditions: data/items.json as frozen in this run; capacity 100.
- **E002** [result, checked]: A valid 26-bin packing of data/items.json exists and is accepted by tools/score.py (score 26; the next-fit baseline scores 32). Best-fit decreasing alone reaches 26, and a waste-pruned DFS with K=26 finds a 26-bin packing in 61 nodes. Conditions: data/items.json, capacity 100, frozen evaluator tools/score.py. Says nothing about whether 25 bins is feasible.
- **E003** [fact, reproduced]: 20000 seeded (seed 1) weight-perturbed best-fit-decreasing restarts, as run by the pack.py script in the R001/P1 draft, do not improve on 26 bins on data/items.json. This is a heuristic search outcome from one seed and is not evidence that 25 bins is infeasible. Conditions: data/items.json, capacity 100, single seed, perturbation 0.8-1.2; the loop stops early only if it reaches 25 bins, which did not happen.

The verifier of R001/P1 regenerated a byte-identical `candidate.json` with `tools/pack.py` and checked validity independently (60 items assigned, maximum bin load 100, 26 bins), per `.hamstercule/final/comparison.json`.

## What else was established

- E001: volume bound 25 and 23 items above 50 (see above). Since no two items above 50 share a bin, at least 23 bins are needed (an immediate consequence; the bound 25 is the stronger one).
- E002 also records that R001/P2's exact search, `tools/exact_pack.py 26`, finds a 26-bin packing in 61 nodes. Reproduce: `cd .hamstercule/trees/R001-P2 && python3 tools/exact_pack.py 26 /tmp/c26.json` (prints `K 26 feasible True nodes 61`). `tools/exact_pack.py` exists only in that tree, not in the main worktree.

## What was ruled out

Verified dead ends: none. The ledger has no excluded entries.

Failed without being ruled out:

- 20000 randomized BFD restarts, one seed, did not reach 25 (E003). This does not show 25 is infeasible.
- R001/P2's exact DFS at K=25 did not finish in about 2 minutes (`.hamstercule/final/comparison.json`, `.hamstercule/record.md`). 25 was neither found nor refuted. This is a timeout, not a result.

## Caveats and open issues

From the comparator (`.hamstercule/final/comparison.json`):

- Both drafts reach 26. The volume bound is 25, so the optimum is 25 or 26. Neither draft found 25 or showed it infeasible.
- P1's restarts use one seed.
- P1's repro in `claim.json` uses an absolute path to `ham`. The direct `python3 tools/score.py` command gives the same result.
- Minor objections on R001/P1 (`.hamstercule/rounds/R001/results.json`): the restart loop stops early at 25 bins (not triggered, so all 20000 ran); the panel did not re-run the 20000-restart claim itself, though the ledger lists E003 as reproduced (verified by R001.lverify.A3).
- R001/P2's pruning rule is argued sound only in a code comment and was tested only at K=26 (comparator). Do not trust a K=25 "infeasible" from it without a test on cases with known answers.
- A lower-bound script `tools/lower_bound.py` and its test exist in the worktree (task T002). No ledger entry covers them.

## Leads for further work

All unverified.

- Finish an exact search for K=25 (slack 41): extend `tools/exact_pack.py` with stronger bounds, test its pruning on small instances with known answers, and record the K=25 outcome even if it times out (R001/P1 and P2 drafts, advisor).
- Run the randomized BFD or a local search with more seeds, different perturbation ranges, or a fill-based objective (literature review L001, direction 2).
- Compute a stronger lower bound than 25 (for example a dual-feasible-function bound) to try to prove 26 optimal (literature review L001, direction 5).
- Library entry K001 (unverified, not in the ledger; answer to T001) reports that the Martello-Toth bound L2 equals 25, the same as the volume bound, so it gives nothing better. It lists an inline recompute command in `.hamstercule/library/K001.md`. K001 also reports its own exhaustive DFS for 25 bins with waste pruning (waste at most 41) hit a 240 s limit after about 46 million nodes without an answer. That is a second timeout, neither finding nor refuting 25.

## How the run went

One round (budget 1), two attempts, both accepted, none rejected. R001/P1 (direction D1, BFD plus restarts) scored 26.0 and became champion over the 32 baseline. R001/P2 (direction D2, exact DFS) also scored 26.0 and was not selected, since the scores tie and P1 was already champion. Three ledger entries were added (E001, E002, E003); all three are verified, none excluded. The run stopped when the round budget was used.
