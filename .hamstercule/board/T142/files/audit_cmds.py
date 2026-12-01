"""T142: print each audit-sample unit with its call's full command (job.sh's audit_sample.txt cuts it)."""
import json, random, sys
sys.path.insert(0, ".")
from hamstercule import census
F = ".hamstercule/board/T142/files/"
rows = [json.loads(l) for l in open(F + "out/census.jsonl")][:-1]
pool = [(r, u) for r in rows if "units" in r for u in r["units"] if u["kind"] in census.RS]
raw = {r["task"]: census._calls(F + "in/streams/" + r["log"])[1] for r in rows if "units" in r}
for i, (r, u) in enumerate(random.Random(127).sample(pool, 40)):
    c = raw[r["task"]][u["call"]]
    cmd = c["args"].get("command") or json.dumps(c["args"])
    print(f"{i:2d} {r['task']} call {u['call']} {u['kind']}/{u['detail']} -> {u['targets']} paths={u['paths']} lines={u.get('lines')}")
    print("    " + cmd.replace("\n", "\n    ")[:1500])
