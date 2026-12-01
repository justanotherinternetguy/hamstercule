#!/usr/bin/env python3
"""T141 step 4: pre-edit read units answered by today's pack vs simtask's, at 4500 B. Imports hamstercule.seed,
changes nothing in it. Usage: readunits.py REPO BOARD UNITS.jsonl FORMAT(t099|t125) [AFTER_SHA] > out.json
A read unit (path, a, b) is answered when at least half its lines are shown in the pack (as T126 pilot.py score)."""
import json, sys, subprocess
from collections import defaultdict
from hamstercule import seed as S

repo, board, upath, fmt = sys.argv[1:5]
after = sys.argv[5] if len(sys.argv) > 5 else None
B = 4500
reads = defaultdict(list)
for line in open(upath):
    if not line.strip():
        continue
    u = json.loads(line)
    if fmt == "t099":
        if u.get("cls") == "code" and u.get("kind") == "read":
            p, _, ab = u["what"].rpartition(":")
            a, b = map(int, ab.split("-"))
            reads[u["task"]].append((p, a, b))
    else:  # T125 census: one line per task log; pre-edit project reads with line ranges
        pre = u.get("pre_calls")
        for x in u["units"]:
            tg = set(x.get("targets") or {})
            if x["kind"] != "read" or not (tg & {"module", "tests"}) or not x.get("lines"):
                continue
            if pre is not None and x["call"] >= pre:
                continue
            for p in x["paths"]:
                reads[u["task"]].append((p, x["lines"][0], x["lines"][1]))
before = None
if after:
    before = set(subprocess.run(["git", "rev-list", after], cwd=repo, capture_output=True, text=True,
                                check=True).stdout.split())
tasks = S.landed_tasks(repo, board)
out = {"budget": B, "units_file": upath, "after": after, "tasks": [], "skipped": []}
tot = defaultdict(int)
for i, t in enumerate(tasks):
    if t["id"] not in reads or (before is not None and t["sha"] in before):
        if t["id"] in reads:
            out["skipped"].append([t["id"], "not after"])
        continue
    files = S.index(repo, t["parent"])
    seed = S.rank(t["title"], t["body"], files, tasks[:i])
    seed["head"] = t["parent"]
    texts, tests, allh = S._pack_inputs(repo, t, seed, files)
    chosen = [f["path"] for f in seed["files"]]
    ctx = {"repo": repo, "task": t, "earlier": tasks[:i], "seed": seed, "files": files, "texts": texts,
           "named": S._named_first(f"{t['title']}\n{t['title']}\n{t['body']}", chosen, files)}
    row = {"id": t["id"], "reads": len(reads[t["id"]])}
    for name, order in (("base", seed["order"]), ("cand", S.SELECTORS["simtask"](ctx))):
        entries = S.pack(order, texts, B, files=files, tests=tests)
        shown = defaultdict(list)
        for e in entries:
            if e["line"] > 0:
                shown[e["path"]].append((e["line"], e.get("shown_end", e["end"])))
        ans = hit = 0
        for p, a, b in reads[t["id"]]:
            k = sum(any(lo <= x <= hi for lo, hi in shown.get(p, [])) for x in range(a, b + 1))
            ans += k * 2 >= (b - a + 1)
            hit += k > 0
        row[name] = {"answered": ans, "touched": hit}
        tot[name + "_answered"] += ans
        tot[name + "_touched"] += hit
    tot["reads"] += row["reads"]
    out["tasks"].append(row)
missing = sorted(set(reads) - {r["id"] for r in out["tasks"]} - {s[0] for s in out["skipped"]})
out["not_landed_or_no_gold"] = missing
out["total"] = dict(tot)
print(json.dumps(out, indent=1))
