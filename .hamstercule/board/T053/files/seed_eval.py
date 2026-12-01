#!/usr/bin/env python3
"""Offline evaluation of a model-free task seed on this run's landed tasks (T053, track task-seed).

For every commit `Tnnn: ...` on the integration history, rebuild what the hub could have known when it issued the
task (the tree at the commit's parent, the earlier landed tasks, their board records and reports), rank the files and
symbols a seed would name, and compare them with what the commit changed. Then read the agents' stream logs and ask
how much of their reading before the first edit went to files the seed would have named.

Stdlib only. Usage:
    seed_eval.py --repo REPO_OR_BUNDLE --board .hamstercule/board --logs DIR --out DIR
where DIR for --logs holds claude/, codex/ and agy/ copies of the nodes' .ham-node/logs.
"""
import argparse
import ast
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

# --------------------------------------------------------------------------- git

def git(repo, *args, binary=False):
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True)
    return out.stdout if binary else out.stdout.decode("utf-8", "replace")


def open_repo(path):
    p = Path(path)
    if p.is_file():                             # a bundle: clone it somewhere private
        d = Path(tempfile.mkdtemp(prefix="seed_eval_"))
        subprocess.run(["git", "clone", "-q", str(p), str(d / "r")], check=True)
        return d / "r"
    return p


def tree_files(repo, sha):
    names = git(repo, "ls-tree", "-r", "--name-only", sha).splitlines()
    return [n for n in names if not n.startswith(".hamstercule/") and Path(n).suffix in TEXT_EXT
            or n.startswith("bin/")]


def read_blobs(repo, sha, names):
    """{path: text} for these paths at `sha`, through one cat-file --batch."""
    req = "".join(f"{sha}:{n}\n" for n in names).encode()
    out = subprocess.run(["git", "-C", str(repo), "cat-file", "--batch"], input=req, capture_output=True,
                         check=True).stdout
    res, i = {}, 0
    for n in names:
        nl = out.index(b"\n", i)
        head = out[i:nl].decode()
        if head.endswith("missing"):
            i = nl + 1
            continue
        size = int(head.split()[2])
        res[n] = out[nl + 1:nl + 1 + size].decode("utf-8", "replace")
        i = nl + 1 + size + 1
    return res


TEXT_EXT = {".py", ".md", ".toml", ".sh", ".service", ".yml", ".json", ".html", ".js", ".css", ".txt"}

# --------------------------------------------------------------------------- words

STOP = set("""a an the and or of to in on for is are be by it its as at with from that this these those not no
was were will would can could should may might do does did done has have had i we you he she they them our your
their there here what which who when where how than then so if else but into out over up down all any each one
two more most some such only own same very just also new old use used using via per like make made get got set
def self cls return none true false import class pass raise try except finally while lambda yield with global
str int dict list bool len print args kwargs f t e x n p d s r k v i j ok""".split())
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def words(text):
    """Lower-case terms: every identifier whole, and its snake/camel parts."""
    out = []
    for w in WORD.findall(text):
        low = w.lower().strip("_")
        if not low:
            continue
        parts = [p.lower() for p in re.findall(r"[A-Z]+(?=[A-Z][a-z]|\b)|[A-Z]?[a-z]+|[A-Z]+|\d+", w.replace("_", " "))]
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
        q = set(query)
        res = []
        for bag, ln in zip(self.bags, self.len):
            s = 0.0
            for w in q:
                tf = bag.get(w)
                if tf:
                    s += self.idf(w) * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * ln / (self.avg or 1)))
            res.append(s)
        return res

# --------------------------------------------------------------------------- symbols

def py_symbols(path, text):
    """[(qualname, start, end, terms)] for every def/class, plus <module> for the rest."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return [("<module>", 1, text.count("\n") + 1, words(path) + words(text))]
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
                name_t = words(ch.name) * 3 + words(prefix.replace(".", " "))
                doc = ast.get_docstring(ch) or ""
                syms.append((q, ch.lineno, ch.end_lineno or ch.lineno, name_t + words(doc) * 2 + body_terms(ch)
                             + words(path)))
                visit(ch, q + ".")
    visit(tree, "")
    mod_doc = ast.get_docstring(tree) or ""
    top = [n for n in tree.body if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    t = words(path) * 3 + words(mod_doc) * 2
    for n in top:
        t += body_terms(n)
    syms.append(("<module>", 1, 1, t))
    return syms


def md_symbols(path, text):
    """Markdown and other text: one symbol per heading section (or the whole file)."""
    lines = text.splitlines()
    heads = [i for i, l in enumerate(lines) if path.endswith(".md") and re.match(r"#{1,4} ", l)]
    if not heads:
        return [("<file>", 1, len(lines), words(path) * 3 + words(text))]
    out = []
    if heads[0] > 0:
        out.append(("<top>", 1, heads[0], words(path) * 3 + words("\n".join(lines[:heads[0]]))))
    for a, b in zip(heads, heads[1:] + [len(lines)]):
        title = lines[a].lstrip("#").strip()
        out.append((title[:60], a + 1, b, words(title) * 3 + words(path) + words("\n".join(lines[a:b]))))
    return out


def symbols(path, text):
    if path.endswith(".py") or (path.startswith("bin/") and text.startswith("#!") and "python" in text[:80]):
        return py_symbols(path, text)
    return md_symbols(path, text)


def enclosing(syms, line):
    """The innermost def/class whose span holds `line`, else None."""
    best = None
    for q, a, b, _ in syms:
        if q.startswith("<"):
            continue
        if a <= line <= b and (best is None or (b - a) < (best[2] - best[1])):
            best = (q, a, b)
    return best[0] if best else None

# --------------------------------------------------------------------------- tasks

def landed_tasks(repo, board):
    """Every `Tnnn: ...` commit, oldest first, with what it changed and the board record of its task."""
    log = git(repo, "log", "--reverse", "--format=%H %P %ct %s", "HEAD").splitlines()
    tasks = []
    for line in log:
        sha, parent, ct, subj = line.split(" ", 3)
        m = re.match(r"(T\d{3,}): ", subj)
        if not m or " " in parent:
            continue
        tid = m.group(1)
        changed = []
        for row in git(repo, "diff", "--name-status", "-M", parent, sha).splitlines():
            st, *paths = row.split("\t")
            path = paths[-1]
            if path.startswith(".hamstercule/") or path.startswith("compute-out/"):
                continue
            changed.append((st[0], paths[0], path))
        rec = {}
        f = Path(board) / f"{tid}.json"
        if f.exists():
            rec = json.loads(f.read_text())
        rep = Path(board) / tid / "report.md"
        tasks.append({"id": tid, "sha": sha, "parent": parent, "time": int(ct), "subject": subj,
                      "title": rec.get("title") or subj.split(": ", 1)[1], "body": rec.get("body") or "",
                      "kind": rec.get("kind", "?"), "changed": changed,
                      "report": rep.read_text() if rep.exists() else ""})
    return tasks


def hunks(repo, parent, sha, path_old, path_new):
    """Old-side and new-side touched line numbers of one file's diff."""
    old, new = set(), set()
    try:
        d = git(repo, "diff", "-U0", parent, sha, "--", path_old, path_new)
    except subprocess.CalledProcessError:
        return old, new
    for m in re.finditer(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", d, re.M):
        a, la, c, lc = int(m.group(1)), int(m.group(2) or 1), int(m.group(3)), int(m.group(4) or 1)
        old.update(range(a, a + la) if la else (a, a + 1))
        new.update(range(c, c + lc) if lc else (c,))
    return old, new


def section(md, name):
    m = re.search(rf"^## {re.escape(name)}\s*$(.*?)(?=^## |\Z)", md, re.M | re.S)
    return m.group(1).strip() if m else ""

# --------------------------------------------------------------------------- seed

MENTION_PATH = re.compile(r"[\w./-]+\.(?:py|md|toml|sh|service|yml|json|html)\b")
MENTION_SYM = re.compile(r"`([A-Za-z_][\w.]*)(?:\(\))?`|\b([a-z_]+\.[a-z_][a-z0-9_]+)\b|\b([a-z]+_[a-z0-9_]+)\b")


def rrf(*rankings, k=10, weights=None):
    s = defaultdict(float)
    for i, r in enumerate(rankings):
        w = (weights or [1] * len(rankings))[i]
        for rank, f in enumerate(r):
            s[f] += w / (k + rank + 1)
    return [f for f, _ in sorted(s.items(), key=lambda x: -x[1])]


def build_seed(task, files, syms_by_file, earlier, top_sym=40):
    """Rankings of files (several methods) and of symbols, for one task, from what was known before it."""
    query_text = f"{task['title']}\n{task['title']}\n{task['body']}"
    q = words(query_text)
    # 1. symbol-level BM25 over the tree, aggregated to files by max
    flat = [(f, s) for f in files for s in syms_by_file[f]]
    bm = BM25([s[3] for _, s in flat])
    sc = bm.scores(q)
    order = sorted(range(len(flat)), key=lambda i: -sc[i])
    sym_rank = [(flat[i][0], flat[i][1][0], flat[i][1][1], round(sc[i], 2)) for i in order[:top_sym] if sc[i] > 0]
    best = {}
    for i in order:
        f = flat[i][0]
        if sc[i] > 0 and f not in best:
            best[f] = sc[i]
    by_sym = list(best)
    # 2. whole-file BM25
    fb = BM25([[w for s in syms_by_file[f] for w in s[3]] for f in files])
    fs = fb.scores(q)
    by_file = [files[i] for i in sorted(range(len(files)), key=lambda i: -fs[i]) if fs[i] > 0]
    # 3. explicit mentions in the task text: paths, then dotted/backticked identifiers that name a symbol
    mentioned = []
    base = defaultdict(list)
    for f in files:
        base[Path(f).name].append(f)
    for m in MENTION_PATH.finditer(query_text):
        p = m.group(0).lstrip("./")
        hits = [p] if p in files else [f for f in files if f.endswith("/" + p)] or base.get(Path(p).name, [])
        mentioned += [h for h in hits if h not in mentioned]
    by_path = list(mentioned)                  # files the task text names by path
    symnames = defaultdict(set)
    for f in files:
        stem = Path(f).stem
        for s in syms_by_file[f]:
            if not s[0].startswith("<"):
                symnames[s[0].split(".")[-1]].add(f)
                symnames[f"{stem}.{s[0]}"].add(f)
    for m in MENTION_SYM.finditer(query_text):
        ident = next(g for g in m.groups() if g)
        cands = symnames.get(ident) or symnames.get(ident.split(".")[-1]) if "." in ident else symnames.get(ident)
        if ident.count(".") == 1 and ident.split(".")[0] + ".py" in base:      # module.func: the module itself
            cands = (cands or set()) | set(base[ident.split(".")[0] + ".py"])
        if cands and len(cands) <= 3:
            mentioned += [c for c in sorted(cands) if c not in mentioned]
    # 4. history: BM25 over earlier tasks' title+body, files they changed, aggregated by score (Gandhi et al. 2025)
    hist, similar = [], []
    if earlier:
        hb = BM25([words(f"{e['title']} {e['title']} {e['body']}") for e in earlier])
        hs = hb.scores(q)
        agg = defaultdict(float)
        top = sorted(range(len(earlier)), key=lambda i: -hs[i])[:5]
        for i in top:
            if hs[i] <= 0:
                continue
            similar.append((earlier[i]["id"], round(hs[i], 2)))
            for _, _, f in earlier[i]["changed"]:
                if f in files:
                    agg[f] += hs[i]
        hist = [f for f, _ in sorted(agg.items(), key=lambda x: -x[1])]
    # 5. prior: how often each file changed before
    pop = Counter(f for e in earlier for _, _, f in e["changed"] if f in files)
    prior = [f for f, _ in pop.most_common()]
    fused = rrf(mentioned, by_sym, hist, weights=[2, 1, 1])
    fused_nohist = rrf(mentioned, by_sym, weights=[2, 1])
    return {"sym": by_sym, "file": by_file, "mention": mentioned, "hist": hist, "prior": prior,
            "fused": fused, "fused_nohist": fused_nohist, "fused_file": rrf(mentioned, by_file, hist, weights=[2, 1, 1]),
            "fused_prior": rrf(mentioned, by_sym, hist, prior, weights=[2, 1, 1, 0.5]),
            "mention_path": by_path,
            "fused_all": rrf(by_path, [m for m in mentioned if m not in by_path], by_file, by_sym, hist, prior,
                             weights=[3, 1, 1, 1, 1, 0.5])}, sym_rank, similar

# --------------------------------------------------------------------------- metrics

def metrics(ranked, gold, ks=(3, 5, 8, 10)):
    gold = set(gold)
    if not gold:
        return None
    m = {}
    for k in ks:
        top = ranked[:k]
        hit = len(gold & set(top))
        m[f"R@{k}"] = hit / len(gold)
        m[f"P@{k}"] = hit / k
        m[f"hit@{k}"] = 1.0 if hit else 0.0
        m[f"F1@{k}"] = (2 * hit / (len(gold) + k))
    rr = 0.0
    for i, f in enumerate(ranked):
        if f in gold:
            rr = 1 / (i + 1)
            break
    m["MRR"] = rr
    return m


def mean(rows, key):
    v = [r[key] for r in rows if r is not None and key in r]
    return round(sum(v) / len(v), 3) if v else None

# --------------------------------------------------------------------------- logs

EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "replace_file_content", "write_to_file",
              "multi_replace_file_content", "sed_file", "notebook_edit", "edit_file", "write_file"}
READ_TOOLS = {"Read", "view_file", "read_file", "view_file_outline", "view_code_item"}
SEARCH_TOOLS = {"Grep", "Glob", "mcp__fff__grep", "mcp__fff__find_files", "mcp__fff__multi_grep", "grep_search",
                "find_by_name", "list_dir", "LS"}
SHELL_EDIT = re.compile(r"\bsed\s+-i|\bapply_patch\b|(?<![<>])>\s*(?!/dev/)[\w./-]+\.(?:py|md|toml|sh|json)|"
                        r"\btee\s+[\w./-]+\.(?:py|md)|\bperl\s+-pi")
SHELL_READ = re.compile(r"\b(cat|sed\s+-n|head|tail|nl|less|bat|awk)\b")
SHELL_SEARCH = re.compile(r"\b(rg|grep|find|ls|git\s+grep|fd|tree)\b")
PATHLIKE = re.compile(r"(?<![\w-])((?:[\w.-]+/)*[\w.-]+\.(?:py|md|toml|sh|service|json|yml|html))\b")


def norm(path, wt):
    p = str(path)
    if wt and p.startswith(wt):
        p = p[len(wt):].lstrip("/")
    p = re.sub(r"^.*?/\.ham-node/wt/T\d+\.\w+(?:\.\d+)?/", "", p)
    return p.lstrip("./")


def is_project(p):
    return bool(p) and not p.startswith(".hamstercule") and not p.startswith("/") and not p.startswith("compute-out")


def classify_shell(cmd):
    """Shell calls: edit / read / search / other, and the project paths they name."""
    c = re.sub(r"<<\s*'?(\w+)'?.*?\n\1\b", "", cmd, flags=re.S)       # heredoc bodies are not paths read
    paths = [m.group(1) for m in PATHLIKE.finditer(c)]
    if "ham compute" in c or "ham check" in c or "pytest" in c or "tests/run.py" in c:
        return "run", paths
    if SHELL_EDIT.search(c) or re.search(r"python3?\s+-\s*<<|python3?\s+-c\s+.*(write_text|\.write\()", cmd):
        return "edit", paths
    if SHELL_SEARCH.search(c) and not SHELL_READ.search(c.split("|")[0]):
        return "search", paths
    if SHELL_READ.search(c):
        return "read", paths
    if SHELL_SEARCH.search(c):
        return "search", paths
    return "other", paths


def calls_claude(path):
    calls, wt, t0 = [], None, None
    for line in open(path, errors="replace"):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        ts = o.get("written_at") or o.get("timestamp")
        if ts and t0 is None:
            t0 = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if o.get("type") == "system" and o.get("subtype") == "init":
            wt = o.get("cwd")
        if o.get("type") != "assistant" or o.get("parent_tool_use_id"):
            continue
        t = (datetime.fromisoformat(ts.replace("Z", "+00:00")) - t0).total_seconds() if ts and t0 else None
        for c in (o.get("message") or {}).get("content") or []:
            if c.get("type") != "tool_use":
                continue
            name, inp = c.get("name"), c.get("input") or {}
            if name in EDIT_TOOLS:
                calls.append(("edit", [norm(inp.get("file_path") or inp.get("notebook_path"), wt)], t, name))
            elif name in READ_TOOLS:
                calls.append(("read", [norm(inp.get("file_path"), wt)], t, name))
            elif name in SEARCH_TOOLS:
                q = " ".join(str(v) for v in inp.values())
                calls.append(("search", [norm(m.group(1), wt) for m in PATHLIKE.finditer(q)], t, name))
            elif name == "Bash":
                kind, paths = classify_shell(inp.get("command", ""))
                calls.append((kind, [norm(p, wt) for p in paths], t, "Bash"))
            else:
                calls.append(("other", [], t, name))
    return calls


def calls_codex(path):
    calls, wt = [], None
    for line in open(path, errors="replace"):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if o.get("type") != "item.completed":
            continue
        it = o.get("item") or {}
        if it.get("type") == "command_execution":
            cmd = it.get("command", "")
            m = re.search(r"-lc ['\"](.*)['\"]$", cmd, re.S)
            kind, paths = classify_shell(m.group(1) if m else cmd)
            calls.append((kind, [norm(p, wt) for p in paths], None, "shell"))
        elif it.get("type") == "file_change":
            calls.append(("edit", [norm(c.get("path"), wt) for c in it.get("changes") or []], None, "file_change"))
        elif it.get("type") in ("mcp_tool_call", "web_search"):
            calls.append(("other", [], None, it.get("type")))
    # codex paths are absolute under the worktree: strip it
    return [(k, [re.sub(r"^.*?/\.ham-node/wt/T\d+\.\w+/", "", p) for p in ps], t, n) for k, ps, t, n in calls]


def calls_agy(path):
    calls, wt, t = [], None, 0.0
    for line in open(path, errors="replace"):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if o.get("event") == "init":
            wt = (o.get("init") or {}).get("cwd")
        su = o.get("step_update") or {}
        if su.get("state") != "DONE":
            continue
        t += float(su.get("duration_seconds") or 0)     # agy logs have no clock: the sum of step durations
        if su.get("step_type") != "tool":
            continue
        name = su.get("tool_name")
        p = ((su.get("tool_info") or {}).get("parameters")) or {}
        if name in EDIT_TOOLS:
            calls.append(("edit", [norm(p.get("TargetFile") or p.get("Path") or p.get("AbsolutePath") or "", wt)], t, name))
        elif name in READ_TOOLS:
            calls.append(("read", [norm(p.get("Path") or p.get("AbsolutePath") or p.get("File") or "", wt)], t, name))
        elif name in SEARCH_TOOLS:
            q = " ".join(str(v) for v in p.values())
            calls.append(("search", [norm(m.group(1), wt) for m in PATHLIKE.finditer(q)], t, name))
        elif name == "run_command":
            kind, paths = classify_shell(p.get("CommandLine", ""))
            calls.append((kind, [norm(x, wt) for x in paths], t, name))
        else:
            calls.append(("other", [], t, name))
    return calls


def before_first_edit(calls):
    """The calls before the first edit of a project file, and that edit's index (None if there is none)."""
    for i, (k, ps, _, _) in enumerate(calls):
        if k == "edit" and any(is_project(p) for p in ps):
            return calls[:i], i
    return calls, None

# --------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--board", required=True)
    ap.add_argument("--logs")
    ap.add_argument("--state", help="the board's state.json (the job's file list leaves it out)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    repo, out = open_repo(a.repo), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    st_file = Path(a.state) if a.state else Path(a.board) / "state.json"
    state = json.loads(st_file.read_text()) if st_file.exists() else {}
    tasks = landed_tasks(repo, a.board)
    print(f"{len(tasks)} landed task commits", file=sys.stderr)
    cache = {}
    rows, seeds_txt = [], []
    methods = ["mention_path", "mention", "sym", "file", "hist", "prior", "fused_nohist", "fused", "fused_file",
               "fused_prior", "fused_all"]
    for i, t in enumerate(tasks):
        files = tree_files(repo, t["parent"])
        texts = read_blobs(repo, t["parent"], files)
        files = [f for f in files if f in texts]
        syms_by_file = {}
        for f in files:
            key = (f, hash(texts[f]))
            if key not in cache:
                cache[key] = symbols(f, texts[f])
            syms_by_file[f] = cache[key]
        earlier = tasks[:i]
        ranks, sym_rank, similar = build_seed(t, files, syms_by_file, earlier)
        gold_all = [p for st, _, p in t["changed"]]
        gold_exist = [p for st, old, p in t["changed"] if old in files]       # what a seed could have named
        gold_src = [p for p in gold_exist if not p.startswith("tests/")]
        # gold symbols: defs at the parent that the diff touched
        gold_syms = set()
        for st, old, new in t["changed"]:
            if old not in files or not old.endswith(".py"):
                continue
            o, _n = hunks(repo, t["parent"], t["sha"], old, new)
            for ln in o:
                q = enclosing(syms_by_file[old], ln)
                if q:
                    gold_syms.add((old, q))
        sym_top = [(f, q) for f, q, _, _ in sym_rank]
        row = {"id": t["id"], "kind": t["kind"], "n_changed": len(gold_all), "n_new": len(gold_all) - len(gold_exist),
               "n_tests": sum(p.startswith("tests/") for p in gold_exist), "gold": gold_exist,
               "similar": similar, "mentioned": ranks["mention"][:8], "n_gold_syms": len(gold_syms),
               "seed_top8": ranks["fused"][:8],
               "sym_R@10": (len(gold_syms & set(sym_top[:10])) / len(gold_syms)) if gold_syms else None,
               "sym_R@20": (len(gold_syms & set(sym_top[:20])) / len(gold_syms)) if gold_syms else None,
               "sym_inGoldFile@10": (sum(f in set(gold_exist) for f, _ in sym_top[:10]) / 10) if sym_top else None}
        for m in methods:
            row[m] = metrics(ranks[m], gold_exist)
            row[m + "_src"] = metrics(ranks[m], gold_src)
        # what a seed adds over the files the task text already names by path
        unnamed = set(gold_exist) - set(ranks["mention_path"])
        row["n_gold_unnamed"] = len(unnamed)
        row["named_by_path"] = len(set(gold_exist) & set(ranks["mention_path"]))
        for m in ("fused", "fused_file", "fused_prior", "fused_all", "hist", "file"):
            row[f"unnamed_R@5_{m}"] = (len(unnamed & set(ranks[m][:5])) / len(unnamed)) if unnamed else None
            row[f"unnamed_hit@5_{m}"] = (1.0 if unnamed & set(ranks[m][:5]) else 0.0) if unnamed else None
        rows.append(row)
        # the seed text a prompt would carry
        seeds_txt.append(render_seed(t, ranks, sym_rank, similar, earlier, texts))
    # summary
    ev = [r for r in rows if r["gold"]]
    summ = {"tasks": len(rows), "tasks_with_existing_gold": len(ev),
            "mean_changed": round(sum(r["n_changed"] for r in rows) / len(rows), 2),
            "share_gold_new_files": round(sum(r["n_new"] for r in rows) / max(1, sum(r["n_changed"] for r in rows)), 3),
            "methods": {}}
    for m in methods:
        for suff in ("", "_src"):
            rs = [r[m + suff] for r in ev]
            summ["methods"][m + suff] = {k: mean(rs, k) for k in
                                         ("R@3", "R@5", "R@8", "R@10", "P@3", "P@5", "hit@3",
                                          "hit@5", "F1@5", "MRR")}
    summ["symbols"] = {"R@10": mean([{"x": r["sym_R@10"]} for r in ev if r["sym_R@10"] is not None], "x"),
                       "R@20": mean([{"x": r["sym_R@20"]} for r in ev if r["sym_R@20"] is not None], "x"),
                       "top10_in_gold_file": mean([{"x": r["sym_inGoldFile@10"]} for r in ev
                                                   if r["sym_inGoldFile@10"] is not None], "x"),
                       "tasks": sum(r["sym_R@10"] is not None for r in ev)}
    # history-only analysis: second half of the run (more history)
    half = ev[len(ev) // 2:]
    summ["second_half"] = {m: {k: mean([r[m] for r in half], k) for k in ("R@5", "hit@5", "MRR")}
                           for m in ("sym", "hist", "fused_nohist", "fused")}
    summ["second_half_ids"] = [r["id"] for r in half]
    un = [r for r in ev if r["n_gold_unnamed"]]
    summ["beyond_named"] = {
        "gold_files": sum(len(r["gold"]) for r in ev),
        "gold_named_by_path_in_task": sum(r["named_by_path"] for r in ev),
        "tasks_with_unnamed_gold": len(un),
        "tasks_naming_no_gold_file": sum(1 for r in ev if r["named_by_path"] == 0),
        **{f"{k}_{m}": mean([{"x": r[f"{k}_{m}"]} for r in un], "x")
           for m in ("fused", "fused_file", "fused_prior", "fused_all", "hist", "file")
           for k in ("unnamed_R@5", "unnamed_hit@5")}}
    # 95% bootstrap intervals over tasks, and paired differences between methods
    import random
    rnd = random.Random(53)
    def boot(f, B=2000):
        vals = sorted(f([rnd.choice(ev) for _ in ev]) for _ in range(B))
        return [round(vals[int(0.025 * B)], 3), round(vals[int(0.975 * B)], 3)]
    ci = {}
    for m in ("mention_path", "file", "sym", "hist", "fused_nohist", "fused", "fused_file", "fused_all"):
        for k in ("R@5", "hit@5", "MRR"):
            ci[f"{m} {k}"] = boot(lambda s, m=m, k=k: sum(r[m][k] for r in s) / len(s))
    for a_, b_ in (("fused_file", "mention_path"), ("fused_file", "fused_nohist"), ("fused", "fused_nohist"),
                   ("fused_file", "file"), ("fused_file", "fused")):
        ci[f"diff {a_}-{b_} R@5"] = boot(lambda s, a_=a_, b_=b_: sum(r[a_]["R@5"] - r[b_]["R@5"] for r in s) / len(s))
    summ["bootstrap95"] = ci
    nonamed = [r for r in ev if r["named_by_path"] == 0]
    summ["tasks_naming_no_gold"] = {m: {k: mean([r[m] for r in nonamed], k) for k in ("R@5", "hit@5", "MRR")}
                                    for m in ("fused", "fused_file", "fused_all", "hist", "file", "sym")}
    (out / "seed_rows.json").write_text(json.dumps(rows, indent=1))
    (out / "seed_examples.md").write_text("\n\n".join(seeds_txt))
    # logs
    if a.logs:
        summ["agents"] = agent_logs(Path(a.logs), tasks, rows, state)
    (out / "seed_summary.json").write_text(json.dumps(summ, indent=1))
    print(json.dumps(summ, indent=1))


def render_seed(t, ranks, sym_rank, similar, earlier, texts, n_files=5, n_syms=8):
    """What the prompt section would look like (and how big it is)."""
    files = ranks["fused"][:n_files]
    lines = [f"### Seed for {t['id']}: {t['title'][:80]}", "",
             "## Where to start (chosen by word match, not checked: read before you rely on it)", ""]
    for f in files:
        ss = [(q, a, None) for ff, q, a, _ in sym_rank if ff == f and not q.startswith("<")][:3]
        why = ("named in the task" if f in ranks["mention_path"] else
               "a name in the task is defined here" if f in ranks["mention"] else
               "changed by similar tasks" if f in ranks["hist"][:5] else "word match")
        lines.append(f"- `{f}` ({why})" + (": " + ", ".join(f"`{q}` :{a}" for q, a, _ in ss) if ss else ""))
    by_id = {e["id"]: e for e in earlier}
    notes = []
    for sid, _ in similar[:3]:
        e = by_id[sid]
        touched = [f for _, _, f in e["changed"] if f in files]
        wk = section(e["report"], "Worth knowing")
        if touched:
            first = wk.split("\n- ")[0].lstrip("- ").strip() if wk else ""
            notes.append(f"- {sid} ({e['title'][:60]}) changed {', '.join('`'+x+'`' for x in touched[:3])}"
                         + (f". Worth knowing: {first[:240]}" if first else ""))
    if notes:
        lines += ["", "Earlier tasks on these files:"] + notes
    text = "\n".join(lines)
    gold = [p for _, _, p in t["changed"]]
    return text + f"\n\n(size {len(text.encode())} bytes; actually changed: {', '.join(gold[:8])})"


def agent_logs(logdir, tasks, rows, state):
    """Per program and task: reading before the first edit, and how much of it the seed's files would cover."""
    seed = {r["id"]: r for r in rows}
    gold = {r["id"]: set(r["gold"]) for r in rows}
    items = state.get("items", {})
    res = {"per_task": [], "by_program": {}}
    parse = {"claude": calls_claude, "codex": calls_codex, "agy": calls_agy}
    for prog, fn in parse.items():
        d = logdir / prog
        if not d.is_dir():
            continue
        for f in sorted(d.glob("T*.do.*.json")):
            m = re.match(r"(T\d+)\.do\.(\d+)\.json$", f.name)
            if not m:                                    # T020.do.1.2.json etc.: a copy's log, not the main agent
                continue
            tid = m.group(1)
            it = items.get(tid, {})
            calls = fn(f)
            if not calls:
                continue
            pre, idx = before_first_edit(calls)
            kinds = Counter(k for k, _, _, _ in pre)
            read_files = []
            for k, ps, _, _ in pre:
                if k == "read":
                    read_files += [p for p in ps if is_project(p)]
            distinct = list(dict.fromkeys(read_files))
            s = seed.get(tid)
            top5 = set(s["seed_top8"][:5]) if s else set()
            g = gold.get(tid, set())
            # calls before the agent first reads (or names in a search) a gold file
            first_gold = next((i for i, (k, ps, _, _) in enumerate(calls)
                               if k in ("read", "search") and any(p in g for p in ps)), None)
            row = {"program": prog, "task": tid, "attempt": int(m.group(2)),
                   "landed_here": bool(it.get("landed")) and prog in str(it.get("by", "")),
                   "calls": len(calls), "edit_index": idx,
                   "t_first_edit": calls[idx][2] if idx is not None else None,
                   "t_total": calls[-1][2],
                   "pre_reads": kinds["read"], "pre_searches": kinds["search"], "pre_other": kinds["other"] + kinds["run"],
                   "pre_distinct_files_read": len(distinct),
                   "pre_files_in_seed5": sum(p in top5 for p in distinct) if s else None,
                   "pre_files_in_gold": sum(p in g for p in distinct) if s else None,
                   "pre_read_calls_on_seed5": sum(1 for k, ps, _, _ in pre if k == "read" and any(p in top5 for p in ps)) if s else None,
                   "calls_to_first_gold": first_gold,
                   "seed5_hits_gold": bool(top5 & g) if s else None,
                   "has_seed_row": s is not None}
            res["per_task"].append(row)
    for prog in parse:
        rs = [r for r in res["per_task"] if r["program"] == prog and r["edit_index"] is not None]
        if not rs:
            continue
        def avg(k, rr=rs):
            v = [r[k] for r in rr if r[k] is not None]
            return round(sum(v) / len(v), 2) if v else None
        def med(k, rr=rs):
            v = sorted(r[k] for r in rr if r[k] is not None)
            return v[len(v) // 2] if v else None
        seeded = [r for r in rs if r["has_seed_row"]]
        res["by_program"][prog] = {
            "logs_with_edit": len(rs), "with_seed_row": len(seeded),
            "median_calls_before_edit": med("edit_index"), "mean_calls_before_edit": avg("edit_index"),
            "median_t_first_edit_s": med("t_first_edit"), "median_t_total_s": med("t_total"),
            "mean_pre_reads": avg("pre_reads"), "mean_pre_searches": avg("pre_searches"),
            "mean_pre_distinct_files_read": avg("pre_distinct_files_read"),
            "share_pre_files_in_seed5": (round(sum(r["pre_files_in_seed5"] for r in seeded) /
                                               max(1, sum(r["pre_distinct_files_read"] for r in seeded)), 3) if seeded else None),
            "share_pre_files_in_gold": (round(sum(r["pre_files_in_gold"] for r in seeded) /
                                              max(1, sum(r["pre_distinct_files_read"] for r in seeded)), 3) if seeded else None),
            "share_pre_read_calls_on_seed5": (round(sum(r["pre_read_calls_on_seed5"] for r in seeded) /
                                                    max(1, sum(r["pre_reads"] for r in seeded)), 3) if seeded else None),
            "median_calls_to_first_gold": med("calls_to_first_gold", seeded),
            "share_seed5_hits_gold": (round(sum(bool(r["seed5_hits_gold"]) for r in seeded) / len(seeded), 3)
                                      if seeded else None),
            # the calls a seed could save at most: those before the first gold contact, where the seed holds gold
            "potential_saved_calls_mean": (round(sum((r["calls_to_first_gold"] or 0) for r in seeded
                                                     if r["seed5_hits_gold"]) / len(seeded), 2) if seeded else None)}
    return res


if __name__ == "__main__":
    main()
