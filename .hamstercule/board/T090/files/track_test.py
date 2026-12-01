#!/usr/bin/env python3
"""T090: the context-v2 track test (blueprint .hamstercule/board/T086/blueprint.json, "test").

One job, four parts, all run from a clean clone of _in/repo.bundle (ham/main HEAD with full history):
  (1) codemap.build at b in 3000/4500/5000/6000/8000: len, name:line symbols, AST exactness, plan.md,
      class Hub/Node, cli.py main/cmd_*, STOP share, INFO.md H2 TOC, 10 timed builds at 6000.
  (2) python3 -m hamstercule.seed replay over the full landed history; T066 slice; per-task compare with T066.
  (3) python3 tests/run.py -j 16.
  (4) task_open events of do tasks after the A/B commit landed, their arms and 2x2 cell counts.
Writes out/results_full.json and prints a summary; exit 0 regardless (the verdict is in the report).
"""
from __future__ import annotations

import ast
import json
import os
import platform
import re
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
IN = HERE / "_in"
OUT = HERE / "out"
OUT.mkdir(exist_ok=True)
BUDGETS = (3000, 4500, 5000, 6000, 8000)
AB_SHA = "f42b17f8b52cd7e7ca42d715920b36fd76922f8a"  # T089, the A/B task


def sh(cmd, cwd=None, **kw):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, **kw)


def log(*a):
    print(*a, flush=True)


tmp = Path(tempfile.mkdtemp(prefix="t090_"))
repo = tmp / "r"
subprocess.run(["git", "clone", "-q", str(IN / "repo.bundle"), str(repo)], check=True)
head = sh(["git", "rev-parse", "HEAD"], cwd=repo).stdout.strip()
ncommits = sh(["git", "rev-list", "--count", "HEAD"], cwd=repo).stdout.strip()
log(f"== host {socket.gethostname()} cpus {os.cpu_count()} python {platform.python_version()} "
    f"clone HEAD {head} ({ncommits} commits)")
sys.path.insert(0, str(repo))
from hamstercule import codemap  # noqa: E402

assert Path(codemap.__file__).resolve().is_relative_to(repo), codemap.__file__
res = {"host": socket.gethostname(), "head": head, "commits": int(ncommits)}

# ------------------------------------------------------------------------------------------- (1) code map
SYM = re.compile(r"([A-Za-z_][\w. ]*):(\d+)")
MOD = re.compile(r"^- `([^`]+)` \((\d+)L\)(?: — (.*))?$")


def parse(text):
    lines = text.splitlines()
    mods, toc = [], {}
    for i, line in enumerate(lines):
        m = MOD.match(line)
        if m:
            syms = []
            if i + 1 < len(lines) and lines[i + 1].startswith("  ") and not lines[i + 1].startswith("  - "):
                syms = [(s.strip(), int(ln)) for s, ln in SYM.findall(lines[i + 1])]
            mods.append({"path": m.group(1), "lines": int(m.group(2)), "doc": m.group(3) or "", "syms": syms})
        d = re.match(r"^### `([^`]+)` sections$", line)
        if d and i + 1 < len(lines):
            toc[d.group(1)] = lines[i + 1]
    return mods, toc


def ast_defs(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    defs = defaultdict(set)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defs[node.name].add(node.lineno)
        elif isinstance(node, ast.ClassDef):
            defs[f"class {node.name}"].add(node.lineno)
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    defs[f"{node.name}.{item.name}"].add(item.lineno)
    return defs


def info_h2():
    out, fence = {}, None
    for i, line in enumerate((repo / "INFO.md").read_text(encoding="utf-8").splitlines(), 1):
        s = line.lstrip()
        m = re.match(r"(`{3,}|~{3,})", s)
        if m:
            mark = m.group(1)
            if fence is None:
                fence = mark
            elif mark[0] == fence[0] and len(mark) >= len(fence) and not s[len(mark):].strip():
                fence = None
            continue
        if fence is None and line.startswith("## "):
            out[i] = line[3:].strip().rstrip("#").strip()
    return out


H2 = info_h2()
cm = {}
for b in BUDGETS:
    t0 = time.perf_counter()
    text = codemap.build(repo, b)
    ms = (time.perf_counter() - t0) * 1000
    (OUT / f"codemap_{b}.md").write_text(text)
    mods, toc = parse(text)
    total = exact = 0
    bad, stop_hits, labels = [], [], []
    for m in mods:
        defs = ast_defs(repo / m["path"]) if m["path"].endswith(".py") else {}
        for label, ln in m["syms"]:
            total += 1
            labels.append((m["path"], label))
            if ln in defs.get(label, ()):
                exact += 1
            else:
                bad.append({"file": m["path"], "label": label, "line": ln, "ast": sorted(defs.get(label, ()))})
            last = label.split()[-1].split(".")[-1]
            if last in codemap.STOP:
                stop_hits.append(f"{m['path']}:{label}")
    cli = [l for p, l in labels if p == "hamstercule/cli.py"]
    info_line = toc.get("INFO.md", "")
    listed = {ln: t for ln, t in H2.items()
              if f"{codemap._sanitize_line(t, codemap.DOC_LIMIT)} (:{ln})" in info_line}
    docs_w = [m["doc"] for m in mods if m["doc"]]
    r = {"len": len(text), "within_budget": len(text) <= b, "build_ms": round(ms, 1), "modules": len(mods),
         "modules_with_doc": len(docs_w), "max_doc_len": max((len(d) for d in docs_w), default=0),
         "symbols": total, "ast_exact": exact, "ast_exact_pct": round(100 * exact / total, 2) if total else None,
         "mismatches": bad[:20], "plan_md": "plan.md" in text,
         "class_Hub": any(l == "class Hub" for _, l in labels), "class_Node": any(l == "class Node" for _, l in labels),
         "cli_main": "main" in cli, "cli_cmd": sum(l.startswith("cmd_") for l in cli), "cli_syms": cli,
         "stop_share_pct": round(100 * len(stop_hits) / total, 2) if total else None, "stop_hits": stop_hits,
         "toc_docs": list(toc), "info_h2_total": len(H2), "info_h2_listed_exact": len(listed),
         "info_h2_missing": [f"{t} (:{ln})" for ln, t in H2.items() if ln not in listed],
         "hub_node_methods": [l for _, l in labels if l.startswith(("Hub.", "Node."))][:30]}
    cm[b] = r
    log(f"codemap b={b}: len={r['len']} syms={total} exact={exact} plan.md={r['plan_md']} Hub={r['class_Hub']} "
        f"Node={r['class_Node']} cli main={r['cli_main']} cmd_={r['cli_cmd']} stop%={r['stop_share_pct']} "
        f"INFO h2 {len(listed)}/{len(H2)} docs={r['modules_with_doc']} maxdoc={r['max_doc_len']}")
times = []
for _ in range(10):
    t0 = time.perf_counter()
    codemap.build(repo, 6000)
    times.append((time.perf_counter() - t0) * 1000)
times.sort()
lat = {"median_ms": round(statistics.median(times), 1), "p95_ms": round(times[min(9, int(round(0.95 * 9)))], 1),
       "max_ms": round(times[-1], 1), "all_ms": [round(t, 1) for t in times]}
log(f"codemap latency at 6000 (10 builds): {lat}")
res["codemap"] = {"budgets": cm, "latency_6000": lat}

# ------------------------------------------------------------------------------------------- (2) seed replay
log("== (2) seed replay")
t0 = time.perf_counter()
p = sh([sys.executable, "-m", "hamstercule.seed", "replay", "--repo", str(IN / "repo.bundle"), "--board",
        str(IN / "board"), "--out", str(OUT / "replay.json")], cwd=repo)
log(p.stdout[-2000:], p.stderr[-2000:], f"replay exit {p.returncode} in {time.perf_counter() - t0:.0f}s")
seed_res = {"exit": p.returncode}
if p.returncode == 0:
    rep = json.loads((OUT / "replay.json").read_text())
    old = json.loads((IN / "t066_replay.json").read_text())
    rows = rep["tasks"]
    num = lambda tid: int(re.sub(r"\D", "", tid))
    mean = lambda rs, k: round(sum(r["fused"][k] for r in rs) / len(rs), 3) if rs else None
    sl = [r for r in rows if num(r["id"]) <= 60]
    oldby = {r["id"]: r for r in old["tasks"]}
    regress, gains, changes = [], [], []
    for r in rows:
        o = oldby.get(r["id"])
        if not o:
            continue
        if o["fused"]["hit@5"] == 1 and r["fused"]["hit@5"] == 0:
            regress.append(r["id"])
        if o["fused"]["hit@5"] == 0 and r["fused"]["hit@5"] == 1:
            gains.append(r["id"])
        if o["fused"]["R@5"] != r["fused"]["R@5"]:
            changes.append({"id": r["id"], "old_R@5": o["fused"]["R@5"], "new_R@5": r["fused"]["R@5"],
                            "gold": r["gold"], "old_top5": o["top5"], "new_top5": r["top5"]})
    by = {r["id"]: r for r in rows}
    seed_res.update({
        "n": rep["n"], "fused": rep["fused"], "named": rep["named"], "max_text_bytes": rep["max_text_bytes"],
        "slice_le_T060": {"n": len(sl), **{k: mean(sl, k) for k in ("R@5", "hit@5", "P@5", "MRR")}},
        "slice_ids_new": sorted(r["id"] for r in sl), "slice_ids_T066": sorted(oldby),
        "slice_same_tasks": sorted(r["id"] for r in sl) == sorted(oldby),
        "T066_on_same_ids": {"n": old["n"], **old["fused"]},
        "after_T060": {"n": len(rows) - len(sl), **{k: mean([r for r in rows if num(r["id"]) > 60], k)
                                                     for k in ("R@5", "hit@5", "MRR")}},
        "T061": by.get("T061", {}).get("fused"), "T049": by.get("T049", {}).get("fused"),
        "T061_top5": by.get("T061", {}).get("top5"), "T049_top5": by.get("T049", {}).get("top5"),
        "hit_regressions_vs_T066": regress, "hit_gains_vs_T066": gains, "r5_changes_vs_T066": changes,
        "misses_hit0": [{"id": r["id"], "gold": r["gold"], "top5": r["top5"]} for r in rows if r["fused"]["hit@5"] == 0],
    })
    log(json.dumps({k: v for k, v in seed_res.items() if k not in ("r5_changes_vs_T066", "slice_ids_new",
                                                                   "slice_ids_T066")}, indent=1))
res["seed"] = seed_res

# ------------------------------------------------------------------------------------------- (3) suite
log("== (3) python3 tests/run.py -j 16")
t0 = time.perf_counter()
p = sh([sys.executable, "tests/run.py", "-j", "16"], cwd=repo, timeout=2400)
(OUT / "suite.log").write_text(p.stdout + "\n--- stderr ---\n" + p.stderr)
tail = (p.stdout + p.stderr).strip().splitlines()[-6:]
log("\n".join(tail), f"\nsuite exit {p.returncode} in {time.perf_counter() - t0:.0f}s")
res["suite"] = {"exit": p.returncode, "tail": tail}

# ------------------------------------------------------------------------------------------- (4) live arms
log("== (4) task_open arms after the A/B commit")
ev = [json.loads(l) for l in (IN / "events.jsonl").read_text().splitlines() if l.strip()]
landed_t = next((e["t"] for e in ev if e.get("event") in ("landed", "task_landed", "merged", "task_completed")
                 and str(e.get("task", "")).startswith("T089")), None)
landed_any = [(e["t"], e["event"]) for e in ev if str(e.get("task", "")).startswith("T089")]
opens = [e for e in ev if e.get("event") == "task_open" and landed_t and e["t"] >= landed_t]
do_opens = [e for e in opens if str(e.get("task", "")).endswith(".do") and "arms" in e]
cells = Counter((e["arms"].get("seed"), e["arms"].get("map")) for e in do_opens)
parity = []
for e in do_opens:
    n = int(re.sub(r"\D", "", e["task"].split(".")[0]))
    want = {"seed": not (n & 1), "map": not ((n >> 1) & 1)}
    parity.append({"task": e["task"], "arms": e["arms"], "expected": want, "ok": e["arms"] == want})
res["live"] = {"T089_events": landed_any[-8:], "landed_t": landed_t, "events_last_t": ev[-1]["t"],
               "task_open_after": [{k: e.get(k) for k in ("t", "task", "cap", "arms")} for e in opens],
               "do_task_open_with_arms": len(do_opens), "cells": {f"seed={s},map={m}": c for (s, m), c in cells.items()},
               "parity": parity}
log(json.dumps(res["live"], indent=1))

(OUT / "results_full.json").write_text(json.dumps(res, indent=1, default=str))
shutil.rmtree(tmp, ignore_errors=True)
log("== done")
