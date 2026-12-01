#!/usr/bin/env python3
"""T117: the test T112's blueprint asks of the evidence pack (T113, landed 85058f3). Pure stdlib.

Run from the job root (the worktree's files at HEAD) with PYTHONPATH=$PWD, so `hamstercule` is the worktree's and not
the executor's own (K114). Inputs in files/_in/ (K039): repo.bundle (HEAD 85058f3, history through 53bc0b3), board/
(Tnnn.json + Tnnn/report.md), seed_53bc0b3.py, t099_units.jsonl. Everything it measures goes to files/out/.

(a) clone the bundle twice: r_base at 53bc0b3 (T099's slice), r_head at HEAD
(b) `python3 -m hamstercule.seed replay` on r_base at --pack 0/4500/6000/9000 and on r_head at 0/4500/6000/9000 with the
    new code; the same replay without --pack with the old code (53bc0b3's package) on both clones
(c) today's seed text: old seed.py (files/_in/seed_53bc0b3.py) against the new one on every landed task, and choose()
    with seed_pack unset / 0 / False / "0" against the old choose(); with seed_pack = 6000 the pack is appended
(d) every body/signature entry at 4500/6000/9000 on r_base: its `:start-end` is an AST def/async def/class (or a
    Markdown heading section) of that file at the task's parent, its header and body match the file, its pack fits
(e) the budget table, plus T099's pre-edit read units scored against the landed pack
"""
import ast
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path.cwd()
F = Path(__file__).resolve().parent
IN, OUT = F / "_in", F / "out"
BOARD = IN / "board"
BASE = "53bc0b3"
BUDGETS = (0, 4500, 6000, 9000)
CUT, FRESH = 72, 89
T0 = time.time()
OUT.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(ROOT))
from hamstercule import seed as new  # noqa: E402

assert Path(new.__file__).resolve().is_relative_to(ROOT.resolve()), new.__file__
spec = importlib.util.spec_from_file_location("hamstercule._seed_53bc0b3", IN / "seed_53bc0b3.py")
old = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = old
spec.loader.exec_module(old)

R = {"env": {"python": sys.version.split()[0], "host": os.uname().nodename, "new_seed": new.__file__,
             "old_seed": old.__file__}, "errors": []}


def log(*a):
    print(f"[{time.time() - T0:6.1f}s]", *a, flush=True)


def git(*a, cwd=None):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout


def num(tid):
    return int(re.sub(r"\D", "", tid) or 0)


def guarded(name):
    def wrap(fn):
        def run(*a, **k):
            try:
                return fn(*a, **k)
            except Exception:
                tb = traceback.format_exc()
                R["errors"].append({"step": name, "trace": tb})
                log(f"ERROR in {name}:\n{tb}")
        return run
    return wrap

# --------------------------------------------------------------------------- (a) clones


tmp = Path(tempfile.mkdtemp(prefix="t117_"))
r_base, r_head = tmp / "r_base", tmp / "r_head"
git("clone", "-q", str(IN / "repo.bundle"), str(r_base))
git("-c", "advice.detachedHead=false", "checkout", "-q", BASE, cwd=r_base)
git("clone", "-q", str(IN / "repo.bundle"), str(r_head))
git("update-ref", "refs/heads/ham/main", "HEAD", cwd=r_base)        # for choose(): the hub's ham/main is HEAD here
R["commits"] = {"r_base": git("rev-parse", "HEAD", cwd=r_base).strip(),
                "r_head": git("rev-parse", "HEAD", cwd=r_head).strip()}
log("clones", R["commits"])

# --------------------------------------------------------------------------- (b) replays, in parallel


def replay_cmd(repo, b, out, code):
    cmd = [sys.executable, "-m", "hamstercule.seed", "replay", "--repo", str(repo), "--board", str(BOARD),
           "--out", str(out)] + (["--pack", str(b)] if b else [])
    return cmd, dict(os.environ, PYTHONPATH=str(code))


procs = {}
for tag, repo in (("base", r_base), ("head", r_head)):
    for b in BUDGETS:
        cmd, env = replay_cmd(repo, b, OUT / f"{tag}_{b}.json", ROOT)
        procs[f"{tag}_{b}"] = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                               stderr=subprocess.STDOUT, text=True)
    cmd, env = replay_cmd(repo, 0, OUT / f"old_{tag}_0.json", r_base)    # 53bc0b3's own package, its own replay
    procs[f"old_{tag}_0"] = subprocess.Popen(cmd, cwd=r_base, env=env, stdout=subprocess.PIPE,
                                             stderr=subprocess.STDOUT, text=True)
log("replays started:", ", ".join(procs))

# --------------------------------------------------------------------------- (c) today's seed text, old against new


@guarded("identity")
def identity(repo, tag):
    to, tn = old.landed_tasks(repo, BOARD), new.landed_tasks(repo, BOARD)
    rows = []
    for i, t in enumerate(tn):
        fo, fn = old.index(repo, t["parent"]), new.index(repo, t["parent"])
        so = old.rank(t["title"], t["body"], fo, to[:i])
        sn = new.rank(t["title"], t["body"], fn, tn[:i])
        so["head"] = sn["head"] = t["parent"]
        order = sn.pop("order", None)
        xo, xn = old.text(so), new.text(sn)
        rows.append({"id": t["id"], "gold": bool([p for p in t["changed"] if p in fn]), "same_text": xo == xn,
                     "same_seed": so == sn, "bytes": len(xn.encode()), "pack_key": "pack" in sn,
                     "order_len": len(order or []), "pack_header_in_text": "## Code to start from" in xn})
    out = {"tasks": len(rows), "with_gold": sum(r["gold"] for r in rows), "landed_lists_equal": to == tn,
           "same_text": sum(r["same_text"] for r in rows), "same_seed_minus_order": sum(r["same_seed"] for r in rows),
           "max_bytes": max(r["bytes"] for r in rows), "over_1500": sum(r["bytes"] > 1500 for r in rows),
           "pack_key": sum(r["pack_key"] for r in rows), "pack_header": sum(r["pack_header_in_text"] for r in rows),
           "differ": [r["id"] for r in rows if not (r["same_text"] and r["same_seed"])]}
    R[f"identity_{tag}"] = out
    log(f"identity {tag}:", json.dumps(out))


class WS:
    """What choose() reads of a Workspace: root, p(), read_json() and (maybe) cfg."""
    def __init__(self, root, d, cfg="absent"):
        self.root, self._d = root, Path(d)
        if cfg != "absent":
            self.cfg = cfg

    def p(self, *a):
        return self._d.joinpath(*a)

    def read_json(self, p):
        try:
            return json.loads(Path(p).read_text())
        except (OSError, ValueError):
            return None


@guarded("choose")
def choose_check(repo):
    tasks = new.landed_tasks(repo, BOARD)
    offs = {"no cfg": "absent", "cfg {}": {}, "board {}": {"board": {}}, "seed_pack 0": {"board": {"seed_pack": 0}},
            "seed_pack False": {"board": {"seed_pack": False}}, "seed_pack '0'": {"board": {"seed_pack": "0"}}}
    res = {k: {"same_dict": 0, "same_text": 0, "pack_key": 0} for k in offs}
    on = {"n": 0, "pack": 0, "prefix_same": 0, "pack_bytes_max": 0, "over_budget": 0, "header_once": 0}
    for t in tasks:
        ref = old.choose(WS(repo, tmp / "ws_old"), {}, t["title"], t["body"])
        ref_text = old.text(ref)
        for k, cfg in offs.items():
            s = new.choose(WS(repo, tmp / "ws_new", cfg), {}, t["title"], t["body"])
            res[k]["same_dict"] += s == ref
            res[k]["same_text"] += new.text(s) == ref_text
            res[k]["pack_key"] += "pack" in s
        s = new.choose(WS(repo, tmp / "ws_new", {"board": {"seed_pack": 6000}}), {}, t["title"], t["body"])
        full, pt = new.text(s), new.pack_text(s)
        on["n"] += 1
        on["pack"] += bool(s.get("pack"))
        on["prefix_same"] += full == ref_text + ("\n\n" + pt if pt else "")
        on["pack_bytes_max"] = max(on["pack_bytes_max"], len(pt.encode()))
        on["over_budget"] += len(pt.encode()) > 6000
        on["header_once"] += full.count("## Code to start from") == (1 if pt else 0)
    R["choose"] = {"tasks_as_titles": len(tasks), "off": res, "on_6000": on}
    log("choose:", json.dumps(R["choose"]))

# --------------------------------------------------------------------------- (d) AST exactness and pack size


HEAD_RX = re.compile(r":(\d+)-(\d+)( \(signature\))?$")
MD_HEAD = re.compile(r"#{1,4} ")
_src = {}


def source(repo, sha, path):
    key = (sha, path)
    if key not in _src:
        raw = subprocess.run(["git", "show", f"{sha}:{path}"], cwd=repo, capture_output=True).stdout
        _src[key] = raw.decode("utf-8", "replace")
    return _src[key]


_ast = {}


def ast_spans(sha, path, text):
    key = (sha, path)
    if key not in _ast:
        spans = defaultdict(set)
        for n in ast.walk(ast.parse(text)):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                spans[(n.lineno, n.end_lineno)].add(n.name)
        _ast[key] = spans
    return _ast[key]


def check_entry(repo, sha, e):
    """None when the entry is exact, else why not."""
    text = source(repo, sha, e["path"])
    L = [x[:-1] if x.endswith("\r") else x for x in text.split("\n")]
    if text.endswith("\n"):
        L = L[:-1]
    first, _, rest = e["text"].partition("\n")
    m = HEAD_RX.search(first)
    if not m or (int(m.group(1)), int(m.group(2))) != (e["line"], e["end"]):
        return f"header {first!r} vs {e['line']}-{e['end']}"
    if bool(m.group(3)) != (e["mode"] == "signature"):
        return "header mode"
    lo, hi = e["line"], e["end"]
    py = e["path"].endswith(".py") or (text.startswith("#!") and "python" in text.split("\n", 1)[0])
    if py:
        names = ast_spans(sha, e["path"], text).get((lo, hi))
        if not names:
            return f"no AST def/class spans {lo}-{hi}"
        if e["q"].split(".")[-1] not in names:
            return f"AST span {lo}-{hi} is {sorted(names)}, not {e['q']}"
    elif e["path"].endswith(".md"):
        ml = text.splitlines()
        if not MD_HEAD.match(ml[lo - 1]) or not (hi == len(ml) or MD_HEAD.match(ml[hi])):
            return f"not a heading section {lo}-{hi}"
    else:
        return "neither python nor markdown"
    fence_open, _, body = rest.partition("\n")
    fence = re.match(r"`+", fence_open).group(0)
    body = body[: -(len(fence) + 1)] if body.endswith("\n" + fence) else None
    if body is None:
        return "fence not closed"
    if e["mode"] == "body":
        if body != "\n".join(L[lo - 1:hi]):
            return "body differs from the file"
    elif body.split("\n")[0] != L[lo - 1]:
        return "signature's first line differs from the file"
    return None


def inside(spans, a, b):
    return sum(any(lo <= x <= hi for lo, hi in spans) for x in range(a, b + 1))


@guarded("packs")
def packs(repo):
    tasks = new.landed_tasks(repo, BOARD)
    units = [json.loads(x) for x in (IN / "t099_units.jsonl").read_text().splitlines() if x.strip()]
    reads = defaultdict(list)
    for u in units:
        if u.get("cls") == "code" and u.get("kind") == "read":
            p, _, ab = u["what"].rpartition(":")
            a, b = map(int, ab.split("-"))
            reads[u["task"]].append((p, a, b))
    per_b = {}
    for B in BUDGETS[1:]:
        st = {"tasks": 0, "entries": Counter(), "checked": 0, "exact": 0, "mismatch": [], "max_bytes": 0,
              "over": [], "where_unchanged": 0, "hunks": 0, "in_chosen": 0, "covered": 0,
              "reads": {"n": 0, "answered": 0, "hit": 0, "by_task": {}}, "rows": []}
        for i, t in enumerate(tasks):
            files = new.index(repo, t["parent"])
            sd = new.rank(t["title"], t["body"], files, tasks[:i])
            sd["head"] = t["parent"]
            chosen = [f["path"] for f in sd["files"]]
            texts = new._read_texts(repo, t["parent"], chosen)
            tests = new._missing_tests(files, chosen, repo=repo, head=t["parent"], files_text=texts)
            entries = new.pack(sd["order"], texts, B, files=files, tests=tests)
            pt = new.pack_text({"head": t["parent"], "pack": entries})
            nb = len(pt.encode())
            st["tasks"] += 1
            st["max_bytes"] = max(st["max_bytes"], nb)
            if nb > B:
                st["over"].append((t["id"], nb))
            where = {k: v for k, v in sd.items() if k != "order"}
            full = new.text({**where, "pack": entries})
            st["where_unchanged"] += full == new.text(where) + ("\n\n" + pt if pt else "") or \
                (not new.text(where) and full == pt)
            for e in entries:
                st["entries"][e["mode"]] += 1
                if e["mode"] in ("body", "signature"):
                    st["checked"] += 1
                    try:
                        why = check_entry(repo, t["parent"], e)
                    except Exception as x:          # a check that cannot run counts as a mismatch
                        why = f"check failed: {type(x).__name__}: {x}"
                    if why:
                        st["mismatch"].append({"task": t["id"], "path": e["path"], "q": e["q"], "why": why})
                    else:
                        st["exact"] += 1
            shown = defaultdict(list)
            for e in entries:
                if e["line"] > 0:
                    shown[e["path"]].append((e["line"], e.get("shown_end", e["end"])))
            gold = [p for p in t["changed"] if p in files]
            if gold:
                hk = {p: v for p, v in new._hunks(repo, t["parent"], t["sha"]).items() if p in files}
                allh = [(p, a, n) for p, v in hk.items() for a, n in v]
                cov = sum(new._hunk_in(shown.get(p, []), a, n) for p, a, n in allh)
                inch = sum(p in chosen for p, a, n in allh)
                st["hunks"] += len(allh)
                st["covered"] += cov
                st["in_chosen"] += inch
                st["rows"].append({"id": t["id"], "bytes": nb, "hunks": len(allh), "covered": cov,
                                   "in_chosen": inch, "modes": dict(Counter(e["mode"] for e in entries)),
                                   "first": [f"{e['path']}:{e['q']}" for e in entries[:3]]})
            for p, a, b in reads.get(t["id"], []):
                k = inside(shown.get(p, []), a, b)
                d = st["reads"]["by_task"].setdefault(t["id"], {"n": 0, "answered": 0, "hit": 0})
                for x in (st["reads"], d):
                    x["n"] += 1
                    x["answered"] += k * 2 >= (b - a + 1)
                    x["hit"] += k > 0
        st["entries"] = dict(st["entries"])
        per_b[B] = st
        log(f"packs {B}: tasks {st['tasks']}, entries {st['entries']}, exact {st['exact']}/{st['checked']}, "
            f"max {st['max_bytes']}, over {len(st['over'])}, reads answered {st['reads']['answered']}/"
            f"{st['reads']['n']} hit {st['reads']['hit']}")
    R["packs_base"] = per_b


identity(r_base, "base")
choose_check(r_base)
packs(r_base)
identity(r_head, "head")

# --------------------------------------------------------------------------- collect the replays


for k, p in procs.items():
    out, _ = p.communicate()
    (OUT / f"{k}.stdout.txt").write_text(out or "")
    R.setdefault("replay_rc", {})[k] = p.returncode
log("replays done:", R["replay_rc"])


def load(name):
    try:
        return json.loads((OUT / f"{name}.json").read_text())
    except (OSError, ValueError):
        return None


rep = {k: load(k) for k in procs}
strip = lambda r: None if r is None else {**{k: v for k, v in r.items() if k not in ("pack", "tasks")},  # noqa: E731
                                          "tasks": [{k: v for k, v in t.items() if k != "pack"} for t in r["tasks"]]}
same = {}
for tag in ("base", "head"):
    ref = strip(rep[f"old_{tag}_0"])
    for b in BUDGETS:
        same[f"{tag}_{b}"] = ref is not None and strip(rep[f"{tag}_{b}"]) == ref
R["replay_matches_old"] = same
R["replay_plain"] = {k: {x: rep[k][x] for x in ("n", "fused", "named", "max_text_bytes")}
                     for k in rep if rep[k] is not None}

# replay rows against the in-process recomputation at the same budget
cross = {}
for B in BUDGETS[1:]:
    mine = {r["id"]: r for r in ((R.get("packs_base") or {}).get(B) or {}).get("rows", [])}
    theirs = {r["id"]: r["pack"] for r in (rep[f"base_{B}"] or {}).get("tasks", [])}
    cross[B] = sum(mine.get(i, {}).get("bytes") == r["bytes"] and mine.get(i, {}).get("covered") == r["hunks_covered"]
                   for i, r in theirs.items()), len(theirs)
R["replay_vs_inprocess"] = cross

# --------------------------------------------------------------------------- (e) the table


def slice_row(name, B, sl):
    s = rep[name]["pack"][sl] if rep.get(name) and "pack" in rep[name] else None
    if not s or not s["n"]:
        return f"| {name} | {B} | {sl} | 0 | | | | | | | |"
    per_kb = s["pooled_hunk_coverage"] / (s["mean_pack_bytes"] / 1000)
    return (f"| {name} | {B} | {sl} | {s['n']} | {s['hunks_covered']}/{s['hunks']} | {s['pooled_hunk_coverage']:.3f} | "
            f"{per_kb:.4f} | {s['mean_pack_bytes']:.0f} | {s['max_pack_bytes']} | {s['func_hit_at_1']}/{s['n']} | "
            f"{s['func_hit_at_3']}/{s['n']} |")


table = ["| replay | budget B | slice | n | hunks covered | pooled coverage | coverage per 1000 B | mean B | max B | "
         "func hit@1 | func hit@3 |", "|---|---|---|---|---|---|---|---|---|---|---|"]
for tag in ("base", "head"):
    for B in BUDGETS[1:]:
        for sl in ("all", "held_out", "post_t089"):
            table.append(slice_row(f"{tag}_{B}", B, sl))
R["table"] = table

# per-task held-out at 6000 on r_base and post-T089 at 6000 on r_head
per = []
for name, keep in (("base_6000", lambda n: n > CUT), ("head_6000", lambda n: n > FRESH)):
    for t in (rep.get(name) or {}).get("tasks", []):
        if keep(num(t["id"])) and t["pack"]["hunks"]:
            p = t["pack"]
            per.append(f"| {name} | {t['id']} | {p['hunks_covered']}/{p['hunks']} | {p['hunk_coverage']} | {p['bytes']} | "
                       f"{int(p['func_hit_at_1'])} | {int(p['func_hit_at_3'])} | {p['full']}/{p['sig']}/{p['tests']} | "
                       f"{'; '.join(p.get('top') or [])} |")
R["per_task"] = ["| replay | task | covered | coverage | bytes | hit@1 | hit@3 | body/sig/test | top functions |",
                 "|---|---|---|---|---|---|---|---|---|"] + per

# --------------------------------------------------------------------------- the criteria


def g(name, sl, k):
    try:
        return rep[name]["pack"][sl][k]
    except (KeyError, TypeError):
        return None


ho = lambda k: g("base_6000", "held_out", k)  # noqa: E731
pb6 = (R.get("packs_base") or {}).get(6000) or {}
ib = R.get("identity_base") or {}
crit = {
    "2_held_out_n": ho("n"),
    "2_held_out_coverage": ho("pooled_hunk_coverage"),
    "2_held_out_mean_bytes": ho("mean_pack_bytes"),
    "2_held_out_max_bytes": ho("max_pack_bytes"),
    "2_held_out_hit1": ho("func_hit_at_1"),
    "2_all_max_bytes": g("base_6000", "all", "max_pack_bytes"),
    "3_entries_checked": pb6.get("checked"), "3_ast_mismatches": len(pb6.get("mismatch", [1])),
    "3_packs_over_6000": len(pb6.get("over", [1])),
    "4_tasks": ib.get("tasks"), "4_same_text": ib.get("same_text"), "4_max_text_bytes": ib.get("max_bytes"),
    "4_replay_plain_matches_old": same.get("base_0"),
}
crit["2_pass"] = bool(ho("n") and ho("pooled_hunk_coverage") >= 0.30 and ho("mean_pack_bytes") <= 6000
                      and ho("max_pack_bytes") <= 6000 and ho("func_hit_at_1") >= 8)
crit["3_pass"] = bool(pb6.get("checked")) and not pb6.get("mismatch") and not pb6.get("over")
crit["4_pass"] = bool(ib.get("tasks")) and ib.get("same_text") == ib.get("tasks") and ib.get("max_bytes", 9e9) <= 1500 \
    and bool(same.get("base_0")) and ib.get("pack_key") == 0
R["criteria"] = crit

(OUT / "verify.json").write_text(json.dumps(R, indent=1, default=str))
print("\n## criteria\n" + json.dumps(crit, indent=1))
print("\n## replay without --pack, old code vs new (all rows, pack fields aside)\n" + json.dumps(same))
print("\n## plain replay metrics\n" + json.dumps(R["replay_plain"], indent=1))
print("\n## replay rows matching the in-process pack (bytes and covered hunks)\n" + json.dumps(cross))
print("\n## budget table (coverage per 1000 B = pooled coverage / (mean pack bytes / 1000))\n" + "\n".join(table))
print("\n## per task\n" + "\n".join(R["per_task"]))
for B, st in (R.get("packs_base") or {}).items():
    print(f"\n## r_base packs at {B}: tasks {st['tasks']}, entries {st['entries']}, AST-exact {st['exact']}/"
          f"{st['checked']}, mismatches {st['mismatch'][:10]}, max bytes {st['max_bytes']}, over {st['over']}, "
          f"where-section unchanged {st['where_unchanged']}/{st['tasks']}, hunks {st['hunks']} (in chosen files "
          f"{st['in_chosen']}, covered {st['covered']}), T099 read units answered {st['reads']['answered']}/"
          f"{st['reads']['n']} (any line {st['reads']['hit']}) {st['reads']['by_task']}")
print(f"\nerrors: {len(R['errors'])}; total {time.time() - T0:.0f}s")
subprocess.run(["rm", "-rf", str(tmp)])
