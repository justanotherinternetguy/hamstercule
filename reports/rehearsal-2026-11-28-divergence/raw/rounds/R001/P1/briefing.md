# Briefing for P1, round 1, direction D1: lower bin count than baseline

Round 1 is the first round. There is no history to select from, so this briefing is short.

## 1. The assignment

Produce a valid packing of the 60 items in `data/items.json` (capacity 100) that scores strictly below 32 under
`tools/score.py`, and report the score. The starting point is the baseline (next-fit in file order, 32 bins).
The claim is established when the candidate file `{"assign": [...]}` is scored by the official evaluator and prints
`bins N` with N < 32. Put the candidate and your evidence under `.hamstercule/rounds/R001/P1/`. A verifier must
be able to reproduce it from the commit alone, so include the command that generates the candidate.

## 2. What was tried, to be avoided

Nothing. `.hamstercule/record.md` has no attempts and `.hamstercule/ledger.md` says "Empty so far."
The only measured point is the baseline: `bins 32` (`.hamstercule/champion/baseline/baseline.json`).

## 3. What may be reused

- Ledger entries: none.
- Evaluator: `python3 tools/score.py <file>` from the repo root, or `ham score <file>`. It exits non-zero with
  "INVALID: ..." for a malformed file or a bin over 100. Per L001, `assign` must be a list of 60 ints (not bools or
  floats), each >= 0, and bin indices need not be contiguous. (L001 reports reading `tools/score.py`; I did not
  re-read it.)
- Starting point: `.hamstercule/champion/baseline/baseline.json`. It is a next-fit packing in file order. Its
  structure carries little value for refinement, since next-fit never reopens earlier bins.
- Facts from L001 (its own checks, not mine): weights sum to 2459, so at least 25 bins are needed.
  Weights range from 20 to 72, so a bin holds at most 5 items. 23 items weigh more than 50, and no two fit
  together.
- Protected files: `tools/score.py`, `data/items.json`. Do not edit them.
- Resources: one core, standard-library Python only, no network, a few minutes.
- Excluded dead ends: none.

## 4. Possible next steps

These differ in kind. L001 proposed all of them, and none has been tested.

1. A sorted greedy such as first-fit decreasing or best-fit decreasing. L001 guesses it reaches under 28, which is
   unverified. The baseline's order-dependence and the 32 vs 25 gap suggest it.
2. Randomised restarts: shuffle the order or perturb weights, run a greedy each time, keep the best valid packing.
   This is cheap within a few minutes on one core.
3. Local search from a greedy packing: move or swap items between bins to empty a bin.
4. Structured construction around the large items. Each item above 50 needs its own bin, so pair it with small items
   (20 to 33) that fit its slack. L001 suggests checking whether the small items can fill that slack.
5. Exact or branch-and-bound search to test whether 25 or 26 bins is feasible. This is a longer shot for a 60-item
   instance. A proof of infeasibility would be a ledger-worthy result.

For this direction, any one of 1 to 3 should be enough to beat 32. Any further gain is a bonus.

## 5. Where things are

- Problem statement: `.hamstercule/problem.md`
- Literature review: `.hamstercule/literature/L001.md`
- Round digest: `.hamstercule/rounds/R001/digest.md`
- Record and ledger: `.hamstercule/record.md`, `.hamstercule/ledger.md` (both empty of results)
- Champion artifact: `.hamstercule/champion/baseline/baseline.json`
- Evaluator and data: `tools/score.py`, `data/items.json`
- Your output directory: `.hamstercule/rounds/R001/P1/` (scratch in `work/`, which is not sent)
