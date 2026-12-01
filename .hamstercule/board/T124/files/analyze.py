#!/usr/bin/env python3
"""T124 (loop 4 ab-final research): read-only analysis of the frozen seed x map A/B as of this lease.

Run inside a clone of repo.bundle (PYTHONPATH=<clone>) with the staged workspace snapshot in ws/.
1. Exact units per program and cell (metrics.units, CLASSIFIER v2), exclusions, SRM, status.
2. Which program produced each window item's unit, and lease history, to estimate program shares.
3. Monte Carlo: how many contiguous useful do tasks fill each program's deficit cells.
4. Opened / not-settled counts with canceled items left out (T120 fix 2), against the current ones.
5. PREREG digest check and a prototype amendment constant's digest.
6. A frozen fixture through ab_block, to give a planner exact numbers to pin.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from hamstercule import metrics, stream
from hamstercule.ws import Workspace

WINDOW_T = 1796153477           # T092 first task_open (PREREG window start)
T119_LANDED_T = 1796163266      # task_completed T119, commit 1667ea0
T120_DONE_T = 1796160143        # task_completed T120 (the loop-3 test stage look)
NEED = {"claude": {"seed_on/map_on": 1, "seed_on/map_off": 1, "seed_off/map_on": 2, "seed_off/map_off": 0},
        "agy": {"seed_on/map_on": 2, "seed_on/map_off": 1, "seed_off/map_on": 0, "seed_off/map_off": 0}}


def num(item):
    return int(re.sub(r"\D", "", str(item)) or 0)


def cell_of_num(n):
    return f"seed_{'off' if n & 1 else 'on'}/map_{'off' if (n >> 1) & 1 else 'on'}"


def section(title):
    print(f"\n=== {title} ===")


def main():
    here = Path(sys.argv[1]).resolve()
    ws = Workspace(here / "ws")
    ev = [e for e in ws.read_jsonl(ws.p("events.jsonl")) if isinstance(e, dict) and isinstance(e.get("event"), str)]
    a = metrics.agents(ws, ev)
    out = {}

    section("1. units per program and cell (v2, metrics.units)")
    print("stream.CLASSIFIER", stream.CLASSIFIER, "PREREG_DIGEST", metrics.PREREG_DIGEST)
    st_units = {}
    for prog in ("claude", "agy", "codex"):
        us, excl = metrics.units(a["runs"], prog, 2)
        cells = defaultdict(list)
        for r in us:
            cells[metrics._cell_of(r)].append(f"{r['item']}({r['difficulty'][0]},{r['outcome'][0]})")
        b = (a["ab"].get(prog) or {}).get("v2")
        print(f"{prog}: n={len(us)} excluded={dict(excl)}")
        for c in metrics.CELLS + ("unknown",):
            print(f"   {c:18s} {len(cells[c])}: {' '.join(cells[c])}")
        if b:
            print(f"   status={b['status']} srm={b['srm']}")
            print(f"   seed on/off n (first edit) = {b['effects']['seed']['first_edit_ms'].get('n_on')}/"
                  f"{b['effects']['seed']['first_edit_ms'].get('n_off')}; map = "
                  f"{b['effects']['map']['first_edit_ms'].get('n_on')}/{b['effects']['map']['first_edit_ms'].get('n_off')}")
            print(f"   balance={b['balance']}")
        st_units[prog] = {c: len(cells[c]) for c in metrics.CELLS}
        out.setdefault("units", {})[prog] = {c: cells[c] for c in metrics.CELLS + ("unknown",)}
        out.setdefault("excluded", {})[prog] = dict(excl)
    for prog, need in NEED.items():
        short = {c: max(0, 3 - st_units[prog][c]) for c in metrics.CELLS}
        total = max(sum(short.values()), 16 - sum(st_units[prog].values()))
        print(f"deficit {prog}: per cell {short}, at least {total} more units")
        out.setdefault("deficit", {})[prog] = {"cells": short, "total": total}

    section("2. window do items: opened, leases, which program produced a unit")
    first_open, leases = {}, defaultdict(list)
    node_prog = {}
    for e in ev:
        if e["event"] == "agent_measure" and e.get("node") and e.get("program"):
            node_prog[e["node"]] = e["program"]
    for e in ev:
        if e["event"] == "task_open" and isinstance(e.get("arms"), dict):
            item = str(e["task"]).split(".")[0]
            first_open.setdefault(item, e)
        if e["event"] == "leased" and str(e.get("task", "")).endswith(".do"):
            leases[str(e["task"]).split(".")[0]].append((e["t"], e["node"]))
    st = json.loads((here / "ws/.hamstercule/board/state.json").read_text())
    unit_by_item = defaultdict(list)
    for prog, cells in out["units"].items():
        for c, xs in cells.items():
            for x in xs:
                unit_by_item[x.split("(")[0]].append(prog)
    window = sorted((i for i, e in first_open.items() if e["t"] >= WINDOW_T), key=num)
    share = Counter()
    for i in window:
        state = (st.get("items", {}).get(i) or {}).get("state")
        ls = [(t, n, node_prog.get(n, "?")) for t, n in leases[i]]
        print(f"  {i} cell={cell_of_num(num(i))} state={state} units={unit_by_item.get(i)} "
              f"leases={[(n.split('-')[0] + '-' + n.split('-')[-1][:4], p, 'post-1667ea0' if t >= T119_LANDED_T else 'pre') for t, n, p in ls]}")
        for p in set(unit_by_item.get(i, [])):
            share[p] += 1
        if not unit_by_item.get(i):
            share["none"] += 1
    print("items with a unit, by program:", dict(share), "of", len(window), "window items")
    print("node -> program:", node_prog)
    out["share"] = dict(share)
    last_lease = defaultdict(Counter)
    for e in ev:
        if e["event"] == "leased" and e["t"] >= T119_LANDED_T:
            last_lease[node_prog.get(e["node"], "?")][e["node"]] += 1
    print("leases (any kind) after 1667ea0 landed, by program/node:", {k: dict(v) for k, v in last_lease.items()})

    section("3. Monte Carlo: contiguous useful do tasks needed")
    rng = random.Random(124)
    sims = 20000
    res = {}
    for p_agy in (0.25, 1 / 3, 0.5):
        for p_unit in (0.9, 1.0):
            row = {}
            for k in (4, 6, 8, 10, 12, 14, 16, 18, 20, 24):
                ok_c = ok_a = ok_both = 0
                for _ in range(sims):
                    start = rng.randrange(4)
                    got = {"claude": Counter(), "agy": Counter()}
                    for j in range(k):
                        if rng.random() > p_unit:
                            continue        # never settles as a first attempt (released, sent back, codex, ...)
                        prog = "agy" if rng.random() < p_agy else "claude"
                        got[prog][cell_of_num(start + j)] += 1
                    def met(prog):
                        need = out["deficit"][prog]
                        return (all(got[prog][c] >= need["cells"][c] for c in metrics.CELLS)
                                and sum(got[prog].values()) >= need["total"])
                    c, g = met("claude"), met("agy")
                    ok_c += c
                    ok_a += g
                    ok_both += c and g
                row[k] = (round(ok_c / sims, 3), round(ok_a / sims, 3), round(ok_both / sims, 3))
            res[f"p_agy={p_agy:.2f},p_unit={p_unit}"] = row
            print(f"p_agy={p_agy:.2f} p_unit={p_unit}: k -> (P claude final, P agy final, P both)")
            for k, v in row.items():
                print(f"    k={k:2d}: {v}")
    out["montecarlo"] = res

    section("4. SRM opened / not settled with canceled items left out")
    for prog in ("claude", "agy"):
        b = a["ab"][prog]["v2"]["srm"]
        print(f"  {prog} now: opened {b['opened']} p={b['opened_p']}, not settled {b['not_settled']} p={b['not_settled_p']}")
    canceled = {i for i, x in st.get("items", {}).items() if x.get("state") == "canceled"}
    in_window_canceled = [i for i in window if i in canceled]
    print("  canceled window do items:", in_window_canceled)
    opened = Counter(cell_of_num(num(i)) for i in window if i not in canceled)
    print("  opened without canceled:", {c: opened[c] for c in metrics.CELLS},
          "p=", metrics.srm_p([opened[c] for c in metrics.CELLS]))
    settled = set(unit_by_item)
    ns = Counter(cell_of_num(num(i)) for i in window if i not in canceled and i not in settled)
    print("  not settled without canceled:", {c: ns[c] for c in metrics.CELLS},
          "p=", metrics.srm_p([ns[c] for c in metrics.CELLS]))

    section("5. PREREG digest and a prototype amendment digest")
    d = hashlib.sha256(json.dumps(metrics.PREREG, sort_keys=True).encode()).hexdigest()[:12]
    print("PREREG digest recomputed:", d, "== pinned fa555fc75447:", d == "fa555fc75447")
    amend = {
        "amends": "fa555fc75447",
        "why": ("the loop-3 test stage (T120) ended the window with every verdict 'n too small': no effect could be "
                "estimated (MIN_SIDE), so no alpha was spent; the window is extended once, on counts only"),
        "final_at": ("per program: n >= 16 settled units with >= 3 in every cell, or the task_open of the loop-4 "
                     "ab-final test stage, whichever is first; one look"),
        "window_end": "units whose run started before the loop-4 ab-final test task opened",
        "masked": "effects, ratios, intervals and p of pre-registered blocks are not printed while status is interim",
        "sensitivity": ("the primary and secondary effects again with strata period x difficulty, period = before or "
                        "after commit 1667ea0 (T119, sandboxed agents) landed, by the run's first lease time"),
        "unchanged": "PREREG, CLASSIFIER 2, the task-number bit rule, MIN_SIDE, the estimator and the verdict rule",
    }
    ad = hashlib.sha256(json.dumps(amend, sort_keys=True).encode()).hexdigest()[:12]
    print("prototype AMEND digest (wording will differ in the build):", ad)
    out["prereg_digest"] = d
    print("prereg_commit() here:", metrics.prereg_commit())

    section("6. frozen fixture through ab_block (estimator pin)")
    fx = []
    diffs = ("easy", "medium", "hard")
    k = 0
    for c in metrics.CELLS:
        s, m = c.split("/")
        for j in range(5):
            k += 1
            base = {"easy": 60000, "medium": 150000, "hard": 300000}[diffs[j % 3]]
            fe = int(base * (0.7 if s == "seed_on" else 1.0) * (1.1 if m == "map_on" else 1.0) * (1 + 0.13 * ((k * 7) % 5)))
            fx.append({"item": f"T{900 + k}", "program": "claude", "v": 2, "kind": "do", "started": True,
                       "attempt": 1, "outcome": "landed", "difficulty": diffs[j % 3],
                       "arms": {"seed": s.split("_")[1], "map": m.split("_")[1]},
                       "first_edit_ms": fe, "elapsed_ms": fe * 3, "calls": 20 + k,
                       "before_edit": {"read": 5 + k % 4, "search": 3 + k % 3}})
    b = metrics.ab_block(fx)
    for f in metrics.ARMS:
        e = b["effects"][f]["first_edit_ms"]
        print(f"  {f}: ratio={e.get('ratio')} ci={e.get('ci')} p={e.get('p')} n_on={e.get('n_on')} n_off={e.get('n_off')}"
              f" verdict={b['verdict'][f]} status={b['status']}")
    (here / "out").mkdir(exist_ok=True)
    (here / "out" / "fixture.json").write_text(json.dumps(fx, indent=1, sort_keys=True))
    (here / "out" / "analysis.json").write_text(json.dumps(out, indent=1, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
