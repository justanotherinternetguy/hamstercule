#!/usr/bin/env python3
"""T143 follow-up: Claude's v2 block on the event prefix that ends where its count rule first held (T137's
task_completed, index from analysis.json count_first), i.e. AMEND final_at 'whichever is first' read strictly.
A deviation check beside the as-implemented final at the snapshot (n=20), never in its place."""
import json, sys
from pathlib import Path
from hamstercule import metrics
from hamstercule.ws import Workspace

here, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
ws = Workspace(here / "ws")
ev = [e for e in ws.read_jsonl(ws.p("events.jsonl")) if isinstance(e, dict) and isinstance(e.get("event"), str)]
cut = json.loads((out / "analysis.json").read_text())["count_first"]["claude"]["index"]
print("cut", cut, ev[cut])
a = metrics.agents(ws, ev[:cut + 1])
b = a["ab"]["claude"]["v2"]
print("n", b["summary"]["n"], "cells", {c: b["cells"][c]["n"] for c in metrics.CELLS}, "status", b["status"], b["final_by"])
print("units", b["units"])
res = {"cut": cut, "n": b["summary"]["n"], "units": b["units"], "verdict": b["verdict"], "effects": b["effects"],
       "srm_flag": b["srm"]["flag"], "guardrail_ok": {f: b["guardrail"][f]["ok"] for f in metrics.ARMS}}
for f in metrics.ARMS:
    for m in metrics.METRICS:
        e = b["effects"][f][m]
        print(f, m, e if "why" in e else f"ratio {e['ratio']:.4f} CI {e['ci']} p={e['p']:.4f} on {e['n_on']} off {e['n_off']}")
print("verdict", b["verdict"], "srm flag", b["srm"]["flag"], "guardrail", res["guardrail_ok"])
(out / "frozen17.json").write_text(json.dumps(res, indent=1, sort_keys=True))
