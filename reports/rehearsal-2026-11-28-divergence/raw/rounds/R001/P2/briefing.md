# Briefing for prover P2, round 1, direction D2: Reach the volume bound

This is round 1. The record and the ledger are empty, so there is no history of attempts. This briefing is short because of that.

## 1. The assignment

Claim (`.hamstercule/directions.json`, D2): find a valid packing of the 60 items into 25 bins of capacity 100. If 25 is infeasible, establish that and give the lowest feasible count you can demonstrate.

What counts as establishing it:
- Feasible: a candidate JSON `{"assign": [...]}` that `python3 tools/score.py <file>` accepts and scores 25 (or the lowest count you reach).
- Infeasible: a proof that a verifier can re-run, such as an exhaustive or branch-and-bound search with a stated bound argument. A failed heuristic run is not a proof. Mark anything unchecked as unverified.
- The score to beat is 32.0 (lower is better).

Your slot explores. You start from the problem statement only, not from any champion material.

## 2. What was tried, to be avoided

Nothing. `.hamstercule/record.md` has no attempts. There is nothing to steer away from, so choose your own line of attack.

## 3. What may be reused

Ledger (`.hamstercule/ledger.md`): empty. No entry is verified yet.

Facts from the survey `.hamstercule/literature/L001.md`. The survey's author marks them as checked. I did not recompute them. Check them yourself before you rely on them.
- Weights sum to 2459, so the volume bound is ceil(2459/100) = 25. That leaves 41 units of slack in total if 25 bins are used.
- Weights range from 20 to 72, so a bin holds at most 5 items.
- 23 items weigh more than 50, and no two of them fit in one bin. One more item weighs exactly 50. The survey lists the sorted weights.
- Bin indices need not be contiguous. Score is the number of distinct indices. `assign` must be a list of 60 ints, each at least 0. Bools and floats are rejected.

Tools:
- `python3 tools/score.py <file>`, run from the repo root. It reads `data/items.json` from the working directory. It exits 1 with "INVALID: ..." for a bad file, and prints `bins N` for a valid one.
- `ham score <file>` is the harness's version of the same check.
- Protected files, do not edit: `tools/score.py`, `data/items.json`.
- Constraints: standard-library Python only, one core, a few minutes, no network.

Excluded dead ends: none.

## 4. Possible next steps

These differ in kind. Pick one or combine them.

1. **Constructive search for 25 bins.** Place the large items one per bin, then fill the gaps with the small ones. The survey's candidate 5 suggests this structure. The slack is only 41 units across 25 bins, so the fit must be tight. Pairing the 23 big items with complements, then packing the remainder, is one way in.
2. **Exact or branch-and-bound feasibility search.** Decide whether 25 is feasible. Use symmetry breaking (items in decreasing order, bins in order, skip equal bin loads) and slack pruning (total waste at most 41). This can either find a packing or prove 25 infeasible. A proof is worth having if no packing exists.
3. **Local search.** Move and swap items between bins to empty a bin, starting from any decent packing. This is the survey's candidate 3. It is cheap, but it cannot prove infeasibility.
4. **Randomised restarts.** Shuffle the order, then run first-fit or best-fit. This is the survey's candidate 6. Use it as a quick way to get a valid candidate below 32 first. Then work toward 25.
5. **Better lower bounds.** Look for a bound above 25 by counting arguments on the large items and their feasible complements. If you find one, 25 is infeasible without a search. Check the argument by hand or by script before you state it.

A sensible order is to get any valid packing below 32 quickly, so that you hand in something. Then try for 25.

## 5. Where things are

- Problem statement: `.hamstercule/problem.md`
- Survey: `.hamstercule/literature/L001.md`
- Directions: `.hamstercule/directions.json`
- Round digest: `.hamstercule/rounds/R001/digest.md`
- Record and ledger: `.hamstercule/record.md`, `.hamstercule/ledger.md` (both empty)
- Instance and evaluator: `data/items.json`, `tools/score.py` (protected)
- Your output directory: `.hamstercule/rounds/R001/P2/`. Put the draft, the evidence and the candidate there. `work/` is scratch and is not sent.
