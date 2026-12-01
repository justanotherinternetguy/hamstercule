"""A task's seed: for a task text, the files it most likely needs, with defs and line numbers, and the notes earlier
tasks on those files left behind. Model-free and stdlib only (T053's recommendation, ported from its seed_eval.py).

Files are ranked by reciprocal rank fusion (k=10) of three lists: files the text names (by path, or by an identifier
they define; weight 2), whole-file BM25 of the text over the tree (weight 1), and the files changed by the most
similar earlier tasks (weight 1). Files named by path then get an additive prior on top of the fused score (Rivet's
code-mention prior, arXiv:2610.34967 section 3.2): more for a file the title names, decaying with its place among the
named files. A task that names no file fuses a fourth list instead, BM25 over each module's docstring and top-level
terms, and weighs history more (T072's measurement). Measure it on landed tasks with

    python3 -m hamstercule.seed replay --repo REPO_OR_BUNDLE --board DIR [--out FILE.json]
"""
from __future__ import annotations

import argparse
import ast
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from . import gitio

MAIN = "refs/heads/ham/main"        # board.MAIN; board imports this module, so it is not imported here
TEXT_EXT = {".py", ".md", ".toml", ".sh", ".service", ".yml", ".json", ".html", ".js", ".css", ".txt"}
SKIP = (".hamstercule/", "compute-out/")
MAX_BYTES = 200_000
K = 10                              # RRF constant
WEIGHTS = [2, 1, 1]                 # mentions, whole-file BM25, history
PROSE_WEIGHTS = [2.0, 1.0, 1.5, 0.5]    # the same, plus module-summary BM25, when the task names no file by path
PRIOR_TITLE = 0.25                  # added to the fused score of a file the title names by path
PRIOR_BODY = 0.14                   # ... or only the body names
PRIOR_DECAY = 0.5                   # the prior of the rk-th named file is divided by 1 + PRIOR_DECAY * rk
MODULE_SYMS = ("<module>", "<top>", "<file>")
NOTE_CHARS = 240

# --------------------------------------------------------------------------- words

STOP = set("""a an the and or of to in on for is are be by it its as at with from that this these those not no
was were will would can could should may might do does did done has have had i we you he she they them our your
their there here what which who when where how than then so if else but into out over up down all any each one
two more most some such only own same very just also new old use used using via per like make made get got set
def self cls return none true false import class pass raise try except finally while lambda yield with global
str int dict list bool len print args kwargs f t e x n p d s r k v i j ok""".split())
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
PARTS = re.compile(r"[A-Z]+(?=[A-Z][a-z]|\b)|[A-Z]?[a-z]+|[A-Z]+|\d+")


def words(text):
    """Lower-case terms: every identifier whole, and its snake/camel parts."""
    out = []
    for w in WORD.findall(text):
        low = w.lower().strip("_")
        if not low:
            continue
        parts = [p.lower() for p in PARTS.findall(w.replace("_", " "))]
        if low not in STOP and len(low) > 1:
            out.append(low)
        if len(parts) > 1:
            out += [p for p in parts if p not in STOP and len(p) > 1 and p != low]
    return out


class BM25:
    def __init__(self, docs, k1=1.2, b=0.75):
        self.bags = [Counter(d) for d in docs]
        self.len = [sum(b_.values()) for b_ in self.bags]
        self.avg = (sum(self.len) / len(self.len)) if self.len else 1
        self.df = Counter(w for b_ in self.bags for w in b_)
        self.n, self.k1, self.b = len(docs), k1, b

    def idf(self, w):
        return math.log(1 + (self.n - self.df[w] + 0.5) / (self.df[w] + 0.5))

    def scores(self, query):
        q = [(w, self.idf(w)) for w in set(query) if self.df[w]]
        res = []
        for bag, ln in zip(self.bags, self.len):
            s = 0.0
            for w, idf in q:
                tf = bag.get(w)
                if tf:
                    s += idf * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * ln / (self.avg or 1)))
            res.append(s)
        return res

# --------------------------------------------------------------------------- symbols


def _sym(q, line, end, terms):
    return {"q": q, "line": line, "end": end, "terms": terms}


def py_symbols(path, text):
    """One symbol per def/class (name x3, docstring x2, body identifiers and strings, path), plus <module>."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return [_sym("<module>", 1, text.count("\n") + 1, words(path) + words(text))]
    syms = []

    def body_terms(node):
        t = []
        for sub in ast.walk(node):
            if isinstance(sub, ast.Name):
                t.append(sub.id)
            elif isinstance(sub, ast.Attribute):
                t.append(sub.attr)
            elif isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                t.append(sub.value)
            elif isinstance(sub, ast.arg):
                t.append(sub.arg)
        return words(" ".join(t))

    def visit(node, prefix):
        for ch in ast.iter_child_nodes(node):
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                q = f"{prefix}{ch.name}"
                doc = ast.get_docstring(ch) or ""
                syms.append(_sym(q, ch.lineno, ch.end_lineno or ch.lineno,
                                 words(ch.name) * 3 + words(prefix.replace(".", " ")) + words(doc) * 2
                                 + body_terms(ch) + words(path)))
                visit(ch, q + ".")
    try:
        visit(tree, "")
    except RecursionError:
        pass
    t = words(path) * 3 + words(ast.get_docstring(tree) or "") * 2
    for n in tree.body:
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            t += body_terms(n)
    syms.append(_sym("<module>", 1, 1, t))
    return syms


def md_symbols(path, text):
    """Markdown: one symbol per heading section. Any other text file: one symbol for the whole file."""
    lines = text.splitlines()
    heads = [i for i, l in enumerate(lines) if path.endswith(".md") and re.match(r"#{1,4} ", l)]
    if not heads:
        return [_sym("<file>", 1, max(1, len(lines)), words(path) * 3 + words(text))]
    out = []
    if heads[0] > 0:
        out.append(_sym("<top>", 1, heads[0], words(path) * 3 + words("\n".join(lines[:heads[0]]))))
    for a, b in zip(heads, heads[1:] + [len(lines)]):
        title = lines[a].lstrip("#").strip()
        out.append(_sym(title[:60], a + 1, b, words(title) * 3 + words(path) + words("\n".join(lines[a:b]))))
    return out


def _python_script(text):
    return text.startswith("#!") and "python" in text.split("\n", 1)[0]


def symbols(path, text):
    if path.endswith(".py") or (path.startswith("bin/") and _python_script(text)):
        return py_symbols(path, text)
    return md_symbols(path, text)

# --------------------------------------------------------------------------- index

_BLOBS: dict = {}       # (blob sha, path) -> symbols
_TREES: dict = {}       # (repo, commit or tree sha) -> {path: symbols}


def _kept(path):
    if path.startswith(SKIP):
        return False
    return Path(path).suffix in TEXT_EXT or path.startswith("bin/")


def index(repo, sha, cache=None) -> dict:
    """{path: [{"q", "line", "end", "terms"}]} for the text files of the tree at `sha`, read without a checkout.
    `cache` is a directory where each blob's symbols are kept as JSON, so a later index reads only what changed."""
    key = (str(repo), sha)
    if key in _TREES:
        return _TREES[key]
    raw = gitio.git(repo, "ls-tree", "-r", "-l", "-z", "--end-of-options", sha, raw=True)
    want = []                           # (path, blob sha)
    for entry in raw.split("\0"):
        meta, _, path = entry.partition("\t")
        f = meta.split()
        if len(f) < 4 or f[1] != "blob" or f[0] == "120000" or not f[3].isdigit():
            continue
        if int(f[3]) < MAX_BYTES and _kept(path):
            want.append((path, f[2]))
    cdir = Path(cache) if cache else None
    out, missing = {}, []
    for path, blob in want:
        syms = _BLOBS.get((blob, path))
        if syms is None and cdir:
            try:
                syms = json.loads((cdir / f"{blob}.json").read_text()).get(path)
            except (OSError, ValueError, AttributeError):
                syms = None
        if syms is None:
            missing.append((path, blob))
        else:
            _BLOBS[(blob, path)] = out[path] = syms
    data = gitio.read_blobs(repo, [b for _, b in missing]) if missing else {}
    for path, blob in missing:
        b = data.get(blob)
        if b is None or b"\0" in b[:8000]:
            continue
        text = b.decode("utf-8", "replace")
        if Path(path).suffix not in TEXT_EXT and not _python_script(text):     # bin/ scripts: python only
            continue
        syms = symbols(path, text)
        _BLOBS[(blob, path)] = out[path] = syms
        if cdir:
            _store(cdir / f"{blob}.json", path, syms)
    out = {p: out[p] for p, _ in want if p in out}
    if len(_BLOBS) > 50_000:
        _BLOBS.clear()
    if len(_TREES) >= 8:
        _TREES.pop(next(iter(_TREES)))
    _TREES[key] = out
    return out


def _store(f, path, syms):
    """Add one path's symbols to a blob's cache file, written whole and renamed into place."""
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        try:
            have = json.loads(f.read_text())
            have = have if isinstance(have, dict) else {}
        except (OSError, ValueError):
            have = {}
        have[path] = syms
        tmp = f.with_name(f"{f.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(have))
        os.replace(tmp, f)
    except OSError:
        pass

# --------------------------------------------------------------------------- rank

MENTION_PATH = re.compile(r"[\w./-]+\.(?:py|md|toml|sh|service|yml|json|html)\b")
MENTION_SYM = re.compile(r"`([A-Za-z_][\w.]*)(?:\(\))?`|\b([a-z_]+\.[a-z_][a-z0-9_]+)\b|\b([a-z]+_[a-z0-9_]+)\b")


def _rrf_scores(rankings, weights=None, k=K):
    """{file: fused score}, in the order files were first met (which sorting keeps for ties)."""
    s = defaultdict(float)
    for i, r in enumerate(rankings):
        w = (weights or [1] * len(rankings))[i]
        for rank_, f in enumerate(r):
            s[f] += w / (k + rank_ + 1)
    return s


def rrf(*rankings, k=K, weights=None):
    s = _rrf_scores(rankings, weights, k)
    return [f for f, _ in sorted(s.items(), key=lambda x: -x[1])]


_BM = {}            # one slot: the BM25 indexes of the last `files` ranked, which the hub reuses for one head


def _indexes(files):
    hit = _BM.get("v")
    if hit and hit[0] is files:
        return hit[1:]
    paths = list(files)
    flat = [(f, s) for f in paths for s in files[f]]
    mods = []                           # a file's summary: the terms of its first <module>/<top>/<file> symbol
    for f in paths:
        m = next((s["terms"] for s in files[f] if s["q"] in MODULE_SYMS), None)
        mods.append(m if m is not None else words(f))
    res = (paths, BM25([[w for s in files[f] for w in s["terms"]] for f in paths]),
           flat, BM25([s["terms"] for _, s in flat]), BM25(mods))
    _BM["v"] = (files, *res)
    return res


def _bases(files):
    base = defaultdict(list)
    for f in files:
        base[Path(f).name].append(f)
    return base


def _path_hits(text, files, base):
    """Every file a path in the text resolves to, once per mention, in order of appearance."""
    out = []
    for m in MENTION_PATH.finditer(text):
        p = m.group(0).lstrip("./")
        out += [p] if p in files else [f for f in files if f.endswith("/" + p)] or base.get(Path(p).name, [])
    return out


def _named_priority(title, body, files):
    """(files named by path in priority order, those of them the title names): the title's in order of appearance,
    then the body-only ones by (-count, first position)."""
    base = _bases(files)
    t_hits = list(dict.fromkeys(_path_hits(title, files, base)))
    every = t_hits + _path_hits(body, files, base)
    counts, first = Counter(every), {}
    for i, f in enumerate(every):
        first.setdefault(f, i)
    in_title = set(t_hits)
    body_only = sorted((f for f in first if f not in in_title), key=lambda f: (-counts[f], first[f]))
    return t_hits + body_only, in_title


def mentions(text, files):
    """Files the text names by path (also by basename), and then files that define an identifier it names."""
    base = _bases(files)
    named = list(dict.fromkeys(_path_hits(text, files, base)))
    mentioned = list(named)
    symnames = defaultdict(set)
    for f, syms in files.items():
        stem = Path(f).stem
        for s in syms:
            if not s["q"].startswith("<"):
                symnames[s["q"].split(".")[-1]].add(f)
                symnames[f"{stem}.{s['q']}"].add(f)
    for m in MENTION_SYM.finditer(text):
        ident = next(g for g in m.groups() if g)
        if "." in ident:
            cands = symnames.get(ident) or symnames.get(ident.split(".")[-1])
        else:
            cands = symnames.get(ident)
        if ident.count(".") == 1 and ident.split(".")[0] + ".py" in base:      # module.func: the module itself
            cands = (cands or set()) | set(base[ident.split(".")[0] + ".py"])
        if cands and len(cands) <= 3:
            mentioned += [c for c in sorted(cands) if c not in mentioned]
    return named, mentioned


def rank(title, body, files, earlier, n_files=5, n_syms=3) -> dict:
    """The seed for one task: `files` from `index`, `earlier` the landed tasks before it, oldest first, each
    {"id", "title", "body", "changed": [paths], "note"}."""
    text = f"{title}\n{title}\n{body}"
    q = words(text)
    paths, file_bm, flat, sym_bm, mod_bm = _indexes(files)
    fs = file_bm.scores(q)
    by_file = [paths[i] for i in sorted(range(len(paths)), key=lambda i: -fs[i]) if fs[i] > 0]
    _, mentioned = mentions(text, files)
    named, in_title = _named_priority(title, body, files)
    hist, similar = [], []
    if earlier:
        hs = BM25([words(f"{e['title']} {e['title']} {e.get('body') or ''}") for e in earlier]).scores(q)
        agg = defaultdict(float)
        for i in sorted(range(len(earlier)), key=lambda i: -hs[i])[:5]:
            if hs[i] <= 0:
                continue
            similar.append(i)
            for f in dict.fromkeys(earlier[i].get("changed") or []):
                if f in files:
                    agg[f] += hs[i]
        hist = [f for f, _ in sorted(agg.items(), key=lambda x: -x[1])]
    by_mod = []
    if named:
        score = _rrf_scores((mentioned, by_file, hist), WEIGHTS)
        for rk, f in enumerate(named):
            score[f] += (PRIOR_TITLE if f in in_title else PRIOR_BODY) / (1 + PRIOR_DECAY * rk)
    else:
        ms = mod_bm.scores(q)
        by_mod = [paths[i] for i in sorted(range(len(paths)), key=lambda i: -ms[i]) if ms[i] > 0]
        score = _rrf_scores((mentioned, by_file, hist, by_mod), PROSE_WEIGHTS)
    ranked = [f for f, _ in sorted(score.items(), key=lambda x: -x[1])]
    chosen = ranked[:max(0, n_files)]
    want = set(chosen)
    ss = sym_bm.scores(q) if chosen else []
    best = defaultdict(list)
    for i in sorted(range(len(flat)), key=lambda i: -ss[i]):
        f, s = flat[i]
        if ss[i] <= 0:
            break
        if f in want and not s["q"].startswith("<") and len(best[f]) < n_syms:
            best[f].append([s["q"], s["line"]])
    out = []
    for f in chosen:
        why = ("named in the task" if f in named else
               "a name in the task is defined here" if f in mentioned else
               "changed by similar tasks" if f in hist[:5] else
               "module summary match" if f in by_mod[:5] else "word match")
        out.append({"path": f, "why": why, "syms": best.get(f, [])})
    notes = []
    for i in similar:
        e = earlier[i]
        touched = [f for f in dict.fromkeys(e.get("changed") or []) if f in want]
        if touched and len(notes) < 3:
            notes.append({"task": e["id"], "title": e.get("title") or "", "files": touched[:3],
                          "note": " ".join((e.get("note") or "").split())[:NOTE_CHARS]})
    return {"files": out, "notes": notes, "ranked": ranked, "named": named}

# --------------------------------------------------------------------------- the hub's entry point


def section(md, name):
    m = re.search(rf"^## {re.escape(name)}\s*$(.*?)(?=^## |\Z)", md, re.M | re.S)
    return m.group(1).strip() if m else ""


def worth_knowing(report):
    """The first bullet of a report's `## Worth knowing`, on one line, or ""."""
    wk = section(report or "", "Worth knowing")
    if not wk:
        return ""
    return " ".join(wk.split("\n- ")[0].lstrip("- ").split())[:NOTE_CHARS]


def changed(repo, sha, parent=None):
    """The paths a commit changed against its first parent (or `parent`), outside the workspace and job outputs.
    A rename counts both names."""
    rc, out, _ = gitio.git_rc(repo, "diff", "--name-only", "--no-renames", parent or f"{sha}^1", sha)
    if rc:
        return []
    return [p for p in out.splitlines() if p and not p.startswith(SKIP)]


_CHANGED: dict = {}         # landed sha -> changed paths: a commit never changes


def _changed_cached(repo, sha, cdir):
    if sha in _CHANGED:
        return _CHANGED[sha]
    f = cdir / f"diff-{sha}.json"
    try:
        res = json.loads(f.read_text())
    except (OSError, ValueError):
        res = None
    if not isinstance(res, list):
        res = changed(repo, sha)
        try:
            cdir.mkdir(parents=True, exist_ok=True)
            tmp = f.with_name(f"{f.name}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(res))
            os.replace(tmp, f)
        except OSError:
            pass
    _CHANGED[sha] = res
    return res


def _order(kv):
    tid, item = kv
    done = item.get("done")
    num = int(re.sub(r"\D", "", tid) or 0)
    return (done if isinstance(done, (int, float)) else 0, num, tid)


def earlier_tasks(ws, st, cdir):
    out = []
    for tid, item in sorted(((k, v) for k, v in (st.get("items") or {}).items()
                             if isinstance(v, dict) and isinstance(v.get("landed"), str) and v.get("landed")),
                            key=_order):
        d = ws.read_json(ws.p("board", f"{tid}.json")) or {}
        try:
            report = ws.p("board", tid, "report.md").read_text(errors="replace")
        except OSError:
            report = ""
        out.append({"id": tid, "title": d.get("title") or tid, "body": d.get("body") or "",
                    "changed": _changed_cached(ws.root, item["landed"], cdir), "note": worth_knowing(report)})
    return out


def choose(ws, st, title, body, n_files=5, n_syms=3) -> dict:
    """The seed for a task the hub is about to issue, over ham/main and the landed tasks in `st`. {} when there is
    none to give or anything goes wrong: a seed never stops a task from being issued."""
    if n_files <= 0:
        return {}
    try:
        head = gitio.rev(ws.root, MAIN)
        if not head:
            return {}
        cdir = ws.p("local", "seed")
        files = index(ws.root, head, cache=cdir)
        res = rank(title or "", body or "", files, earlier_tasks(ws, st or {}, cdir), n_files, n_syms)
        res["head"] = head
        return res
    except Exception:
        return {}


def text(seed, cap=1500) -> str:
    """The prompt section for a seed, at most `cap` bytes: notes go first, then files from the end."""
    if not seed or not seed.get("files"):
        return ""
    head = ["## Where to start", "",
            f"Chosen by word match over ham/main at {str(seed.get('head') or '')[:8]} and earlier tasks; "
            "not checked: open them before relying on them."]
    files = []
    for f in seed["files"]:
        syms = ", ".join(f"`{q}` :{line}" for q, line in f.get("syms") or [])
        files.append(f"- `{f['path']}` ({f['why']})" + (f": {syms}" if syms else ""))
    notes = []
    for n in seed.get("notes") or []:
        title = " ".join(str(n.get("title") or "").split())[:60]
        line = f"- {n['task']}" + (f" ({title})" if title else "") + " changed " + \
            ", ".join(f"`{p}`" for p in n.get("files") or [])
        notes.append(line + (f". Worth knowing: {n['note']}" if n.get("note") else "."))
    while files:
        out = "\n".join(head + files + (["", "Earlier tasks on these files:"] + notes if notes else []))
        if len(out.encode()) <= cap:
            return out
        if notes:
            notes.pop()
        else:
            files.pop()
    return ""

# --------------------------------------------------------------------------- replay


def landed_tasks(repo, board):
    """Every non-merge `Tnnn: ...` commit on HEAD, oldest first, with what it changed and its board record."""
    log = gitio.git(repo, "log", "--reverse", "--format=%H %P\t%s", "HEAD").splitlines()
    tasks = []
    for line in log:
        shas, _, subj = line.partition("\t")
        sha, *parents = shas.split()
        m = re.match(r"(T\d{3,}): ", subj)
        if not m or len(parents) != 1:
            continue
        tid = m.group(1)
        rec = {}
        f = Path(board) / f"{tid}.json"
        try:
            rec = json.loads(f.read_text())
        except (OSError, ValueError):
            pass
        try:
            report = (Path(board) / tid / "report.md").read_text(errors="replace")
        except OSError:
            report = ""
        tasks.append({"id": tid, "sha": sha, "parent": parents[0], "subject": subj,
                      "title": rec.get("title") or subj.split(": ", 1)[1], "body": rec.get("body") or "",
                      "changed": changed(repo, sha, parents[0]), "note": worth_knowing(report)})
    return tasks


def metrics(ranked, gold, k=5):
    gold = set(gold)
    if not gold:
        return None
    hit = len(gold & set(ranked[:k]))
    rr = next((1 / (i + 1) for i, f in enumerate(ranked) if f in gold), 0.0)
    return {f"R@{k}": hit / len(gold), f"hit@{k}": 1.0 if hit else 0.0, f"P@{k}": hit / k, "MRR": rr}


def _mean(rows, key):
    return round(sum(r[key] for r in rows) / len(rows), 3) if rows else None


def replay(repo, board):
    """Rank every landed task from what was known before it, and score the ranking against what it changed."""
    tasks = landed_tasks(repo, board)
    rows, biggest = [], 0
    for i, t in enumerate(tasks):
        files = index(repo, t["parent"])
        gold = [p for p in t["changed"] if p in files]
        if not gold:
            continue
        seed = rank(t["title"], t["body"], files, tasks[:i])
        seed["head"] = t["parent"]
        biggest = max(biggest, len(text(seed).encode()))
        rows.append({"id": t["id"], "gold": gold, "top5": seed["ranked"][:5], "named": seed["named"],
                     "fused": metrics(seed["ranked"], gold), "baseline": metrics(seed["named"], gold)})
    keys = ("R@5", "hit@5", "P@5", "MRR")
    return {"n": len(rows),
            "fused": {k: _mean([r["fused"] for r in rows], k) for k in keys},
            "named": {k: _mean([r["baseline"] for r in rows], k) for k in keys},
            "max_text_bytes": biggest, "tasks": rows}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m hamstercule.seed", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("replay", help="score the seed on the landed tasks of a repository's history")
    r.add_argument("--repo", required=True, help="a repository directory or a git bundle")
    r.add_argument("--board", required=True, help="the directory holding Tnnn.json and Tnnn/report.md")
    r.add_argument("--out", help="write the result here as JSON too")
    a = ap.parse_args(argv)
    tmp = None
    try:
        repo = Path(a.repo)
        if repo.is_file():
            tmp = tempfile.mkdtemp(prefix="seed_replay_")
            subprocess.run(["git", "clone", "-q", str(repo), str(Path(tmp) / "r")], check=True)
            repo = Path(tmp) / "r"
        res = replay(repo, a.board)
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    summary = {k: v for k, v in res.items() if k != "tasks"}
    print(json.dumps(summary, indent=1))
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
