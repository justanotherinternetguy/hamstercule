"""Offline research evaluation for Loop 2 context-v2 (T072).

Runs on the Proxmox compute cluster via `ham compute run` against a staged full-history
git bundle and board snapshot (which are removed before hand-in).
Evaluates:
  1. Current AGENTS.md trusted-section size and realistic codemap headroom.
  2. Codemap variants across budgets 2000..8000 (symbol counts, line counts,
     core-module symbol quality, latency).
  3. Task-seed variants on the full landed-task replay (both the 35-task T066 slice
     and the full HEAD corpus including unseen post-T060 tasks).
"""
from __future__ import annotations

import ast
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import tokenize
import io
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from hamstercule import codemap, instructions, seed, ws as ws_mod  # noqa: E402

FILES = Path(__file__).resolve().parent
IN_DIR = FILES / "_in"
OUT_DIR = FILES / "out"


# ============================================================================
# 1. Codemap prototype variants
# ============================================================================

SKIP_DOCS = codemap.OWN_DOCS | {"plan.md", "PLAN.md", "CHANGELOG.md", "HISTORY.md"}


def _docs_v2(root: Path, files, max_docs: int = 1) -> list:
    big = []
    for f in files:
        if "/" in f or not f.endswith(".md") or f in SKIP_DOCS:
            continue
        try:
            if (root / f).stat().st_size > codemap.BIG_DOC:
                big.append(f)
        except OSError:
            continue
    big.sort(key=lambda f: (f != "INFO.md", f))
    out = []
    for f in big:
        toc = codemap._markdown_toc(root / f)
        if toc:
            out.append((f, toc))
            if len(out) >= max_docs:
                break
    return out


def _parse_python_v2(wt, files) -> tuple:
    """Like codemap._parse_python, plus raw docstring storage and tighter bare-attribute resolution
    (bare attributes do not match class methods on unrelated classes, stopping ws.cfg -> Hub.cfg
    and Path.unlink -> Node.unlink collisions)."""
    root = Path(wt)
    modules, trees = {}, {}
    for f in files:
        text = codemap._read(root / f)
        m = {"lines": codemap._count_lines(text) if text is not None else 0,
             "raw_doc": "", "doc": "", "top": [], "methods": [], "class_methods": defaultdict(int)}
        modules[f] = m
        if text is None:
            continue
        try:
            tree = ast.parse(text, filename=f)
        except (SyntaxError, ValueError, RecursionError):
            continue
        trees[f] = tree
        try:
            raw = ast.get_docstring(tree) or ""
            m["raw_doc"] = raw
            m["doc"] = codemap._sanitize_line(raw, codemap.DOC_LIMIT)
        except (TypeError, ValueError):
            pass
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                m["top"].append((node.lineno, "def", node.name))
            elif isinstance(node, ast.ClassDef):
                m["top"].append((node.lineno, "class", node.name))
                if node.name.startswith("_"):
                    continue
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and not item.name.startswith("_"):
                        m["methods"].append((item.lineno, f"{node.name}.{item.name}"))
                        m["class_methods"][node.name] += 1

    by_dot = {codemap._dotted(f): f for f in modules}
    stems = defaultdict(list)
    for f in modules:
        stems[Path(f).stem if Path(f).stem != "__init__" else Path(f).parent.name].append(f)

    def resolve(name):
        if not name:
            return None
        if name in by_dot:
            return by_dot[name]
        hits = [f for d, f in by_dot.items() if d.endswith("." + name)]
        if len(hits) == 1:
            return hits[0]
        cands = stems.get(name.rsplit(".", 1)[-1], [])
        return cands[0] if len(cands) == 1 else None

    defines_top = defaultdict(set)
    defines_method = defaultdict(set)
    for f, m in modules.items():
        for _, _, name in m["top"]:
            if not name.startswith("_"):
                defines_top[name].add(f)
        for _, qual in m["methods"]:
            defines_method[qual.split(".", 1)[1]].add(f)

    edges = []
    for f, tree in trees.items():
        pkg = codemap._dotted(f) if f.endswith("__init__.py") else codemap._dotted(f).rpartition(".")[0]
        alias_map, sym_map, imported = {}, {}, set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    dst = resolve(a.name)
                    if dst:
                        imported.add(dst)
                        alias_map[a.asname or a.name] = dst
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    up = pkg.split(".") if pkg else []
                    up = up[:len(up) - (node.level - 1)] if node.level > 1 else up
                    base = ".".join(up + ([node.module] if node.module else []))
                    exact = by_dot.get(base) if base else None
                else:
                    base = node.module or ""
                    exact = resolve(base)
                if exact:
                    imported.add(exact)
                for a in node.names:
                    if a.name == "*":
                        continue
                    sub = by_dot.get(f"{base}.{a.name}" if base else a.name)
                    if sub is None and not node.level:
                        sub = by_dot.get(f"{node.module}.{a.name}") if node.module else None
                    if sub:
                        imported.add(sub)
                        alias_map[a.asname or a.name] = sub
                    elif exact:
                        sym_map[a.asname or a.name] = exact
        for dst in imported:
            if dst != f:
                edges.append((f, dst, 2.0, ""))
        qual, bare_name, bare_attr = Counter(), Counter(), Counter()
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                owner = codemap._expr_name(node.value)
                if owner in alias_map:
                    qual[(alias_map[owner], node.attr)] += 1
                else:
                    bare_attr[node.attr] += 1
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                if node.id in sym_map:
                    qual[(sym_map[node.id], node.id)] += 1
                else:
                    bare_name[node.id] += 1
        for (dst, ident), n in qual.items():
            if dst != f and not ident.startswith("_"):
                ndef = len(defines_top.get(ident, set()) | defines_method.get(ident, set()))
                edges.append((f, dst, 2.0 * codemap._mul(ident, ndef) * math.sqrt(n), ident))
        # Bare Name references match top-level defs/classes (not random method names).
        for ident, n in bare_name.items():
            if ident.startswith("_") or ident in codemap.BUILTINS or ident in codemap.STOP or ident not in defines_top:
                continue
            w = codemap._mul(ident, len(defines_top[ident])) * math.sqrt(n)
            for dst in defines_top[ident]:
                if dst != f:
                    edges.append((f, dst, w, ident))
        # Bare Attribute references match methods ONLY if the attribute is distinctive (len>=6 or snake/camel)
        # AND the source file imports the defining module (or defines_top matches).
        for ident, n in bare_attr.items():
            if ident.startswith("_") or ident in codemap.BUILTINS or ident in codemap.STOP:
                continue
            if ident in defines_top:
                w = 0.7 * codemap._mul(ident, len(defines_top[ident])) * math.sqrt(n)
                for dst in defines_top[ident]:
                    if dst != f and dst in imported:
                        edges.append((f, dst, w, ident))
            if ident in defines_method and len(ident) >= 5:
                w = 0.5 * codemap._mul(ident, len(defines_method[ident])) * math.sqrt(n)
                for dst in defines_method[ident]:
                    if dst != f and dst in imported:
                        edges.append((f, dst, w, ident))
    return modules, edges


def _symbols_v2(modules, sym_rank) -> dict:
    """Improved symbol selection:
    - Top-level classes with >=2 public methods inherit the max rank of their methods + structural boost,
      so `class Hub:306`, `class Node`, `class Workspace`, `class Server` always surface first in class modules.
    - Entry-point handlers (`main`, `cmd_*`) get a tie-break boost when sym_rank is 0 (e.g., cli.py).
    """
    out = {}
    for f, m in modules.items():
        cap = 0 if m["lines"] < 50 else 4 if m["lines"] < 300 else codemap.SLOTS
        # Compute max method rank per class so class anchors beat any single method of that class
        cls_method_max = defaultdict(float)
        for _, qual in m["methods"]:
            cname, mname = qual.split(".", 1)
            r = sym_rank.get((f, mname), 0.0)
            if r > cls_method_max[cname]:
                cls_method_max[cname] = r

        cands = []
        for ln, kind, name in m["top"]:
            if name.startswith("_"):
                continue
            r = sym_rank.get((f, name), 0.0)
            if kind == "class":
                n_meth = m["class_methods"].get(name, 0)
                # Anchor class above its own methods; boost container classes with multiple methods
                r = max(r, cls_method_max.get(name, 0.0)) + (0.05 if n_meth >= 3 else 0.005)
            elif name == "main":
                r += 0.02
            elif name.startswith("cmd_"):
                r += 0.01
            cands.append((ln, kind, name, r))
        for ln, qual in m["methods"]:
            mname = qual.split(".", 1)[1]
            r = sym_rank.get((f, mname), 0.0)
            cands.append((ln, "method", qual, r))
        cands.sort(key=lambda c: (-c[3], c[0]))
        out[f] = [(ln, f"class {name}" if kind == "class" else name) for ln, kind, name, _ in cands[:cap]]
    return out


def build_codemap_variant(wt: Path, budget: int, variant: str) -> tuple[str, dict]:
    """Run one codemap variant and return (text, metadata)."""
    if variant == "baseline":
        txt = codemap.build(wt, budget)
        return txt, {"doc_tier": "orig"}

    files = codemap._tracked_files(wt)
    prod, tests = codemap._split(files)
    use_v2_rank = variant in ("ladder_v2", "ladder_selective")
    if use_v2_rank:
        modules, edges = _parse_python_v2(wt, prod)
        rank, sym_rank = codemap._rank(modules, edges)
        order = codemap._order(modules, rank, codemap._git_churn(wt))
        per_mod = _symbols_v2(modules, sym_rank)
    else:
        modules, edges = codemap._parse_python(wt, prod)
        for m in modules.values():
            m["raw_doc"] = m["doc"]
        rank, sym_rank = codemap._rank(modules, edges)
        order = codemap._order(modules, rank, codemap._git_churn(wt))
        per_mod = codemap._symbols(modules, sym_rank)

    schedule = [(f, per_mod[f][k]) for k in range(codemap.SLOTS) for f in order if k < len(per_mod[f])]
    stems = list(dict.fromkeys(Path(f).stem for f in tests))
    docs = _docs_v2(wt, files, max_docs=1)

    def render(n, doc_limit=75, doc_top_k=None, with_tests=True, ndocs=None, keep=None):
        chosen = defaultdict(list)
        for f, sym in schedule[:n]:
            chosen[f].append(sym)
        mods = order if keep is None else order[:keep]
        out = [codemap.HEADER, ""]
        for idx, f in enumerate(mods):
            m = modules[f]
            show_doc = doc_limit > 0 and (doc_top_k is None or idx < doc_top_k)
            dstr = codemap._sanitize_line(m.get("raw_doc") or m["doc"], doc_limit) if show_doc else ""
            out.append(f"- `{f}` ({m['lines']}L)" + (f" — {dstr}" if dstr else ""))
            if chosen[f]:
                out.append("  " + ", ".join(f"{label}:{ln}" for ln, label in sorted(chosen[f])))
        if keep is not None and keep < len(order):
            out.append(f"- … and {len(order) - keep} more modules")
        if with_tests and stems:
            out += ["", "### Tests (`tests/`)", ", ".join(f"`{s}`" for s in stems)]
        out += codemap._toc_lines(docs if ndocs is None else docs[:ndocs])
        return "\n".join(out)

    def bsearch(kw):
        if len(render(0, **kw)) > budget:
            return None
        lo, hi = 0, len(schedule)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if len(render(mid, **kw)) <= budget:
                lo = mid
            else:
                hi = mid - 1
        return lo, render(lo, **kw)

    if variant == "drop_plan_only":
        levels = [dict(doc_limit=75), dict(doc_limit=0), dict(doc_limit=0, ndocs=0),
                  dict(doc_limit=0, ndocs=0, with_tests=False)]
        for kw in levels:
            got = bsearch(kw)
            if got is not None:
                return got[1], {"doc_tier": kw.get("doc_limit")}
        return "", {"doc_tier": "none"}

    # Representation ladder with symbol-share floor!
    if variant == "ladder_30pct":
        doc_rungs = [dict(doc_limit=75), dict(doc_limit=45), dict(doc_limit=0)]
        min_sym_share = 0.30
    elif variant == "ladder_v2":
        doc_rungs = [dict(doc_limit=60), dict(doc_limit=42), dict(doc_limit=28), dict(doc_limit=0)]
        min_sym_share = 0.33
    elif variant == "ladder_selective":
        doc_rungs = [dict(doc_limit=60), dict(doc_limit=45, doc_top_k=15), dict(doc_limit=40, doc_top_k=10),
                     dict(doc_limit=0)]
        min_sym_share = 0.35
    else:
        raise ValueError(variant)

    min_syms = min(len(schedule), 80)
    best_fallback = None
    for kw in doc_rungs:
        got = bsearch(kw)
        if got is None:
            continue
        n_syms, txt = got
        base_len = len(render(0, **kw))
        sym_chars = len(txt) - base_len
        if best_fallback is None:
            best_fallback = (txt, kw)
        # Accept this docstring rung if it fits all symbols, OR preserves both symbol share and breadth
        if (n_syms >= len(schedule)
                or kw.get("doc_limit", 0) == 0
                or (sym_chars >= min_sym_share * budget and (budget < 4500 or n_syms >= min_syms))):
            return txt, {"doc_tier": kw}
    # Overflow degradation (same as current codemap)
    for kw in [dict(doc_limit=0, ndocs=0), dict(doc_limit=0, ndocs=0, with_tests=False)]:
        got = bsearch(kw)
        if got is not None:
            return got[1], {"doc_tier": kw}
    kw = dict(doc_limit=0, ndocs=0, with_tests=False)
    lo, hi = 0, len(order)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if len(render(0, keep=mid, **kw)) <= budget:
            lo = mid
        else:
            hi = mid - 1
    return render(0, keep=lo, **kw), {"doc_tier": "truncated"}


def analyze_codemap_text(txt: str) -> dict:
    lines = txt.splitlines()
    mod_lines = [l for l in lines if l.startswith("- `")]
    sym_lines = [l for l in lines if l.startswith("  ") and not l.startswith("  -")]
    syms = []
    for sl in sym_lines:
        for tok in sl.strip().split(", "):
            if ":" in tok:
                syms.append(tok)
    sym_chars = sum(len(l) + 1 for l in sym_lines)
    doc_chars = sum(len(l.split(" — ", 1)[1]) + 3 for l in mod_lines if " — " in l)
    mods_with_doc = sum(1 for l in mod_lines if " — " in l)
    top_mods = [l.split("`")[1] for l in mod_lines]
    # Per-module symbols for core modules
    core = {}
    for i, l in enumerate(lines):
        if l.startswith("- `"):
            m = l.split("`")[1]
            if m in ("hamstercule/ws.py", "hamstercule/hub.py", "hamstercule/board.py",
                     "hamstercule/cli.py", "hamstercule/node.py", "hamstercule/httpd.py"):
                s = lines[i + 1].strip() if i + 1 < len(lines) and lines[i + 1].startswith("  ") else ""
                core[m] = s
    return {
        "chars": len(txt),
        "lines": len(lines),
        "modules": len(mod_lines),
        "mods_with_doc": mods_with_doc,
        "mods_with_syms": len(sym_lines),
        "symbols": len(syms),
        "sym_chars": sym_chars,
        "sym_share": round(sym_chars / len(txt), 3) if txt else 0.0,
        "doc_chars": doc_chars,
        "has_plan_md": "plan.md" in txt,
        "has_info_md": "INFO.md" in txt,
        "has_class_Hub": "class Hub:" in txt,
        "has_class_Node": "class Node:" in txt,
        "has_class_Workspace": "class Workspace:" in txt,
        "has_cmd_in_cli": "cmd_" in core.get("hamstercule/cli.py", ""),
        "cli_rank": top_mods.index("hamstercule/cli.py") + 1 if "hamstercule/cli.py" in top_mods else None,
        "httpd_rank": top_mods.index("hamstercule/httpd.py") + 1 if "hamstercule/httpd.py" in top_mods else None,
        "core_syms": core,
    }


# ============================================================================
# 2. Seed prototype variants
# ============================================================================

def extract_comments(text: str) -> str:
    out = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT:
                out.append(tok.string.lstrip("#").strip())
    except (tokenize.TokenError, IndentationError):
        pass
    return " ".join(out)


def extract_file_fields(path: str, text: str) -> dict:
    """Structured fields for BM25F and module-summary indexing."""
    path_terms = seed.words(path)
    if path.endswith(".py") or (path.startswith("bin/") and seed._python_script(text)):
        try:
            tree = ast.parse(text)
            mod_doc = ast.get_docstring(tree) or ""
            sym_names, sym_docs = [], []
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    sym_names.append(node.name)
                    d = ast.get_docstring(node)
                    if d:
                        sym_docs.append(d)
            comments = extract_comments(text)
            return {
                "path": path_terms,
                "mod_doc": seed.words(mod_doc),
                "sym": seed.words(" ".join(sym_names)),
                "sigdoc": seed.words(mod_doc + " " + " ".join(sym_docs)),
                "comments": seed.words(comments),
            }
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            pass
    # Markdown or other text file
    lines = text.splitlines()
    heads = [l.lstrip("#").strip() for l in lines if path.endswith(".md") and re.match(r"#{1,4} ", l)]
    first = " ".join(lines[:5])
    return {
        "path": path_terms,
        "mod_doc": seed.words(first + " " + " ".join(heads[:10])),
        "sym": seed.words(" ".join(heads)),
        "sigdoc": seed.words(first + " " + " ".join(heads)),
        "comments": [],
    }


class BM25F:
    """Fielded BM25 (Rivet §3.2 / Robertson et al.) in pure stdlib Python."""
    def __init__(self, docs_fields: list[dict[str, list[str]]], weights: dict[str, float],
                 bs: dict[str, float], k1: float = 1.2):
        self.fields = list(weights)
        self.weights = weights
        self.bs = bs
        self.k1 = k1
        self.n = len(docs_fields)
        self.bags = {f: [Counter(d.get(f) or []) for d in docs_fields] for f in self.fields}
        self.lens = {f: [sum(b.values()) for b in self.bags[f]] for f in self.fields}
        self.avgs = {f: (sum(self.lens[f]) / max(1, sum(1 for x in self.lens[f] if x > 0)))
                     for f in self.fields}
        # Corpus df across union of fields per doc
        self.df = Counter()
        for i in range(self.n):
            seen = set()
            for f in self.fields:
                seen.update(self.bags[f][i].keys())
            for w in seen:
                self.df[w] += 1

    def idf(self, w):
        return math.log(1 + (self.n - self.df[w] + 0.5) / (self.df[w] + 0.5))

    def scores(self, query: list[str]) -> list[float]:
        q = [(w, self.idf(w)) for w in set(query) if self.df[w]]
        res = []
        for i in range(self.n):
            s = 0.0
            for w, idf in q:
                tf_eff = 0.0
                for f in self.fields:
                    tf = self.bags[f][i].get(w)
                    if tf:
                        b = self.bs[f]
                        avg = self.avgs[f] or 1.0
                        tf_eff += self.weights[f] * tf / (1.0 - b + b * self.lens[f][i] / avg)
                if tf_eff:
                    s += idf * tf_eff * (self.k1 + 1.0) / (tf_eff + self.k1)
            res.append(s)
        return res


def named_with_priority(title: str, body: str, files: dict) -> tuple[list[str], list[str], list[str]]:
    """Return (title_named, all_named_ordered, sym_mentioned_only)."""
    base = defaultdict(list)
    for f in files:
        base[Path(f).name].append(f)

    def find_paths(txt):
        hits_list = []
        for m in seed.MENTION_PATH.finditer(txt):
            p = m.group(0).lstrip("./")
            hits = [p] if p in files else [f for f in files if f.endswith("/" + p)] or base.get(Path(p).name, [])
            hits_list.extend(hits)
        return hits_list

    t_hits = list(dict.fromkeys(find_paths(title)))
    b_hits = find_paths(body)
    all_raw = find_paths(title) + b_hits
    counts = Counter(all_raw)
    first_pos = {}
    for idx, h in enumerate(all_raw):
        first_pos.setdefault(h, idx)
    # All unique named paths in first-appearance order (matches seed.mentions)
    named_first = list(dict.fromkeys(all_raw))
    # Priority order: title-named first (in title order), then body-named by (-count, first_pos)
    t_set = set(t_hits)
    body_only = [f for f in named_first if f not in t_set]
    body_only.sort(key=lambda f: (-counts[f], first_pos[f]))
    named_prio = t_hits + body_only

    _, mentioned = seed.mentions(f"{title}\n{title}\n{body}", files)
    sym_only = [f for f in mentioned if f not in set(named_first)]
    return t_hits, named_first, named_prio, sym_only, mentioned


def run_seed_experiments(repo: Path, board_dir: Path) -> dict:
    tasks = seed.landed_tasks(repo, board_dir)
    # Pre-cache file indexes and raw blobs per parent commit
    parent_cache = {}
    for t in tasks:
        p = t["parent"]
        if p in parent_cache:
            continue
        files = seed.index(repo, p)
        # Also read raw text once for comment + fielded extraction
        raw = seed.gitio.git(repo, "ls-tree", "-r", "-l", "-z", "--end-of-options", p, raw=True)
        blob_by_path = {}
        for entry in raw.split("\0"):
            meta, _, path = entry.partition("\t")
            flds = meta.split()
            if len(flds) >= 4 and flds[1] == "blob" and path in files:
                blob_by_path[path] = flds[2]
        blobs = seed.gitio.read_blobs(repo, list(set(blob_by_path.values())))
        paths = list(files)
        fields_by_path = {}
        for path in paths:
            b = blobs.get(blob_by_path.get(path, ""), b"")
            txt = b.decode("utf-8", "replace")
            fd = extract_file_fields(path, txt)
            fd["content"] = [w for s in files[path] for w in s["terms"]]
            fd["content_comments"] = fd["content"] + fd["comments"]
            fd["summary"] = fd["path"] * 2 + fd["mod_doc"] * 2 + fd["comments"]
            fields_by_path[path] = fd

        file_bm = seed.BM25([fields_by_path[path]["content"] for path in paths])
        file_bm_comm = seed.BM25([fields_by_path[path]["content_comments"] for path in paths])
        moddoc_bm = seed.BM25([fields_by_path[path]["path"] * 2 + fields_by_path[path]["mod_doc"] * 2
                               for path in paths])
        moddoc_comm_bm = seed.BM25([fields_by_path[path]["summary"] for path in paths])
        bm25f = BM25F(
            [fields_by_path[path] for path in paths],
            weights={"path": 3.0, "sym": 2.5, "sigdoc": 2.0, "content": 1.0},
            bs={"path": 0.40, "sym": 0.50, "sigdoc": 0.55, "content": 0.75},
        )
        bm25f_comm = BM25F(
            [fields_by_path[path] for path in paths],
            weights={"path": 3.0, "sym": 2.5, "sigdoc": 2.0, "content_comments": 1.0},
            bs={"path": 0.40, "sym": 0.50, "sigdoc": 0.55, "content_comments": 0.75},
        )
        parent_cache[p] = (files, paths, file_bm, file_bm_comm, moddoc_bm, moddoc_comm_bm, bm25f, bm25f_comm)

    variants = [
        "baseline_named",
        "V0_current",
        "V1_pin2_first",
        "V2_pin3_first",
        "V3_pin_title_plus2",
        "V4_rivet_prior",
        "V5_split_rrf",
        "V6_v0_plus_moddoc",
        "V7_pin2_plus_moddoc",
        "V8_pin2_plus_moddoc_comm",
        "V9_pin2_bm25f",
        "V10_pin2_bm25f_comm",
        "V11_pin_title_bm25f_comm",
        "V12_rivet_prior_bm25f_comm",
    ]
    per_var = {v: [] for v in variants}
    diagnostics = []

    for i, t in enumerate(tasks):
        files, paths, file_bm, file_bm_comm, moddoc_bm, moddoc_comm_bm, bm25f, bm25f_comm = parent_cache[t["parent"]]
        gold = [p for p in t["changed"] if p in files]
        if not gold:
            continue
        title, body = t["title"], t["body"]
        text = f"{title}\n{title}\n{body}"
        q = seed.words(text)

        def top_list(scores):
            return [paths[j] for j in sorted(range(len(paths)), key=lambda j: -scores[j]) if scores[j] > 0]

        by_file = top_list(file_bm.scores(q))
        by_file_comm = top_list(file_bm_comm.scores(q))
        by_moddoc = top_list(moddoc_bm.scores(q))
        by_moddoc_comm = top_list(moddoc_comm_bm.scores(q))
        by_bm25f = top_list(bm25f.scores(q))
        by_bm25f_comm = top_list(bm25f_comm.scores(q))

        t_hits, named_first, named_prio, sym_only, mentioned = named_with_priority(title, body, files)

        earlier = tasks[:i]
        hist = []
        if earlier:
            hs = seed.BM25([seed.words(f"{e['title']} {e['title']} {e.get('body') or ''}") for e in earlier]).scores(q)
            agg = defaultdict(float)
            for j in sorted(range(len(earlier)), key=lambda j: -hs[j])[:5]:
                if hs[j] <= 0:
                    continue
                for f in dict.fromkeys(earlier[j].get("changed") or []):
                    if f in files:
                        agg[f] += hs[j]
            hist = [f for f, _ in sorted(agg.items(), key=lambda x: -x[1])]

        def pin(pinned, rest):
            seen = set()
            out = []
            for f in list(pinned) + list(rest):
                if f not in seen:
                    seen.add(f)
                    out.append(f)
            return out

        def rrf_scores(*rankings, k=seed.K, weights=None):
            s = defaultdict(float)
            for idx_r, r in enumerate(rankings):
                w = (weights or [1] * len(rankings))[idx_r]
                for rk, f in enumerate(r):
                    s[f] += w / (k + rk + 1)
            return s

        r_v0 = seed.rrf(mentioned, by_file, hist, weights=seed.WEIGHTS)
        r_v1 = pin(named_first[:2], r_v0)
        r_v2 = pin(named_first[:3], r_v0)
        r_v3 = pin(named_prio[:max(2, len(t_hits))][:3], r_v0)

        # V4: Rivet-style additive prior on top of RRF (no hard pin)
        s4 = rrf_scores(mentioned, by_file, hist, weights=seed.WEIGHTS)
        for rk, f in enumerate(named_prio):
            s4[f] += (0.25 if f in set(t_hits) else 0.14) / (1 + 0.5 * rk)
        r_v4 = [f for f, _ in sorted(s4.items(), key=lambda x: -x[1])]

        # V5: split named vs sym_only in RRF
        r_v5 = seed.rrf(named_prio, sym_only, by_file, hist, weights=[3.0, 1.5, 1.0, 1.0])

        # V6-V8: adding module-docstring / summary list to RRF
        r_v6 = seed.rrf(mentioned, by_file, hist, by_moddoc, weights=[2.0, 1.0, 1.0, 0.75])
        r_v7 = pin(named_first[:2], r_v6)
        r_v8 = pin(named_first[:2], seed.rrf(mentioned, by_file_comm, hist, by_moddoc_comm, weights=[2.0, 1.0, 1.0, 0.75]))

        # V9-V12: Fielded BM25F (separates path, sym, sigdoc, content)
        r_v9 = pin(named_first[:2], seed.rrf(mentioned, by_bm25f, hist, weights=[2.0, 1.25, 1.0]))
        r_v10 = pin(named_first[:2], seed.rrf(mentioned, by_bm25f_comm, hist, weights=[2.0, 1.25, 1.0]))
        r_v11 = pin(named_prio[:max(2, len(t_hits))][:3], seed.rrf(mentioned, by_bm25f_comm, hist, weights=[2.0, 1.25, 1.0]))

        s12 = rrf_scores(mentioned, by_bm25f_comm, hist, weights=[2.0, 1.25, 1.0])
        for rk, f in enumerate(named_prio):
            s12[f] += (0.25 if f in set(t_hits) else 0.14) / (1 + 0.5 * rk)
        r_v12 = [f for f, _ in sorted(s12.items(), key=lambda x: -x[1])]

        ranks = {
            "baseline_named": named_first,
            "V0_current": r_v0,
            "V1_pin2_first": r_v1,
            "V2_pin3_first": r_v2,
            "V3_pin_title_plus2": r_v3,
            "V4_rivet_prior": r_v4,
            "V5_split_rrf": r_v5,
            "V6_v0_plus_moddoc": r_v6,
            "V7_pin2_plus_moddoc": r_v7,
            "V8_pin2_plus_moddoc_comm": r_v8,
            "V9_pin2_bm25f": r_v9,
            "V10_pin2_bm25f_comm": r_v10,
            "V11_pin_title_bm25f_comm": r_v11,
            "V12_rivet_prior_bm25f_comm": r_v12,
        }
        for v, rlist in ranks.items():
            m = seed.metrics(rlist, gold)
            per_var[v].append({"id": t["id"], "metrics": m, "top5": rlist[:5]})

        m0 = seed.metrics(r_v0, gold)
        if m0["hit@5"] == 0 or t["id"] in ("T015", "T049", "T061", "T057", "T060", "T063", "T064", "T065", "T074", "T077"):
            diagnostics.append({
                "id": t["id"],
                "title": title,
                "gold": gold,
                "q_sample": q[:15],
                "t_hits": t_hits,
                "named_first": named_first[:6],
                "named_prio": named_prio[:6],
                "by_file5": by_file[:5],
                "by_moddoc5": by_moddoc[:5],
                "by_moddoc_comm5": by_moddoc_comm[:5],
                "by_bm25f5": by_bm25f[:5],
                "by_bm25f_comm5": by_bm25f_comm[:5],
                "hist5": hist[:5],
                "V0_R5": round(m0["R@5"], 3),
                "V1_R5": round(seed.metrics(r_v1, gold)["R@5"], 3),
                "V7_R5": round(seed.metrics(r_v7, gold)["R@5"], 3),
                "V8_R5": round(seed.metrics(r_v8, gold)["R@5"], 3),
                "V10_R5": round(seed.metrics(r_v10, gold)["R@5"], 3),
                "V11_R5": round(seed.metrics(r_v11, gold)["R@5"], 3),
                "V12_R5": round(seed.metrics(r_v12, gold)["R@5"], 3),
            })

    def agg_slice(rows):
        keys = ("R@5", "hit@5", "P@5", "MRR")
        return {"n": len(rows), **{k: seed._mean([r["metrics"] for r in rows], k) for k in keys}}

    # Find split index where T060 sits (exact T066 35-task corpus)
    ids = [r["id"] for r in per_var["V0_current"]]
    t060_idx = ids.index("T060") + 1 if "T060" in ids else len(ids)

    summary = {}
    for v in variants:
        rows = per_var[v]
        # Count wins/losses vs V0
        wins = losses = 0
        for r, r0 in zip(rows, per_var["V0_current"]):
            d = r["metrics"]["R@5"] - r0["metrics"]["R@5"]
            if d > 1e-9:
                wins += 1
            elif d < -1e-9:
                losses += 1
        summary[v] = {
            "all": agg_slice(rows),
            "t066_35": agg_slice(rows[:t060_idx]),
            "post_t060": agg_slice(rows[t060_idx:]),
            "vs_v0_wins": wins,
            "vs_v0_losses": losses,
        }
    return {"task_ids": ids, "summary": summary, "diagnostics": diagnostics}


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    bundle = IN_DIR / "repo.bundle"
    board_in = IN_DIR / "board"
    ws_in = IN_DIR / "ws_snap"

    tmp = Path(tempfile.mkdtemp(prefix="ctx_v2_"))
    try:
        repo = tmp / "repo"
        subprocess.run(["git", "clone", "-q", str(bundle), str(repo)], check=True)

        # 0. Realistic AGENTS.md trusted-section size on this run
        trusted_info = {}
        if ws_in.exists():
            # Copy ws_snap to tmp_ws/.hamstercule so instructions._trusted can read it
            fake_root = tmp / "ws_root"
            shutil.copytree(ws_in, fake_root / ".hamstercule")
            w = ws_mod.Workspace(fake_root)
            trusted_txt = instructions._trusted(w)
            room = instructions.BUDGET - len(trusted_txt) - (2 if trusted_txt else 0)
            trusted_info = {
                "trusted_chars": len(trusted_txt),
                "budget": instructions.BUDGET,
                "map_budget": instructions.MAP_BUDGET,
                "room_left": room,
                "effective_map_budget": min(instructions.MAP_BUDGET, room),
            }

        # 1. Codemap diagnostics & variant sweep
        files = codemap._tracked_files(repo)
        prod, _ = codemap._split(files)
        m1, e1 = codemap._parse_python(repo, prod)
        _, sr1 = codemap._rank(m1, e1)
        m2, e2 = _parse_python_v2(repo, prod)
        _, sr2 = codemap._rank(m2, e2)

        def top_cands(mods, sr, target_mod):
            m = mods[target_mod]
            c = [(ln, kind, nm, sr.get((target_mod, nm), 0.0)) for ln, kind, nm in m["top"] if not nm.startswith("_")]
            c += [(ln, "method", q, sr.get((target_mod, q.split(".", 1)[1]), 0.0)) for ln, q in m["methods"]]
            c.sort(key=lambda x: (-x[3], x[0]))
            return [(ln, k, nm, round(r, 5)) for ln, k, nm, r in c[:8]]

        sym_diag = {}
        for mod in ("hamstercule/hub.py", "hamstercule/node.py", "hamstercule/cli.py", "hamstercule/ws.py"):
            sym_diag[mod] = {
                "v1_top8": top_cands(m1, sr1, mod),
                "v2_top8": top_cands(m2, sr2, mod),
                "v2_selected": _symbols_v2(m2, sr2)[mod],
            }

        budgets = [2000, 3000, 4000, 4500, 5000, 5500, 6000, 8000]
        cm_variants = ["baseline", "drop_plan_only", "ladder_30pct", "ladder_v2", "ladder_selective"]
        cm_results = {}
        for v in cm_variants:
            cm_results[v] = {}
            for b in budgets:
                txt, meta = build_codemap_variant(repo, b, v)
                st = analyze_codemap_text(txt)
                st["meta"] = meta
                cm_results[v][str(b)] = st
                if v == "ladder_v2" and b in (5000, 6000):
                    (OUT_DIR / f"codemap_{v}_{b}.md").write_text(txt)

        # Latency for baseline vs ladder_v2 at b=5000
        lat = {}
        for v in ("baseline", "ladder_v2"):
            ts = []
            for _ in range(5):
                t0 = time.perf_counter()
                build_codemap_variant(repo, 5000, v)
                ts.append((time.perf_counter() - t0) * 1000)
            lat[v] = {"median_ms": round(statistics.median(ts), 1), "runs_ms": [round(x, 1) for x in ts]}

        # 2. Seed experiments
        seed_res = run_seed_experiments(repo, board_in)

        out = {
            "trusted_headroom": trusted_info,
            "codemap_sym_diag": sym_diag,
            "codemap_sweep": cm_results,
            "codemap_latency_b5000": lat,
            "seed": seed_res,
        }
        (OUT_DIR / "results.json").write_text(json.dumps(out, indent=2))

        # Print concise human-readable summary
        print("=== TRUSTED HEADROOM ===")
        print(json.dumps(trusted_info, indent=2))
        print("\n=== CODEMAP SWEEP (b=3000, 5000, 6000) ===")
        for v in cm_variants:
            row = []
            for b in ("3000", "4500", "5000", "6000"):
                s = cm_results[v][b]
                row.append(f"b={b}: {s['chars']}ch/{s['lines']}L/{s['symbols']}sym(docs={s['mods_with_doc']},share={s['sym_share']},Hub={s['has_class_Hub']},cmd={s['has_cmd_in_cli']})")
            print(f"  {v:18s} | " + " | ".join(row))
        print("\n=== CODEMAP LATENCY (b=5000) ===")
        print(json.dumps(lat))
        print("\n=== SEED REPLAY SUMMARY ===")
        for v, s in seed_res["summary"].items():
            a, t35, p6 = s["all"], s["t066_35"], s["post_t060"]
            print(f"  {v:28s} | all(n={a['n']}): R@5={a['R@5']:.3f} hit@5={a['hit@5']:.3f} MRR={a['MRR']:.3f} "
                  f"| t066(n={t35['n']}): R@5={t35['R@5']:.3f} | post(n={p6['n']}): R@5={p6['R@5']:.3f} "
                  f"| W/L={s['vs_v0_wins']}/{s['vs_v0_losses']}")
        print("\n=== KEY SEED DIAGNOSTICS ===")
        for d in seed_res["diagnostics"]:
            print(f"  {d['id']} ({d['title'][:45]}): gold={d['gold']} | V0={d['V0_R5']} V1={d['V1_R5']} V7={d['V7_R5']} V8={d['V8_R5']} V10={d['V10_R5']} V11={d['V11_R5']} V12={d['V12_R5']}")
            if d["id"] in ("T015", "T049", "T061"):
                print(f"     named_first={d['named_first']} by_file={d['by_file5']} by_moddoc={d['by_moddoc5']} by_bm25f_comm={d['by_bm25f_comm5']} hist={d['hist5']}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
