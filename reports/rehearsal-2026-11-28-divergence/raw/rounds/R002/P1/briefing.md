# Briefing for R002/P1 (direction D2: Reach the volume bound, slot "refine")

I read the record, ledger, L001, both R001 drafts, the advisor and panel notes. I ran nothing. Every number below is traced to a file.

## 1. The assignment
Find a valid packing of the 60 items (capacity 100) into 25 bins, or show 25 is infeasible and report the lowest count you can demonstrate (26 is already in hand). You start from the champion R001/P1 (26 bins) and should change one thing at a time, scoring each change with `ham score`.

What counts as establishing it:
- Feasible: a candidate that `ham score` reports as 25.
- Infeasible: a search that finishes and says so. A timeout does not count. Say how you know the search is complete and exhaustive.
- Anything else: report as inconclusive, with seeds, time limits and run counts (the orchestrator and advisor ask for this).

## 2. What was tried (steer away; do not copy)
The list is ground already covered. Pick an approach that differs from both entries.

1. **R001/P2, exact DFS for K=25** (`.hamstercule/rounds/R001/P2/solve.py`, draft `.hamstercule/rounds/R001/P2/draft.md`).
   Items in decreasing order. Skip bins whose load was already tried for this item. Open only one empty bin. Prune when the space left in bins that cannot take the lightest item exceeds K*100-2459 (slack 41 at K=25).
   Ended: "K=25 timeout after 150 s, 132,313,088 nodes, no packing, no proof." The draft's own words: "Plain DFS with only the dead-bin waste bound is too weak for 25 (slack 41): 1.3e8 nodes, undecided." One run, one time limit. Inconclusive, not evidence of infeasibility.
2. **R001/P1, best-fit decreasing plus random order-swap restarts** (`.hamstercule/rounds/R001/P1/gen.py`).
   Ended: "BFD + 20000 restarts: 26 (no restart improved it)", seed 1 only. The draft says "Random order-swap restarts on top of BFD never got below 26 in 20000 tries (one seed)." Inconclusive. Note that the restarts only reshuffle the greedy's order. They never move items between finished bins.

No verifier objection sank either attempt. The weaknesses came from the advisor and panel, listed below.

## 3. What may be reused
Ledger (`.hamstercule/ledger.md`). Both entries are self-checked by the producer's own owner, with 0 independent checkers. Treat them as leads.
- E001 [checked]: `.hamstercule/rounds/R001/P1/candidate.json` (also `.hamstercule/rounds/R001/P2/cand26.json`) is a valid 26-bin packing. `python3 tools/score.py` prints `bins 26`. The P2 file came from a DFS for K=26 that finished after 61 nodes.
- E002 [reproduced]: the weights sum to 2459, so at least 25 bins. The optimum is therefore 25 or 26. Whether 25 is feasible is undecided.
- No excluded dead ends exist in the ledger. Nothing is recorded as ruled out.

Facts from `.hamstercule/literature/L001.md` (the survey says it counted them from `data/items.json`; the panel recomputed "23 items >50" in `.hamstercule/rounds/R001/panel.json`):
- Weights range 20 to 72. The smallest is 20, so a bin holds at most 5 items.
- 23 items weigh more than 50, so no two share a bin. One more item weighs exactly 50. The survey lists the sorted weights, so you can check this yourself.
- The panel noted: "(23 items >50 each need their own bin, which leaves only 2 extra bins for the rest)". Neither R001 prover used this. I did not work out what it implies.

Tools:
- `python3 tools/score.py <file>` or `/home/thinkies/NewGit/hamstercule/bin/ham -C . score <file>`. Format: `{"assign":[bin per item]}`, bin ids need not be contiguous, score is the count of distinct ids. Protected: `tools/score.py`, `data/items.json`. Standard-library Python only, one core, a few minutes.
- `solve.py K TIMELIMIT OUT` and `gen.py` from R001 (paths above). They are small enough to read in full.
- The advisor flagged that `gen.py` overwrites its own candidate file. Write script output to a new path so the committed artifact survives a rerun.

Starting point (R001/P1, 26 bins). Its draft states BFD alone gives 26, and the restarts added nothing. So the 26 comes from plain best-fit decreasing, and you have no evidence that any search around it helps. If you build on `candidate.json`, you can inspect its bin loads to see how much slack each bin has (I did not).

## 4. Possible next steps (options; you choose)
These differ in kind. None is verified.
- **A. Move-based local search from the 26-bin packing.** Try to empty one bin by moving or swapping items between bins. Evidence: the advisor says neither prover did this. Both draft "open issues" name it. Needs a measure that rewards near-empty bins, because plain bin count gives no gradient.
- **B. Exact search with stronger reasoning.** Evidence: P2's DFS had one weak bound and timed out. P2's own next steps name "bin-completion dominance, pair-sum reasoning on the 23 items >50". Use the 23-big-items observation to split the problem into the 23 large items, one per bin, plus the 37 others that go into the gaps.
- **C. Constructive pairing.** Fix the 23-plus big-item bins, then check how the remaining items can fill the gaps. L001 candidate direction 5 proposes this, and P2's draft listed it ("big-item-plus-complement pairing") without trying it. It is not clear whether the sum 2459 leaves enough room; checking that arithmetic is the first step.
- **D. Re-run the DFS under a different regime.** For example another item order, a randomised order with several seeds and cut-offs, or a longer limit. Evidence: the advisor says one seed and one limit carry no information. This costs little but resembles P2's method, so label any result as a variation on it.
- **E. Reformulate as subset-sum or exact-fit enumeration.** Enumerate fills of a bin that use at least, say, 99 weight units. With slack only 41 across 25 bins, such fills dominate. Nobody has tried this. I have not checked how many such subsets exist.

## 5. Where things are
- Problem: `.hamstercule/problem.md`. Record: `.hamstercule/record.md`. Ledger: `.hamstercule/ledger.md`.
- Survey: `.hamstercule/literature/L001.md`.
- R001 drafts, code and evidence: `.hamstercule/rounds/R001/P1/` (draft.md, gen.py, candidate.json, evidence/), `.hamstercule/rounds/R001/P2/` (draft.md, solve.py, cand26.json, evidence/run25.txt).
- Advisor and panel notes: `.hamstercule/rounds/R001/advisor.json`, `.hamstercule/rounds/R001/panel.json`.
- Your output directory: `.hamstercule/rounds/R002/P1/` (scratch in `work/`, not sent).
- `.hamstercule/library/INDEX.md` does not exist, so nothing has been shared there.
