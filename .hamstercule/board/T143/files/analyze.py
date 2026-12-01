#!/usr/bin/env python3
"""T143 (loop 4 ab-final test): checks the closed seed x code-map A/B on the staged workspace snapshot.

Run inside a clone of repo.bundle (PYTHONPATH=<clone>): python3 analyze.py <files dir> <out dir>.
A. Pins: PREREG_DIGEST, AMEND_DIGEST against tests/test_metrics.py.
B. Step 4: metrics.agents() on every event prefix up to the AMEND build's task_completed (T135): every v2
   per-program seed/map first_edit_ms effect must read 'n too small'.
C. Per program v2 at the snapshot: status, final_by, cells, excluded, SRM, the 10 effects, guardrails, verdicts,
   sensitivity (from agents(), and the same from compute()'s masked view to show nothing stays masked).
D. T118 (superseded) is out of SRM opened / not settled: counterfactual with its task_superseded event removed.
E. Exploratory, never the result: the first_edit_ms effect within each period alone (before / after 1667ea0),
   to report a sign flip as heterogeneity.
F. When Claude's count rule first held (event index), and which units came after it.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from hamstercule import metrics, stream
from hamstercule.ws import Workspace

PROGS = ("claude", "agy")


def sec(title):
    print(f"\n=== {title} ===", flush=True)


def eff_str(e):
    if "why" in e:
        return f"{e['why']} (on n={e['n_on']}, off n={e['n_off']})"
    ci = f"{e['ci'][0]:.4f}-{e['ci'][1]:.4f}" if e.get("ci") else "n/a"
    return f"ratio {e['ratio']:.4f} (90% CI {ci}) p={e['p']:.4f} on n={e['n_on']} off n={e['n_off']}"


def main():
    here, out_dir = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    repo = Path(metrics.__file__).resolve().parent.parent
    ws = Workspace(here / "ws")
    ev = [e for e in ws.read_jsonl(ws.p("events.jsonl")) if isinstance(e, dict) and isinstance(e.get("event"), str)]
    res = {"checks": {}, "metrics": {}}
    chk = res["checks"]

    sec("A. pins")
    pinned = re.findall(r'AMEND_DIGEST, "([0-9a-f]{12})"', (repo / "tests/test_metrics.py").read_text())
    print("PREREG_DIGEST", metrics.PREREG_DIGEST, "AMEND_DIGEST", metrics.AMEND_DIGEST, "pinned in test:", pinned,
          "CLASSIFIER", stream.CLASSIFIER, "RULES_DIGEST", getattr(stream, "RULES_DIGEST", None))
    chk["prereg_digest"] = metrics.PREREG_DIGEST == "fa555fc75447"
    chk["amend_digest_pinned"] = bool(pinned) and all(p == metrics.AMEND_DIGEST for p in pinned)
    print("AMEND keys:", sorted(metrics.AMEND))

    sec("B. step 4: prefixes up to the AMEND build's task_completed")
    amend_done = next((i for i, e in enumerate(ev) if e["event"] == "task_completed"
                       and str(e.get("task")).split(".")[0] == "T135"), None)
    print("T135 task_completed index", amend_done, ev[amend_done] if amend_done is not None else None)
    # every prefix ending at a settle event (task_completed / task_sent_back) from the PREREG window start on, plus
    # the prefix ending at T135's task_completed itself: the most units any pre-mask ham metrics could have seen
    start = next(i for i, e in enumerate(ev) if e.get("t", 0) >= 1796153477)
    cuts = [i for i in range(start, amend_done + 1) if ev[i]["event"] in ("task_completed", "task_sent_back")]
    bad, max_side = [], {}
    for cut in cuts:
        a = metrics.agents(ws, ev[:cut + 1])
        assert not a["ab_window_ended"]
        for prog, vs in a["ab"].items():
            b = vs.get("v2")
            if not b:
                continue
            for f in metrics.ARMS:
                e = b["effects"][f]["first_edit_ms"]
                key = f"{prog}/{f}"
                max_side[key] = max(max_side.get(key, (0, 0)), (e.get("n_on", 0), e.get("n_off", 0)),
                                    key=lambda x: min(x))
                if e.get("why") != "n too small":
                    bad.append((cut, prog, f, eff_str(e)))
    a = metrics.agents(ws, ev[:amend_done + 1])
    print(f"{len(cuts)} prefixes checked (event {start}..{amend_done}); per-program v2 first_edit_ms effects not "
          f"'n too small': {bad}")
    print("largest (on, off) per program/factor over those prefixes:", max_side)
    for prog, vs in a["ab"].items():
        b = vs.get("v2")
        if b:
            print(f"  at T135 landing: {prog} v2 n={b['summary']['n']} cells "
                  f"{ {c: b['cells'][c]['n'] for c in metrics.CELLS} } status={b['status']} "
                  f"seed={eff_str(b['effects']['seed']['first_edit_ms'])} map={eff_str(b['effects']['map']['first_edit_ms'])}")
    pool = a["ab_pooled"].get("v2")
    if pool:
        has = any("ratio" in pool["effects"][f]["first_edit_ms"] for f in metrics.ARMS)
        print(f"  pooled (exploratory) v2 at T135 landing: n={pool['summary']['n']}, has ratio: {has} "
              f"(effects not printed here; exposure (ii))")
    chk["step4_all_n_too_small"] = not bad
    res["step4"] = {"amend_completed_index": amend_done, "prefixes": len(cuts), "not_n_too_small": bad,
                    "max_side": {k: list(v) for k, v in max_side.items()}}

    sec("C. per program v2 at the snapshot (agents(), unmasked)")
    wend = metrics.window_end(ws, ev)
    print("window_end index", wend, ev[wend] if wend is not None else None)
    A = metrics.agents(ws, ev)
    M = metrics.compute(ws)
    res["window_end"] = {"index": wend, "event": ev[wend] if wend is not None else None}
    res["programs"] = {}
    for prog in PROGS:
        b = A["ab"].get(prog, {}).get("v2")
        mb = (M.get("agents") or {}).get("ab", {}).get(prog, {}).get("v2")
        if not b:
            print(prog, "no v2 block")
            chk[f"{prog}_final"] = False
            continue
        cells = {c: b["cells"][c]["n"] for c in metrics.CELLS + ("unknown",)}
        print(f"{prog}: n={b['summary']['n']} cells={cells} status={b['status']} final_by={b['final_by']} "
              f"masked in compute(): {mb.get('masked') if mb else None}")
        print(f"  units: {b['units']}")
        print(f"  excluded: {b['excluded']}")
        print(f"  srm: {json.dumps(b['srm'])}")
        print(f"  balance: {json.dumps(b['balance'])}")
        for f in metrics.ARMS:
            for m in metrics.METRICS:
                print(f"  {f} {m}: {eff_str(b['effects'][f][m])}")
        for f in metrics.ARMS:
            print(f"  {f} guardrail: {json.dumps(b['guardrail'][f])}  verdict: {b['verdict'][f]}")
        s = b["sensitivity"]
        print(f"  sensitivity periods {s['periods']}")
        for f in metrics.ARMS:
            for m in metrics.METRICS:
                print(f"    sens {f} {m}: {eff_str(s['effects'][f][m])}")
        print(f"    sens verdicts: {s['verdict']}")
        chk[f"{prog}_final"] = b["status"] == "final" and b["final_by"] in ("count", "window end")
        chk[f"{prog}_unmasked_in_compute"] = bool(mb) and mb.get("masked") is False
        res["programs"][prog] = {"n": b["summary"]["n"], "cells": cells, "status": b["status"],
                                 "final_by": b["final_by"], "excluded": b["excluded"], "srm": b["srm"],
                                 "units": b["units"], "effects": b["effects"], "guardrail": b["guardrail"],
                                 "verdict": b["verdict"], "sensitivity": s}
        # per-unit table, for the record (cell, difficulty, period, outcome, first edit s)
        us, _ = metrics.units(A["runs"], prog, 2)
        print("  unit table: item cell difficulty period outcome first_edit_s node")
        for r in us:
            fe = r["first_edit_ms"]
            print(f"    {r['item']} {metrics._cell_of(r)} {r['difficulty']} {metrics.period(r)} {r['outcome']} "
                  f"{'n/a' if fe is None else round(fe / 1000)} {r['node']}")
    pool = A["ab_pooled"].get("v2")
    mpool = (M.get("agents") or {}).get("ab_pooled", {}).get("v2")
    print(f"pooled v2 (exploratory): n={pool['summary']['n']} masked in compute(): {mpool.get('masked')}")
    for f in metrics.ARMS:
        print(f"  pooled {f} first_edit_ms: {eff_str(pool['effects'][f]['first_edit_ms'])} verdict {pool['verdict'][f]}")
    other = {p: list(vs) for p, vs in A["ab"].items() if p not in PROGS}
    print("other programs' A/B blocks:", other)

    sec("D. T118 out of the SRM counts (counterfactual: its task_superseded removed)")
    ev_cf = [e for e in ev if not (e["event"] in ("task_superseded", "task_canceled")
                                   and str(e.get("task")).split(".")[0] == "T118")]
    A_cf = metrics.agents(ws, ev_cf)
    t118_open = next(e for e in ev if e["event"] == "task_open" and str(e.get("task")).startswith("T118"))
    print("T118 first task_open:", t118_open)
    print("T118 drop events:", [e for e in ev if e["event"] in ("task_superseded", "task_canceled")
                                and str(e.get("task")).split(".")[0] == "T118"])
    dropped_all = sorted({str(e["task"]).split(".")[0] for e in ev
                          if e["event"] in ("task_canceled", "task_superseded") and e.get("task")})
    print("all canceled/superseded items:", dropped_all)
    t118_ok = True
    for prog in PROGS:
        s, s_cf = A["ab"][prog]["v2"]["srm"], A_cf["ab"][prog]["v2"]["srm"]
        d_open = {c: s_cf["opened"][c] - s["opened"][c] for c in metrics.CELLS}
        d_ns = {c: s_cf["not_settled"][c] - s["not_settled"][c] for c in metrics.CELLS}
        print(f"{prog}: opened {s['opened']} (with T118 kept: {s_cf['opened']}, diff {d_open}); "
              f"not settled {s['not_settled']} (with T118 kept: {s_cf['not_settled']}, diff {d_ns})")
        t118_ok &= d_open == {c: int(c == "seed_on/map_off") for c in metrics.CELLS}
        t118_ok &= d_ns == {c: int(c == "seed_on/map_off") for c in metrics.CELLS}
    chk["t118_out_of_srm"] = t118_ok

    sec("E. exploratory: first_edit_ms within each period alone (heterogeneity only, never the result)")
    res["periods"] = {}
    for prog in PROGS:
        us, _ = metrics.units(A["runs"], prog, 2)
        for p in ("before", "after"):
            sub = [r for r in us if metrics.period(r) == p]
            bb = metrics.ab_block(sub)
            cells = {c: bb["cells"][c]["n"] for c in metrics.CELLS}
            row = {f: bb["effects"][f]["first_edit_ms"] for f in metrics.ARMS}
            res["periods"][f"{prog}/{p}"] = {"n": len(sub), "cells": cells, **row}
            print(f"{prog} {p}: n={len(sub)} cells={cells} seed {eff_str(row['seed'])}; map {eff_str(row['map'])}")
        for f in metrics.ARMS:
            b4, af = res["periods"][f"{prog}/before"][f], res["periods"][f"{prog}/after"][f]
            if "ratio" in b4 and "ratio" in af:
                flip = (b4["ratio"] - 1) * (af["ratio"] - 1) < 0
                print(f"  {prog} {f}: sign flip between periods: {flip}")
            else:
                print(f"  {prog} {f}: no within-period estimate on both sides (MIN_SIDE)")

    sec("F. when the count rule first held per program (in the window)")
    settles = [i for i in range(len(ev)) if ev[i]["event"] in ("task_completed", "task_sent_back")
               and (wend is None or i < wend)]
    for prog in PROGS:
        hit = None
        for cut in settles:
            a = metrics.agents(ws, ev[:cut + 1])
            b = a["ab"].get(prog, {}).get("v2")
            if b and b["final_by"] == "count":
                hit = (cut, ev[cut].get("task"), ev[cut].get("t"), b["summary"]["n"],
                       {c: b["cells"][c]["n"] for c in metrics.CELLS}, list(b["units"]))
                break
        if hit:
            later = [u for u in res["programs"][prog]["units"] if u not in hit[5]]
            print(f"{prog}: count rule first held at event {hit[0]} ({hit[1]} settled, t={hit[2]}), n={hit[3]} "
                  f"cells={hit[4]}; units at the snapshot that came after: {later}")
            res.setdefault("count_first", {})[prog] = {"index": hit[0], "task": hit[1], "n": hit[3],
                                                       "cells": hit[4], "later_units": later}
        else:
            print(f"{prog}: count rule never held inside the window")

    res["passed_checks"] = all(chk.values())
    print("\nchecks:", json.dumps(chk))
    (out_dir / "analysis.json").write_text(json.dumps(res, indent=1, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
