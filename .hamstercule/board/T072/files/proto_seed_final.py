"""Final verification of the parameter-light seed.py candidates (no magic thresholds)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from hamstercule import seed  # noqa: E402
import proto_eval as pe  # noqa: E402

FILES = Path(__file__).resolve().parent
IN_DIR = FILES / "_in"
OUT_DIR = FILES / "out"


def main():
    tmp = Path(tempfile.mkdtemp(prefix="ctx_v2_p3_"))
    try:
        repo = tmp / "repo"
        subprocess.run(["git", "clone", "-q", str(IN_DIR / "repo.bundle"), str(repo)], check=True)
        tasks = seed.landed_tasks(repo, IN_DIR / "board")
        pcache = {}
        for t in tasks:
            p = t["parent"]
            if p in pcache:
                continue
            files = seed.index(repo, p)
            paths = list(files)
            file_bm = seed.BM25([[w for s in files[path] for w in s["terms"]] for path in paths])
            mod_docs = []
            for path in paths:
                ms = [s["terms"] for s in files[path] if s["q"] in ("<module>", "<top>", "<file>")]
                mod_docs.append(ms[0] if ms else seed.words(path))
            mod_bm = seed.BM25(mod_docs)
            pcache[p] = (files, paths, file_bm, mod_bm)

        cands = [
            "V0_current",
            "B_prior_only",
            "B1_prior_plus_prose_hist15",
            "B2_prior_plus_prose_hist15_mod05",
            "B3_prior_plus_prose_mod05_only",
            "P1_pin2_plus_prose_hist15",
        ]
        per = {c: [] for c in cands}

        for i, t in enumerate(tasks):
            files, paths, file_bm, mod_bm = pcache[t["parent"]]
            gold = [p for p in t["changed"] if p in files]
            if not gold:
                continue
            title, body = t["title"], t["body"]
            text = f"{title}\n{title}\n{body}"
            q = seed.words(text)
            fs = file_bm.scores(q)
            by_file = [paths[j] for j in sorted(range(len(paths)), key=lambda j: -fs[j]) if fs[j] > 0]
            ms = mod_bm.scores(q)
            by_mod = [paths[j] for j in sorted(range(len(paths)), key=lambda j: -ms[j]) if ms[j] > 0]
            t_hits, named_first, named_prio, _, mentioned = pe.named_with_priority(title, body, files)
            t_set = set(t_hits)

            earlier = tasks[:i]
            hist = []
            if earlier:
                hs = seed.BM25([seed.words(f"{e['title']} {e['title']} {e.get('body') or ''}") for e in earlier]).scores(q)
                agg = defaultdict(float)
                for j in sorted(range(len(earlier)), key=lambda j: -hs[j])[:5]:
                    if hs[j] <= 0:
                        continue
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

            prose = not named_first
            r_v0 = seed.rrf(mentioned, by_file, hist, weights=seed.WEIGHTS)
            r_b = add_prior(rrf_map(mentioned, by_file, hist, weights=[2.0, 1.0, 1.0]))
            r_b1 = add_prior(rrf_map(mentioned, by_file, hist, weights=[2.0, 1.0, 1.5 if prose else 1.0]))
            r_b2 = (add_prior(rrf_map(mentioned, by_file, hist, by_mod, weights=[2.0, 1.0, 1.5, 0.5]))
                    if prose else r_b)
            r_b3 = (add_prior(rrf_map(mentioned, by_file, hist, by_mod, weights=[2.0, 1.0, 1.0, 0.5]))
                    if prose else r_b)
            r_p1 = (seed.rrf(mentioned, by_file, hist, weights=[2.0, 1.0, 1.5])
                    if prose else pin(named_first[:2], r_v0))

            for c, rlist in [
                ("V0_current", r_v0),
                ("B_prior_only", r_b),
                ("B1_prior_plus_prose_hist15", r_b1),
                ("B2_prior_plus_prose_hist15_mod05", r_b2),
                ("B3_prior_plus_prose_mod05_only", r_b3),
                ("P1_pin2_plus_prose_hist15", r_p1),
            ]:
                per[c].append({"id": t["id"], "prose": prose, "m": seed.metrics(rlist, gold)})

        ids = [r["id"] for r in per["V0_current"]]
        t060_idx = ids.index("T060") + 1

        def agg(rows):
            keys = ("R@5", "hit@5", "P@5", "MRR")
            return {"n": len(rows), **{k: seed._mean([r["m"] for r in rows], k) for k in keys}}

        res = {}
        for c in cands:
            rows = per[c]
            pr = [r for r in rows if r["prose"]]
            diffs = []
            w = l = 0
            for r, r0 in zip(rows, per["V0_current"]):
                d = r["m"]["R@5"] - r0["m"]["R@5"]
                if abs(d) > 1e-9:
                    diffs.append((r["id"], round(r0["m"]["R@5"], 3), round(r["m"]["R@5"], 3)))
                if d > 1e-9:
                    w += 1
                elif d < -1e-9:
                    l += 1
            res[c] = {
                "all": agg(rows), "t066_35": agg(rows[:t060_idx]), "post6": agg(rows[t060_idx:]),
                "prose": agg(pr), "W": w, "L": l, "diffs": diffs,
                "key3": {tid: round(next(r["m"]["R@5"] for r in rows if r["id"] == tid), 3)
                         for tid in ("T015", "T049", "T061")},
            }
            a, t35, p6, prm = res[c]["all"], res[c]["t066_35"], res[c]["post6"], res[c]["prose"]
            print(f"{c:34s} | all({a['n']}): R@5={a['R@5']:.3f} hit={a['hit@5']:.3f} MRR={a['MRR']:.3f} "
                  f"| t066={t35['R@5']:.3f} | post6={p6['R@5']:.3f} | prose({prm['n']})={prm['R@5']:.3f} "
                  f"| W/L={w}/{l} | 15/49/61={res[c]['key3']}")
            if diffs:
                print(f"    diffs: {diffs}")
        (OUT_DIR / "results_seed_final.json").write_text(json.dumps(res, indent=2))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
