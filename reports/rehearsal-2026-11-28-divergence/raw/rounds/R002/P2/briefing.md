# Briefing for P2, round 2, direction D3: Decide 25 bins with reported effort

I only read files for this briefing. I ran nothing and computed nothing. Every fact below cites a file.

## 1. The assignment

Settle whether 25 bins is feasible for the 60 items in `data/items.json` (capacity 100).
- **Feasible:** write a packing to `.hamstercule/rounds/R002/P2/` that `python3 tools/score.py` scores 25.
- **Infeasible:** give an argument a verifier can check. The orchestrator wants a method other than exact branch and bound and other than greedy construction.
- **Either way:** report the seed, time limit and run count of every search you use. R001/P2 ran one search, K=25, with one 150 s timeout. That gives no comparison point beyond "undecided after 1.3e8 nodes".
- **Panel point:** the bound on items above 50 has not been used. L001 counts 23 such items, and no two fit in one bin. Its count is marked checked (`.hamstercule/literature/L001.md`). With 25 bins, only 2 bins would hold no big item. Nobody has followed this up.

Short of a decision, an honest "undecided, with these runs" still counts. State it as undecided, not as infeasible.

## 2. Tried before: steer away from these, do not copy them

This list is ground already covered. You are asked for an approach that differs from all of them.

1. **R001/P2, waste-bounded DFS for K=25** (`.hamstercule/rounds/R001/P2/draft.md`, `solve.py`). Items run in decreasing weight. It skips bins whose load was already tried for the item, and opens at most one empty bin. It prunes when the leftover space in bins that cannot take the lightest item exceeds K*100-2459 (slack 41).
   - Result: "TIMEOUT 132313088" at 150 s, which is 1.3e8 nodes (`.hamstercule/rounds/R001/P2/evidence/run25.txt`).
   - Draft: "Plain DFS with only the dead-bin waste bound is too weak for 25 (slack 41): 1.3e8 nodes, undecided."
   - Panel: the timeout "says nothing about whether 25 is feasible" (`.hamstercule/rounds/R001/panel.json`).
2. **R001 randomized or swap restarts on a greedy start.** The panel note says it got 26 and nothing lower.
   - Verifier objection, quoted: "The 20000 swap restarts add nothing over plain BFD (best stays 26)".
   - Plain randomized greedy restarts have no recorded sign of reaching 25. The record holds only this one seed, so it is also no evidence that 25 is infeasible.

The record (`.hamstercule/record.md`) holds only the two R001 attempts. I found nothing else to list.

## 3. What may be reused

Ledger (`.hamstercule/ledger.md`):
- **E001** [checked, 0 independent checkers]: `.hamstercule/rounds/R001/P2/cand26.json` is a valid 26-bin packing. You can start local search from it. Moving the whole 25-bin question to a repair-style search is one option.
- **E002** [reproduced]: the weights sum to 2459, so at least 25 bins are needed. The best proven range is 25 to 26. Feasibility of 25 is open.

From L001 [checked there]:
- Weights run from 20 to 72, so a bin holds at most 5 items.
- 23 items are above 50, and one is exactly 50.
- The sorted weight list is in `.hamstercule/literature/L001.md`.

Tools:
- `python3 tools/score.py <file>` prints `bins N` or `INVALID: ...`.
- `/home/thinkies/NewGit/hamstercule/bin/ham -C <repo> score <file>` is the same evaluator.
- `assign` must be a list of 60 ints >= 0. Bin ids need not be contiguous.
- Standard-library Python only, 1 core, a few minutes, no network (`.hamstercule/problem.md`).
- Do not edit `tools/score.py` or `data/items.json`.

Excluded dead ends: the ledger lists none.

## 4. Possible next steps (options of different kinds; you choose)

- **A. Count the structure around the big items.**
  - Idea: 23 items above 50 need 23 separate bins. Of 25 bins, at most 2 hold only small items.
  - Evidence: the panel's shared blind spot and L001 candidate 5 (`.hamstercule/rounds/R001/panel.json`, `.hamstercule/literature/L001.md`).
  - Work: from the weights, compute how much room is left beside each big item. Compare the 37 other items' total and sizes with that room.
  - Possible result: a counting argument that 25 is infeasible, or a tight system that makes the search small.
  - Status: unverified. I did not compute any of it.
- **B. Constraint or integer-model style search without branch and bound.**
  - Idea: pattern or set-partition view. List all feasible bin contents, then do exact cover or a matching of the small items to the big-item gaps.
  - Evidence: the 5-items-per-bin cap and the narrow weight range (L001) keep the pattern count small. Whether it is small enough is unchecked.
  - Caveat: the draft's bound and the item-by-item search are the only exact route tried so far, so this differs in kind.
- **C. Local search that allows overloaded bins.**
  - Idea: aim at 25 bins and minimise total overload with moves and swaps. Examples: simulated annealing, tabu, or min-conflicts. Start from `cand26.json` or from random.
  - Reporting: give the seeds, the number of restarts and the time per run, as the claim asks. A zero-overload state is checkable by `tools/score.py`.
  - Caveat: failure here proves nothing about infeasibility. Say so.
- **D. Meet in the middle or dynamic programming on the small items.**
  - Idea: choose the 2 extra bins, or the fill of the big-item gaps, as a subset-sum problem. The small items are 20 to 45. Use DP over sums, or split the item set and join the halves.
  - Evidence: the weights are integers, and the gap sizes depend on the pairing.
  - Status: unverified.
- **E. Stronger lower bounds.**
  - Idea: use dual-feasible functions or a wasted-space bound, combined with the big-item count. This could prove 26 optimal without search.
  - Caveat: I found no result in the files for this. It is a lead only. It needs a hand check that you write into the draft.

If you do pick exact search, a verifier must be able to rerun it. Report the nodes, the time and the full pruning rule.

## 5. Where things are

- Problem and rules: `.hamstercule/problem.md`
- Attempts, pooled by direction: `.hamstercule/record.md`
- Verified results: `.hamstercule/ledger.md`
- Literature review: `.hamstercule/literature/L001.md`
- R001/P2 draft, code, logs: `.hamstercule/rounds/R001/P2/draft.md`, `solve.py`, `evidence/run25.txt`, `evidence/run26.txt`, `cand26.json`
- R001 panel review (blind spots): `.hamstercule/rounds/R001/panel.json`
- R001/P2 verifier verdict: `.hamstercule/rounds/R001/P2/verdict.solo.json`
- Your output directory: `.hamstercule/rounds/R002/P2/`. Put bulky files in `work/`. Anything a claim rests on needs a regeneration command in your draft.
