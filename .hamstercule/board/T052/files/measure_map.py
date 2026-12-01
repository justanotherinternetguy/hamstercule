"""Empirical sizing, ranking, timing, and historical coverage measurements for T052 codemap research.

Run on the compute cluster via:
    ham compute run -- python3 .hamstercule/board/T052/files/measure_map.py
"""
from __future__ import annotations

import ast
import builtins
import math
import re
import subprocess
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path.cwd()
BUILTINS = set(dir(builtins))


def git_out(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout


def tracked_files() -> list[str]:
    try:
        out = git_out("ls-files", "-z")
        return [p for p in out.split("\0") if p and not p.startswith(".hamstercule/")]
    except subprocess.CalledProcessError:
        skip = {".git", ".hamstercule", "__pycache__", ".venv", "venv", "node_modules", "compute-out"}
        found = []
        for p in sorted(ROOT.rglob("*")):
            rel = p.relative_to(ROOT)
            if any(part in skip or part.startswith(".") for part in rel.parts):
                continue
            if p.is_file():
                found.append(rel.as_posix())
        return found


def first_sentence(doc: str | None, limit: int = 110) -> str:
    if not doc:
        return ""
    line = " ".join(doc.strip().split())
    # Take first sentence or paragraph boundary if short enough
    m = re.search(r"^(.+?[.!?])(?:\s|$)", line)
    if m and len(m.group(1)) <= limit:
        line = m.group(1)
    if len(line) > limit:
        line = line[: limit - 1].rstrip() + "…"
    return line


def parse_python_repo(files: list[str]):
    """Parse tracked .py files using stdlib ast only."""
    t0 = time.perf_counter()
    py_files = [f for f in files if f.endswith(".py")]
    modules = {}
    defines: dict[str, set[str]] = defaultdict(set)
    # (file, name) -> list of (lineno, kind, sig)
    defs_detail: dict[tuple[str, str], list[tuple[int, str, str]]] = defaultdict(list)
    refs: dict[str, list[str]] = defaultdict(list)
    imports_by_file: dict[str, set[str]] = defaultdict(set)

    # Map module stem -> rel path for package-local import resolution
    stem_to_path: dict[str, str] = {}
    for f in py_files:
        p = Path(f)
        if p.name != "__init__.py":
            stem_to_path[p.stem] = f

    total_lines = 0
    total_chars = 0
    for f in py_files:
        path = ROOT / f
        if not path.is_file():
            continue
        try:
            src = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        lines = src.splitlines()
        total_lines += len(lines)
        total_chars += len(src)
        try:
            tree = ast.parse(src, filename=f)
        except SyntaxError:
            modules[f] = {"lines": len(lines), "doc": "", "top": [], "methods": {}}
            continue

        doc = first_sentence(ast.get_docstring(tree))
        top = []
        methods = {}
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = [a.arg for a in node.args.args]
                if node.args.vararg:
                    args.append("*" + node.args.vararg.arg)
                if node.args.kwarg:
                    args.append("**" + node.args.kwarg.arg)
                sig = f"{node.name}({', '.join(args[:5])}{', …' if len(args) > 5 else ''})"
                top.append((node.lineno, "def", node.name, sig))
                defines[node.name].add(f)
                defs_detail[(f, node.name)].append((node.lineno, "def", sig))
            elif isinstance(node, ast.ClassDef):
                sig = f"class {node.name}"
                top.append((node.lineno, "class", node.name, sig))
                defines[node.name].add(f)
                defs_detail[(f, node.name)].append((node.lineno, "class", sig))
                cm = []
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        cm.append((item.lineno, item.name))
                        defines[item.name].add(f)
                        defs_detail[(f, item.name)].append((item.lineno, "method", f"{node.name}.{item.name}"))
                methods[node.name] = cm

        # Collect references and imports
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    base = alias.name.split(".")[-1]
                    if base in stem_to_path and stem_to_path[base] != f:
                        imports_by_file[f].add(stem_to_path[base])
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    base = node.module.split(".")[-1]
                    if base in stem_to_path and stem_to_path[base] != f:
                        imports_by_file[f].add(stem_to_path[base])
                for alias in node.names:
                    if alias.name in stem_to_path and stem_to_path[alias.name] != f:
                        imports_by_file[f].add(stem_to_path[alias.name])
                    refs[alias.name].append(f)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                if node.id not in BUILTINS:
                    refs[node.id].append(f)
            elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
                if node.attr not in BUILTINS:
                    refs[node.attr].append(f)

        modules[f] = {"lines": len(lines), "doc": doc, "top": top, "methods": methods}

    t_ast = (time.perf_counter() - t0) * 1000.0
    return modules, defines, defs_detail, refs, imports_by_file, total_lines, total_chars, t_ast


def pagerank(nodes: list[str], edges: dict[str, list[tuple[str, float, str]]], damping: float = 0.85, iters: int = 30):
    """Pure-stdlib weighted PageRank matching Aider's edge-distribution scheme."""
    n = len(nodes)
    if n == 0:
        return {}, {}
    out_weight = {u: sum(w for _, w, _ in edges.get(u, [])) for u in nodes}
    rank = {u: 1.0 / n for u in nodes}
    for _ in range(iters):
        dangling = sum(rank[u] for u in nodes if out_weight[u] == 0.0)
        new_rank = {u: (1.0 - damping) / n + damping * dangling / n for u in nodes}
        for u in nodes:
            tw = out_weight[u]
            if tw <= 0.0:
                continue
            share = damping * rank[u] / tw
            for v, w, _ in edges.get(u, []):
                new_rank[v] += share * w
        rank = new_rank

    # Distribute file rank across outgoing edges to (dst_file, symbol), as in Aider
    sym_rank: dict[tuple[str, str], float] = defaultdict(float)
    for u in nodes:
        tw = out_weight[u]
        if tw <= 0.0:
            continue
        for v, w, ident in edges.get(u, []):
            if ident:
                sym_rank[(v, ident)] += rank[u] * w / tw
    return rank, sym_rank


def build_graph_and_rank(modules, defines, refs, imports_by_file, exclude_tests=True):
    t0 = time.perf_counter()
    nodes = sorted(
        f for f in modules if not (exclude_tests and f.startswith("tests/"))
    )
    node_set = set(nodes)
    edges: dict[str, list[tuple[str, float, str]]] = defaultdict(list)

    # Import edges (module-level dependency)
    for src in nodes:
        for dst in imports_by_file.get(src, ()):
            if dst in node_set and dst != src:
                edges[src].append((dst, 2.0, ""))

    # Symbol reference edges (Aider-style weighting)
    idents = set(defines.keys()) & set(refs.keys())
    for ident in idents:
        definers = [d for d in defines[ident] if d in node_set]
        if not definers:
            continue
        mul = 1.0
        is_snake = ("_" in ident) and any(c.isalpha() for c in ident)
        is_camel = any(c.isupper() for c in ident) and any(c.islower() for c in ident)
        if (is_snake or is_camel) and len(ident) >= 8:
            mul *= 5.0
        if ident.startswith("_"):
            mul *= 0.1
        if len(definers) > 5:
            mul *= 0.1
        ref_counts = Counter(r for r in refs[ident] if r in node_set)
        for src, cnt in ref_counts.items():
            w = mul * math.sqrt(cnt)
            for dst in definers:
                if src == dst:
                    continue
                edges[src].append((dst, w, ident))

    file_rank, sym_rank = pagerank(nodes, edges)
    t_pr = (time.perf_counter() - t0) * 1000.0
    return file_rank, sym_rank, t_pr


def _git_log_lines(limit_commits: int = 100) -> tuple[list[str], float]:
    t0 = time.perf_counter()
    try:
        out = git_out("log", f"-n{limit_commits}", "--pretty=format:COMMIT %s", "--name-only")
        return out.splitlines(), (time.perf_counter() - t0) * 1000.0
    except subprocess.CalledProcessError:
        snap = ROOT / ".hamstercule" / "board" / "T052" / "files" / "git_log_snapshot.txt"
        lines = snap.read_text(encoding="utf-8").splitlines() if snap.is_file() else []
        return lines, (time.perf_counter() - t0) * 1000.0


def git_churn(limit_commits: int = 100):
    lines, t_ms = _git_log_lines(limit_commits)
    counts = Counter(line.strip() for line in lines if line.strip() and not line.startswith("COMMIT "))
    return counts, t_ms


def markdown_toc(path: Path, max_level: int = 2) -> tuple[list[tuple[int, int, str]], float]:
    t0 = time.perf_counter()
    headings = []
    if path.is_file():
        in_fence = False
        for lineno, raw in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            stripped = raw.lstrip()
            if stripped.startswith("```") or stripped.startswith("~~~"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            m = re.match(r"^(#{1,6})\s+(.+?)\s*$", raw)
            if m and len(m.group(1)) <= max_level:
                headings.append((lineno, len(m.group(1)), " ".join(m.group(2).split())))
    return headings, (time.perf_counter() - t0) * 1000.0


def task_history_files() -> dict[str, set[str]]:
    """Map Tnnn -> set of non-.hamstercule files changed by commits 'Tnnn: ...'."""
    lines, _ = _git_log_lines(200)
    tasks: dict[str, set[str]] = defaultdict(set)
    cur = None
    for line in lines:
        if line.startswith("COMMIT "):
            m = re.match(r"COMMIT (T\d+):", line)
            cur = m.group(1) if m else None
        elif cur and line.strip() and not line.startswith(".hamstercule/"):
            tasks[cur].add(line.strip())
    return dict(tasks)


def render_compact_map(modules, file_rank, sym_rank, churn, info_toc, budget: int, rank_mode: str = "pagerank"):
    """Render Format A: module + docstring + line-numbered top symbols + INFO.md TOC within `budget` chars."""
    prod_files = [f for f in modules if not f.startswith("tests/")]
    test_files = sorted(f for f in modules if f.startswith("tests/"))
    max_churn = max((churn.get(f, 0) for f in prod_files), default=1) or 1
    max_pr = max((file_rank.get(f, 0.0) for f in prod_files), default=1.0) or 1.0

    def score(f):
        pr = file_rank.get(f, 0.0) / max_pr
        ch = churn.get(f, 0) / max_churn
        if rank_mode == "pagerank":
            return (pr, modules[f]["lines"], f)
        if rank_mode == "churn":
            return (ch, pr, f)
        if rank_mode == "hybrid":
            return (0.6 * pr + 0.4 * ch, modules[f]["lines"], f)
        return (f,)

    ordered = sorted(prod_files, key=score, reverse=(rank_mode != "alpha"))

    def build_with_k(max_syms: int, include_tests: bool = True) -> str:
        lines = ["## Code map (generated from this commit)", ""]
        lines.append("### Python modules (path, lines, summary; top symbols with line numbers)")
        for f in ordered:
            m = modules[f]
            doc = f" — {m['doc']}" if m["doc"] else ""
            lines.append(f"- `{f}` ({m['lines']}L){doc}")
            if max_syms > 0 and m["top"]:
                # Rank top-level symbols in this file by sym_rank, tiebreak by public first then line number
                ranked_top = sorted(
                    m["top"],
                    key=lambda t: (
                        not t[2].startswith("_"),
                        sym_rank.get((f, t[2]), 0.0),
                        -t[0],
                    ),
                    reverse=True,
                )[:max_syms]
                # Display in source line order for readability
                ranked_top.sort(key=lambda t: t[0])
                syms = ", ".join(
                    f"{'class ' if kind == 'class' else ''}{name}:{ln}"
                    for ln, kind, name, _ in ranked_top
                )
                lines.append(f"  symbols: {syms}")
        if include_tests and test_files:
            lines.append("")
            lines.append("### Tests")
            lines.append("- " + ", ".join(f"`{Path(f).name}` ({modules[f]['lines']}L)" for f in test_files))
        if info_toc:
            lines.append("")
            lines.append("### INFO.md sections (line numbers)")
            lines.append("- " + "; ".join(f"{title} (:{ln})" for ln, lvl, title in info_toc if lvl >= 2))
        return "\n".join(lines)

    # Pick largest max_syms that fits budget
    best = build_with_k(0, include_tests=False)
    best_k = 0
    for k in range(0, 25):
        cand = build_with_k(k, include_tests=True)
        if len(cand) <= budget:
            best = cand
            best_k = k
        else:
            break
    return best, best_k, ordered


def render_aider_skeleton(modules, file_rank, sym_rank, budget: int):
    """Render Format B: Aider-style file + signature lines with line numbers, binary-searched to budget."""
    prod_files = [f for f in modules if not f.startswith("tests/")]
    # Global ranked list of (score, file, lineno, sig)
    items = []
    for f in prod_files:
        for ln, kind, name, sig in modules[f]["top"]:
            s = sym_rank.get((f, name), 0.0) + 1e-6 * file_rank.get(f, 0.0)
            if name.startswith("_"):
                s *= 0.2
            items.append((s, f, ln, kind, sig))
    items.sort(key=lambda x: x[0], reverse=True)

    def render_n(n: int) -> tuple[str, set[str]]:
        by_file: dict[str, list[tuple[int, str, str]]] = defaultdict(list)
        for _, f, ln, kind, sig in items[:n]:
            by_file[f].append((ln, kind, sig))
        out = []
        for f in sorted(by_file.keys(), key=lambda x: file_rank.get(x, 0.0), reverse=True):
            out.append(f"{f}:")
            for ln, kind, sig in sorted(by_file[f]):
                prefix = "" if kind == "class" else "def "
                out.append(f"  {ln}: {prefix}{sig}")
        return "\n".join(out), set(by_file.keys())

    lo, hi = 0, len(items)
    best_text, best_files, best_n = "", set(), 0
    while lo <= hi:
        mid = (lo + hi) // 2
        txt, fset = render_n(mid)
        if len(txt) <= budget:
            best_text, best_files, best_n = txt, fset, mid
            lo = mid + 1
        else:
            hi = mid - 1
    return best_text, best_files, best_n


def main():
    files = tracked_files()
    modules, defines, defs_detail, refs, imports_by_file, total_lines, total_chars, t_ast = parse_python_repo(files)
    file_rank, sym_rank, t_pr = build_graph_and_rank(modules, defines, refs, imports_by_file, exclude_tests=True)
    churn, t_churn = git_churn(100)
    info_toc, t_toc = markdown_toc(ROOT / "INFO.md", max_level=2)
    tasks = task_history_files()

    prod_files = [f for f in modules if not f.startswith("tests/")]
    test_files = [f for f in modules if f.startswith("tests/")]
    prod_lines = sum(modules[f]["lines"] for f in prod_files)
    test_lines = sum(modules[f]["lines"] for f in test_files)
    prod_top = sum(len(modules[f]["top"]) for f in prod_files)
    prod_pub_top = sum(1 for f in prod_files for _, _, name, _ in modules[f]["top"] if not name.startswith("_"))
    prod_with_doc = sum(1 for f in prod_files if modules[f]["doc"])

    print("=== 1. REPOSITORY PROFILE ===")
    print(f"Tracked files total: {len(files)}")
    print(f"Python files total: {len(modules)} ({len(prod_files)} non-test, {len(test_files)} test)")
    print(f"Python lines total: {total_lines} ({prod_lines} non-test, {test_lines} test), {total_chars} chars")
    print(f"Non-test modules with docstrings: {prod_with_doc}/{len(prod_files)}")
    print(f"Non-test top-level defs/classes: {prod_top} total ({prod_pub_top} public)")
    print(f"INFO.md: {(ROOT / 'INFO.md').stat().st_size} bytes, {len((ROOT / 'INFO.md').read_text().splitlines())} lines, {len(info_toc)} H1/H2 headings")
    print()

    print("=== 2. TIMING (pure stdlib) ===")
    print(f"AST parse all {len(modules)} .py files: {t_ast:.1f} ms")
    print(f"Graph build + 30-iter PageRank: {t_pr:.1f} ms")
    print(f"git log -n100 churn: {t_churn:.1f} ms")
    print(f"INFO.md heading scan: {t_toc:.1f} ms")
    print(f"Total (without git log): {t_ast + t_pr + t_toc:.1f} ms")
    print(f"Total (with git log): {t_ast + t_pr + t_churn + t_toc:.1f} ms")
    print()

    print("=== 3. TOP 15 MODULES: PAGERANK vs GIT CHURN (last 100 commits) ===")
    top_pr = sorted(prod_files, key=lambda f: file_rank.get(f, 0.0), reverse=True)[:15]
    top_ch = sorted(prod_files, key=lambda f: churn.get(f, 0), reverse=True)[:15]
    print(f"{'Rank':<4} {'PageRank top':<30} {'PR':>7} | {'Churn top':<30} {'Commits':>7}")
    for i in range(15):
        fp, fc = top_pr[i], top_ch[i]
        print(f"{i+1:<4} {fp:<30} {file_rank[fp]:>7.4f} | {fc:<30} {churn[fc]:>7d}")
    print()

    print("=== 4. FORMAT SIZE & COVERAGE COMPARISON ===")
    # Format C: flat module + docstring only
    flat_only = "\n".join(
        f"- `{f}` ({modules[f]['lines']}L)" + (f" — {modules[f]['doc']}" if modules[f]["doc"] else "")
        for f in sorted(prod_files)
    )
    info_line = "; ".join(f"{title} (:{ln})" for ln, lvl, title in info_toc if lvl >= 2)
    print(f"Format C (all {len(prod_files)} non-test modules + 1-sentence docstring, no symbols): {len(flat_only)} chars")
    print(f"INFO.md H2 TOC line alone: {len(info_line)} chars ({len([x for x in info_toc if x[1] >= 2])} sections)")
    print()

    for budget in (3000, 4000, 5000, 6000, 8000, 12000):
        txt_a, k_a, _ = render_compact_map(modules, file_rank, sym_rank, churn, info_toc, budget, "hybrid")
        txt_b, files_b, n_b = render_aider_skeleton(modules, file_rank, sym_rank, budget)
        # Historical task file coverage on T001..T049
        task_py_files = [f for fs in tasks.values() for f in fs if f.endswith(".py") and not f.startswith("tests/")]
        cov_b = sum(1 for f in task_py_files if f in files_b) / max(len(task_py_files), 1)
        print(
            f"Budget {budget:>5} chars | "
            f"Format A (all {len(prod_files)} mods + top-{k_a} syms/mod + tests + INFO TOC): {len(txt_a):>5} chars, 100.0% prod-file cov | "
            f"Format B (Aider skeleton): {len(txt_b):>5} chars, {len(files_b):>2}/{len(prod_files)} mods, {n_b:>3} syms, {cov_b*100:>5.1f}% hist-task cov"
        )
    print()

    print("=== 5. SAMPLE FORMAT A AT 6,000-CHAR BUDGET (hybrid rank) ===")
    sample_6k, k_6k, _ = render_compact_map(modules, file_rank, sym_rank, churn, info_toc, 6000, "hybrid")
    print(f"(length={len(sample_6k)} chars, lines={len(sample_6k.splitlines())}, max_syms_per_mod={k_6k})")
    print(sample_6k)
    print()

    print("=== 6. HISTORICAL TASK COVERAGE STATS (T001..T049) ===")
    all_task_files = Counter(f for fs in tasks.values() for f in fs)
    print(f"Tasks found in git log (Tnnn: ...): {len(tasks)}")
    print("Top 15 most-edited files across Tnnn tasks:")
    for f, c in all_task_files.most_common(15):
        print(f"  {c:>2} tasks: {f}")


if __name__ == "__main__":
    main()
