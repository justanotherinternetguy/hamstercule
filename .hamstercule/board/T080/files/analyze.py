"""T080: loop 2 test of track `measure-v2` (blueprint .hamstercule/board/T073/blueprint.json), steps (0), (3), (4).

Run from the worktree root by test.sh, after the v1 and v2 replays: python3 F/analyze.py F
Reads F/raw/, F/manifest.json, F/t051_baseline.json, F/out/replay-v1.jsonl, F/out/replay-v2.jsonl.
Writes into F/out: sha.json, summary.json, changes.json, first_edits.json, audit_blind.jsonl (no labels) and
audit_key.json (labels; not to be read before the hand labels exist). Prints only aggregates, never a sampled
call's label, so that the job log can be read before the blind audit."""
import hashlib
import importlib.util
import io
import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, ".")
import hamstercule.stream as S2  # noqa: E402

F = Path(sys.argv[1])
O = F / "out"
spec = importlib.util.spec_from_file_location("stream_v1", F / "stream_v1.py")
S1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S1)
PROGS = ("claude", "codex", "agy")
ALLOWED = {"shell.sort-o", "shell.uniq-out"}        # the v1-subset invariant's named exceptions
print(f"== v1 CLASSIFIER {S1.CLASSIFIER}, v2 CLASSIFIER {S2.CLASSIFIER}, v2 RULES_DIGEST {S2.RULES_DIGEST}")

# ---- (0) every staged log against the manifest
manifest = json.loads((F / "manifest.json").read_text())
sha, bad, missing = [], [], []
for m in manifest:
    path = F / "raw" / m["program"] / m["log"]
    h = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
    if h is None:
        missing.append(f"{m['program']}/{m['log']}")
    elif h != m["sha256"]:
        bad.append(f"{m['program']}/{m['log']}")
    sha.append({**m, "staged_sha256": h, "identical": h == m["sha256"]})
(O / "sha.json").write_text(json.dumps(sha, indent=1))
print(f"== (0) sha256: {sum(s['identical'] for s in sha)}/{len(sha)} identical to the manifest; "
      f"missing {missing}; differing {bad}")

# ---- the census
base = json.loads((F / "t051_baseline.json").read_text())
CENSUS = {p: base["totals"][p]["calls"] for p in PROGS}
t051_log = {(r["program"], r["log"]): r["calls"] for r in base["raw_logs"]}


def load(name):
    return [json.loads(x) for x in (O / name).read_text().splitlines() if x.strip()]


R1 = {(x["program"], x["log"]): x for x in load("replay-v1.jsonl")}
R2 = {(x["program"], x["log"]): x for x in load("replay-v2.jsonl")}
print(f"== replay lines: v1 {len(R1)}, v2 {len(R2)}; errors v1 {sum('error' in x for x in R1.values())}, "
      f"v2 {sum('error' in x for x in R2.values())}")

summary = {"programs": {}, "sha": {"identical": sum(s["identical"] for s in sha), "n": len(sha),
                                   "missing": missing, "differing": bad}}

# ---- (3a,b) unknown share, kinds sums, census
sum_fail, census_fail = {"v1": [], "v2": []}, []
for p in PROGS:
    row = {}
    for tag, R in (("v1", R1), ("v2", R2)):
        k, calls, logs = Counter(), 0, 0
        rules = Counter()
        for (pp, log), x in R.items():
            if pp != p or "error" in x:
                continue
            logs += 1
            calls += x["calls"]
            k.update(x["kinds"])
            if sum(x["kinds"].values()) != x["calls"] or len(x.get("trace", [])) != x["calls"]:
                sum_fail[tag].append(f"{p}/{log}")
            for _l, lab, rule in x.get("trace", []):
                if lab == "unknown":
                    rules[rule] += 1
        row[tag] = {"logs": logs, "calls": calls, "kinds": dict(k), "unknown": k["unknown"],
                    "unknown_share": k["unknown"] / calls if calls else None,
                    "unknown_by_rule": dict(rules.most_common())}
    for (pp, log), x in R2.items():
        if pp == p and "error" not in x and x["calls"] != t051_log.get((p, log)):
            census_fail.append({"log": f"{p}/{log}", "v2": x["calls"], "t051": t051_log.get((p, log))})
    row["census"] = CENSUS[p]
    row["census_equal"] = row["v2"]["calls"] == CENSUS[p]
    row["root_sources"] = dict(Counter(x.get("root_source") for (pp, _), x in R2.items() if pp == p))
    summary["programs"][p] = row
    print(f"  {p}: logs {row['v2']['logs']}; calls v1 {row['v1']['calls']} v2 {row['v2']['calls']} census "
          f"{CENSUS[p]}; unknown v1 {row['v1']['unknown']} ({100 * row['v1']['unknown_share']:.1f}%) -> v2 "
          f"{row['v2']['unknown']} ({100 * row['v2']['unknown_share']:.1f}%); root_source {row['root_sources']}")
    print(f"     v2 unknown by rule: {list(row['v2']['unknown_by_rule'].items())[:10]}")
    print(f"     v2 kinds {row['v2']['kinds']}")
summary["kinds_sum_failures"] = sum_fail
summary["census_failures"] = census_fail
print(f"== (3b) kinds != calls (or trace length != calls): v1 {sum_fail['v1']}, v2 {sum_fail['v2']}; "
      f"logs whose v2 calls differ from T051's census: {census_fail}")


# ---- per-call capture, with full arguments and each call's project-edit status
def patched(M, rows):
    oc, os_ = M.classify, M.Activity.started
    last = [None]

    def classify(name, args):
        k = oc(name, args)
        last[0] = (name, args, k)
        return k

    def started(self, line, kind=None, child=False, timed=True):
        L = last[0]
        same = L is not None and kind is not None and L[2] is kind
        k = kind if isinstance(kind, M.Kind) else M.Kind(M.UNKNOWN, "none", ())
        rows.append({"name": L[0] if same else None, "args": L[1] if same else None, "line": line,
                     "label": M.label(k), "rule": k.rule, "kinds": sorted(k.kinds), "paths": list(k.paths),
                     "timed": timed, "child": child, "pe": bool(timed and self.project_edit(k)),
                     "root": self.root})
        return os_(self, line, kind, child, timed)
    M.classify, M.Activity.started = classify, started
    return lambda: (setattr(M, "classify", oc), setattr(M.Activity, "started", os_))


def via_replay(M, program, path):
    rows = []
    undo = patched(M, rows)
    buf = io.StringIO()
    try:
        M.replay(program, [str(path)], calls=True, out=buf)
    finally:
        undo()
    return json.loads(buf.getvalue()), rows


def rooted(M, program, path, root):
    """v1 with a given root (a92090f's replay takes none): the same loop as its replay()."""
    rows = []
    undo = patched(M, rows)
    try:
        data = path.read_bytes()
        now = [None]
        act = M.Activity(root=root, trace=[], clock=lambda: now[0])
        s = M.Stream(program, act, repeats=0, root=root)
        for raw in data.split(b"\n"):
            try:
                ts = M.when(json.loads(raw))
            except ValueError:
                ts = None
            if ts is not None:
                now[0] = ts if now[0] is None else max(now[0], ts)
                if act.t0 is None:
                    act.t0 = ts
            s.feed(raw + b"\n")
        s.close()
    finally:
        undo()
    return act.measure(), rows


def show(r):
    if r is None:
        return None
    return {k: r[k] for k in ("line", "label", "rule", "paths", "pe")}


pool, changes, first_edits, mismatch, unpaired = {p: [] for p in PROGS}, [], {}, [], 0
for p in PROGS:
    for path in sorted((F / "raw" / p).glob("*.json")):
        said2, rows2 = via_replay(S2, p, path)
        said1, rows1 = via_replay(S1, p, path)
        if [[r["line"], r["label"], r["rule"]] for r in rows2] != R2[(p, path.name)]["trace"]:
            mismatch.append(f"v2 {p}/{path.name}")
        if [[r["line"], r["label"], r["rule"]] for r in rows1] != R1[(p, path.name)]["trace"]:
            mismatch.append(f"v1 {p}/{path.name}")
        root = said2["root"]
        meas1r, rows1r = rooted(S1, p, path, root)
        unpaired += sum(r["name"] is None for r in rows2)
        if len(rows1) != len(rows2):
            mismatch.append(f"length {p}/{path.name} {len(rows1)} != {len(rows2)}")
        for i, (a, b) in enumerate(zip(rows1, rows2)):
            ar = rows1r[i] if i < len(rows1r) else None
            rec = {"program": p, "log": path.name, "ordinal": i, "name": b["name"], "args": b["args"],
                   "v1": a["label"], "v1_rule": a["rule"], "v2": b["label"], "v2_rule": b["rule"],
                   "v2_kinds": b["kinds"], "v2_paths": b["paths"], "v2_pe": b["pe"], "v1_pe": a["pe"],
                   "v1_rooted_pe": ar["pe"] if ar else None, "timed": b["timed"]}
            pool[p].append(rec)
            if a["label"] != b["label"] or rec["v1_rooted_pe"] != b["pe"]:
                changes.append({k: v for k, v in rec.items() if k != "args"} | {"line": b["line"]})
        f1 = next((r for r in rows1 if r["pe"]), None)
        f1r = next((r for r in rows1r if r["pe"]), None)
        f2i = next((i for i, r in enumerate(rows2) if r["pe"]), None)
        first_edits[f"{p}/{path.name}"] = {
            "root": root, "root_source": said2["root_source"],
            "v1": {"first_edit_attempt_ms": said1["first_edit_attempt_ms"], "first_edit_ms": said1["first_edit_ms"],
                   "call": show(f1)},
            "v1_rooted": {"first_edit_attempt_ms": meas1r["first_edit_attempt_ms"],
                          "first_edit_ms": meas1r["first_edit_ms"], "call": show(f1r)},
            "v2": {"first_edit_attempt_ms": said2["first_edit_attempt_ms"], "first_edit_ms": said2["first_edit_ms"],
                   "elapsed_ms": said2["elapsed_ms"], "ordinal": f2i,
                   "call": show(rows2[f2i]) if f2i is not None else None,
                   "v1_label_of_that_call": rows1[f2i]["label"] if f2i is not None else None,
                   "v1_rooted_pe_of_that_call": rows1r[f2i]["pe"] if f2i is not None else None}}
print(f"== capture: traces differing from the replay lines: {mismatch}; v2 calls whose args were not paired: "
      f"{unpaired}")
(O / "first_edits.json").write_text(json.dumps(first_edits, indent=1))

# ---- (3c) T017 / T046
summary["B"] = {}
print("== (3c) claude first edits, v2 replay without --root, against T051")
for log, target in (("T017.do.1.json", 391906), ("T046.do.1.2.json", 114301)):
    x2, x1 = R2[("claude", log)], R1[("claude", log)]
    d = lambda v: None if v is None else v - target
    summary["B"][log] = {"target_ms": target, "v2_first_edit_ms": x2["first_edit_ms"],
                         "v2_attempt_ms": x2["first_edit_attempt_ms"], "v2_delta_ms": d(x2["first_edit_ms"]),
                         "v1_first_edit_ms": x1["first_edit_ms"], "v1_delta_ms": d(x1["first_edit_ms"]),
                         "root_source": x2["root_source"], "root": x2["root"]}
    print(f"  {log}: v2 {x2['first_edit_ms']} ms (delta {d(x2['first_edit_ms'])} ms, attempt "
          f"{x2['first_edit_attempt_ms']}), root_source {x2['root_source']}; v1 {x1['first_edit_ms']} "
          f"(delta {d(x1['first_edit_ms'])})")

# ---- (3d) null first edits among claude do logs
nulls = {}
for tag in ("v1", "v1_rooted", "v2"):
    nulls[tag] = sorted(k.split("/", 1)[1] for k, v in first_edits.items()
                        if k.startswith("claude/") and ".do." in k and v[tag]["first_edit_ms"] is None)
summary["null_first_edit_claude_do"] = nulls
summary["T037"] = first_edits["claude/T037.do.1.json"]
print(f"== (3d) claude do logs with null first_edit_ms: v1 {len(nulls['v1'])} {nulls['v1']}; "
      f"v1 with v2's root {len(nulls['v1_rooted'])} {nulls['v1_rooted']}; v2 {len(nulls['v2'])} {nulls['v2']}")
print(f"  T037: v1 {first_edits['claude/T037.do.1.json']['v1']['first_edit_ms']}, v2 "
      f"{first_edits['claude/T037.do.1.json']['v2']['first_edit_ms']} ms")
for p in ("codex", "agy"):
    n = {t: sum(1 for k, v in first_edits.items() if k.startswith(p + "/") and v[t]["first_edit_ms"] is None)
         for t in ("v1", "v1_rooted", "v2")}
    summary.setdefault("null_first_edit_other", {})[p] = n
    print(f"  {p}: null first edits {n}")

# ---- (3f,g) label changes and the v1-subset invariant
lab_changes = [c for c in changes if c["v1"] != c["v2"]]
by = Counter((c["program"], c["v1"], c["v2"], c["v2_rule"]) for c in lab_changes)
unexpected = [c for c in lab_changes if c["v1"] != "unknown" and c["v2_rule"] not in ALLOWED]
pe_changes = [c for c in changes if c["v1"] == c["v2"] and c["v1_rooted_pe"] != c["v2_pe"]]
(O / "changes.json").write_text(json.dumps({"label_changes": lab_changes, "project_edit_changes_same_label":
                                            pe_changes, "unexpected": unexpected}, indent=1, default=str))
summary["label_changes"] = {f"{p}|{a}->{b}|{r}": n for (p, a, b, r), n in sorted(by.items())}
summary["invariant"] = {"label_changes": len(lab_changes), "from_non_unknown": sum(c["v1"] != "unknown"
                                                                                   for c in lab_changes),
                        "allowed_exceptions": sum(c["v1"] != "unknown" and c["v2_rule"] in ALLOWED
                                                  for c in lab_changes),
                        "unexpected": len(unexpected),
                        "project_edit_flips_same_label": len(pe_changes)}
print(f"== (3f) label changes v1 -> v2: {len(lab_changes)} calls")
for (p, a, b, r), n in sorted(by.items(), key=lambda kv: (-kv[1], kv[0])):
    print(f"   {n:4d}  {p}: {a} -> {b}  [{r}]")
print(f"== (3g) v1-subset invariant: {summary['invariant']}")
for c in unexpected:
    print("   UNEXPECTED", c["program"], c["log"], c["ordinal"], c["v1"], "->", c["v2"], c["v2_rule"], c["line"])
for c in pe_changes:
    print("   project-edit flip (same label)", c["program"], c["log"], c["ordinal"], c["v2"], c["v2_rule"],
          "v1_rooted_pe", c["v1_rooted_pe"], "v2_pe", c["v2_pe"], c["v2_paths"], c["line"])

# ---- (4) the blind audit sample
rng = random.Random(2)
picked = {}
for p in PROGS:
    for r in rng.sample(pool[p], 30):
        picked[(p, r["log"], r["ordinal"])] = {"rec": r, "random": True, "new_edit": False}
new = [r for p in PROGS for r in pool[p] if r["v2"] == "edit" and r["v1"] != "edit"]
new_total = len(new)
if len(new) > 60:
    new = random.Random(2).sample(new, 60)
for r in new:
    key = (r["program"], r["log"], r["ordinal"])
    picked.setdefault(key, {"rec": r, "random": False, "new_edit": False})["new_edit"] = True
order = sorted(picked)
random.Random(2).shuffle(order)


def text(r):
    a = r["args"]
    if isinstance(a, str):
        try:
            a = json.loads(a)
        except ValueError:
            pass
    if r["name"] in S2.SHELL_TOOLS and isinstance(a, dict):
        for k in S2.SHELL_TOOLS[r["name"]]:
            if isinstance(a.get(k), (str, list)):
                v = a[k]
                return " ".join(map(str, v)) if isinstance(v, list) else v
    if isinstance(a, (list, str)) and r["name"] in S2.SHELL_TOOLS:
        return " ".join(map(str, a)) if isinstance(a, list) else a
    if isinstance(a, dict):
        a = {k: (v if not isinstance(v, str) or len(v) <= 300 else v[:300] + f"...[{len(v)} chars]")
             for k, v in a.items()}
    return json.dumps(a, default=str)


def clip(s, n=5000):
    return s if len(s) <= n else s[:3000] + f"\n...[{len(s) - 4500} chars elided]...\n" + s[-1500:]


key = {}
with open(O / "audit_blind.jsonl", "w") as f:
    for n, k in enumerate(order):
        e = picked[k]
        r = e["rec"]
        aid = f"A{n:03d}"
        f.write(json.dumps({"id": aid, "program": r["program"], "tool": r["name"], "text": clip(text(r))}) + "\n")
        key[aid] = {"program": r["program"], "log": r["log"], "ordinal": r["ordinal"], "random": e["random"],
                    "new_edit": e["new_edit"], "v1": r["v1"], "v1_rule": r["v1_rule"], "v2": r["v2"],
                    "v2_rule": r["v2_rule"], "v2_kinds": r["v2_kinds"], "v2_paths": r["v2_paths"],
                    "v2_pe": r["v2_pe"], "v1_rooted_pe": r["v1_rooted_pe"]}
(O / "audit_key.json").write_text(json.dumps(key, indent=1))
summary["audit"] = {"sampled": len(order), "random": sum(e["random"] for e in picked.values()),
                    "new_edit_total": new_total, "new_edit_sampled": len(new)}
print(f"== (4) audit sample: {summary['audit']} (labels in audit_key.json, not printed)")
(O / "summary.json").write_text(json.dumps(summary, indent=1, default=str))
