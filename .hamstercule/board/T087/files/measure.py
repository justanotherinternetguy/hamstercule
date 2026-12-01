"""Measure codemap.build on this worktree at several budgets."""
import re
import sys
from pathlib import Path

root = Path.cwd()
sys.path.insert(0, str(root))
from hamstercule import codemap  # noqa: E402

for b in (3000, 4000, 5000, 6000):
    out = codemap.build(root, b)
    syms = re.findall(r"[\w.]+:\d+", "\n".join(x for x in out.splitlines() if x.startswith("  ")))
    docs = [x.split(" — ", 1)[1] for x in out.splitlines() if x.startswith("- `") and " — " in x]
    print(f"budget={b} len={len(out)} lines={len(out.splitlines())} symbols={len(syms)} docs={len(docs)} "
          f"maxdoc={max(map(len, docs), default=0)} plan.md={'plan.md' in out} INFO.md={'INFO.md' in out}")
    for want in ("class Hub:", "class Node:", "Hub.cfg:", "Node.unlink:", "main:", "cmd_"):
        print(f"  {want!r}: {want in out}")
    if b == 5000:
        print(out)
