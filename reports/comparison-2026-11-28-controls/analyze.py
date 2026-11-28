"""Compare the arms: the champion's score as a function of agent calls spent, per run and per arm."""
import json
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

S = Path(__file__).resolve().parent
ARMS = ("full", "independent", "random")
MARKS = (16, 32, 48, 60)


def load(run):
    ws = run / "proj" / ".hamstercule"
    ev = [json.loads(l) for l in (ws / "events.jsonl").read_text().splitlines() if l.strip()]
    calls, champ, best, traj, scored, rounds = 0, None, None, [], [], {}
    for e in ev:
        k = e["event"]
        if k == "task_open" and not str(e.get("task", "")).startswith("F."):
            calls += 1
        elif k == "baseline":
            champ = best = e["score"]
        elif k == "champion" and not e.get("reason"):
            champ = e["score"]
            traj.append((calls, champ, e.get("source")))
        elif k == "scored" and e.get("ok") and not e.get("final"):
            best = min(best, e["score"])
            scored.append((calls, e["score"], e.get("source")))
        elif k == "round_closed":
            rounds[e["round"]] = {"calls": calls, "champion": champ, "best_scored": best}
    rec = {}
    for l in (ws / "record.jsonl").read_text().splitlines() if (ws / "record.jsonl").exists() else []:
        e = json.loads(l)
        rec[(e["round"], e["slot"])] = e
    rec = list(rec.values())
    st = json.loads((ws / "state.json").read_text())
    log = (run / "up.log").read_text()
    runs = re.findall(r"(\S+) ok, (\d+) turns, \$([\d.]+) \((\d+)s\)", log)
    fam = lambda e: " ".join(re.findall(r"[a-z0-9]+", str(e.get("approach") or "").split(":")[0].lower()))
    at = lambda n: min([s for c, s, _ in traj if c <= n], default=None)
    return {"run": run.name, "status": st["status"], "round": st["round"], "calls": calls, "traj": traj,
            "rounds": rounds, "final": (st.get("champion") or {}).get("score"), "selected": st.get("selected"),
            "at": {n: at(n) for n in MARKS}, "attempts": len(rec),
            "accepted": sum(e["status"] == "accepted" for e in rec),
            "no_draft": sum(e["status"] == "no_draft" for e in rec),
            "families": len({fam(e) for e in rec if fam(e)}),
            "family_names": sorted({fam(e) for e in rec if fam(e)}),
            "repeats": sum(1 for e in rec if e.get("near")),
            "explore_wins": [f"R{e['round']:03d}/{e['slot']}" for e in rec if e.get("champion") and e.get("mode") in ("explore", "combine")],
            "modes": [(e["round"], e["slot"], e.get("mode"), e.get("parent"), e["status"], e.get("gate_score")) for e in sorted(rec, key=lambda e: (e["round"], e["slot"]))],
            "agent_runs": len(runs), "turns": sum(int(r[1]) for r in runs), "api_usd": round(sum(float(r[2]) for r in runs), 2),
            "agent_min": round(sum(int(r[3]) for r in runs) / 60, 1),
            "failed": st.get("failed", []), "done": "ham up exited" in log}


def main():
    by = defaultdict(list)
    for run in sorted((S / (next((a for a in sys.argv[1:] if not a.startswith("--")), "runs"))).iterdir()):
        if (run / "proj" / ".hamstercule" / "events.jsonl").exists():
            by[run.name.rsplit("-", 1)[0]].append(load(run))
    if "--json" in sys.argv:
        print(json.dumps(by, indent=1))
        return
    for arm in ARMS:
        for r in by.get(arm, []):
            per = "  ".join(f"R{k}:{v['champion']:.0f}@{v['calls']}" for k, v in r["rounds"].items())
            print(f"{r['run']:14} {r['status']:8} calls {r['calls']:3}  final {r['final']:.1f}  | {per}")
            print(f"{'':14} attempts {r['attempts']} accepted {r['accepted']} no_draft {r['no_draft']} families {r['families']} "
                  f"repeats {r['repeats']} runs {r['agent_runs']} turns {r['turns']} api-equiv ${r['api_usd']} "
                  f"{'done' if r['done'] else 'RUNNING'}" + (f" failed {r['failed']}" if r["failed"] else "")
                  + (f" explore-wins {r['explore_wins']}" if r["explore_wins"] else ""))
    print()
    print(f"{'champion at':14}" + "".join(f"{n:>10} calls" for n in MARKS) + f"{'final':>12}")
    for arm in ARMS:
        rs = by.get(arm, [])
        if not rs:
            continue
        cells = []
        for n in MARKS:
            xs = [r["at"][n] for r in rs if r["at"][n] is not None and r["calls"] >= n]
            cells.append(f"{statistics.fmean(xs):9.0f} ({len(xs)})" if xs else f"{'-':>13}")
        fin = [r["final"] for r in rs if r["done"]]
        cells.append(f"{statistics.fmean(fin):9.0f} ({len(fin)})" if fin else f"{'-':>13}")
        print(f"{arm:14}" + "  ".join(cells))


main()
