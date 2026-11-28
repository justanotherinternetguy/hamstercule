# T001: best provable lower bound for data/items.json

## Answer

**25 bins. I could not prove more than 25, and I could not prove 25 is achievable.** Every standard bound I computed gives exactly 25, so none of them beats the volume bound. The best known packing is 26 bins (first-fit decreasing). So the optimum is 25 or 26, and I did not settle which.

## Evidence (all run in this worktree)

Instance: 60 items, capacity 100, total weight 2459.

| Bound | Value | Why |
|---|---|---|
| L1 (volume) | 25 | ceil(2459/100) = ceil(24.59) |
| Items > C/2 | 23 | 23 items are > 50, and one item equals 50. This only forces 23 bins, below L1. |
| Items >= 34 | 18 | 35 items are >= 34; at most 2 fit per bin, so >= 18 bins. Weaker than L1. |
| Martello-Toth L2 | 25 | Max over k = 0..50 of the N1/N2/N3 formula. The maximum is 25, reached at k=0. |
| Fekete-Schepers f_{0,eps} (eps = 0..50) | 25 | Dual feasible function. |
| Fekete-Schepers u^(k) (k = 1..59) | 25 | Dual feasible function. |

Upper bound: first-fit decreasing uses 26 bins (computed). The spare capacity at 25 bins is 41, so 25 bins is not ruled out by volume.

Recompute everything (standard library only, from the repo root). Save the block below to a file outside the repo and run it with `python3 <file>`, or paste it into `python3 -`:

```
import json, math
from fractions import Fraction as F
d = json.load(open("data/items.json")); C = d["capacity"]; w = d["weights"]
print("L1", -(-sum(w)//C), "items>C/2", sum(x*2 > C for x in w), "items>=34", sum(x >= 34 for x in w))
def l2(k):
    n1 = [x for x in w if x > C-k]; n2 = [x for x in w if C/2 < x <= C-k]; n3 = [x for x in w if k <= x <= C/2]
    return len(n1)+len(n2)+max(0, -(-(sum(n3)-(len(n2)*C-sum(n2)))//C))
print("L2", max(l2(k) for k in range(C//2+1)))
print("FS f0eps", max(math.ceil(sum(1 if x > C-e else F(x, C) if x >= e else 0 for x in w)) for e in range(C//2+1)))
print("FS u^k", max(math.ceil(sum(F(x, C) if F((k+1)*x, C).denominator == 1 else F(math.floor(F((k+1)*x, C)), k) for x in w)) for k in range(1, 60)))
bins = []
for x in sorted(w, reverse=True):
    for i, b in enumerate(bins):
        if b+x <= C: bins[i] += x; break
    else: bins.append(x)
print("FFD bins", len(bins))
```

Earlier runs of the same formulas printed: L1 25, items>C/2 23, items>=34 35 (so 18 bins), L2 25, FS f0eps 25, FS u^k 25, FFD bins 26.

## What I could not establish

- Whether 25 bins is feasible. I ran two exact searches for a 25-bin packing, and neither finished.
  - A plain item-by-item DFS with equal-load symmetry pruning and a wasted-space bound hit a 6,000,000-node cap after 27 s.
  - A bin-completion search with memoisation ran for more than 10 minutes without finishing; I stopped waiting.
  - A finished infeasibility result would prove a bound of 26. It would need a stronger method, such as an exact solver, branch-and-price, or a C implementation of bin completion.
- I did not try the arc-flow/column-generation LP bound, which is often tighter than L2 and could show 26. This is the most promising next step.
- I ran the block above as written afterwards and it printed the same values: L1 25, items>C/2 23, items>=34 35, L2 25, FS f0eps 25, FS u^k 25, FFD bins 26.
