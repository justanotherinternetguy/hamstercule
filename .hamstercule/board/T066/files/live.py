import json, re, sys
from pathlib import Path
src, out = Path(sys.argv[1]), Path(sys.argv[2])
ev = [json.loads(l) for l in (src / "events.jsonl").read_text().splitlines() if l.strip()]
landed = [e["t"] for e in ev if e.get("event") == "task_completed" and e.get("task") == "T060"]
t0 = landed[0] if landed else None
idx0 = next(i for i, e in enumerate(ev) if e.get("event") == "task_completed" and e.get("task") == "T060")
rows = []
for i, e in enumerate(ev):
    if e.get("event") != "task_open" or i <= idx0:
        continue
    tid = e["task"].split(".")[0]
    rec = json.loads((src / "board" / f"{tid}.json").read_text()) if (src / "board" / f"{tid}.json").exists() else {}
    p = src / "prompts" / f"{e['task']}.md"
    txt = p.read_text() if p.exists() else ""
    m = re.search(r"^## Where to start\n.*?(?=^## |\Z)", txt, re.S | re.M)
    sec = m.group(0) if m else ""
    rows.append({"task": e["task"], "kind": rec.get("kind"), "seed_off": rec.get("seed_off"),
                 "has_section": bool(m), "bytes": len(sec.rstrip("\n").encode()),
                 "files": len(re.findall(r"^- `", sec, re.M))})
sc = [e for e in ev if e.get("event") == "seed_scored"]
r5 = [e.get("recall5") for e in sc if e.get("recall5") is not None]
hit = [e.get("hit") for e in sc if e.get("hit") is not None]
res = {"wiring_landed_t": t0, "opened_after": rows,
       "do_opened_after": [r for r in rows if r["kind"] == "do"],
       "seed_scored": {"n": len(sc), "mean_recall5": sum(r5) / len(r5) if r5 else None,
                       "mean_hit": sum(hit) / len(hit) if hit else None,
                       "seeded": sum(1 for e in sc if not e.get("off")), "off": sum(1 for e in sc if e.get("off")),
                       "events": sc}}
print(json.dumps(res, indent=1)); out.write_text(json.dumps(res, indent=1))
