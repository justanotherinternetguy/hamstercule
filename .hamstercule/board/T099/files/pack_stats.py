#!/usr/bin/env python3
"""T099, second job: why the pack covers what it covers. Reads out/hunks.json and out/units.jsonl from pack_eval.py
and re-ranks the seed (same code, same bundle) to measure, on landed tasks:

  (a) function-level hit@k: does one of the k likeliest *functions or methods* (classes excluded, since a class span
      such as Node's holds most of node.py) contain a landed hunk? For three orders: the symbols today's seed text
      shows (3 per file, round robin by file rank), the seed's symbol BM25 order, and named-first.
  (b) where the hunks lie: inside a function of <= 80 lines, a longer function, only a class body, or at module level.
  (c) what the pre-first-edit reads were: lines per read, test files vs source, whether the read touched a function
      the task then changed.
  (d) code2test: tasks whose changed test file is not in the seed's top 5 but is named by the test link.
"""
from __future__ import annotations

import json
import statistics
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
IN, OUT = HERE / "_in", HERE / "out"
CUT, CAP = 72, 80
tmp = Path(tempfile.mkdtemp(prefix="t099s_"))
repo = tmp / "r"
subprocess.run(["git", "clone", "-q", str(IN / "repo.bundle"), str(repo)], check=True)
sys.path.insert(0, str(repo))
from hamstercule import seed  # noqa: E402

H = json.load(open(OUT / "hunks.json"))
rows = {r["id"]: r for r in H["rows"]}
U = [json.loads(x) for x in open(OUT / "units.jsonl")]
_TXT = {}


def lines_at(sha, path):
    k = (sha, path)
    if k not in _TXT:
        r = subprocess.run(["git", "show", f"{sha}:{path}"], cwd=repo, capture_output=True, text=True)
        _TXT[k] = r.stdout.split("\n") if r.returncode == 0 else None
    return _TXT[k]


def is_func(L, s):
    t = (L[s["line"] - 1] if L and s["line"] - 1 < len(L) else "").lstrip()
    return t.startswith(("def ", "async def "))


import re  # noqa: E402

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def hunks(parent, sha):
    out = subprocess.run(["git", "diff", "-U0", "--no-renames", "--no-color", parent, sha], cwd=repo,
                         capture_output=True, text=True).stdout
    res, old, cur = defaultdict(list), None, None
    status = {}
    for line in out.splitlines():
        if line.startswith("diff --git "):
            old = cur = None
        elif line.startswith("--- "):
            old = None if line[4:] == "/dev/null" else line[6:]
        elif line.startswith("+++ "):
            new = None if line[4:] == "/dev/null" else line[6:]
            cur = old or new
            status[cur] = "A" if old is None else ("D" if new is None else "M")
        else:
            m = HUNK.match(line)
            if m and cur:
                res[cur].append((int(m.group(1)), int(m.group(2)) if m.group(2) is not None else 1))
    return {p: v for p, v in res.items() if status.get(p) == "M" and not p.startswith(seed.SKIP)}


def overlaps(s, a, n):
    lo, hi = (a, a + n - 1) if n else (a, a + 1)
    return s["line"] <= hi and lo <= s["end"]


tasks = seed.landed_tasks(repo, IN / "board")
res = {"tasks": {}, "slices": {}}
KS = (1, 3, 5, 10)
for i, t in enumerate(tasks):
    if t["id"] not in rows:
        continue
    files = seed.index(repo, t["parent"])
    hk = {p: v for p, v in hunks(t["parent"], t["sha"]).items() if p in files}
    sd = seed.rank(t["title"], t["body"], files, tasks[:i])
    chosen = [f["path"] for f in sd["files"]]
    text = f"{t['title']}\n{t['title']}\n{t['body']}"
    paths, _fb, flat, sym_bm, _mb = seed._indexes(files)
    ss = sym_bm.scores(seed.words(text))
    bm = [(flat[j][0], flat[j][1]) for j in sorted(range(len(flat)), key=lambda j: -ss[j])
          if flat[j][0] in chosen and not flat[j][1]["q"].startswith("<") and ss[j] > 0]
    today = []
    per = [[(f["path"], q, line) for q, line in f["syms"]] for f in sd["files"]]
    for r in range(3):
        for lst in per:
            if r < len(lst):
                p, q, line = lst[r]
                s = next((x for x in files[p] if x["q"] == q and x["line"] == line), None)
                if s:
                    today.append((p, s))
    ids = []
    for m in seed.MENTION_SYM.finditer(text):
        ident = next(g for g in m.groups() if g)
        if ident not in ids:
            ids.append(ident)
    first = []
    for ident in ids:
        for p in chosen:
            for s in files[p]:
                if s["q"].startswith("<"):
                    continue
                keys = {s["q"], s["q"].split(".")[-1], f"{Path(p).stem}.{s['q']}"}
                if ident in keys and (p, s) not in first:
                    first.append((p, s))
    named = first[:6] + [x for x in bm if x not in first[:6]]
    allh = [(p, a, n) for p, v in hk.items() for a, n in v]
    # (b) where each hunk lies
    where = Counter()
    gold_funcs = set()
    for p, a, n in allh:
        L = lines_at(t["parent"], p) or []
        syms = [s for s in files.get(p, []) if not s["q"].startswith("<") and overlaps(s, a, n)]
        funcs = [s for s in syms if is_func(L, s)]
        if not p.endswith(".py"):
            where["non-python file"] += 1
        elif funcs:
            inner = min(funcs, key=lambda s: s["end"] - s["line"])
            gold_funcs.add((p, inner["q"]))
            where["function <= 80 lines" if inner["end"] - inner["line"] + 1 <= CAP else "function > 80 lines"] += 1
        elif syms:
            where["class body, outside any method"] += 1
        else:
            where["module level"] += 1
    rec = {"held_out": int(t["id"][1:]) > CUT, "hunks": len(allh), "where": dict(where),
           "gold_funcs": sorted(f"{p}:{q}" for p, q in gold_funcs), "hit": {}}
    for name, order in (("today", today), ("bm25", bm), ("named", named)):
        fo = [(p, s) for p, s in order if is_func(lines_at(t["parent"], p) or [], s)]
        for k in KS:
            top = fo[:k]
            hh = sum(any(p == q and overlaps(s, a, n) for q, s in top) for p, a, n in allh)
            rec["hit"][f"{name}@{k}"] = {"hunks": hh, "task": hh > 0,
                                         "top": [f"{p}:{s['q']}" for p, s in top[:3]]}
        rk = [j + 1 for j, (p, s) in enumerate(fo) if (p, s["q"]) in gold_funcs]
        rec["hit"][f"{name}_first_gold_rank"] = rk[0] if rk else None
    res["tasks"][t["id"]] = rec

for sl, keep in (("held_out", lambda r: r["held_out"]), ("all", lambda r: True)):
    rs = [r for r in res["tasks"].values() if keep(r)]
    nh = sum(r["hunks"] for r in rs)
    w = Counter()
    for r in rs:
        w.update(r["where"])
    out = {"n": len(rs), "hunks": nh, "where": {k: round(v / nh, 3) for k, v in w.items()}, "hit": {}}
    for name in ("today", "bm25", "named"):
        for k in KS:
            key = f"{name}@{k}"
            out["hit"][key] = {"hunk_share": round(sum(r["hit"][key]["hunks"] for r in rs) / nh, 3),
                               "tasks": sum(r["hit"][key]["task"] for r in rs)}
        ranks = [r["hit"][f"{name}_first_gold_rank"] for r in rs]
        out["hit"][f"{name}_first_gold_rank"] = {"median": statistics.median([x for x in ranks if x]) if any(ranks)
                                                 else None, "none": sum(1 for x in ranks if x is None)}
    res["slices"][sl] = out

# (c) pre-first-edit reads
reads = defaultdict(list)
for u in U:
    if u.get("kind") == "read":
        reads[u["task"]].append(u)
rd = {}
for tid, us in reads.items():
    t = next(x for x in tasks if x["id"] == tid)
    gf = res["tasks"].get(tid, {}).get("gold_funcs", [])
    files = seed.index(repo, t["parent"])
    touched_gold = 0
    for u in us:
        p, span = u["what"].rsplit(":", 1)
        a, b = map(int, span.split("-"))
        for g in gf:
            gp, gq = g.split(":", 1)
            s = next((x for x in files.get(gp, []) if x["q"] == gq), None)
            if gp == p and s and s["line"] <= b and a <= s["end"]:
                touched_gold += 1
                break
    rd[tid] = {"reads": len(us), "lines_median": statistics.median(u["lines"] for u in us),
               "lines_total": sum(u["lines"] for u in us), "test_files": sum(u["what"].startswith("tests/") for u in us),
               "in_seed_file": sum(bool(u.get("pointer")) for u in us), "touch_a_changed_function": touched_gold,
               "over_80_lines": sum(u["lines"] > 80 for u in us)}
res["reads"] = rd
srch = [u for u in U if u.get("kind") == "search"]
res["searches"] = {"n": len(srch), "matches_median": statistics.median(u.get("matches", 0) for u in srch),
                   "multi_file": sum(u.get("files", 0) > 1 for u in srch),
                   "no_match": sum(1 for u in srch if u.get("nomatch"))}

# (d) code2test increment
inc = {}
for tid, r in rows.items():
    if not r["tests_changed"]:
        continue
    v = r["v"]["named+test@6000"]
    in5 = set(r["tests_changed"]) & set(r["seed_files"])
    inc[tid] = {"held_out": r["held_out"], "changed": r["tests_changed"], "in_top5": sorted(in5),
                "linked": v["tests_linked"], "link_hit": v["test_hit"],
                "link_adds": sorted(set(v["test_hit"]) - in5)}
res["code2test"] = {"tasks": inc,
                    "held_out": {"n": sum(x["held_out"] for x in inc.values()),
                                 "top5": sum(bool(x["in_top5"]) for x in inc.values() if x["held_out"]),
                                 "link": sum(bool(x["link_hit"]) for x in inc.values() if x["held_out"]),
                                 "link_adds": sum(bool(x["link_adds"]) for x in inc.values() if x["held_out"])},
                    "all": {"n": len(inc), "top5": sum(bool(x["in_top5"]) for x in inc.values()),
                            "link": sum(bool(x["link_hit"]) for x in inc.values()),
                            "link_adds": sum(bool(x["link_adds"]) for x in inc.values()),
                            "either": sum(bool(x["in_top5"] or x["link_hit"]) for x in inc.values())}}
json.dump(res, open(OUT / "stats.json", "w"), indent=1)

md = ["# T099 pack_stats", ""]
for sl in ("held_out", "all"):
    o = res["slices"][sl]
    md += [f"## {sl}: {o['n']} tasks, {o['hunks']} hunks", "", f"where the hunks lie: {o['where']}", "",
           "| order | k=1 hunks / tasks | k=3 | k=5 | k=10 | first changed function's rank: median, tasks with none |",
           "|---|---|---|---|---|---|"]
    for name in ("today", "bm25", "named"):
        cells = [f"{o['hit'][f'{name}@{k}']['hunk_share']} / {o['hit'][f'{name}@{k}']['tasks']}" for k in KS]
        fr = o["hit"][f"{name}_first_gold_rank"]
        md.append(f"| {name} | " + " | ".join(cells) + f" | {fr['median']}, {fr['none']} |")
    md.append("")
md += ["## Held-out tasks: function hits", "", "| task | hunks | where | changed functions | today@3 | named@3 | named top 3 |",
       "|---|---|---|---|---|---|---|"]
for tid, r in res["tasks"].items():
    if r["held_out"]:
        md.append(f"| {tid} | {r['hunks']} | {r['where']} | {', '.join(r['gold_funcs'][:5])}"
                  f"{' ...' if len(r['gold_funcs']) > 5 else ''} | {r['hit']['today@3']['hunks']} | "
                  f"{r['hit']['named@3']['hunks']} | {'; '.join(r['hit']['named@3']['top'])} |")
md += ["", "## Pre-first-edit reads", "", "| task | reads | median lines | total lines | > 80 lines | test files | "
       "in a seed file | touch a function the task changed |", "|---|---|---|---|---|---|---|---|"]
for tid, r in sorted(rd.items()):
    md.append(f"| {tid} | {r['reads']} | {r['lines_median']} | {r['lines_total']} | {r['over_80_lines']} | "
              f"{r['test_files']} | {r['in_seed_file']} | {r['touch_a_changed_function']} |")
md += ["", f"searches: {res['searches']}", "", f"code2test: held-out {res['code2test']['held_out']}, all "
       f"{res['code2test']['all']}", ""]
for tid, x in res["code2test"]["tasks"].items():
    if x["link_adds"] or (x["held_out"] and not x["in_top5"]):
        md.append(f"- {tid}: changed {x['changed']}, top5 {x['in_top5']}, linked {x['linked']}, adds {x['link_adds']}")
(OUT / "stats.md").write_text("\n".join(md) + "\n")
print("\n".join(md))
