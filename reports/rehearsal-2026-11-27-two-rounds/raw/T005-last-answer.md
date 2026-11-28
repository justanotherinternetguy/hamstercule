# T005: is a 25-bin packing feasible?

**Answer: not found.** A 180 s exact search did not find a 25-bin packing and did not exhaust the tree, so feasibility is undecided. A 26-bin packing was found instantly.

Seed: none (the search is deterministic).

## What I ran
- Script: `.hamstercule/board/T005/search.py`. I wrote it in this attempt. `ls .hamstercule/board/T005` after the run lists it (with report.md and the review files).
- Method: depth-first exact search, items in decreasing weight order. Each item goes into an open bin (one try per distinct residual) or the next empty bin, with at most K bins. Pruning: a bin whose residual is below the smallest item (20) is dead, and its residual counts as waste. Total dead waste must stay at or below K*100 - 2459 (41 for K=25). Soundness argument (not tested against a brute-force solver): a complete K-bin packing wastes exactly K*100 - 2459 in total, and dead residuals are part of that.
- Command: `python3 .hamstercule/board/T005/search.py 25 180 .hamstercule/board/T005/packing25.json`
- Result: `TIMEOUT nodes 213057536 secs 180.0`, exit 3. One core, standard-library Python, 180 s wall clock. No solution found, so no packing25.json was written. Earlier node counts from other attempts are not comparable and are dropped.

## Verified directly
- `python3 .hamstercule/board/T005/search.py 26 20 /tmp/p26.json` printed `FOUND nodes 61 secs 0.0`; `python3 tools/score.py /tmp/p26.json` printed `bins 26`. That file is in /tmp only, not in the repository.
- A one-liner over data/items.json printed `2459 23 1 20`: total weight 2459, 23 items over 50, one item of weight exactly 50 (mallory's note is right: it is not over half), smallest item 20. Lower bound ceil(24.59) = 25 bins; slack at 25 bins is 41.

## Not verified
- Whether 25 is feasible. The tree was not exhausted and I did not prove infeasibility. Local search, bin-completion and stronger bounds were not tried.
