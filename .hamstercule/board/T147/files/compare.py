"""Old (HEAD e4ef1ce) vs new census: every pre-edit unit of every saved Claude log whose class changed, and the
saved census output (rows + summary) diffed field by field. Run from the worktree root."""
import importlib.util, json, sys, subprocess, glob, collections
sys.path.insert(0, ".")
from hamstercule import census as new
F = ".hamstercule/board/T147/files"
spec = importlib.util.spec_from_file_location("hamstercule.census_old", F + "/in/census_old.py")
old = importlib.util.module_from_spec(spec); sys.modules[spec.name] = old; spec.loader.exec_module(old)
logs = sorted(glob.glob(F + "/in/logs/*.json"))
moved, n_units, n_calls = [], 0, 0
for log in logs:
    try:
        root, calls, first = new.pre_edit(log)
    except Exception as e:
        print("skip", log, type(e).__name__, e); continue
    if root is None:
        continue
    for i, c in enumerate(calls[:first if first is not None else len(calls)]):
        if c["child"]:
            continue
        n_calls += 1
        uo, un = old.units(c["name"], c["args"], root), new.units(c["name"], c["args"], root)
        n_units += len(un)
        a = [(u.kind, u.paths, old.targets(u)) for u in uo]
        b = [(u.kind, u.paths, new.targets(u)) for u in un]
        if a != b:
            moved.append({"log": log.rsplit("/", 1)[-1], "call": i, "cmd": str(c["args"].get("command", ""))[:300],
                          "old": [[k, list(p), t] for k, p, t in a], "new": [[k, list(p), t] for k, p, t in b]})
print(f"{len(logs)} logs, {n_calls} pre-edit calls, {n_units} units; calls whose units moved: {len(moved)}")
cls = collections.Counter()
for m in moved:
    for (_, _, to), (_, _, tn) in zip(m["old"], m["new"]):
        if to != tn:
            cls[(",".join(to) or "-") + " -> " + (",".join(tn) or "-")] += 1
    if len(m["old"]) != len(m["new"]):
        cls["unit count changed"] += 1
for k, v in cls.most_common():
    print(f"  {v:4d}  {k}")
json.dump(moved, open(F + "/out/moved.json", "w"), indent=1)
for m in moved:
    print("-", m["log"], m["call"], repr(m["cmd"][:160]))
    print("    old", [(k, p, t) for k, p, t in m["old"]])
    print("    new", [(k, p, t) for k, p, t in m["new"]])
