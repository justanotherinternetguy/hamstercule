"""Turn the rehearsal's logs into a timeline: what each task waited for, who did it, what it cost."""
import glob
import json
import os
import sys
from collections import defaultdict

R = os.path.dirname(os.path.abspath(__file__))
events = [json.loads(l) for l in open(f"{R}/hub/.hamstercule/events.jsonl")]
start = int(open(f"{R}/logs/t0").read())            # when the agents were started
rel = lambda t: t - start

by_task = defaultdict(list)
for e in events:
    if e.get("task"):
        by_task[e["task"]].append(e)

# what each `claude -p` process reported
runs = {}
for path in glob.glob(f"{R}/*/.ham-node/wt/*/.hamstercule/logs/*.json"):
    node = path[len(R) + 1:].split("/")[0]
    name = os.path.basename(path)[:-5]
    try:
        d = json.load(open(path))
    except Exception as ex:
        runs[(node, name)] = {"error": f"unreadable log: {ex}", "raw": open(path).read()[:300]}
        continue
    runs[(node, name)] = {"s": d.get("duration_ms", 0) / 1000, "turns": d.get("num_turns"),
                          "usd": d.get("total_cost_usd", 0), "denied": d.get("permission_denials") or [],
                          "is_error": d.get("is_error"), "result": (d.get("result") or "")[:200]}

if "--events" in sys.argv:
    for e in events:
        if e["t"] >= start - 60:
            print(f"+{rel(e['t']):6.0f}s", {k: v for k, v in e.items() if k != "t"})
    sys.exit()

print(f"{'task':22} {'node':6} {'open':>6} {'wait':>5} {'work':>5} {'events after hand-in'}")
rows = []
for tid, evs in by_task.items():
    opened = leased = None
    for e in evs:
        if e["event"] == "task_open":
            opened, leased = e["t"], None
        elif e["event"] == "leased":
            leased, node = e["t"], e["node"]
        elif e["event"] in ("submitted", "ingested", "task_submitted") and leased:
            rows.append((opened or leased, tid, node, opened, leased, e["t"]))
            leased = None
for opened0, tid, node, opened, leased, done in sorted(rows):
    after = [f"{e['event']}@+{rel(e['t']):.0f}" for e in by_task[tid] if e["t"] >= done and e["event"] not in ("submitted",)][:4]
    print(f"{tid:22} {node:6} {rel(opened or leased):6.0f} {leased - (opened or leased):5.0f} {done - leased:5.0f} {' '.join(after)}")

print()
kinds = defaultdict(int)
for e in events:
    kinds[e["event"]] += 1
print("events:", dict(sorted(kinds.items())))

print()
print(f"{'agent run':28} {'node':6} {'secs':>5} {'turns':>5} {'usd':>6}  denied / error")
tot = 0
for (node, name), r in sorted(runs.items(), key=lambda kv: kv[0][1]):
    if "error" in r:
        print(f"{name:28} {node:6} {r['error']} {r['raw']!r}")
        continue
    tot += r["usd"] or 0
    den = [f"{d.get('tool_name')}:{json.dumps(d.get('tool_input'))[:90]}" for d in r["denied"]]
    print(f"{name:28} {node:6} {r['s']:5.0f} {r['turns'] or 0:5} {r['usd'] or 0:6.2f}  {'ERROR ' if r['is_error'] else ''}{'; '.join(den)}")
print(f"{len(runs)} agent runs, ${tot:.2f}, {sum(r.get('s', 0) for r in runs.values()) / 60:.0f} agent-minutes")
