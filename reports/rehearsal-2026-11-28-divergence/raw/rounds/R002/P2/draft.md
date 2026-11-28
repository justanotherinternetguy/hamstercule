# P2 draft: simulated annealing (min-overload, K=25) did not find 25 bins in 4 x 40 s; 25 stays undecided

## Claim addressed
D3. Does NOT decide 25 bins. Reports one extra search family (annealing) with seeds/limits, plus a counting fact about the big items.

## Method
Approaches considered: (1) counting argument on the 23 items >50 (could prove infeasible; small chance, since the counts below leave room); (2) exact cover over bin patterns (not tried); (3) min-overload local search / annealing (tried); (4) subset-sum DP on the 2 free bins (not tried); (5) exact DFS (already R001/P2, excluded). Chose (3): "local search: min-overload tabu on 25 bins with big-item anchors" was the registered label, but what I ran is plain simulated annealing with no tabu list and no big-item anchoring. `ham approach` said no earlier attempt is close.
`sa.py SEED TIMELIMIT OUT`: random assignment to 25 bins, moves = relocate one item or swap two items, cost = total overload sum(max(0, load-100)), Metropolis acceptance, T starts 3.0, multiplied by 0.995 every 2000 iterations, floor 0.15. Writes OUT only if cost reaches 0. No ledger entries used except E002 (sum 2459, so 25 is the volume bound).

## Results
Counting facts (computed with a one-line python script, see C1): 23 items above 50 (sum 1328) and 37 items <=50 (sum 1131). Big-item gaps total 972. Any bin with a big item has gap <=48, so it holds at most 2 smaller items (two items >=20 and a third would exceed it only if >=60 total... three items >=20 sum >=60 > 48). So at most 2 of 25 bins hold no big item, and those two must absorb at least 1131-972=159 of small weight.
Annealing, K=25, 40 s each, seeds 1-4 (raw: evidence/sa_runs.txt):
| seed | iters | final overload |
|---|---|---|
| 1 | 39,801,121 | 1 |
| 2 | 38,533,891 | 1 |
| 3 | 38,570,234 | 3 |
| 4 | 39,866,864 | 1 |
No run reached overload 0. Best is overload 1 (one unit over capacity in one bin).

## Claims
C1: 23 items >50, 37 items <=50 with sums 1328 and 1131; gap total 972. Repro: `python3 -c "import json;w=json.load(open('data/items.json'))['weights'];b=[x for x in w if x>50];s=[x for x in w if x<=50];print(len(b),sum(b),len(s),sum(s),sum(100-x for x in b))"`.
C2 (negative, inconclusive per S001: 4 seeds, one 40 s limit): annealing with this schedule did not reach 25 bins; best overload 1. Repro: `python3 .hamstercule/rounds/R002/P2/sa.py 1 40 /tmp/x25.json`. Proves nothing about infeasibility.

## Candidate
none

## What did not work
Annealing as above: stuck at overload 1 in 3 of 4 runs. Not tried: other schedules, longer runs, tabu, anchoring big items.

## Open issues and next steps
The overload-1 plateau hints 25 may be infeasible or very tight; undecided. Next: exact decision via pattern enumeration: the 23 big bins take 0-2 small items, so enumerate (big, small-pair) fills and match the small items, with the 2 free bins chosen by subset-sum (a method other than DFS/greedy). I did not run this.
