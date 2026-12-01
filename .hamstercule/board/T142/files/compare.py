"""T142: compare hamstercule.census (as landed) with T125's prototype, per log and in summary, on what this node
holds; list the events-based sections; draw the 40-unit audit sample (random.Random(127)). Run from the worktree
root after job.sh's census runs."""
import collections
import json
import random
import sys

sys.path.insert(0, ".")
from hamstercule import census, stream  # noqa: E402

F = ".hamstercule/board/T142/files/"
I, O = F + "in/", F + "out/"
RS = census.RS
CL = census.CLASSES


def lines(p):
    return [json.loads(x) for x in open(p).read().strip().split("\n") if x.strip()]


def rs(r):
    return [u for u in r["units"] if u["kind"] in RS]


def per_class(r):
    c = collections.Counter()
    for u in rs(r):
        for k, w in u["targets"].items():
            c[k] += w
    return {k: round(v, 2) for k, v in sorted(c.items())}


def mods(r):
    m = [u for u in r["units"] if u["kind"] == "read" and u["targets"].get("module")]
    return {"n": len(m), "seed_file": sum(bool(u.get("seed_file")) for u in m),
            "seed_sym": sum(bool(u.get("seed_sym")) for u in m), "map_file": sum(bool(u.get("map_file")) for u in m)}


def sig(u):
    return (u["call"], u["kind"], u["detail"], tuple(u["paths"]), tuple(sorted((k, round(w, 3)) for k, w in u["targets"].items())))


def brief(r):
    return {"pre": r["pre_calls"], "first": r["first_edit_call"], "replay": (r.get("replay_before") or {}).get("calls"),
            "units": len(rs(r)), "classes": per_class(r), "mods": mods(r),
            "bytes": round(sum(float(u.get("bytes") or 0) * sum(u["targets"].values()) for u in rs(r)))}


main = lines(O + "census.jsonl")
rows, last = main[:-1], main[-1]
print("== census.jsonl (every log given):", len(rows), "rows; replay_agreement", json.dumps(last["replay_agreement"]))
print("skipped", json.dumps(last["skipped"]))
for r in rows:
    if "error" in r:
        print("ERROR", r)
        continue
    print(" ", r["task"], "pre", r["pre_calls"], "replay", (r["replay_before"] or {}).get("calls"), "units",
          len(rs(r)), "window", r["window"], "seed", r["seed_on"], "map", r["map_on"], "base", (r["base"] or "")[:8],
          "distinct", r.get("distinct_read_bytes"))

# ---- per log: landed module vs T125's original rows vs the prototype re-run here on the same inputs
mod = {r["task"]: r for r in lines(O + "census_t125set.jsonl")[:-1] if "units" in r}
t125 = {r["task"]: r for r in lines(I + "t125_rows.jsonl")}
proto = {r["task"]: r for r in lines(O + "proto_rows.jsonl")}
print("\n== per log, T125-set logs: module | T125 original row | prototype re-run")
for t in sorted(set(mod) | set(proto)):
    for name, src in (("module", mod), ("t125", t125), ("proto", proto)):
        if t in src:
            print(f"  {t} {name:6s}", json.dumps(brief(src[t])))
        else:
            print(f"  {t} {name:6s} (none)")
    if t in mod and t in t125:
        a, b = [sig(u) for u in rs(mod[t])], [sig(u) for u in rs(t125[t])]
        sa, sb = collections.Counter(a), collections.Counter(b)
        only_m, only_t = list((sa - sb).elements()), list((sb - sa).elements())
        print(f"  {t} unit-level: {len(a)} vs {len(b)}; only in module {len(only_m)}, only in T125 {len(only_t)}")
        for x in only_m[:12]:
            print("     +module", x)
        for x in only_t[:12]:
            print("     -t125  ", x)

# ---- T130's window rows (hub owner's logs) vs T125's rows for the same tasks
print("\n== per log, T130's census.jsonl rows (core only, hub owner's logs) vs T125's rows")
for r in lines(I + "t130_census.jsonl")[:-1]:
    if "units" not in r:
        continue
    t = r["task"]
    a, b = brief(r), brief(t125[t]) if t in t125 else None
    print(f"  {t} t130", json.dumps({k: a[k] for k in ("pre", "first", "replay", "units", "classes")}))
    if b:
        print(f"  {t} t125", json.dumps({k: b[k] for k in ("pre", "first", "replay", "units", "classes")}))
        sa, sb = collections.Counter(sig(u) for u in rs(r)), collections.Counter(sig(u) for u in rs(t125[t]))
        om, ot = list((sa - sb).elements()), list((sb - sa).elements())
        print(f"  {t} unit-level: only in T130/module {len(om)}, only in T125 {len(ot)}")
        for x in om[:8]:
            print("     +module", x)
        for x in ot[:8]:
            print("     -t125  ", x)

# ---- summaries on the same 6 logs: module splits.all vs prototype claude_logs_all
ml = lines(O + "census_t125set.jsonl")[-1]
ps = json.load(open(O + "proto_summary.json"))
m, p = ml["splits"]["all"], ps["claude_logs_all"]
print("\n== summary on the same logs: module splits.all vs prototype re-run claude_logs_all")
print("tasks", m["tasks"], p["tasks"])
print("replay", json.dumps(ml["replay_agreement"]), json.dumps(ps["replay_agreement"]))
print("skipped", json.dumps(ml["skipped"]), json.dumps(ps["skipped"]))
for k in ("pre_calls", "units"):
    print(k, json.dumps({x: m[k][x] for x in ("median", "p25", "p75", "min", "max")}),
          json.dumps({x: p[k][x] for x in ("median", "p25", "p75", "min", "max")}))
print("pooled_share module", json.dumps(m["pooled_share"]))
print("pooled_share proto ", json.dumps(p["pooled_share"]))
print("answered (LIGHT) module", json.dumps(m["answered"]))
print("light_upper_bound proto", json.dumps(p["light_upper_bound"]))
print("module_reads_seeded_tasks", json.dumps(m["module_reads_seeded_tasks"]), json.dumps(p["module_reads_seeded_tasks"]))
print("module_reads", json.dumps(m["module_reads"]))
print("module_reads proto", json.dumps(p["module_reads"]))
print("distinct module", json.dumps(m["distinct_read_bytes_per_task"]["module"]),
      json.dumps(p["distinct_read_bytes_per_task"]["module"]))
print("distinct tests ", json.dumps(m["distinct_read_bytes_per_task"]["tests"]),
      json.dumps(p["distinct_read_bytes_per_task"]["tests"]))
print("window split", m and ml["splits"]["window"]["tasks"], ps["claude_logs_window"]["tasks"])

# ---- the landed summary() over T125's own 36 per-log rows (prototype units): does the port's arithmetic reproduce?
print("\n== census.summary() over T125's 36 original rows (the prototype's units; checks the summary/LIGHT port)")
rr = []
for r in t125.values():
    r = dict(r)
    r["units"] = [{"lo": 0, "hi": 0, **u} for u in r["units"]]
    rr.append(r)
s = census.summary(rr)
T = json.load(open(I + "t125_summary.json"))["claude_logs_all"]
print("units", json.dumps(s["units"]), "| T125", json.dumps(T["units"]))
print("pre_calls", json.dumps(s["pre_calls"]), "| T125", json.dumps(T["pre_calls"]))
print("pooled_share", json.dumps(s["pooled_share"]))
print("T125 share  ", json.dumps(T["pooled_share"]))
print("answered", json.dumps(s["answered"]), "| T125 light", json.dumps(T["light_upper_bound"]))
print("module_reads_seeded_tasks", json.dumps(s["module_reads_seeded_tasks"]), "| T125", json.dumps(T["module_reads_seeded_tasks"]))
win = [r for r in rr if r.get("arms")]
sw = census.summary(win)
print("window", sorted(r["task"] for r in win), "answered", json.dumps(sw["answered"]))

# ---- events: measures_before_edit and heartbeats
print("\n== --events sections (census.jsonl last line)")
for prog, v in last.get("measures_before_edit", {}).items():
    print(prog, "n", v["n"], "window n", v["window"]["n"], "calls", json.dumps(v["calls"]), "r+s",
          json.dumps(v["read_plus_search"]), "window r+s", json.dumps(v["window"]["read_plus_search"]))
for prog, v in last.get("heartbeats", {}).items():
    print("heartbeats", prog, json.dumps(v))

# ---- audit sample: 40 units, random.Random(127), from census.jsonl's per-log lines
print("\n== audit sample (random.Random(127), 40 of the read/search/list/ham/git units in census.jsonl)")
pool = [(r, u) for r in rows if "units" in r for u in rs(r)]
print("pool", len(pool))
raw = {}
for r in rows:
    if "units" in r:
        raw[r["task"]] = census._calls(I + "streams/" + r["log"])[1]
out = []
for i, (r, u) in enumerate(random.Random(127).sample(pool, 40)):
    c = raw[r["task"]][u["call"]]
    cmd = c["args"].get("command") or c["args"].get("file_path") or c["args"].get("pattern") or json.dumps(c["args"])
    s1 = (f"{i:2d} {r['task']} call {u['call']} {u['kind']}/{u['detail']} -> {u['targets']} paths={u['paths']} "
          f"lo,hi={u['lo']},{u['hi']} lines={u.get('lines')}\n      {c['name']}: {stream.scrub(str(cmd))[:400]!r}")
    out.append(s1)
    print(s1)
open(O + "audit_sample.txt", "w").write("\n".join(out) + "\n")
