"""Focused second evaluation pass for Loop 2 context-v2 (T072).

Tests:
  1. Codemap: word-boundary _sanitize_line + refined ladder rungs + 100% AST line-number verification
     across budgets (2000..8000).
  2. Seed: combining Rivet-style code-mention prior + module-docstring BM25 + prose-only behavior,
     checking all 41 landed tasks, 35-task T066 slice, 6-task post-T060 holdout, per-task wins/losses,
     max_text_bytes, and latency.
"""
from __future__ import annotations

import ast
import json
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from hamstercule import codemap, seed  # noqa: E402
import proto_eval as pe  # noqa: E402

FILES = Path(__file__).resolve().parent
IN_DIR = FILES / "_in"
OUT_DIR = FILES / "out"


def sanitize_word_boundary(text, limit: int = 75) -> str:
    """Like codemap._sanitize_line, but truncates at a word boundary when possible."""
    if not text:
        return ""
    s = " ".join(str(text).split())
    s = re.sub(r"^#+\s*", "", s)
    s = codemap.MARKER.sub(r"&lt;!--\1", s)
    m = re.match(r"(.+?[.!?])(?=\s|$)", s)
    if m:
        s = m.group(1)
    if len(s) > limit:
        cut = s[:max(limit - 1, 0)]
        if " " in cut and cut.rfind(" ") >= limit // 2:
            cut = cut[:cut.rfind(" ")]
        s = cut.rstrip(" ,;:-") + "…"
    return s


def build_codemap_refined(wt: Path, budget: int, rungs: tuple[int, ...], min_sym_share: float = 0.33,
                          min_syms_floor: int = 80) -> tuple[str, dict]:
    files = codemap._tracked_files(wt)
    prod, tests = codemap._split(files)
    modules, edges = pe._parse_python_v2(wt, prod)
    rank, sym_rank = codemap._rank(modules, edges)
    order = codemap._order(modules, rank, codemap._git_churn(wt))
    per_mod = pe._symbols_v2(modules, sym_rank)
    schedule = [(f, per_mod[f][k]) for k in range(codemap.SLOTS) for f in order if k < len(per_mod[f])]
    stems = list(dict.fromkeys(Path(f).stem for f in tests))
    docs = pe._docs_v2(wt, files, max_docs=1)

    def render(n, doc_limit=75, with_tests=True, ndocs=None, keep=None):
        chosen = defaultdict(list)
        for f, sym in schedule[:n]:
            chosen[f].append(sym)
        mods = order if keep is None else order[:keep]
        out = [codemap.HEADER, ""]
        for f in mods:
            m = modules[f]
            dstr = sanitize_word_boundary(m.get("raw_doc") or m["doc"], doc_limit) if doc_limit > 0 else ""
            out.append(f"- `{f}` ({m['lines']}L)" + (f" — {dstr}" if dstr else ""))
            if chosen[f]:
                out.append("  " + ", ".join(f"{label}:{ln}" for ln, label in sorted(chosen[f])))
        if keep is not None and keep < len(order):
            out.append(f"- … and {len(order) - keep} more modules")
        if with_tests and stems:
            out += ["", "### Tests (`tests/`)", ", ".join(f"`{s}`" for s in stems)]
        out += codemap._toc_lines(docs if ndocs is None else docs[:ndocs])
        return "\n".join(out)

    def bsearch(kw):
        base = render(0, **kw)
        if len(base) > budget:
            return None
        lo, hi = 0, len(schedule)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if len(render(mid, **kw)) <= budget:
                lo = mid
            else:
                hi = mid - 1
        txt = render(lo, **kw)
        return lo, txt, len(txt) - len(base)

    # Dynamic symbol target: min(all scheduled symbols, min_syms_floor) when budget >= 4500
    target_syms = min(len(schedule), min_syms_floor)
    for dl in rungs:
        got = bsearch(dict(doc_limit=dl))
        if got is None:
            continue
        n_syms, txt, sym_chars = got
        if (n_syms >= len(schedule)
                or dl == 0
                or (sym_chars >= min_sym_share * budget and (budget < 4500 or n_syms >= target_syms))):
            return txt, {"doc_limit": dl, "n_syms": n_syms, "sym_chars": sym_chars}

    for kw in (dict(doc_limit=0, ndocs=0), dict(doc_limit=0, ndocs=0, with_tests=False)):
        got = bsearch(kw)
        if got is not None:
            return got[1], {"doc_limit": 0, **kw}
    kw = dict(doc_limit=0, ndocs=0, with_tests=False)
    lo, hi = 0, len(order)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if len(render(0, keep=mid, **kw)) <= budget:
            lo = mid
        else:
            hi = mid - 1
    return render(0, keep=lo, **kw), {"doc_limit": 0, "keep": lo}


def verify_ast_accuracy(repo: Path, txt: str) -> dict:
    """Verify every rendered symbol:line against actual AST of the file."""
    lines = txt.splitlines()
    cur_mod = None
    checked = exact = 0
    bad = []
    stop_hits = 0
    for line in lines:
        if line.startswith("- `"):
            cur_mod = line.split("`")[1]
        elif line.startswith("  ") and cur_mod and cur_mod.endswith(".py"):
            tree = ast.parse((repo / cur_mod).read_text())
            defs = {}
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    defs[node.name] = node.lineno
                elif isinstance(node, ast.ClassDef):
                    defs[f"class {node.name}"] = node.lineno
                    for item in node.body:
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            defs[f"{node.name}.{item.name}"] = item.lineno
            for tok in line.strip().split(", "):
                label, ln = tok.rsplit(":", 1)
                ln = int(ln)
                checked += 1
                bare = label.split(".")[-1].removeprefix("class ")
                if bare in codemap.STOP:
                    stop_hits += 1
                if defs.get(label) == ln:
                    exact += 1
                else:
                    bad.append((cur_mod, label, ln, defs.get(label)))
    return {"checked": checked, "exact": exact, "stop_hits": stop_hits, "bad": bad}


def run_seed_ablation(repo: Path, board_dir: Path) -> dict:
    tasks = seed.landed_tasks(repo, board_dir)
    # Build per-parent caches
    pcache = {}
    for t in tasks:
        p = t["parent"]
        if p in pcache:
            continue
        files = seed.index(repo, p)
        paths = list(files)
        file_bm = seed.BM25([[w for s in files[path] for w in s["terms"]] for path in paths])
        # Module docstring / <module> terms are ALREADY inside files[path] as the `<module>` / `<top>` / `<file>` symbol!
        # Check! In seed.py:126-130, `<module>` has `words(path)*3 + words(mod_doc)*2 + module-level constants`!
        # That means module-docstring BM25 needs ZERO extra AST parsing or blob reads!
        mod_docs = []
        for path in paths:
            ms = [s["terms"] for s in files[path] if s["q"] in ("<module>", "<top>", "<file>")]
            mod_docs.append(ms[0] if ms else seed.words(path))
        mod_bm = seed.BM25(mod_docs)
        pcache[p] = (files, paths, file_bm, mod_bm)

    configs = [
        "V0_current",
        "A_pin2",
        "B_prior_only",
        "C_prior_plus_moddoc_0.5",
        "D_prior_plus_moddoc_0.75",
        "E_prior_plus_moddoc_1.0",
        "F_prior_plus_prose_boost",      # when named==[], boost hist(1.5) + moddoc(0.75)
        "G_pin2_plus_moddoc_0.5",
        "H_pin2_plus_prose_boost",
        "I_prior_hist_gated",            # prior + moddoc(0.5) + hist only when top hist score >= 2.0 or prose
    ]
    per = {c: [] for c in configs}
    t_rank_ms = []
    max_bytes = 0

    for i, t in enumerate(tasks):
        files, paths, file_bm, mod_bm = pcache[t["parent"]]
        gold = [p for p in t["changed"] if p in files]
        if not gold:
            continue
        title, body = t["title"], t["body"]
        text = f"{title}\n{title}\n{body}"
        q = seed.words(text)

        t0 = time.perf_counter()
        fs = file_bm.scores(q)
        by_file = [paths[j] for j in sorted(range(len(paths)), key=lambda j: -fs[j]) if fs[j] > 0]
        ms = mod_bm.scores(q)
        by_mod = [paths[j] for j in sorted(range(len(paths)), key=lambda j: -ms[j]) if ms[j] > 0]

        t_hits, named_first, named_prio, sym_only, mentioned = pe.named_with_priority(title, body, files)
        t_set = set(t_hits)

        earlier = tasks[:i]
        hist, top_hs = [], 0.0
        if earlier:
            hs = seed.BM25([seed.words(f"{e['title']} {e['title']} {e.get('body') or ''}") for e in earlier]).scores(q)
            agg = defaultdict(float)
            for j in sorted(range(len(earlier)), key=lambda j: -hs[j])[:5]:
                if hs[j] <= 0:
                    continue
                top_hs = max(top_hs, hs[j])
                for f in dict.fromkeys(earlier[j].get("changed") or []):
                    if f in files:
                        agg[f] += hs[j]
            hist = [f for f, _ in sorted(agg.items(), key=lambda x: -x[1])]

        def rrf_map(*rankings, weights):
            s = defaultdict(float)
            for r, w in zip(rankings, weights):
                for rk, f in enumerate(r):
                    s[f] += w / (seed.K + rk + 1)
            return s

        def add_prior(s):
            for rk, f in enumerate(named_prio):
                s[f] += (0.25 if f in t_set else 0.14) / (1.0 + 0.5 * rk)
            return [f for f, _ in sorted(s.items(), key=lambda x: -x[1])]

        def pin(pinned, rest):
            out, seen = [], set()
            for f in list(pinned) + list(rest):
                if f not in seen:
                    seen.add(f)
                    out.append(f)
            return out

        r_v0 = seed.rrf(mentioned, by_file, hist, weights=seed.WEIGHTS)
        r_a = pin(named_first[:2], r_v0)
        r_b = add_prior(rrf_map(mentioned, by_file, hist, weights=[2.0, 1.0, 1.0]))
        r_c = add_prior(rrf_map(mentioned, by_file, hist, by_mod, weights=[2.0, 1.0, 1.0, 0.5]))
        r_d = add_prior(rrf_map(mentioned, by_file, hist, by_mod, weights=[2.0, 1.0, 1.0, 0.75]))
        r_e = add_prior(rrf_map(mentioned, by_file, hist, by_mod, weights=[2.0, 1.0, 1.0, 1.0]))
        # F: prose-only boost (no path mentions): weight hist 1.5 and mod_doc 0.75
        if not named_first:
            r_f = add_prior(rrf_map(mentioned, by_file, hist, by_mod, weights=[2.0, 1.0, 1.5, 0.75]))
            r_h = seed.rrf(mentioned, by_file, hist, by_mod, weights=[2.0, 1.0, 1.5, 0.75])
        else:
            r_f = r_c
            r_h = pin(named_first[:2], seed.rrf(mentioned, by_file, hist, by_mod, weights=[2.0, 1.0, 1.0, 0.5]))
        r_g = pin(named_first[:2], seed.rrf(mentioned, by_file, hist, by_mod, weights=[2.0, 1.0, 1.0, 0.5]))
        # I: hist weight scales slightly down when not prose and top_hs is weak
        hw = 1.5 if not named_first else (1.0 if top_hs >= 5.0 else 0.75)
        r_i = add_prior(rrf_map(mentioned, by_file, hist, by_mod, weights=[2.0, 1.0, hw, 0.5]))

        t_rank_ms.append((time.perf_counter() - t0) * 1000)

        # Check text cap for C
        s_obj = seed.rank(title, body, files, earlier)
        s_obj["head"] = t["parent"]
        max_bytes = max(max_bytes, len(seed.text(s_obj).encode()))

        for name, rlist in [
            ("V0_current", r_v0), ("A_pin2", r_a), ("B_prior_only", r_b),
            ("C_prior_plus_moddoc_0.5", r_c), ("D_prior_plus_moddoc_0.75", r_d),
            ("E_prior_plus_moddoc_1.0", r_e), ("F_prior_plus_prose_boost", r_f),
            ("G_pin2_plus_moddoc_0.5", r_g), ("H_pin2_plus_prose_boost", r_h),
            ("I_prior_hist_gated", r_i),
        ]:
            per[name].append({"id": t["id"], "prose": not named_first, "m": seed.metrics(rlist, gold), "top5": rlist[:5]})

    ids = [r["id"] for r in per["V0_current"]]
    t060_idx = ids.index("T060") + 1

    def agg(rows):
        keys = ("R@5", "hit@5", "P@5", "MRR")
        return {"n": len(rows), **{k: seed._mean([r["m"] for r in rows], k) for k in keys}}

    out = {"max_text_bytes": max_bytes, "median_rank_ms": round(statistics.median(t_rank_ms), 2), "summary": {}, "diffs": {}}
    for c in configs:
        rows = per[c]
        prose = [r for r in rows if r["prose"]]
        wins, losses, changed_tasks = 0, 0, []
        for r, r0 in zip(rows, per["V0_current"]):
            d = r["m"]["R@5"] - r0["m"]["R@5"]
            if abs(d) > 1e-9:
                changed_tasks.append((r["id"], round(r0["m"]["R@5"], 3), round(r["m"]["R@5"], 3)))
            if d > 1e-9:
                wins += 1
            elif d < -1e-9:
                losses += 1
        out["summary"][c] = {
            "all": agg(rows),
            "t066_35": agg(rows[:t060_idx]),
            "post6": agg(rows[t060_idx:]),
            "prose_only": agg(prose),
            "W": wins, "L": losses,
            "t015_t049_t061": {tid: round(next(r["m"]["R@5"] for r in rows if r["id"] == tid), 3)
                               for tid in ("T015", "T049", "T061")},
        }
        out["diffs"][c] = changed_tasks
    return out


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="ctx_v2_p2_"))
    try:
        repo = tmp / "repo"
        subprocess.run(["git", "clone", "-q", str(IN_DIR / "repo.bundle"), str(repo)], check=True)

        print("=== CODEMAP REFINED LADDER COMPARISON ===")
        cm_out = {}
        for name, rungs in [
            ("rungs_60_42_0", (60, 42, 0)),
            ("rungs_60_42_28_0", (60, 42, 28, 0)),
            ("rungs_70_45_30_0", (70, 45, 30, 0)),
        ]:
            cm_out[name] = {}
            parts = []
            for b in (3000, 4000, 4500, 5000, 5500, 6000, 8000):
                txt, meta = build_codemap_refined(repo, b, rungs)
                st = pe.analyze_codemap_text(txt)
                acc = verify_ast_accuracy(repo, txt)
                st["meta"] = meta
                st["ast_acc"] = acc
                cm_out[name][str(b)] = st
                if b in (3000, 5000, 6000):
                    parts.append(f"b={b}: {st['chars']}ch/{st['lines']}L/{st['symbols']}sym(dl={meta['doc_limit']},acc={acc['exact']}/{acc['checked']},stop={acc['stop_hits']})")
                if name == "rungs_60_42_0" and b in (5000, 6000):
                    (OUT_DIR / f"codemap_refined_{b}.md").write_text(txt)
                if name == "rungs_70_45_30_0" and b in (5000, 6000):
                    (OUT_DIR / f"codemap_r704530_{b}.md").write_text(txt)
            print(f"  {name:18s} | " + " | ".join(parts))

        print("\n=== SEED ABLATION (ZERO EXTRA AST PASSES: REUSING <module> TERMS) ===")
        s_out = run_seed_ablation(repo, IN_DIR / "board")
        for c, s in s_out["summary"].items():
            a, t35, p6, pr = s["all"], s["t066_35"], s["post6"], s["prose_only"]
            print(f"  {c:26s} | all({a['n']}): R@5={a['R@5']:.3f} hit={a['hit@5']:.3f} MRR={a['MRR']:.3f} "
                  f"| t066: {t35['R@5']:.3f} | post6: {p6['R@5']:.3f} | prose({pr['n']}): {pr['R@5']:.3f} "
                  f"| W/L={s['W']}/{s['L']} | 15/49/61={s['t015_t049_t061']}")
        print("\n=== PER-TASK DIFFS VS V0 ===")
        for c in ("A_pin2", "B_prior_only", "C_prior_plus_moddoc_0.5", "F_prior_plus_prose_boost", "I_prior_hist_gated"):
            print(f"  {c}: {s_out['diffs'][c]}")

        (OUT_DIR / "results_pass2.json").write_text(json.dumps({"codemap": cm_out, "seed": s_out}, indent=2))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
