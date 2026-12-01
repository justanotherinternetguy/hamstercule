"""T080 (2g) why two replays differ: for each pair of replay files, the keys whose values differ, per line."""
import json, sys
from collections import Counter
a, b = sys.argv[1], sys.argv[2]
A = [json.loads(x) for x in open(a)]
B = [json.loads(x) for x in open(b)]
assert len(A) == len(B), (len(A), len(B))
keys = Counter()
for x, y in zip(A, B):
    for k in set(x) | set(y):
        if x.get(k) != y.get(k):
            keys[k] += 1
strip = lambda L: [json.dumps({k: v for k, v in x.items() if k != "run"}) for x in L]
print(f"  {a.split('/')[-1]} vs {b.split('/')[-1]}: {len(A)} lines; keys differing (lines): {dict(keys)}; "
      f"identical once 'run' is removed: {strip(A) == strip(B)}")
