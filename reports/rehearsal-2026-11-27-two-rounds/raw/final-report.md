# Toy bin packing: final report

## Result

A valid packing of the 60 items into **26 bins** was found and verified. Gate score: **26.0** (lower is better). The starting point was the next-fit baseline with 32 bins, so the run saved 6 bins. Whether 25 bins is possible is still open (see Caveats).

- Selected attempt: R001/P1 (ledger E001, checked; produced by bob, verified by carol).
- Artifact: `.hamstercule/champion/R001-P1/candidate.json`. The same file is at `.hamstercule/rounds/R001/P1/candidate.json`.
- Re-score it (from the repository root):
  `python3 tools/score.py .hamstercule/champion/R001-P1/candidate.json`
  This prints `bins 26` and exits 0. I ran it while writing this report and got `bins 26`. `ham score <file>` gives 26.0.
- Regenerate it:
  `python3 tools/ffd.py /tmp/out.json && python3 tools/score.py /tmp/out.json`
  The verifier (R001.verify.P1) confirmed that this output is byte-identical to the saved candidate (E001). I did not re-run the regeneration myself.
- The baseline score of 32 comes from the harness (`baseline.json`, next-fit). A literature note (L001) re-scored it as `bins 32`. The R001/P1 prover did not re-score it, and the solo verifier marked it "not checked". The R002/P1 draft records a re-score of 32 (R002/P1 record entry), but E003 does not state this as a ledger fact.

## The problem

- Goal: pack the 60 items in `data/items.json` into as few bins of capacity 100 as possible.
- Metric: a candidate is a JSON file `{"assign": [b0, b1, ...]}` with one non-negative integer bin index per item, in file order. `ham score <file>` (equivalent: `python3 tools/score.py <file>`) exits non-zero if any bin's total weight exceeds 100. Otherwise it prints the number of distinct bins used. Fewer is better.
- Baseline: `baseline.json`, a next-fit packing in file order, 32 bins.
- Resources: one CPU core, standard-library Python only, a few minutes at most.
- Rules: do not edit `tools/score.py` or `data/items.json`. Standard-library Python only. No network access.

## How the result works

The method is first-fit decreasing (FFD), in `tools/ffd.py`:

1. Sort item indices by weight, descending. Break ties by index (ascending).
2. Take the items in that order. Put each one into the first bin where it fits (bin capacity 100). Open a new bin if none fits.
3. Write `{"assign": [...]}` with the bin index of each item, in file order.

The method is deterministic. There are no seeds and no randomness. The tool reads only `data/items.json`.

Ledger entry it depends on, in full:

- **E001** (result, checked): "First-fit decreasing on data/items.json (item indices sorted by weight descending, ties by index; each item goes into the first bin it fits; bin capacity 100; output written in file order) gives a valid assignment using 26 bins. The score of this packing is 26.0, against a previous champion score of 32." Conditions: `data/items.json` as at commit 796ab7e, scored with `tools/score.py`. Verified by regenerating the output with `tools/ffd.py` and comparing it byte for byte with the saved candidate.

## What else was established

- **E002** (fact, reproduced): `data/items.json` has 60 items with total weight 2459 and bin capacity 100. 35 items weigh more than 33 and 23 items weigh more than 50. The 23 items above 50 each need their own bin. The weight-sum lower bound on the bin count is 25 (2500 - 2459 = 41 units of spare room at 25 bins). Conditions: the file at commit 796ab7e; counts checked with a short `python3 -I` script. Produced by alice, verified by carol.
- **E003** (fact, reproduced): A bin-completion depth-first search (`tools/bc25.py`, in the tree `.hamstercule/trees/R002-P1`) finds a valid 26-bin packing almost instantly (27 nodes, about 0 s), and `tools/score.py` reports `bins 26` for it. The same search with K=25 does not finish within 90 s (verifier run: 15,039,488 nodes, timeout). The prover's 200 s run also timed out (34,012,160 nodes; the exact count was not reproduced). The timeout shows neither that 25 bins are feasible nor that they are infeasible. Conditions: the file at commit 796ab7e; single core, deterministic; node counts and speed (about 167k nodes/s) depend on the machine. The dominance rule used by `bc25.py` (maximal completions) was argued, not tested, so an "infeasible" output from this tool would not be trustworthy without validation on small instances. Produced by alice, verified by bob.

Consequence of E001 and E002 together: the optimum is 25 or 26. This follows from the lower bound 25 (E002) and the 26-bin packing (E001). It is my reading of the two entries, not a separate ledger entry.

## What was ruled out

No verified dead ends are in the ledger. The ledger holds no "infeasible" result.

Attempts that failed without being ruled out (none proves anything about 25 bins):

- R001/P2 (rejected): an exact DFS with symmetry and waste pruning timed out at 400 s. A simulated-annealing search on overfill with 25 bins (seed 1, 150 s) found nothing. The same annealer found 26 bins at once (sanity check). Only one seed and one time limit were used. Infeasibility is not shown. The solo verifier rejected the draft because it supplied no 25-bin packing and no proof.
- R002/P1 (accepted as a report of a failed search; backs E003): bin-completion DFS with K=25 timed out at 200 s (34M nodes).
- R002/P2 (abandoned): a gap-by-gap memoised DFS (`tools/gap25.py`) that places the 23 large items one per bin and fits the 37 small items into the gaps plus 2 free bins. It timed out at 120 s and at 200 s. No node counts were recorded. Nothing established.
- Board report T001 claimed 26 items above 50 and that "26 is optimal". L001 recounted 23 items above 50 (consistent with E002) and judged T001's conclusion unsupported. That is a literature-note finding, not a ledger entry. The T001 claim is not established.

## Caveats and open issues

- Comparator caveats (`.hamstercule/final/comparison.json`):
  - The result was verified by a single verifier.
  - One minor objection is open: the prover's commit for R001/P1 also holds unrelated files from tasks T002-T004 (`tools/big.py`, README edits, a `.pyc`). They do not affect the candidate.
  - No 25-bin packing was found and infeasibility was not proven, so 26 may not be optimal.
- The 25-bin question is open. The volume bound is 25 and the best found is 26. All search attempts timed out without an answer.
- The search tools (`tools/bc25.py`, `tools/gap25.py`, `tools/anneal25.py`, `tools/pack25.py`) live in the draft trees under `.hamstercule/trees/`, not in the main worktree. Their correctness was not tested against brute force on small instances. The run's advisor also flagged this.
- The baseline of 32 is given by the harness. It was not re-scored by the R001/P1 verifier.

## Leads for further work

All of these are unverified.

- Stronger lower bound: 35 items weigh more than 33, so no bin holds 3 of them (E002 gives the count; the bound idea is from L001, not computed). A Martello-Toth style (L2) bound might show that 25 is impossible.
- Reduce the 25-bin question to the 37 small items fitting into the 23 gaps plus 2 extra bins (L001 direction 5, R002/P2). R002/P2 notes that every gap under 40 holds exactly one item and that gaps of 40 or more hold at most two. Pair-count bounds and dead-waste bounds on each gap might prune much earlier. Periodic node counts would record coverage when a run times out.
- Local search or randomised restarts with several seeds and tuned parameters (R001/P2 used one seed). Validate any exhaustive tool on small instances before trusting an "infeasible" answer.
- A faster exact method in plain Python than the 200 s searches above, such as a stronger bound inside bin completion.

## How the run went

- Two rounds, with two drafts per round, four drafts in all.
- R001: P1 (FFD, direction D1) accepted. P2 (25-bin search, direction D2) rejected.
- R002: P1 (bin-completion DFS, D2) accepted as a report of a failed search. P2 (gap matching, D3) abandoned.
- Totals: 2 accepted, 1 rejected, 1 abandoned. Three ledger entries (E001 to E003). The champion went from 32 (baseline) to 26.0 (R001/P1) and did not change in round 2.
