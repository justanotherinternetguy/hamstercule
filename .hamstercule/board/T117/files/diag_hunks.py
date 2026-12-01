#!/usr/bin/env python3
"""T117 diagnostic (after the test): where do the hunks the 6000-byte pack misses lie? For held-out tasks > T072 at
53bc0b3 and the fresh tasks > T089 at HEAD, each hunk of a modified existing file goes to the first class that fits:
covered by the pack; file not among the seed's 5 files; module level; class body outside any method; inside a function
packed whole (yet still not covered: the hunk runs past it); inside a function given only its signature; inside a
function of <= 80 lines not packed; inside a function of > 80 lines not packed. Run from the job root, PYTHONPATH=$PWD."""
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path.cwd()
F = Path(__file__).resolve().parent
IN, OUT = F / "_in", F / "out"
sys.path.insert(0, str(ROOT))
from hamstercule import seed  # noqa: E402

assert Path(seed.__file__).resolve().is_relative_to(ROOT.resolve()), seed.__file__
B = 6000


def git(*a, cwd=None):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout


def num(tid):
    return int(re.sub(r"\D", "", tid) or 0)


def classify(repo, keep):
    tasks = seed.landed_tasks(repo, IN / "board")
    tot, per = Counter(), {}
    for i, t in enumerate(tasks):
        if not keep(num(t["id"])):
            continue
        files = seed.index(repo, t["parent"])
        if not [p for p in t["changed"] if p in files]:
            continue
        sd = seed.rank(t["title"], t["body"], files, tasks[:i])
        chosen = [f["path"] for f in sd["files"]]
        texts = seed._read_texts(repo, t["parent"], chosen)
        tests = seed._missing_tests(files, chosen, repo=repo, head=t["parent"], files_text=texts)
        entries = seed.pack(sd["order"], texts, B, files=files, tests=tests)
        shown, modes = defaultdict(list), {}
        for e in entries:
            if e["line"] > 0:
                shown[e["path"]].append((e["line"], e.get("shown_end", e["end"])))
                modes[(e["path"], e["line"])] = e["mode"]
        hk = {p: v for p, v in seed._hunks(repo, t["parent"], t["sha"]).items() if p in files}
        c = Counter()
        for p, v in hk.items():
            L = seed._lines(texts.get(p, ""))
            syms = [s for s in files.get(p, []) if not s["q"].startswith("<")]
            for a, n in v:
                x = a if n else a + 1
                if seed._hunk_in(shown.get(p, []), a, n):
                    c["covered"] += 1
                    continue
                if p not in chosen:
                    c["file not in seed"] += 1
                    continue
                fn = [s for s in syms if s["line"] <= x <= s["end"] and seed._is_func(L, s["line"])]
                if not fn:
                    cls = [s for s in syms if s["line"] <= x <= s["end"]]
                    c["class body" if cls else "module level"] += 1
                    continue
                s = min(fn, key=lambda s: s["end"] - s["line"])
                m = modes.get((p, s["line"]))
                long = s["end"] - s["line"] + 1 > seed.PACK_CAP_LINES
                c[{"body": "function packed whole, hunk runs past it", "signature": "function given signature only"}
                  .get(m, "function > 80 lines, not packed" if long else "function <= 80 lines, not packed")] += 1
        per[t["id"]] = dict(c)
        tot.update(c)
    n = sum(tot.values())
    return {"hunks": n, "classes": {k: [v, round(v / n, 3)] for k, v in tot.most_common()}, "tasks": per}


tmp = Path(tempfile.mkdtemp(prefix="t117d_"))
r_base, r_head = tmp / "r_base", tmp / "r_head"
git("clone", "-q", str(IN / "repo.bundle"), str(r_base))
git("-c", "advice.detachedHead=false", "checkout", "-q", "53bc0b3", cwd=r_base)
git("clone", "-q", str(IN / "repo.bundle"), str(r_head))
res = {"budget": B, "held_out_53bc0b3": classify(r_base, lambda k: k > 72),
       "post_t089_head": classify(r_head, lambda k: k > 89)}
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "diag_hunks.json").write_text(json.dumps(res, indent=1))
print(json.dumps(res, indent=1))
subprocess.run(["rm", "-rf", str(tmp)])
