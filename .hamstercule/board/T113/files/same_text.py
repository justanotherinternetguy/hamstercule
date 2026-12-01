"""T113: dump today's seed text for every landed task, with whichever hamstercule is first on sys.path.
Run once with the old code (a clone of the bundle) and once with the new, then compare the two dumps."""
import json
import sys

from hamstercule import seed

repo, board, out = sys.argv[1:4]
tasks = seed.landed_tasks(repo, board)
texts = {}
for i, t in enumerate(tasks):
    files = seed.index(repo, t["parent"])
    sd = seed.rank(t["title"], t["body"], files, tasks[:i])
    sd["head"] = t["parent"]
    sd.pop("order", None)               # the new key: everything else must be what it was
    texts[t["id"]] = {"text": seed.text(sd), "seed": sd}
json.dump({"seed_file": seed.__file__, "texts": texts, "replay": seed.replay(repo, board)}, open(out, "w"), indent=1)
print(seed.__file__, len(texts))
