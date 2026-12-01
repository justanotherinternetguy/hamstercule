#!/usr/bin/env python3
"""T099: offline score of a model-free, function-level evidence pack (research prototype, not the build).

For every landed task (seed.landed_tasks over _in/repo.bundle, ham/main 53bc0b3), the seed is ranked exactly as
`python3 -m hamstercule.seed replay` ranks it (seed.rank at the task's parent, earlier landed tasks as history). From
the seed's five files a pack of code is cut at several byte budgets, in several variants:

  bodies      symbols by the seed's own symbol BM25 score; whole bodies, greedy, skip what does not fit
  ladder      same order; a body of <= CAP_LINES lines if it fits, else its signature (+ docstring line, + a class's
              method list), Rivet's "full snippet > signature" ladder
  named       ladder, but symbols the task text names (`Node.prepare`, seed.rank, snake_case) go first
  named+test  named, plus one line per seeded module naming its test file and the test methods that mention the packed
              symbols (code2test), paid from the same budget
  named+call  named+test, plus up to 3 call sites of each of the two first anchors (Rivet usage evidence)
  gold        reference only: the symbols that hold the landed hunks, in the seed's file order (needs the answer)

Measured (1) the share of the landed diff hunks (git diff -U0 parent..commit, existing files only) inside the packed
lines, and the share of hunks inside the span of a symbol the pack names at all (pointer reach), and (2) for the saved
Claude logs and T084's live v2 summaries, the share of the reads and searches made before the first project edit that
the pack would have answered. Nothing is run that the agent ran: commands are parsed, never executed.
"""
from __future__ import annotations

import fnmatch
import json
import os
import platform
import re
import shlex
import socket
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
IN, OUT = HERE / "_in", HERE / "out"
(OUT / "examples").mkdir(parents=True, exist_ok=True)
BUDGETS = (1500, 3000, 4500, 6000, 9000, 12000, 18000)
CUT = 72                    # tasks after T072 are outside the seed's tuning set (T090's held-out slice)
CAP_LINES = 80              # ladder: a longer body is shown as its signature
VARIANTS = ("bodies", "ladder", "named", "named+test", "named+call", "gold", "outline", "outline+named")
# outline        every def/class of each seeded file and its linked test file, as `name :start-end`, no bodies
# outline+named  the outline in at most half the budget, then the named ladder in the rest
HEADER = ("## Code to start from\n\nCut from ham/main at {head} by word match, not checked; line numbers are where "
          "the code was then.\n")
T0 = time.time()


def log(*a):
    print(*a, flush=True)


def sh(*cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


tmp = Path(tempfile.mkdtemp(prefix="t099_"))
repo = tmp / "r"
subprocess.run(["git", "clone", "-q", str(IN / "repo.bundle"), str(repo)], check=True)
HEAD = sh("git", "rev-parse", "HEAD", cwd=repo).stdout.strip()
sys.path.insert(0, str(repo))
from hamstercule import seed, stream  # noqa: E402

assert Path(seed.__file__).resolve().is_relative_to(repo), seed.__file__
log(f"== host {socket.gethostname()} python {platform.python_version()} clone HEAD {HEAD}")

# ------------------------------------------------------------------------------------------------ git helpers
_TXT: dict = {}


def lines_at(sha, path):
    k = (sha, path)
    if k not in _TXT:
        r = sh("git", "show", f"{sha}:{path}", cwd=repo)
        _TXT[k] = r.stdout.split("\n") if r.returncode == 0 else None
        if _TXT[k] and _TXT[k][-1] == "":
            _TXT[k].pop()
    return _TXT[k]


HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def hunks(parent, sha):
    """{path: [(old_start, old_count)]} of the existing files a commit changed, and {path: A/M/D}."""
    out = sh("git", "diff", "-U0", "--no-renames", "--no-color", parent, sha, cwd=repo).stdout
    res, status, old, cur = defaultdict(list), {}, None, None
    for line in out.splitlines():
        if line.startswith("diff --git "):
            old = cur = None
        elif line.startswith("--- "):
            old = None if line[4:] == "/dev/null" else line[6:]
        elif line.startswith("+++ "):
            new = None if line[4:] == "/dev/null" else line[6:]
            cur = old or new
            status[cur] = "A" if old is None else ("D" if new is None else "M")
        else:
            m = HUNK.match(line)
            if m and cur:
                res[cur].append((int(m.group(1)), int(m.group(2)) if m.group(2) is not None else 1))
    keep = lambda p: not p.startswith(seed.SKIP)
    return {p: v for p, v in res.items() if keep(p)}, {p: s for p, s in status.items() if keep(p)}

# ------------------------------------------------------------------------------------------------ spans


def inside(spans, a, b):
    """How many of the lines a..b lie in the (lo, hi) spans."""
    n = 0
    for x in range(a, b + 1):
        if any(lo <= x <= hi for lo, hi in spans):
            n += 1
    return n


def hunk_in(spans, a, n):
    if n == 0:                              # an insertion after line a: next to a packed line
        return any(lo <= a <= hi or lo <= a + 1 <= hi for lo, hi in spans)
    return inside(spans, a, a + n - 1) == n


def hunk_touch(spans, a, n):
    if n == 0:
        return hunk_in(spans, a, n)
    return inside(spans, a, a + n - 1) > 0

# ------------------------------------------------------------------------------------------------ the pack


def real_syms(files, path):
    return [s for s in files.get(path) or [] if not s["q"].startswith("<")]


def named_idents(text):
    out = []
    for m in seed.MENTION_SYM.finditer(text):
        ident = next(g for g in m.groups() if g)
        if ident not in out:
            out.append(ident)
    return out


def sym_keys(path, s):
    q = s["q"]
    return {q, q.split(".")[-1], f"{Path(path).stem}.{q}", f"{Path(path).stem}.{q.split('.')[-1]}"}


def order_of(task, sd, files, mode, gold_spans=None):
    """(path, sym) in the order a pack considers them."""
    text = f"{task['title']}\n{task['title']}\n{task['body']}"
    chosen = [f["path"] for f in sd["files"]]
    want = set(chosen)
    paths, _fb, flat, sym_bm, _mb = seed._indexes(files)
    ss = sym_bm.scores(seed.words(text))
    cand = sorted((i for i in range(len(flat)) if flat[i][0] in want and not flat[i][1]["q"].startswith("<")
                   and ss[i] > 0), key=lambda i: -ss[i])
    order = [(flat[i][0], flat[i][1]) for i in cand]
    if mode == "gold":
        g = []
        for f in chosen:
            for s in real_syms(files, f):
                if any(s["line"] <= a + max(n, 1) - 1 and a <= s["end"] for a, n in (gold_spans or {}).get(f, [])):
                    g.append((f, s))
        g.sort(key=lambda fs: (chosen.index(fs[0]), -(fs[1]["end"] - fs[1]["line"])))   # innermost last
        inner = []
        for f, s in g:          # keep the innermost symbols that hold a hunk, outer ones after them
            inner.append((f, s))
        inner.sort(key=lambda fs: (chosen.index(fs[0]), fs[1]["end"] - fs[1]["line"]))
        return inner
    if mode in ("named", "named+test", "named+call", "outline+named"):
        ids = named_idents(text)
        first = []
        for ident in ids:
            for f in chosen:
                for s in real_syms(files, f):
                    if ident in sym_keys(f, s) and (f, s) not in first:
                        first.append((f, s))
        first = first[:6]
        order = first + [x for x in order if x not in first]
    return order


def signature(L, s):
    """The def/class line(s) up to the colon, the docstring's first line, and a class's method names."""
    out, i = [], s["line"] - 1
    while i < len(L) and i < s["line"] - 1 + 6:
        out.append(L[i])
        if L[i].rstrip().endswith(":"):
            break
        i += 1
    span_end = i + 1
    j = i + 1
    if j < len(L) and L[j].strip().startswith(('"""', "'''")):
        out.append(L[j])
        span_end = j + 1
    return out, (s["line"], span_end)


def methods_of(files, path, s, n=12):
    pre = s["q"] + "."
    ms = [x for x in real_syms(files, path) if x["q"].startswith(pre) and "." not in x["q"][len(pre):]]
    return ", ".join(f"{x['q'][len(pre):]} :{x['line']}" for x in ms[:n])


def test_links(task_i, tasks, files, chosen, parent):
    """{module: [test files]} for each seeded non-test .py: tests/test_<stem>.py, else the test file that names the
    module most, else the test file changed most often together with it by earlier tasks."""
    out = {}
    tests = [p for p in files if p.startswith("tests/") and p.endswith(".py")]
    for f in chosen:
        if not f.endswith(".py") or f.startswith("tests/"):
            continue
        stem = Path(f).stem
        direct = f"tests/test_{stem}.py"
        if direct in files:
            out[f] = ([direct], "name")
            continue
        refs = Counter()
        for p in tests:
            L = lines_at(parent, p) or []
            t = "\n".join(L)
            n = len(re.findall(rf"\b{re.escape(stem)}\.", t)) + len(re.findall(rf"^\s*(from|import)\b.*\b{re.escape(stem)}\b", t, re.M))
            if n:
                refs[p] = n
        if refs:
            out[f] = ([refs.most_common(1)[0][0]], "refs")
            continue
        hist = Counter()
        for e in tasks[:task_i]:
            if f in (e.get("changed") or []):
                for c in e["changed"]:
                    if c.startswith("tests/") and c in files:
                        hist[c] += 1
        if hist:
            out[f] = ([hist.most_common(1)[0][0]], "history")
    return out


def test_methods(files, tpath, parent, names, n=3):
    L = lines_at(parent, tpath) or []
    out = []
    for s in real_syms(files, tpath):
        if not s["q"].split(".")[-1].startswith("test"):
            continue
        body = "\n".join(L[s["line"] - 1:s["end"]])
        if any(re.search(rf"\b{re.escape(nm)}\b", body) for nm in names):
            out.append(s)
        if len(out) >= n:
            break
    return out


def call_sites(files, parent, paths, s, n=3):
    name = s["q"].split(".")[-1]
    if name.startswith("__") or len(name) < 4:
        return []
    rx = re.compile(rf"(?<![\w]){re.escape(name)}\(")
    out = []
    for p in paths:
        L = lines_at(parent, p) or []
        for k, line in enumerate(L, 1):
            if rx.search(line) and not re.match(r"\s*(def|class)\s", line):
                out.append((p, k, line.strip()[:110]))
                if len(out) >= n:
                    return out
    return out


def build(task_i, tasks, sd, files, parent, mode, budget, gold_spans=None):
    """(text, {path: [(lo, hi)] shown}, {path: [(lo, hi)] named}, info)."""
    order = order_of(tasks[task_i], sd, files, mode, gold_spans)
    head = HEADER.format(head=parent[:8])
    parts, used = [head], len(head.encode())
    shown, named = defaultdict(list), defaultdict(list)
    info = {"full": 0, "sig": 0, "tests": 0, "calls": 0, "order_top": [f"{p}:{s['q']}" for p, s in order[:3]]}
    reserve = 0
    links = {}
    if mode in ("named+test", "named+call"):
        links = test_links(task_i, tasks, files, [f["path"] for f in sd["files"]], parent)
        reserve = 90 * len(links)               # keep room for the test lines
    if mode.startswith("outline"):
        chosen = [f["path"] for f in sd["files"]]
        tl = test_links(task_i, tasks, files, chosen, parent)
        seq = []
        for f in chosen:
            for x in [f] + tl.get(f, ([], ""))[0]:
                if x not in seq:
                    seq.append(x)
        cap_o = budget if mode == "outline" else budget // 2
        for f in seq:
            syms = sorted(real_syms(files, f), key=lambda s: s["line"])
            if not syms:
                continue
            L = lines_at(parent, f) or []
            ents = [f"{s['q']} :{s['line']}-{s['end']}" for s in syms]
            while ents:
                line = f"\n- `{f}` ({len(L)} lines): " + ", ".join(ents)
                if used + len(line.encode()) <= cap_o:
                    break
                ents.pop()
            if len(ents) < min(5, len(syms)):
                continue
            parts.append(line)
            used += len(line.encode())
            for s in syms[:len(ents)]:
                shown[f].append((s["line"], s["line"]))
                named[f].append((s["line"], s["end"]))
        parts.append("\n")
        used += 1
        info["outline_files"] = sum(1 for f in seq if f in shown)
        if mode == "outline":
            order = []
    anchors = []
    for p, s in order:
        lo, hi = s["line"], s["end"]
        if inside(shown[p], lo, hi) == hi - lo + 1:
            continue
        L = lines_at(parent, p) or []
        body = L[lo - 1:hi]
        full = f"\n`{p}` `{s['q']}` :{lo}-{hi}\n```python\n" + "\n".join(body) + "\n```\n"
        nb = len(full.encode())
        fits_full = used + nb + reserve <= budget and (mode == "bodies" or hi - lo + 1 <= CAP_LINES)
        if fits_full:
            parts.append(full)
            used += nb
            shown[p].append((lo, hi))
            named[p].append((lo, hi))
            info["full"] += 1
            anchors.append((p, s))
            continue
        if mode == "bodies":
            continue
        sig, span = signature(L, s)
        extra = methods_of(files, p, s) if s["q"] and L and L[lo - 1].lstrip().startswith("class ") else ""
        st = f"\n`{p}` `{s['q']}` :{lo}-{hi} (signature)\n```python\n" + "\n".join(sig) + \
             ("\n# methods: " + extra if extra else "") + "\n```\n"
        nb = len(st.encode())
        if used + nb + reserve <= budget:
            parts.append(st)
            used += nb
            shown[p].append(span)
            named[p].append((lo, hi))
            info["sig"] += 1
            anchors.append((p, s))
    if links:
        lines = ["", "Tests:"]
        for mod, (tps, how) in links.items():
            names = [s["q"].split(".")[-1] for p, s in anchors if p == mod][:4] or [Path(mod).stem]
            for tp in tps:
                ms = test_methods(files, tp, parent, names)
                lines.append(f"- `{mod}` -> `{tp}`" + (": " + ", ".join(f"`{m['q']}` :{m['line']}" for m in ms)
                                                       if ms else ""))
                for m in ms:
                    named[tp].append((m["line"], m["end"]))
        t = "\n".join(lines) + "\n"
        if used + len(t.encode()) <= budget:
            parts.append(t)
            used += len(t.encode())
            info["tests"] = len(links)
    if mode == "named+call" and anchors:
        paths = [f["path"] for f in sd["files"]] + [tp for tps, _ in links.values() for tp in tps]
        cl = []
        for p, s in anchors[:2]:
            for cp, k, code in call_sites(files, parent, paths, s):
                line = f"- `{cp}:{k}` `{code}`"
                if used + len(line.encode()) + 1 > budget:
                    break
                cl.append(line)
                used += len(line.encode()) + 1
                shown[cp].append((k, k))
                info["calls"] += 1
        if cl:
            parts.append("\nCalled from:\n" + "\n".join(cl) + "\n")
    return "".join(parts), shown, named, {**info, "bytes": len("".join(parts).encode()), "links": {
        m: {"tests": v[0], "how": v[1]} for m, v in links.items()}}

# ------------------------------------------------------------------------------------------------ (1) hunks


tasks = seed.landed_tasks(repo, IN / "board")
log(f"landed tasks: {len(tasks)}")
rows = []
packs = {}              # (tid, variant, budget) -> (shown, named, bytes)
for i, t in enumerate(tasks):
    num = int(t["id"][1:])
    files = seed.index(repo, t["parent"])
    hk, status = hunks(t["parent"], t["sha"])
    hk = {p: v for p, v in hk.items() if status.get(p) == "M" and p in files}
    new_files = [p for p, s in status.items() if s == "A"]
    if not hk:
        continue
    sd = seed.rank(t["title"], t["body"], files, tasks[:i])
    sd["head"] = t["parent"]
    chosen = [f["path"] for f in sd["files"]]
    today = defaultdict(list)          # today's pointers: the spans of the symbols the seed text names
    for f in sd["files"]:
        for q, line in f["syms"]:
            s = next((x for x in real_syms(files, f["path"]) if x["q"] == q and x["line"] == line), None)
            if s:
                today[f["path"]].append((s["line"], s["end"]))
    allh = [(p, a, n) for p, v in hk.items() for a, n in v]
    src = [(p, a, n) for p, a, n in allh if p.endswith(".py") and not p.startswith("tests/")]
    row = {"id": t["id"], "num": num, "held_out": num > CUT, "hunks": len(allh), "src_hunks": len(src),
           "files_changed": sorted(hk), "new_files": new_files, "seed_files": chosen,
           "in_seed_files": sum(p in chosen for p, _, _ in allh),
           "today_reach": sum(hunk_touch(today[p], a, n) for p, a, n in allh),
           "seed_text_bytes": len(seed.text(sd).encode()), "v": {}}
    tests_changed = sorted(p for p in hk if p.startswith("tests/"))
    row["tests_changed"] = tests_changed
    for mode in VARIANTS:
        for b in BUDGETS:
            txt, shown, named, info = build(i, tasks, sd, files, t["parent"], mode, b, gold_spans=hk)
            packs[(t["id"], mode, b)] = (shown, named, info["bytes"])
            cov = sum(hunk_in(shown[p], a, n) for p, a, n in allh)
            touch = sum(hunk_touch(shown[p], a, n) for p, a, n in allh)
            reach = sum(hunk_touch(named[p], a, n) for p, a, n in allh)
            scov = sum(hunk_in(shown[p], a, n) for p, a, n in src)
            linked = sorted({tp for v in info["links"].values() for tp in v["tests"]})
            row["v"][f"{mode}@{b}"] = {"cov": cov, "touch": touch, "reach": reach, "src_cov": scov,
                                       "bytes": info["bytes"], "full": info["full"], "sig": info["sig"],
                                       "calls": info["calls"], "tests_linked": linked,
                                       "test_hit": sorted(set(linked) & set(tests_changed)),
                                       "top": info["order_top"]}
            if (mode, b) in (("named+test", 6000), ("outline", 3000), ("outline+named", 6000)) and \
                    t["id"] in ("T084", "T088", "T082", "T077", "T074", "T089"):
                (OUT / "examples" / f"{t['id']}_{mode}_{b}.md").write_text(txt)
    rows.append(row)
    log(f"{t['id']}: hunks {len(allh)} (src {len(src)}), in seed files {row['in_seed_files']}, today reach "
        f"{row['today_reach']}, named+test@6000 cov {row['v']['named+test@6000']['cov']} "
        f"reach {row['v']['named+test@6000']['reach']}")


def pool(rs, key, field):
    num = sum(r["v"][key][field] for r in rs)
    den = sum(r["hunks"] if field != "src_cov" else r["src_hunks"] for r in rs)
    return round(num / den, 3) if den else None


def task_mean(rs, key, field):
    vals = [r["v"][key][field] / (r["hunks"] if field != "src_cov" else r["src_hunks"]) for r in rs
            if (r["hunks"] if field != "src_cov" else r["src_hunks"])]
    return round(sum(vals) / len(vals), 3) if vals else None


summary = {"host": socket.gethostname(), "head": HEAD, "n_all": len(rows), "slices": {}}
for name, rs in (("held_out", [r for r in rows if r["held_out"]]), ("all", rows)):
    sl = {"n": len(rs), "ids": [r["id"] for r in rs], "hunks": sum(r["hunks"] for r in rs),
          "src_hunks": sum(r["src_hunks"] for r in rs),
          "hunks_in_seed_files": round(sum(r["in_seed_files"] for r in rs) / max(1, sum(r["hunks"] for r in rs)), 3),
          "today_pointer_reach": round(sum(r["today_reach"] for r in rs) / max(1, sum(r["hunks"] for r in rs)), 3),
          "seed_text_bytes_max": max((r["seed_text_bytes"] for r in rs), default=0), "v": {}}
    tested = [r for r in rs if r["tests_changed"]]
    for mode in VARIANTS:
        for b in BUDGETS:
            k = f"{mode}@{b}"
            sl["v"][k] = {"cov_pooled": pool(rs, k, "cov"), "cov_task_mean": task_mean(rs, k, "cov"),
                          "touch_pooled": pool(rs, k, "touch"), "reach_pooled": pool(rs, k, "reach"),
                          "src_cov_pooled": pool(rs, k, "src_cov"),
                          "bytes_mean": round(sum(r["v"][k]["bytes"] for r in rs) / max(1, len(rs))),
                          "tasks_any_cov": sum(1 for r in rs if r["v"][k]["cov"] > 0),
                          "test_tasks": len(tested),
                          "test_hit_tasks": sum(1 for r in tested if r["v"][k]["test_hit"]),
                          "tests_linked_mean": round(sum(len(r["v"][k]["tests_linked"]) for r in rs) / max(1, len(rs)), 2)}
    sl["tests_in_seed_top5"] = sum(1 for r in tested if set(r["tests_changed"]) & set(r["seed_files"]))
    summary["slices"][name] = sl

# ------------------------------------------------------------------------------------------------ (2) reads

SEP = {";", "&&", "||", "|", "&", ";;"}
VALUED_GREP = {"-e", "-f", "-A", "-B", "-C", "-m", "--max-count", "-g", "--glob", "-t", "--type", "--include",
               "--exclude", "--exclude-dir", "-T"}
POSIX = {"[:space:]": r"\s", "[:alpha:]": "A-Za-z", "[:digit:]": "0-9", "[:alnum:]": "A-Za-z0-9",
         "[:upper:]": "A-Z", "[:lower:]": "a-z", "[:punct:]": r"!-/:-@\[-`{-~"}


def to_rx(pats, ere, fixed, word, icase):
    out = []
    for pat in pats:
        for k, v in POSIX.items():
            pat = pat.replace(k, v)
        if fixed:
            rx = re.escape(pat)
        elif ere:
            rx = pat.replace(r"\<", r"\b").replace(r"\>", r"\b")
        else:
            o, i = [], 0
            while i < len(pat):
                c = pat[i]
                if c == "\\" and i + 1 < len(pat):
                    n = pat[i + 1]
                    o.append(n if n in "|(){}+?" else (r"\b" if n in "<>" else "\\" + n))
                    i += 2
                    continue
                o.append("\\" + c if c in "|(){}+?" else c)
                i += 1
            rx = "".join(o)
        out.append(rx)
    rx = "|".join(f"(?:{r})" for r in out)
    if word:
        rx = rf"\b(?:{rx})\b"
    try:
        return re.compile(rx, re.I if icase else 0)
    except re.error:
        try:
            return re.compile("|".join(re.escape(p) for p in pats), re.I if icase else 0)
        except re.error:
            return None


def segments(cmd):
    cmd = cmd.split("<<", 1)[0]
    cmd = re.sub(r"\d?>&\d", " ", cmd).replace("\n", " ; ")
    try:
        lx = shlex.shlex(cmd, posix=True, punctuation_chars=";&|")
        lx.whitespace_split = True
        toks = list(lx)
    except ValueError:
        return None
    segs, cur, piped, skip = [], [], False, False
    for tk in toks:
        if skip:
            skip = False
            continue
        if re.match(r"^\d*[<>]{1,2}$", tk):        # a redirection and its target
            skip = True
            continue
        if re.match(r"^\d*[<>]{1,2}\S", tk):
            continue
        if tk in SEP:
            if cur:
                segs.append((cur, piped))
            piped = tk == "|"
            cur = []
        else:
            cur.append(tk)
    if cur:
        segs.append((cur, piped))
    return segs


def resolve(p, cwd, root):
    full = os.path.normpath(os.path.join(cwd, p))
    rel = os.path.relpath(full, root)
    return rel


def units_of_call(name, args, root):
    """[(kind, payload)] for a call: ("read", path, a, b), ("search", rx, [paths], before, after, listing),
    ("nav", what), ("other", what). Paths are relative to the root ('..' when outside it)."""
    if name == "Read":
        p = args.get("file_path") or ""
        off = int(args.get("offset") or 1)
        lim = int(args.get("limit") or 2000)
        return [("read", resolve(p, root, root), off, off + lim - 1)]
    if name == "Grep":
        rx = to_rx([args.get("pattern") or ""], True, False, False, bool(args.get("-i")))
        p = args.get("path") or "."
        g = args.get("glob")
        return [("search", rx, [resolve(p, root, root)], int(args.get("-B") or args.get("-C") or 0),
                 int(args.get("-A") or args.get("-C") or 0), args.get("output_mode") in (None, "files_with_matches", "count"), g)]
    if name == "Glob":
        return [("nav", "glob")]
    if name not in ("Bash",):
        return [("other", name)]
    cmd = args.get("command") or ""
    segs = segments(cmd)
    if segs is None:
        return [("other", "unparsed")]
    out, cwd = [], root
    for words, piped in segs:
        while words and re.match(r"^[A-Z_]+=", words[0]):
            words = words[1:]
        if not words:
            continue
        prog = os.path.basename(words[0])
        a = words[1:]
        if prog == "cd":
            cwd = os.path.normpath(os.path.join(cwd, a[0])) if a else root
            continue
        if prog == "sed":
            script, files, i = [], [], 0
            quiet = False
            while i < len(a):
                w = a[i]
                if w in ("-n", "--quiet"):
                    quiet = True
                elif w == "-e" and i + 1 < len(a):
                    script.append(a[i + 1])
                    i += 1
                elif w.startswith("-") and len(w) > 1:
                    quiet = quiet or "n" in w
                elif not script:
                    script.append(w)
                else:
                    files.append(w)
                i += 1
            s = ";".join(script)
            rngs = [(int(x), int(y)) for x, y in re.findall(r"(\d+)\s*,\s*(\d+)\s*p", s)]
            rngs += [(int(x), 10 ** 6) for x in re.findall(r"(\d+)\s*,\s*\$\s*p", s)]
            rngs += [(int(x), int(x)) for x in re.findall(r"(?:^|[;\s])(\d+)\s*p", s)]
            if not quiet or not rngs or not files:
                out.append(("other", "sed"))
                continue
            for f in files:
                for x, y in rngs:
                    out.append(("read", resolve(f, cwd, root), x, y))
            continue
        if prog in ("cat", "nl", "less", "more", "bat"):
            fs = [w for w in a if not w.startswith("-")]
            out += [("read", resolve(f, cwd, root), 1, 10 ** 6) for f in fs] or [("other", prog)]
            continue
        if prog in ("head", "tail"):
            n, fs, i = 10, [], 0
            plus = False
            while i < len(a):
                w = a[i]
                if w == "-n" and i + 1 < len(a):
                    plus = a[i + 1].startswith("+")
                    n = int(a[i + 1].lstrip("+-") or 10)
                    i += 1
                elif re.match(r"^-n?\+?\d+$", w):
                    plus = "+" in w
                    n = int(re.sub(r"\D", "", w))
                elif w.startswith("-"):
                    pass
                else:
                    fs.append(w)
                i += 1
            if not fs:
                continue                     # filters a pipe
            for f in fs:
                rel = resolve(f, cwd, root)
                if prog == "head":
                    out.append(("read", rel, 1, n))
                else:
                    out.append(("read", rel, n if plus else -n, 10 ** 6))
            continue
        if prog == "awk":
            m = re.search(r"NR\s*>=?\s*(\d+)\s*&&\s*NR\s*<=?\s*(\d+)", " ".join(a))
            fs = [w for w in a[1:] if not w.startswith("-")]
            if m and fs:
                out += [("read", resolve(f, cwd, root), int(m.group(1)), int(m.group(2))) for f in fs]
            else:
                out.append(("other", "awk"))
            continue
        if prog in ("grep", "egrep", "fgrep", "rg", "ag"):
            pats, files, i = [], [], 0
            ere = prog in ("egrep", "rg", "ag")
            fixed, word, icase, listing, before, after = prog == "fgrep", False, False, False, 0, 0
            incl = []
            invert = False
            while i < len(a):
                w = a[i]
                if w == "--":
                    files += a[i + 1:]
                    break
                if w in VALUED_GREP and i + 1 < len(a):
                    v = a[i + 1]
                    if w == "-e":
                        pats.append(v)
                    elif w in ("-A",):
                        after = int(v) if v.isdigit() else 0
                    elif w in ("-B",):
                        before = int(v) if v.isdigit() else 0
                    elif w in ("-C",):
                        before = after = int(v) if v.isdigit() else 0
                    elif w in ("--include", "-g", "--glob"):
                        incl.append(v)
                    i += 2
                    continue
                if w.startswith("--include=") or w.startswith("--glob="):
                    incl.append(w.split("=", 1)[1])
                elif w.startswith("--"):
                    pass
                elif w.startswith("-") and len(w) > 1:
                    m = re.match(r"^-([A-Za-z]*)([ABC])(\d+)$", w)
                    flags = w[1:]
                    if m:
                        flags = m.group(1)
                        k, v = m.group(2), int(m.group(3))
                        if k == "A":
                            after = v
                        elif k == "B":
                            before = v
                        else:
                            before = after = v
                    ere |= "E" in flags or "P" in flags
                    fixed |= "F" in flags
                    word |= "w" in flags
                    icase |= "i" in flags
                    listing |= "l" in flags or "c" in flags or "L" in flags
                    invert |= "v" in flags
                elif not pats:
                    pats.append(w)
                else:
                    files.append(w)
                i += 1
            if invert or not pats:
                out.append(("other", "grep-v"))
                continue
            if not files and piped:
                continue                     # filters a pipe
            if not files:
                files = ["."]
            rx = to_rx(pats, ere, fixed, word, icase)
            out.append(("search", rx, [resolve(f, cwd, root) for f in files], before, after, listing,
                        incl[0] if incl else None))
            continue
        if prog in ("ls", "find", "tree", "wc", "file", "stat", "du"):
            out.append(("nav", prog))
            continue
        if prog == "git" and a[:1] == ["grep"]:
            out.append(("nav", "git-grep"))
            continue
        out.append(("other", prog))
    return out


def tree_files(files, target, glob=None):
    if target in files:
        return [target]
    if target in (".", ""):
        cands = list(files)
    else:
        pre = target.rstrip("/") + "/"
        cands = [p for p in files if p.startswith(pre)]
        if not cands and any(ch in target for ch in "*?["):
            cands = [p for p in files if fnmatch.fnmatch(p, target)]
    if glob:
        cands = [p for p in cands if fnmatch.fnmatch(Path(p).name, glob) or fnmatch.fnmatch(p, glob)]
    return cands


def eval_unit(u, files, parent, shown, pointed):
    """{"cls": code|workspace|outside|missing|nav|other, "answered": bool, "hit": bool, "pointer": bool}"""
    kind = u[0]
    if kind in ("nav", "other"):
        return {"cls": kind, "what": u[1]}
    if kind == "read":
        _, p, a, b = u
        if p.startswith(".."):
            return {"cls": "outside", "what": p}
        if p.startswith(".hamstercule/"):
            return {"cls": "workspace", "what": p}
        L = lines_at(parent, p)
        if L is None:
            return {"cls": "missing", "what": p}
        n = len(L)
        if a < 0:
            a = max(1, n + a + 1)
        b = min(b, n)
        if b < a:
            return {"cls": "missing", "what": p}
        k = inside(shown.get(p, []), a, b)
        return {"cls": "code", "kind": "read", "what": f"{p}:{a}-{b}", "lines": b - a + 1,
                "answered": k * 2 >= (b - a + 1), "full": k == b - a + 1, "hit": k > 0, "pointer": p in pointed}
    _, rx, targets, before, after, listing, glob = u
    if rx is None:
        return {"cls": "other", "what": "bad-regex"}
    if all(t.startswith("..") for t in targets):
        return {"cls": "outside", "what": ",".join(targets)}
    if all(t.startswith(".hamstercule") for t in targets):
        return {"cls": "workspace", "what": ",".join(targets)}
    cand = []
    for t in targets:
        cand += tree_files(files, t, glob)
    if not cand:
        return {"cls": "missing", "what": ",".join(targets)}
    m = []
    for p in cand:
        for k, line in enumerate(lines_at(parent, p) or [], 1):
            if rx.search(line):
                m.append((p, k))
    if not m:
        return {"cls": "code", "kind": "search", "what": rx.pattern[:60], "matches": 0, "answered": False,
                "hit": False, "pointer": False, "nomatch": True}
    need = set()
    for p, k in m:
        n = len(lines_at(parent, p) or [])
        for x in range(max(1, k - before), min(n, k + after) + 1):
            need.add((p, x))
    got = sum(1 for p, x in need if any(lo <= x <= hi for lo, hi in shown.get(p, [])))
    hitm = sum(1 for p, k in m if any(lo <= k <= hi for lo, hi in shown.get(p, [])))
    mf = {p for p, _ in m}
    return {"cls": "code", "kind": "search", "what": rx.pattern[:60], "matches": len(m), "files": len(mf),
            "answered": (mf <= set(pointed)) if listing else got == len(need), "hit": hitm > 0,
            "pointer": mf <= set(pointed)}


def calls_of(path):
    root, calls, res = None, [], {}
    for line in open(path, errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "system" and e.get("subtype") == "init" and root is None:
            root = e.get("cwd")
        msg = e.get("message") if isinstance(e.get("message"), dict) else {}
        blocks = msg.get("content") if isinstance(msg.get("content"), list) else []
        if e.get("type") == "assistant" and e.get("parent_tool_use_id") is None:
            for b in blocks:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    calls.append((b.get("id"), b.get("name"), b.get("input") or {}))
        if e.get("type") == "user":
            for b in blocks:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    res[b.get("tool_use_id")] = bool(b.get("is_error"))
    act = stream.Activity(root)
    first = None
    for k, (cid, name, args) in enumerate(calls):
        if act.project_edit(stream.classify(name, args)) and not res.get(cid, False):
            first = k
            break
    return root, calls, first


by_id = {t["id"]: (i, t) for i, t in enumerate(tasks)}
logs = []
for f in sorted((IN / "streams").glob("*.json")):
    tid = f.name.split(".")[0]
    root, calls, first = calls_of(f)
    pre = calls[:first] if first is not None else calls
    logs.append({"task": tid, "source": "saved log", "root": root, "calls": len(calls), "first_edit_call": first,
                 "pre": [(n, a) for _, n, a in pre]})
# T084: the live v2 heartbeats keep the last six calls of each beat, cut at about 100 characters
beats = [json.loads(x) for x in open(IN / "t084_activity.jsonl")]
seen, pre84 = 0, []
for bt in beats:
    first_edit_calls = ((bt.get("measure") or {}).get("before_edit") or {}).get("calls")
    rec = bt.get("recent") or []
    start = seen + bt["calls"] - len(rec)
    for k, line in enumerate(rec):
        ordinal = start + k                  # 0-based ordinal of the call
        if first_edit_calls is not None and ordinal >= first_edit_calls:
            break
        if line.startswith("Bash: "):
            cmd = line[6:]
            if cmd.endswith("…"):                  # drop the cut-off last command
                cut = max(cmd.rfind("; "), cmd.rfind(" && "), cmd.rfind(" | "))
                cmd = cmd[:cut] if cut > 0 else ""
            if cmd:
                pre84.append(("Bash", {"command": cmd}))
    seen += bt["calls"]
    if first_edit_calls is not None and seen >= first_edit_calls:
        break
logs.append({"task": "T084", "source": "live v2 heartbeats (partial: last 6 calls per beat, cut at ~100 chars)",
             "root": "/ROOT", "calls": None, "first_edit_call": 13, "pre": pre84, "pre_known": len(pre84)})

read_res = {"logs": [], "pooled": {}}
units_dump = []
audit = []
for lg in logs:
    tid = lg["task"]
    if tid not in by_id:
        log(f"{tid}: not a landed task, skipped")
        continue
    i, t = by_id[tid]
    files = seed.index(repo, t["parent"])
    sd = seed.rank(t["title"], t["body"], files, tasks[:i])
    pointed = [f["path"] for f in sd["files"]]
    entry = {"task": tid, "source": lg["source"], "held_out": int(tid[1:]) > CUT, "calls": lg["calls"],
             "first_edit_call": lg["first_edit_call"], "pre_calls": len(lg["pre"]), "units": Counter(), "v": {}}
    us = []
    for k, (name, args) in enumerate(lg["pre"]):
        for u in units_of_call(name, args, lg["root"]):
            us.append((k, u))
    for k, u in us:
        r0 = eval_unit(u, files, t["parent"], {}, pointed)
        entry["units"][r0["cls"] + ("/" + r0.get("kind", "") if r0["cls"] == "code" else "")] += 1
        units_dump.append({"task": tid, "call": k, **{x: y for x, y in r0.items() if x != "answered"}})
    code_units = [(k, u) for k, u in us if eval_unit(u, files, t["parent"], {}, pointed)["cls"] == "code"]
    entry["code_units"] = len(code_units)
    entry["pointer_files"] = sum(eval_unit(u, files, t["parent"], {}, pointed)["pointer"] for _, u in code_units)
    for mode in VARIANTS:
        for b in BUDGETS:
            if (tid, mode, b) not in packs:
                continue
            shown, named, nbytes = packs[(tid, mode, b)]
            ev = [eval_unit(u, files, t["parent"], shown, pointed) for _, u in code_units]
            calls_ans = defaultdict(list)
            for (k, _), e in zip(code_units, ev):
                calls_ans[k].append(e["answered"])
            entry["v"][f"{mode}@{b}"] = {
                "answered": sum(e["answered"] for e in ev), "hit": sum(e["hit"] for e in ev),
                "reads": sum(e["kind"] == "read" for e in ev),
                "reads_answered": sum(e["answered"] for e in ev if e["kind"] == "read"),
                "searches": sum(e["kind"] == "search" for e in ev),
                "searches_answered": sum(e["answered"] for e in ev if e["kind"] == "search"),
                "calls_with_code": len(calls_ans), "calls_all_answered": sum(all(v) for v in calls_ans.values()),
                "bytes": nbytes}
    for k, u in code_units:          # each code unit under a few packs, for audit
        d = {"task": tid, "call": k, "unit": [x if isinstance(x, (str, int, type(None))) else
                                               getattr(x, "pattern", str(x)) for x in u]}
        for key in ("named+test@6000", "outline@3000", "outline+named@6000", "gold@6000"):
            mode, b = key.split("@")
            if (tid, mode, int(b)) in packs:
                e = eval_unit(u, files, t["parent"], packs[(tid, mode, int(b))][0], pointed)
                d[key] = {"answered": e["answered"], "hit": e["hit"]}
        audit.append(d)
    entry["units"] = dict(entry["units"])
    read_res["logs"].append(entry)
    v6 = entry["v"].get("named+test@6000", {})
    log(f"{tid} ({lg['source'][:9]}): pre-edit calls {len(lg['pre'])}, units {entry['units']}, code units "
        f"{len(code_units)}, named+test@6000 answered {v6.get('answered')} hit {v6.get('hit')}")
for name, ents in (("held_out", [e for e in read_res["logs"] if e["held_out"]]), ("all", read_res["logs"])):
    pooled = {"tasks": [e["task"] for e in ents], "code_units": sum(e["code_units"] for e in ents),
              "pointer_files": sum(e["pointer_files"] for e in ents), "v": {}}
    for mode in VARIANTS:
        for b in BUDGETS:
            k = f"{mode}@{b}"
            vs = [e["v"][k] for e in ents if k in e["v"]]
            pooled["v"][k] = {x: sum(v[x] for v in vs) for x in ("answered", "hit", "reads", "reads_answered",
                                                                   "searches", "searches_answered",
                                                                   "calls_with_code", "calls_all_answered")}
    read_res["pooled"][name] = pooled

json.dump({"summary": summary, "rows": rows}, open(OUT / "hunks.json", "w"), indent=1)
json.dump(read_res, open(OUT / "reads.json", "w"), indent=1, default=list)
with open(OUT / "units.jsonl", "w") as fh:
    for u in units_dump:
        fh.write(json.dumps(u) + "\n")
with open(OUT / "units_audit.jsonl", "w") as fh:
    for u in audit:
        fh.write(json.dumps(u) + "\n")

# ------------------------------------------------------------------------------------------------ tables
md = [f"# T099 pack_eval (host {summary['host']}, clone {HEAD[:8]}, {time.time() - T0:.0f} s)", ""]
for name in ("held_out", "all"):
    sl = summary["slices"][name]
    md += [f"## Hunks, slice `{name}`: n={sl['n']} tasks, {sl['hunks']} hunks ({sl['src_hunks']} in non-test .py)",
           "", f"hunks in a seed file: {sl['hunks_in_seed_files']}; inside a symbol today's seed names: "
           f"{sl['today_pointer_reach']}; seed.text max {sl['seed_text_bytes_max']} B; tasks changing an existing "
           f"test file: {sl['v']['named@1500']['test_tasks']}, of which the changed test is in the seed's top 5: "
           f"{sl['tests_in_seed_top5']}", "",
           "| variant | budget B | mean bytes | hunks inside packed lines | any overlap | inside a named symbol | "
           "non-test .py hunks inside | tasks with >=1 | test file hit (tasks) | marginal cov per KB |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for mode in VARIANTS:
        prev_c, prev_b = 0.0, 0
        for b in BUDGETS:
            v = sl["v"][f"{mode}@{b}"]
            c = v["cov_pooled"] or 0
            marg = (c - prev_c) / max(1e-9, (v["bytes_mean"] - prev_b) / 1000) if v["bytes_mean"] > prev_b else 0
            md.append(f"| {mode} | {b} | {v['bytes_mean']} | {v['cov_pooled']} (task mean {v['cov_task_mean']}) | "
                      f"{v['touch_pooled']} | {v['reach_pooled']} | {v['src_cov_pooled']} | {v['tasks_any_cov']} | "
                      f"{v['test_hit_tasks']}/{v['test_tasks']} | {marg:.3f} |")
            prev_c, prev_b = c, v["bytes_mean"]
    md.append("")
for name in ("held_out", "all"):
    p = read_res["pooled"][name]
    md += [f"## Pre-first-edit reads and searches, slice `{name}`: tasks {p['tasks']}, {p['code_units']} code units "
           f"(file named by the seed today: {p['pointer_files']})", "",
           "| variant | budget | answered | hit (any line) | reads answered | searches answered | calls fully answered |",
           "|---|---|---|---|---|---|---|"]
    for mode in VARIANTS:
        for b in BUDGETS:
            v = p["v"][f"{mode}@{b}"]
            md.append(f"| {mode} | {b} | {v['answered']}/{p['code_units']} | {v['hit']} | {v['reads_answered']}/"
                      f"{v['reads']} | {v['searches_answered']}/{v['searches']} | {v['calls_all_answered']}/"
                      f"{v['calls_with_code']} |")
    md.append("")
md += ["## Per task (named+test at 6000 B)", "", "| task | held out | hunks | in seed files | today reach | cov | "
       "reach | bytes | full/sig | tests linked | test hit | top symbols |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
for r in rows:
    v = r["v"]["named+test@6000"]
    md.append(f"| {r['id']} | {r['held_out']} | {r['hunks']} | {r['in_seed_files']} | {r['today_reach']} | {v['cov']} | "
              f"{v['reach']} | {v['bytes']} | {v['full']}/{v['sig']} | {', '.join(v['tests_linked'])} | "
              f"{', '.join(v['test_hit']) or '-'} (changed: {', '.join(r['tests_changed']) or '-'}) | "
              f"{'; '.join(v['top'])} |")
md += ["", "## Logs", ""]
for e in read_res["logs"]:
    md.append(f"- {e['task']} ({e['source']}): calls {e['calls']}, first edit at call {e['first_edit_call']}, "
              f"pre-edit calls {e['pre_calls']}, units {e['units']}")
(OUT / "summary.md").write_text("\n".join(md) + "\n")
print("\n".join(md))
log(f"done in {time.time() - T0:.0f} s")
