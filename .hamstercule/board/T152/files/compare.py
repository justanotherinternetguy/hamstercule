"""T152: CLASSIFIER 3 against 2 (HEAD 97b71aff) and 1 (a92090f) on every saved Claude log, and the task's examples.

Run from the worktree root: python3 F/compare.py F. Reads F/in/stream_v{1,2}.py and F/in/raw/*.json; writes
F/out/compare.json and prints a summary. Every call a replay classifies is recorded, then classified again by each
version, so the three see the same (name, args)."""
import importlib.util
import io
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, ".")
import hamstercule.stream as S3  # noqa: E402

F = Path(sys.argv[1])
O = F / "out"
O.mkdir(exist_ok=True)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


S1, S2 = load("stream_v1", F / "in" / "stream_v1.py"), load("stream_v2", F / "in" / "stream_v2.py")
print(f"== CLASSIFIER v1 {S1.CLASSIFIER}, v2 {S2.CLASSIFIER} {S2.RULES_DIGEST}, "
      f"new {S3.CLASSIFIER} {S3.RULES_DIGEST}")

lab = lambda S, cmd: (lambda k: (S.label(k), k.rule, list(k.paths)))(S.classify("Bash", {"command": cmd}))
EXAMPLES = [
    "(git cat-file -e x || git fetch o); git show x",
    'for f in a b; do echo "$f: $(grep -rnw foo $f)"; done',
]
for t in json.loads((F / "examples.json").read_text()):
    EXAMPLES.append(t)
print("== examples: v1 | v2 | v3")
for cmd in EXAMPLES:
    print(f"  {cmd[:90]!r}\n     {lab(S1, cmd)} | {lab(S2, cmd)} | {lab(S3, cmd)}")

# ---- every call of every saved Claude log
# The hub's attachment quota was full: in/calls.jsonl holds every tool_use of the 82 logs (jq-extracted), and in/raw
# only the logs whose first edit is worth replaying (T037, T041), tool results and Write/Edit bodies blanked.
calls, fe = [], {}
for log in sorted((F / "in" / "raw").glob("*.json")):
    out3, out2 = io.StringIO(), io.StringIO()
    S3.replay("claude", [log], out=out3)
    S2.replay("claude", [log], out=out2)
    l2, l3 = json.loads(out2.getvalue()), json.loads(out3.getvalue())
    fe[log.name] = (l2.get("first_edit_ms"), l3.get("first_edit_ms"))
by_log = {}
for line in (F / "in" / "calls.jsonl").read_text().splitlines():
    c = json.loads(line)
    by_log.setdefault(c["log"], []).append((c["name"], c["input"]))
for log, rec in sorted(by_log.items()):
    for i, (name, args) in enumerate(rec):
        k1, k2, k3 = S1.classify(name, args), S2.classify(name, args), S3.classify(name, args)
        calls.append({"log": log, "i": i, "name": name,
                      "cmd": (args.get("command") if isinstance(args, dict) else str(args))
                      if name in S3.SHELL_TOOLS else None,
                      "v1": S1.label(k1), "v2": S2.label(k2), "v3": S3.label(k3),
                      "r2": k2.rule, "r3": k3.rule, "p2": list(k2.paths), "p3": list(k3.paths),
                      "k2": sorted(k2.kinds), "k3": sorted(k3.kinds)})

print(f"== logs {len(by_log)}, calls {len(calls)}, replayed {len(fe)}")
for v in ("v1", "v2", "v3"):
    c = Counter(x[v] for x in calls)
    print(f"  {v}: unknown {c['unknown']} ({100 * c['unknown'] / max(1, len(calls)):.1f}%), labels {dict(c)}")
print("  v2 unknown by rule:", dict(Counter(x["r2"] for x in calls if x["v2"] == "unknown").most_common()))
print("  v3 unknown by rule:", dict(Counter(x["r3"] for x in calls if x["v3"] == "unknown").most_common()))

known_to_unknown = [x for x in calls if x["v2"] != "unknown" and x["v3"] == "unknown"]
kinds_changed = [x for x in calls if x["v2"] != "unknown" and x["v3"] != "unknown" and x["k2"] != x["k3"]]
paths_changed = [x for x in calls if x["v2"] != "unknown" and x["k2"] == x["k3"] and x["p2"] != x["p3"]]
newly = [x for x in calls if x["v2"] == "unknown" and x["v3"] != "unknown"]
v1_lost = [x for x in calls if x["v1"] != "unknown" and x["v3"] == "unknown"]
v1_v2_lost = [x for x in calls if x["v1"] != "unknown" and x["v2"] == "unknown"]
print(f"== invariants: v2 known -> v3 unknown {len(known_to_unknown)}; v2 known kinds -> other known kinds "
      f"{len(kinds_changed)}; same kinds, other paths {len(paths_changed)}")
for x in known_to_unknown + kinds_changed + paths_changed:
    print(f"  {x['log']} #{x['i']} {x['name']}: v2 {x['k2']} {x['r2']} {x['p2']} -> v3 {x['k3']} {x['r3']} {x['p3']}"
          f"\n     {str(x['cmd'])[:200]!r}")
print(f"== v2 unknown -> v3 known: {len(newly)}, by v2 rule {dict(Counter(x['r2'] for x in newly))}, "
      f"by v3 label {dict(Counter(x['v3'] for x in newly))}")
for x in newly:
    print(f"  {x['log']} #{x['i']} {x['r2']} -> {x['v3']} {x['r3']} {x['p3']}: {str(x['cmd'])[:140]!r}")
print(f"== v1 known -> v2 unknown: {len(v1_v2_lost)}; v1 known -> v3 unknown: {len(v1_lost)}")
for x in v1_v2_lost:
    print(f"  {x['log']} #{x['i']} v1 {x['v1']} v2 {x['r2']} v3 {x['v3']} {x['r3']}: {str(x['cmd'])[:140]!r}")
for x in v1_lost:
    print(f"  still lost: {x['log']} #{x['i']} v1 {x['v1']} v3 {x['r3']}: {str(x['cmd'])[:140]!r}")
v1_label_diff = [x for x in calls if x["v1"] != "unknown" and x["v3"] != "unknown" and x["v1"] != x["v3"]
                 and x["v1"] == x["v2"]]
print(f"== v1 label = v2 label but v3 differs: {len(v1_label_diff)}")
for x in v1_label_diff:
    print(f"  {x['log']} #{x['i']} {x['v1']} -> {x['v3']} {x['r3']}: {str(x['cmd'])[:140]!r}")
moved = {k: v for k, v in fe.items() if v[0] != v[1]}
print(f"== first_edit_ms v2 -> v3 changed on {len(moved)} logs: {moved}")
print(f"   null first edit: v2 {sum(v[0] is None for v in fe.values())}, v3 {sum(v[1] is None for v in fe.values())}")
(O / "compare.json").write_text(json.dumps({"first_edit_ms": fe, "known_to_unknown": known_to_unknown,
                                            "kinds_changed": kinds_changed, "paths_changed": paths_changed,
                                            "newly_known": newly, "v1_lost": v1_lost}, indent=1))
