"""T067 analysis of the replay of T051's 61 archived node logs with the landed stream.py (no code changed).

Writes into F: sha.json, summary.json, audit_sample.jsonl and prints a readable summary."""
import hashlib
import io
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, ".")
import hamstercule.stream as S  # noqa: E402

F = Path(sys.argv[1])
PROGS = ("claude", "codex", "agy")
base = json.loads((F / "t051_baseline.json").read_text())
CENSUS = {p: base["totals"][p]["calls"] for p in PROGS}
T051_UNKNOWN = {p: base["totals"][p]["categories"]["unknown"] / base["totals"][p]["calls"] for p in PROGS}
t051_log = {(r["program"], r["log"]): r for r in base["raw_logs"]}

# ---- sha256 of every staged log against T051's manifest
sha, bad = [], []
for m in base["manifest"]:
    path = F / "raw" / m["program"] / m["log"]
    h = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
    ok = h == m["sha256"]
    sha.append({**m, "staged_sha256": h, "identical": ok})
    if not ok:
        bad.append(m["log"])
(F / "sha.json").write_text(json.dumps(sha, indent=1))
print(f"== sha256: {len(sha) - len(bad)}/{len(sha)} identical to T051's manifest; differing: {bad}")

# ---- the replay lines the blueprint's command wrote
lines = [json.loads(x) for x in (F / "replay.jsonl").read_text().splitlines() if x.strip()]
errors = [x for x in lines if "error" in x]
per = {p: {"logs": 0, "calls": 0, "kinds": Counter(), "contains": Counter(), "rules": Counter()} for p in PROGS}
sum_fail, cons_fail, log_cmp = [], [], []
for x in lines:
    if "error" in x:
        continue
    p = x["program"]
    s = per[p]
    s["logs"] += 1
    s["calls"] += x["calls"]
    s["kinds"].update(x["kinds"])
    s["contains"].update(x["contains"])
    for _line, lab, rule in x.get("trace", []):
        s["rules"][(lab, rule)] += 1
    if sum(x["kinds"].values()) != x["calls"] or len(x.get("trace", [])) != x["calls"]:
        sum_fail.append(x["log"])
    # the consistency checks of (C), applied to every replayed run's measure
    problems = []
    if not x["ended"]:
        problems.append("not ended")
    if x["elapsed_ms"] is None or x["elapsed_ms"] <= 0:
        problems.append(f"elapsed_ms={x['elapsed_ms']}")
    if x["first_edit_ms"] is not None and x["elapsed_ms"] is not None and x["first_edit_ms"] > x["elapsed_ms"]:
        problems.append("first_edit_ms > elapsed_ms")
    if x["first_edit_attempt_ms"] is not None and x["first_edit_ms"] is not None \
            and x["first_edit_attempt_ms"] > x["first_edit_ms"]:
        problems.append("attempt after success")
    if problems:
        cons_fail.append({"program": p, "log": x["log"], "problems": problems})
    t = t051_log.get((p, x["log"]))
    log_cmp.append({"program": p, "log": x["log"], "replay_calls": x["calls"],
                    "t051_calls": t["calls"] if t else None,
                    "diff": x["calls"] - t["calls"] if t else None,
                    "unknown": x["kinds"]["unknown"], "mixed": x["kinds"]["mixed"],
                    "first_edit_attempt_ms": x["first_edit_attempt_ms"], "first_edit_ms": x["first_edit_ms"],
                    "elapsed_ms": x["elapsed_ms"], "before_edit": x["before_edit"]})

summary = {"replay_lines": len(lines), "replay_errors": errors, "kinds_sum_failures": sum_fail,
           "measure_consistency_failures": cons_fail, "programs": {}, "logs": log_cmp}
print(f"== replay: {len(lines)} lines, {len(errors)} errors; kinds != calls on {len(sum_fail)} logs {sum_fail}")
print(f"== measure consistency failures: {len(cons_fail)}")
for c in cons_fail:
    print("   ", c)
print("== per program (replay vs T051 census)")
for p in PROGS:
    s = per[p]
    c = s["calls"]
    unk = s["kinds"]["unknown"] / c if c else None
    gap = (c - CENSUS[p]) / CENSUS[p]
    summary["programs"][p] = {"logs": s["logs"], "calls": c, "t051_census": CENSUS[p], "gap": gap,
                              "kinds": dict(s["kinds"]), "contains": dict(s["contains"]),
                              "unknown_share": unk, "t051_research_unknown_share": T051_UNKNOWN[p],
                              "mixed_share": s["kinds"]["mixed"] / c if c else None,
                              "rules": {f"{lab}|{rule}": n for (lab, rule), n in s["rules"].most_common()}}
    print(f"  {p}: logs {s['logs']} calls {c} (T051 {CENSUS[p]}, gap {100 * gap:+.1f}%), "
          f"unknown {100 * unk:.1f}% (T051 research {100 * T051_UNKNOWN[p]:.0f}%), "
          f"mixed {100 * s['kinds']['mixed'] / c:.1f}%, kinds {dict(s['kinds'])}")
    print(f"     unknown by rule: {[(r, n) for (lab, r), n in s['rules'].most_common() if lab == 'unknown'][:12]}")
print("== logs whose replayed calls differ from T051's count")
for r in log_cmp:
    if r["diff"]:
        print("   ", r["program"], r["log"], r["replay_calls"], "vs", r["t051_calls"])

# ---- a second replay that keeps each call's full arguments (for the audit) and, as a check of (B), one with the
# task's worktree as root (the node always has one; `replay` has none, so it skips absolute paths)
cap = []
_classify, _started = S.classify, S.Activity.started
last = [None]


def classify(name, args):
    last[0] = (name, args)
    return _classify(name, args)


def started(self, line, kind=None, child=False, timed=True):
    if getattr(self, "capture", None) is not None:
        self.capture.append({"name": last[0][0] if last[0] else None, "args": last[0][1] if last[0] else None,
                             "line": line, "label": S.label(kind) if kind else "unknown",
                             "rule": kind.rule if kind else None, "child": child})
    return _started(self, line, kind, child, timed)


S.classify, S.Activity.started = classify, started
ROOT = re.compile(rb'(/[^"\s\\]*?/\.ham-node/wt/T\d+\.do[\w.]*)')


def rerun(program, path, root=None):
    data = path.read_bytes()
    now = [None]
    act = S.Activity(root=root, trace=[], clock=lambda: now[0])
    act.capture = []
    s = S.Stream(program, act, repeats=0, root=root)
    for raw in data.split(b"\n"):
        try:
            ts = S.when(json.loads(raw))
        except ValueError:
            ts = None
        if ts is not None:
            now[0] = ts if now[0] is None else max(now[0], ts)
            if act.t0 is None:
                act.t0 = ts
        s.feed(raw + b"\n")
    s.close()
    return act


def cut(v, n=400):
    if isinstance(v, str):
        return v if len(v) <= n else v[:n] + f"...[{len(v)} chars]"
    if isinstance(v, dict):
        return {k: cut(x, 1500 if k in ("command", "CommandLine", "cmd") else n) for k, x in v.items()}
    if isinstance(v, list):
        return [cut(x, n) for x in v[:20]]
    return v


by_line = {(x["program"], x["log"]): x for x in lines if "error" not in x}
mismatch, rooted, audit = [], {}, []
for p in PROGS:
    pool = []
    for path in sorted((F / "raw" / p).glob("*.json")):
        act = rerun(p, path)
        rep = by_line[(p, path.name)]
        if [[c["line"], c["label"], c["rule"]] for c in act.capture] != rep["trace"]:
            mismatch.append(path.name)
        for i, c in enumerate(act.capture):
            pool.append({"program": p, "log": path.name, "ordinal": i, **c})
        m = ROOT.search(path.read_bytes())
        root = m.group(1).decode() if m else None
        ract = rerun(p, path, root)
        meas = ract.measure()
        first = None
        if meas["first_edit_attempt_ms"] is not None:
            # the first call that is a project edit under this root
            for i, c in enumerate(ract.capture):
                k = S.classify(c["name"], c["args"]) if c["name"] else None
                if k and ract.project_edit(k):
                    first = {"ordinal": i, "line": c["line"], "rule": c["rule"]}
                    break
        rooted[f"{p}/{path.name}"] = {"root": root, "first_edit_attempt_ms": meas["first_edit_attempt_ms"],
                                      "first_edit_ms": meas["first_edit_ms"], "elapsed_ms": meas["elapsed_ms"],
                                      "calls": meas["calls"], "first_edit_call": first}
    rng = random.Random(56)
    shell = [c for c in pool if c["name"] in S.SHELL_TOOLS]
    pick = rng.sample(shell, 10)
    ids = {(c["log"], c["ordinal"]) for c in pick}
    rest = [c for c in pool if (c["log"], c["ordinal"]) not in ids]
    pick += rng.sample(rest, 20)
    for n, c in enumerate(pick):
        audit.append({"id": f"{p}-{n:02d}", "program": p, "log": c["log"], "ordinal": c["ordinal"],
                      "tool": c["name"], "args": cut(c["args"]), "classifier_label": c["label"], "rule": c["rule"]})
    print(f"== audit pool {p}: {len(pool)} calls, {len(shell)} shell; sampled 30 ({sum(c['name'] in S.SHELL_TOOLS for c in pick)} shell)")
print(f"== capture replay traces differing from the blueprint replay: {mismatch}")
with open(F / "audit_sample.jsonl", "w") as f:
    for a in audit:
        f.write(json.dumps(a) + "\n")

print("== (B) first edit, claude")
for log, target in (("T017.do.1.json", 391906), ("T046.do.1.2.json", 114301)):
    x = by_line[("claude", log)]
    r = rooted[f"claude/{log}"]
    summary.setdefault("B", {})[log] = {"target_ms": target, "replay": {k: x[k] for k in (
        "first_edit_attempt_ms", "first_edit_ms", "elapsed_ms", "before_edit")}, "rooted": r}
    d = lambda v: "n/a" if v is None else f"{v - target:+d} ms"
    print(f"  {log}: replay (no root) attempt {x['first_edit_attempt_ms']} ({d(x['first_edit_attempt_ms'])}), "
          f"success {x['first_edit_ms']}; with root {r['root']}: attempt {r['first_edit_attempt_ms']} "
          f"({d(r['first_edit_attempt_ms'])}), success {r['first_edit_ms']}, first edit call {r['first_edit_call']}")
summary["rooted"] = rooted
summary["capture_mismatch"] = mismatch
none_root = sum(1 for v in rooted.values() if v["first_edit_attempt_ms"] is None)
none_plain = sum(1 for x in log_cmp if x["first_edit_attempt_ms"] is None)
print(f"== logs without a first edit attempt: replay as shipped {none_plain}/{len(log_cmp)}, with root {none_root}/{len(rooted)}")
(F / "summary.json").write_text(json.dumps(summary, indent=1, default=str))
