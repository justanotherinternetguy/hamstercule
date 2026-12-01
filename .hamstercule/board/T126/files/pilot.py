#!/usr/bin/env python3
"""T126 pilot: does choosing the evidence pack's functions differently (same-file neighbours, co-change, history)
reach more of what tasks changed, at the same 4500/6000-byte budget and the same ladder? Pure stdlib.

Run from the job root with PYTHONPATH=$PWD (K114): `hamstercule.seed` is the worktree's (seed.py unchanged since
85058f3). Inputs (K039): files/_in/repo.bundle (HEAD 1667ea0), files/_in/board/ (Tnnn.json + Tnnn/report.md),
files/_in/t099_units.jsonl (T099's 37 pre-edit read units, copied from T117/files/_in).

Discipline: candidates are scored ONLY on the development set, tasks landed at or before 85058f3 (T113's commit).
Tasks landed after 85058f3 are the evaluation set; on them this script computes ONLY today's pack (the frozen
baseline), never a candidate, and writes nothing about where its misses lie.
"""
import json
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

import ast

ROOT = Path.cwd()
F = Path(__file__).resolve().parent
IN, OUT = F / "_in", F / "out"
BOARD = IN / "board"
DEV_END = "85058f3"
BUDGETS = (4500, 6000)
CAP = 80
T0 = time.time()
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT))
from hamstercule import seed as S  # noqa: E402


def log(*a):
    print(f"[{time.time() - T0:6.1f}s]", *a, flush=True)


def git(repo, *a):
    return subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True).stdout


def num(tid):
    return int(re.sub(r"\D", "", tid) or 0)


tmp = Path(tempfile.mkdtemp(prefix="t126_"))
repo = tmp / "r"
subprocess.run(["git", "clone", "-q", str(IN / "repo.bundle"), str(repo)], check=True)
HEAD = git(repo, "rev-parse", "HEAD").strip()
DEV_END_FULL = git(repo, "rev-parse", DEV_END).strip()
log("clone", HEAD)

tasks = S.landed_tasks(repo, BOARD)
pos = {t["sha"]: i for i, t in enumerate(tasks)}
dev_cut = pos[DEV_END_FULL]
for i, t in enumerate(tasks):
    t["split"] = "dev" if i <= dev_cut else "eval"
log("tasks", len(tasks), "dev", dev_cut + 1, "eval", len(tasks) - dev_cut - 1)

# --------------------------------------------------------------------------- per-commit changed functions


def funcs_of(syms):
    """[(q, line, end)] of real symbols (defs and classes) of one file."""
    return [(s["q"], s["line"], s["end"]) for s in syms if not s["q"].startswith("<")]


def innermost(fs, x):
    best = None
    for q, lo, hi in fs:
        if lo <= x <= hi and (best is None or hi - lo < best[2] - best[1]):
            best = (q, lo, hi)
    return best


def changed_funcs(repo, parent, sha, files):
    """{(path, q)} of the innermost symbols holding a changed (old-side) line of the commit; module-level lines give
    (path, "<module>")."""
    out = set()
    for p, hs in S._hunks(repo, parent, sha).items():
        fs = funcs_of(files.get(p) or [])
        if p not in files:
            continue
        for a, n in hs:
            xs = range(a, a + n) if n else (a, a + 1)
            for x in list(xs)[:400]:
                s = innermost(fs, x)
                out.add((p, s[0] if s else "<module>"))
    return out


commits = git(repo, "rev-list", "--reverse", "--no-merges", "--first-parent", "HEAD").split()
allc = git(repo, "rev-list", "--reverse", "--no-merges", "HEAD").split()
CH = {}                     # sha -> {(path, q)}
FILES_CH = {}               # sha -> {path}
for c in allc:
    ps = git(repo, "rev-list", "--parents", "-n", "1", c).split()[1:]
    if len(ps) != 1:
        continue
    files = S.index(repo, ps[0])
    CH[c] = changed_funcs(repo, ps[0], c, files)
    FILES_CH[c] = {p for p, _ in CH[c]}
log("commit map", len(CH))


def history(parent):
    """Commits known before a task: the non-merge ancestors of its parent, oldest first."""
    return [c for c in git(repo, "rev-list", "--reverse", "--no-merges", parent).split() if c in CH]


# --------------------------------------------------------------------------- candidate lists


def calls_in(text, lo, hi):
    try:
        node = ast.parse("\n".join(text[lo - 1:hi]).replace("\t", "    "))
    except SyntaxError:
        import textwrap
        try:
            node = ast.parse(textwrap.dedent("\n".join(text[lo - 1:hi])))
        except SyntaxError:
            return set()
    out = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Call):
            f = n.func
            out.add(f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None)
    out.discard(None)
    return out


def short_funcs(files, L, path):
    """[(q, line, end)] of defs of at most CAP lines in a seeded file, in file order."""
    return [(q, lo, hi) for q, lo, hi in sorted(funcs_of(files.get(path) or []), key=lambda x: x[1])
            if S._is_func(L.get(path, []), lo) and hi - lo + 1 <= CAP]


def item(files, path, q):
    for s in files.get(path) or []:
        if s["q"] == q:
            return [path, q, s["line"], s["end"]]
    return None


def anchors_of(order, named, L, k):
    """The named symbols, then the first k functions of the BM25 order."""
    out = [x for x in named]
    rest = [x for x in order[len(named):] if S._is_func(L.get(x[0], []), x[2])]
    return out + rest[:k]


def cand_line(files, L, anchors):
    """Same-file line neighbours: the def just before and just after each anchor among its file's short defs at the
    same nesting (same prefix)."""
    out = []
    for p, q, lo, hi in anchors:
        pre = q.rsplit(".", 1)[0] + "." if "." in q else ""
        sib = [x for x in short_funcs(files, L, p)
               if (x[0].rsplit(".", 1)[0] + "." if "." in x[0] else "") == pre]
        idx = next((i for i, x in enumerate(sib) if x[0] == q), None)
        if idx is None:
            # anchor is long or a class: its nearest short defs by line
            sib2 = sorted(short_funcs(files, L, p), key=lambda x: min(abs(x[1] - hi), abs(x[2] - lo)))
            out += [[p, *x] for x in sib2[:2]]
            continue
        for j in (idx + 1, idx - 1):
            if 0 <= j < len(sib):
                out.append([p, *sib[j]])
    return out


def cand_call(files, L, anchors):
    """Same-file call neighbours (RepoNav): short defs of the anchor's file it calls, then those that call it."""
    out = []
    for p, q, lo, hi in anchors:
        sf = short_funcs(files, L, p)
        callees = calls_in(L.get(p, []), lo, hi)
        last = q.split(".")[-1]
        a = [[p, *x] for x in sf if x[0].split(".")[-1] in callees and x[0] != q]
        b = [[p, *x] for x in sf if x[0] != q and last in calls_in(L.get(p, []), x[1], x[2])]
        out += a + b
    return out


def cand_cochange(files, L, anchors, chosen, hist, maxsize=40):
    """Function co-change (ROSE-style rules, support >= 1): short defs of the seeded files ordered by summed
    confidence n(a,b)/n(a) over the anchors; commits that changed more than `maxsize` symbols are skipped."""
    keys = {(p, q) for p, q, *_ in anchors}
    na, nab = Counter(), Counter()
    for c in hist:
        s = CH[c]
        if len(s) > maxsize:
            continue
        hit = keys & s
        for a in hit:
            na[a] += 1
            for b in s:
                if b != a:
                    nab[(a, b)] += 1
    score = defaultdict(float)
    for (a, b), n in nab.items():
        score[b] += n / na[a]
    out = []
    for (p, q), sc in sorted(score.items(), key=lambda x: -x[1]):
        if p in chosen:
            it = item(files, p, q)
            if it and S._is_func(L.get(p, []), it[2]) and it[3] - it[2] + 1 <= CAP:
                out.append(it)
    return out


def cand_filecochange(files, L, named_files, chosen, hist, maxsize=40):
    """Short defs of the seeded files ordered by how often they changed in commits that also changed a file the task
    names (or, when it names none, the top seeded file)."""
    keys = set(named_files) or set(chosen[:1])
    sc = Counter()
    for c in hist:
        s = CH[c]
        if len(s) > maxsize or not (FILES_CH[c] & keys):
            continue
        for b in s:
            sc[b] += 1
    out = []
    for (p, q), n in sc.most_common():
        if p in chosen:
            it = item(files, p, q)
            if it and S._is_func(L.get(p, []), it[2]) and it[3] - it[2] + 1 <= CAP:
                out.append(it)
    return out


def cand_hot(files, L, chosen, hist, half=40):
    """Churn: short defs of the seeded files by recency-weighted change count (weight halves every `half` commits)."""
    sc = defaultdict(float)
    n = len(hist)
    for i, c in enumerate(hist):
        w = 0.5 ** ((n - 1 - i) / half)
        for b in CH[c]:
            sc[b] += w
    out = []
    for (p, q), v in sorted(sc.items(), key=lambda x: -x[1]):
        if p in chosen:
            it = item(files, p, q)
            if it and S._is_func(L.get(p, []), it[2]) and it[3] - it[2] + 1 <= CAP:
                out.append(it)
    return out


def cand_simtask(files, L, t, earlier, chosen):
    """Functions the most similar earlier tasks changed (rank()'s history list, at function level)."""
    if not earlier:
        return []
    q = S.words(f"{t['title']}\n{t['title']}\n{t['body']}")
    hs = S.BM25([S.words(f"{e['title']} {e['title']} {e.get('body') or ''}") for e in earlier]).scores(q)
    agg = defaultdict(float)
    for i in sorted(range(len(earlier)), key=lambda i: -hs[i])[:5]:
        if hs[i] <= 0:
            continue
        for b in CH.get(earlier[i]["sha"], ()):
            agg[b] += hs[i]
    out = []
    for (p, qq), v in sorted(agg.items(), key=lambda x: -x[1]):
        if p in chosen:
            it = item(files, p, qq)
            if it and S._is_func(L.get(p, []), it[2]) and it[3] - it[2] + 1 <= CAP:
                out.append(it)
    return out


def dedup(xs):
    seen, out = set(), []
    for x in xs:
        k = (x[0], x[1])
        if k not in seen:
            seen.add(k)
            out.append(x)
    return out


def insert_after(order, named, L, k, cands, maxc=6):
    """named + first k BM25 functions (and whatever non-functions sit among them) + up to maxc candidates + rest."""
    head = list(order[:len(named)])
    rest = list(order[len(named):])
    taken, j = 0, 0
    while j < len(rest) and taken < k:
        if S._is_func(L.get(rest[j][0], []), rest[j][2]):
            taken += 1
        j += 1
    head += rest[:j]
    have = {(x[0], x[1]) for x in head}
    add = [c for c in dedup(cands) if (c[0], c[1]) not in have][:maxc]
    have |= {(x[0], x[1]) for x in add}
    return head + add + [x for x in rest[j:] if (x[0], x[1]) not in have]


def fuse(order, named, cands, w=1.0, kk=10):
    """named first, then RRF of the BM25 rest and the candidate list."""
    rest = list(order[len(named):])
    key = lambda x: (x[0], x[1])  # noqa: E731
    sc, byk = defaultdict(float), {}
    for r, x in enumerate(rest):
        sc[key(x)] += 1 / (kk + r + 1)
        byk.setdefault(key(x), x)
    for r, x in enumerate(dedup(cands)):
        sc[key(x)] += w / (kk + r + 1)
        byk.setdefault(key(x), x)
    have = {key(x) for x in named}
    return list(named) + [byk[k_] for k_, _ in sorted(sc.items(), key=lambda z: -z[1]) if k_ not in have]


# --------------------------------------------------------------------------- scoring

units = [json.loads(x) for x in (IN / "t099_units.jsonl").read_text().splitlines() if x.strip()]
reads = defaultdict(list)
for u in units:
    if u.get("cls") == "code" and u.get("kind") == "read":
        p, _, ab = u["what"].rpartition(":")
        a, b = map(int, ab.split("-"))
        reads[u["task"]].append((p, a, b))


def score(ctx, order, B):
    entries = S.pack(order, ctx["texts"], B, files=ctx["files"], tests=ctx["tests"])
    nb = len(S.pack_text({"head": ctx["parent"], "pack": entries}).encode())
    shown = defaultdict(list)
    for e in entries:
        if e["line"] > 0:
            shown[e["path"]].append((e["line"], e.get("shown_end", e["end"])))
    allh = ctx["allh"]
    cov = sum(S._hunk_in(shown.get(p, []), a, n) for p, a, n in allh)
    fo = [x for x in order if S._is_func(ctx["L"].get(x[0], []), x[2])]

    def hit(k):
        return any(p == x[0] and S._overlaps(x[2], x[3], a, n) for x in fo[:k] for p, a, n in allh)
    ans = hitr = nr = 0
    for p, a, b in reads.get(ctx["id"], []):
        k = sum(any(lo <= x <= hi for lo, hi in shown.get(p, [])) for x in range(a, b + 1))
        nr += 1
        ans += k * 2 >= (b - a + 1)
        hitr += k > 0
    return {"bytes": nb, "hunks": len(allh), "cov": cov, "h1": hit(1), "h3": hit(3), "reads": nr, "ans": ans,
            "rhit": hitr, "body": sum(e["mode"] == "body" for e in entries),
            "sig": sum(e["mode"] == "signature" for e in entries)}


ctxs = []
earlier_all = []
for i, t in enumerate(tasks):
    files = S.index(repo, t["parent"])
    gold = [p for p in t["changed"] if p in files]
    sd = S.rank(t["title"], t["body"], files, tasks[:i])
    chosen = [f["path"] for f in sd["files"]]
    texts = S._read_texts(repo, t["parent"], chosen)
    tests = S._missing_tests(files, chosen, repo=repo, head=t["parent"], files_text=texts)
    hk = {p: v for p, v in S._hunks(repo, t["parent"], t["sha"]).items() if p in files}
    allh = [(p, a, n) for p, v in hk.items() for a, n in v]
    L = {p: S._lines(x) for p, x in texts.items()}
    text = f"{t['title']}\n{t['title']}\n{t['body']}"
    named = S._named_first(text, chosen, files)
    named_files, _ = S._named_priority(t["title"], t["body"], files)
    ctxs.append({"id": t["id"], "split": t["split"], "parent": t["parent"], "sha": t["sha"], "files": files,
                 "chosen": chosen, "texts": texts, "tests": tests, "allh": allh, "L": L, "order": sd["order"],
                 "named": named, "named_files": [f for f in named_files if f in chosen], "gold": bool(gold),
                 "t": t, "earlier": tasks[:i]})
log("contexts", len(ctxs))

# --------------------------------------------------------------------------- baseline on both splits

R = {"head": HEAD, "dev_end": DEV_END_FULL, "budgets": BUDGETS,
     "eval_ids": [c["id"] for c in ctxs if c["split"] == "eval"],
     "dev_ids": [c["id"] for c in ctxs if c["split"] == "dev"]}


def agg(rows):
    rows = [r for r in rows if r["hunks"] > 0]
    n = len(rows)
    H, C = sum(r["hunks"] for r in rows), sum(r["cov"] for r in rows)
    return {"n": n, "hunks": H, "cov": C, "pooled": round(C / H, 3) if H else None,
            "mean_task": round(sum(r["cov"] / r["hunks"] for r in rows) / n, 3) if n else None,
            "h1": sum(r["h1"] for r in rows), "h3": sum(r["h3"] for r in rows),
            "mean_bytes": round(sum(r["bytes"] for r in rows) / n) if n else None,
            "max_bytes": max((r["bytes"] for r in rows), default=0)}


def slices(rows):
    out = {}
    for name, keep in (("dev_all", lambda c: c["split"] == "dev"),
                       ("dev_gt72", lambda c: c["split"] == "dev" and num(c["id"]) > 72),
                       ("dev_post89", lambda c: c["split"] == "dev" and num(c["id"]) > 89)):
        out[name] = agg([r for c, r in rows if keep(c)])
    rr = [r for c, r in rows if c["split"] == "dev"]
    out["reads"] = {"n": sum(r["reads"] for r in rr), "answered": sum(r["ans"] for r in rr),
                    "touched": sum(r["rhit"] for r in rr)}
    return out


base = {}
for B in BUDGETS:
    rows = [(c, score(c, c["order"], B)) for c in ctxs]
    base[B] = slices(rows)
    ev = [(c, r) for c, r in rows if c["split"] == "eval"]
    base[B]["EVAL_frozen_baseline"] = agg([r for c, r in ev])
    base[B]["EVAL_rows"] = [{"id": c["id"], "hunks": r["hunks"], "cov": r["cov"], "bytes": r["bytes"],
                             "h1": r["h1"], "h3": r["h3"]} for c, r in ev]
R["baseline"] = base
log("baseline", json.dumps({B: {k: v for k, v in base[B].items() if k != "EVAL_rows"} for B in BUDGETS}))

# from here on: development tasks only
dev = [c for c in ctxs if c["split"] == "dev"]

# --------------------------------------------------------------------------- diagnostic: which signal reaches the misses


def lists(c, k=1):
    L, files = c["L"], c["files"]
    anchors = anchors_of(c["order"], c["named"], L, k)
    hist = history(c["parent"])
    return {
        "line": cand_line(files, L, anchors),
        "call": cand_call(files, L, anchors),
        "cochange": cand_cochange(files, L, anchors, c["chosen"], hist),
        "filecochange": cand_filecochange(files, L, c["named_files"], c["chosen"], hist),
        "hot": cand_hot(files, L, c["chosen"], hist),
        "simtask": cand_simtask(files, L, c["t"], c["earlier"], c["chosen"]),
    }


diag = {"targets": 0, "tasks_with_targets": 0, "reach_any": Counter(), "reach_top6": Counter(),
        "proposed_mean": Counter(), "proposed_hit_top6": Counter(), "by_split": {}}
DL = {}
for c in dev:
    DL[c["id"]] = ls_ = lists(c)
    entries = S.pack(c["order"], c["texts"], 6000, files=c["files"], tests=c["tests"])
    shown = defaultdict(list)
    for e in entries:
        if e["line"] > 0:
            shown[e["path"]].append((e["line"], e.get("shown_end", e["end"])))
    targets = set()
    for p, a, n in c["allh"]:
        if p not in c["chosen"] or S._hunk_in(shown.get(p, []), a, n):
            continue
        sf = short_funcs(c["files"], c["L"], p)
        s = innermost([(q, lo, hi) for q, lo, hi in funcs_of(c["files"].get(p) or [])], a if n == 0 else a)
        if s and any(s[0] == x[0] for x in sf) and not any(lo <= s[1] <= hi for lo, hi in shown.get(p, [])):
            targets.add((p, s[0]))
    diag["targets"] += len(targets)
    diag["tasks_with_targets"] += bool(targets)
    for name, cl in ls_.items():
        keys = [(x[0], x[1]) for x in dedup(cl)]
        diag["proposed_mean"][name] += len(keys)
        diag["reach_any"][name] += len(targets & set(keys))
        diag["reach_top6"][name] += len(targets & set(keys[:6]))
        diag["proposed_hit_top6"][name] += sum(k_ in targets for k_ in keys[:6])
diag["proposed_mean"] = {k: round(v / len(dev), 1) for k, v in diag["proposed_mean"].items()}
for k in ("reach_any", "reach_top6", "proposed_hit_top6"):
    diag[k] = dict(diag[k])
R["diag_dev_6000"] = diag
log("diag", json.dumps(diag))

# --------------------------------------------------------------------------- variants, dev only

variants = {}


def run_variant(name, make):
    out = {}
    for B in BUDGETS:
        rows = [(c, score(c, make(c), B)) for c in dev]
        out[B] = slices(rows)
        out[B]["per_task"] = [(c["id"], r["cov"], r["hunks"]) for c, r in rows if r["hunks"] > 0]
    variants[name] = out
    log(name, " | ".join(f"{B}: all {out[B]['dev_all']['pooled']} gt72 {out[B]['dev_gt72']['pooled']} "
                         f"p89 {out[B]['dev_post89']['pooled']} reads {out[B]['reads']['answered']}/"
                         f"{out[B]['reads']['n']}" for B in BUDGETS))


run_variant("base", lambda c: c["order"])
for sig in ("line", "call", "cochange", "filecochange", "hot", "simtask"):
    for k in (1, 3):
        def mk(c, sig=sig, k=k):
            ls_ = DL[c["id"]] if k == 1 else lists(c, k)
            return insert_after(c["order"], c["named"], c["L"], k, ls_[sig])
        run_variant(f"{sig}_after{k}", mk)
    run_variant(f"{sig}_rrf", lambda c, sig=sig: fuse(c["order"], c["named"], DL[c["id"]][sig]))
run_variant("line+call_after1", lambda c: insert_after(c["order"], c["named"], c["L"], 1,
                                                       DL[c["id"]]["call"] + DL[c["id"]]["line"]))
run_variant("simtask+call_after1", lambda c: insert_after(c["order"], c["named"], c["L"], 1,
                                                          DL[c["id"]]["simtask"][:3] + DL[c["id"]]["call"]))
run_variant("cochange+line_after1", lambda c: insert_after(c["order"], c["named"], c["L"], 1,
                                                           DL[c["id"]]["cochange"][:3] + DL[c["id"]]["line"]))


for half in (10, 20, 40, 80, 10**9):
    for w in (0.5, 1.0, 2.0):
        run_variant(f"hot_h{half}_w{w}_rrf", lambda c, half=half, w=w: fuse(
            c["order"], c["named"], cand_hot(c["files"], c["L"], c["chosen"], history(c["parent"]), half), w))
run_variant("hot_rrf_k20", lambda c: fuse(c["order"], c["named"], DL[c["id"]]["hot"], 1.0, 20))
run_variant("hot+simtask_rrf", lambda c: fuse(fuse(c["order"], c["named"], DL[c["id"]]["hot"]), c["named"],
                                               DL[c["id"]]["simtask"]))




def cand_short(c):
    """Short defs of the seeded files that match the task at all (in the BM25 order), shortest first."""
    fo = [x for x in c["order"][len(c["named"]):] if S._is_func(c["L"].get(x[0], []), x[2]) and x[3] - x[2] + 1 <= CAP]
    return sorted(fo, key=lambda x: (x[3] - x[2], x[0], x[2]))


def round_robin(c):
    """named, then the BM25 rest taken one per seeded file in turn (the seed's file order)."""
    rest = list(c["order"][len(c["named"]):])
    per = defaultdict(list)
    for x in rest:
        per[x[0]].append(x)
    out, files_ = [], [f for f in c["chosen"] if per.get(f)]
    while any(per[f] for f in files_):
        for f in files_:
            if per[f]:
                out.append(per[f].pop(0))
    return list(c["named"]) + out


run_variant("short_rrf", lambda c: fuse(c["order"], c["named"], cand_short(c)))
run_variant("short_rrf_w0.5", lambda c: fuse(c["order"], c["named"], cand_short(c), 0.5))
run_variant("round_robin", round_robin)

# where the missed short functions sit in today's order (dev, 6000)
pos = Counter()
samefile = Counter()
for c in dev:
    entries = S.pack(c["order"], c["texts"], 6000, files=c["files"], tests=c["tests"])
    shown = defaultdict(list)
    for e in entries:
        if e["line"] > 0:
            shown[e["path"]].append((e["line"], e.get("shown_end", e["end"])))
    fo = [(x[0], x[1]) for x in c["order"] if S._is_func(c["L"].get(x[0], []), x[2])]
    top = fo[0][0] if fo else None
    seen = set()
    for p, a, n in c["allh"]:
        if p not in c["chosen"] or S._hunk_in(shown.get(p, []), a, n):
            continue
        s_ = innermost(funcs_of(c["files"].get(p) or []), a)
        if not s_ or (p, s_[0]) in seen or not any(s_[0] == x[0] for x in short_funcs(c["files"], c["L"], p)):
            continue
        if any(lo <= s_[1] <= hi for lo, hi in shown.get(p, [])):
            continue
        seen.add((p, s_[0]))
        k_ = (p, s_[0])
        r = fo.index(k_) if k_ in fo else None
        pos["not in order (no word match)" if r is None else "rank 1-10" if r < 10 else "rank 11-30" if r < 30
            else "rank 31+"] += 1
        samefile["same file as top function" if p == top else "other seeded file"] += 1
R["diag_dev_6000_positions"] = {"bm25_rank": dict(pos), "file": dict(samefile)}
log("positions", json.dumps(R["diag_dev_6000_positions"]))


# reference: the gold ladder (the changed short functions first), the ceiling of selection at this budget
def gold_order(c):
    want = []
    for p, a, n in c["allh"]:
        if p in c["chosen"]:
            s = innermost(funcs_of(c["files"].get(p) or []), a)
            if s:
                it = item(c["files"], p, s[0])
                if it:
                    want.append(it)
    return dedup(want) + c["order"]


run_variant("REF_gold_first", gold_order)
R["variants_dev"] = variants
(OUT / "pilot.json").write_text(json.dumps(R, indent=1, default=str))
log("done")
