#!/usr/bin/env python3
"""T146: AMEND-2 on this run's events (T143's snapshot, files/ws). Compares the frozen per-program block with T143's
strict prefix freeze (files/in/frozen17.json), and the open-window mask on the prefix before T143 opened.
argv: <files dir> <out dir>. Prints verdicts only (the window has ended; T143 published them)."""
import json
import sys
from pathlib import Path

from hamstercule import metrics
from hamstercule.ws import Workspace

here, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
ws = Workspace(here / "ws")
ev = [e for e in ws.read_jsonl(ws.p("events.jsonl")) if isinstance(e, dict) and isinstance(e.get("event"), str)]
ref = json.loads((here / "in" / "frozen17.json").read_text())
cf = json.loads((here / "in" / "analysis.json").read_text())["count_first"]["claude"]
res = {"AMEND2_DIGEST": metrics.AMEND2_DIGEST, "events": len(ev), "window_end": metrics.window_end(ws, ev)}
print("PREREG AMEND AMEND2", metrics.PREREG_DIGEST, metrics.AMEND_DIGEST, metrics.AMEND2_DIGEST)

a = metrics.agents(ws, ev)
for prog, vs in a["ab"].items():
    for v, b in vs.items():
        line = {"n": b["summary"]["n"], "status": b["status"], "final_by": b["final_by"], "frozen_at": b["frozen_at"],
                "excluded": b["excluded"], "verdict": b["verdict"], "sensitivity_verdict": b["sensitivity"]["verdict"],
                "cells": {c: b["cells"][c]["n"] for c in metrics.CELLS}, "units": b["units"]}
        res[f"{prog} {v}"] = line
        print(prog, v, json.dumps(line, sort_keys=True))
c = a["ab"]["claude"]["v2"]
cmp = {"freeze_index_matches_T143": c["frozen_at"]["event"] == ref["cut"] == cf["index"],
       "units_match_T143_prefix": c["units"] == ref["units"],
       "effects_match_T143_prefix": c["effects"] == ref["effects"],
       "verdict_matches_T143_prefix": c["verdict"] == ref["verdict"],
       "after_final_equals_T143_later_units": c["excluded"]["after final"] == len(cf["later_units"])}
res["compare"] = cmp
print("compare with T143 strict freeze:", json.dumps(cmp, sort_keys=True))

# Before T143 opened (the window open): Claude is final by count, and the default mask hides every number.
pre = ev[:res["window_end"]]
m = metrics.mask(metrics.agents(ws, pre))
cb = m["ab"]["claude"]["v2"]
txt = "\n".join(metrics.agent_lines(m))
res["open_window"] = {"claude": [cb["status"], cb["final_by"], cb["summary"]["n"], cb["masked"], cb["verdict"]],
                      "pooled_masked": all(b["masked"] for b in m["ab_pooled"].values()),
                      "ratio_lines": sum(": ratio " in x for x in txt.splitlines()),
                      "json_ratio_keys": json.dumps(m["ab"]).count('"ratio"') + json.dumps(m["ab_pooled"]).count('"ratio"')}
print("open window:", json.dumps(res["open_window"], sort_keys=True))
(out / "check.json").write_text(json.dumps(res, indent=1, sort_keys=True))
ok = all(cmp.values()) and res["open_window"]["ratio_lines"] == 0 and res["open_window"]["json_ratio_keys"] == 0
print("CHECK", "OK" if ok else "FAILED")
sys.exit(0 if ok else 1)
