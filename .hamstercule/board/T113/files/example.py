"""T113: the full seed text (today's section + the 6000-byte pack) a landed task would have been given."""
import sys
from pathlib import Path

from hamstercule import seed

repo, board, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
tasks = seed.landed_tasks(repo, board)
for i, t in enumerate(tasks):
    if t["id"] not in ("T084", "T088"):
        continue
    files = seed.index(repo, t["parent"])
    sd = seed.rank(t["title"], t["body"], files, tasks[:i])
    sd["head"] = t["parent"]
    chosen = [f["path"] for f in sd["files"]]
    texts = seed._read_texts(repo, t["parent"], chosen)
    tests = seed._missing_tests(files, chosen, repo=repo, head=t["parent"], files_text=texts)
    sd["pack"] = seed.pack(sd.pop("order"), texts, 6000, files=files, tests=tests)
    txt = seed.text(sd)
    (out / f"example_{t['id']}.md").write_text(txt + "\n")
    print(t["id"], "where", len(seed.text({k: v for k, v in sd.items() if k != "pack"}).encode()),
          "pack", len(seed.pack_text(sd).encode()), [e["mode"] for e in sd["pack"]])
