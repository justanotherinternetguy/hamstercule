"""Format D (Tiered Compact Map) sizing & coverage check on this repository."""
from __future__ import annotations

import time
from collections import defaultdict
from pathlib import Path

from measure_map import (
    ROOT,
    build_graph_and_rank,
    first_sentence,
    git_churn,
    markdown_toc,
    parse_python_repo,
    task_history_files,
    tracked_files,
)


def render_tiered_map(modules, file_rank, sym_rank, churn, info_toc, budget: int = 6000, doc_cap: int = 75) -> tuple[str, dict]:
    prod_files = [f for f in modules if not f.startswith("tests/") and not f.startswith("examples/")]
    test_files = sorted(f for f in modules if f.startswith("tests/"))
    max_pr = max((file_rank.get(f, 0.0) for f in prod_files), default=1.0) or 1.0
    max_ch = max((churn.get(f, 0) for f in prod_files), default=1) or 1
    max_ln = max((modules[f]["lines"] for f in prod_files), default=1) or 1

    def file_imp(f: str) -> float:
        pr = file_rank.get(f, 0.0) / max_pr
        ch = churn.get(f, 0) / max_ch
        sz = modules[f]["lines"] / max_ln
        return 0.45 * pr + 0.40 * ch + 0.15 * sz

    ordered = sorted(prod_files, key=file_imp, reverse=True)

    # Build global pool of public top-level symbols ranked by file_imp + normalized sym_rank
    max_sr = max((v for v in sym_rank.values()), default=1.0) or 1.0
    pool = []
    for f in ordered:
        fi = file_imp(f)
        for ln, kind, name, _ in modules[f]["top"]:
            if name.startswith("_"):
                continue
            sr = sym_rank.get((f, name), 0.0) / max_sr
            # Prefer classes and heavily-referenced/entry functions
            kind_bonus = 0.15 if kind == "class" else 0.0
            score = 0.55 * fi + 0.45 * sr + kind_bonus
            pool.append((score, f, ln, kind, name))
    pool.sort(key=lambda x: x[0], reverse=True)

    def render_with_n_syms(n: int) -> str:
        chosen: dict[str, list[tuple[int, str, str]]] = defaultdict(list)
        for _, f, ln, kind, name in pool[:n]:
            chosen[f].append((ln, kind, name))
        lines = ["## Code map (derived from this commit's source; paths and line numbers are exact)", ""]
        for f in ordered:
            m = modules[f]
            doc = first_sentence(m["doc"], doc_cap)
            head = f"- `{f}` ({m['lines']}L)" + (f" — {doc}" if doc else "")
            if chosen[f]:
                syms = ", ".join(
                    f"{'class ' if k == 'class' else ''}{nm}:{ln}"
                    for ln, k, nm in sorted(chosen[f])
                )
                lines.append(f"{head}\n  {syms}")
            else:
                lines.append(head)
        if test_files:
            lines.append("")
            lines.append("### Tests (`tests/`)")
            lines.append(", ".join(f"`{Path(f).stem}`" for f in test_files))
        if info_toc:
            lines.append("")
            lines.append("### `INFO.md` sections")
            lines.append("; ".join(f"{t} (:{ln})" for ln, lvl, t in info_toc if lvl >= 2))
        return "\n".join(lines)

    lo, hi = 0, len(pool)
    best = render_with_n_syms(0)
    best_n = 0
    while lo <= hi:
        mid = (lo + hi) // 2
        cand = render_with_n_syms(mid)
        if len(cand) <= budget:
            best, best_n = cand, mid
            lo = mid + 1
        else:
            hi = mid - 1
    files_with_syms = len({f for _, f, _, _, _ in pool[:best_n]})
    return best, {"chars": len(best), "lines": len(best.splitlines()), "syms": best_n, "files_with_syms": files_with_syms, "prod_files": len(prod_files)}


def main():
    t0 = time.perf_counter()
    files = tracked_files()
    # Parse only non-test .py files for speed benchmark
    non_test_files = [f for f in files if not f.startswith("tests/")]
    modules_nt, defines, defs_detail, refs, imports_by_file, _, _, t_ast_nt = parse_python_repo(non_test_files)
    file_rank, sym_rank, t_pr = build_graph_and_rank(modules_nt, defines, refs, imports_by_file, exclude_tests=True)
    churn, _ = git_churn(100)
    info_toc, t_toc = markdown_toc(ROOT / "INFO.md", max_level=2)
    t_total = (time.perf_counter() - t0) * 1000.0

    # Add test file names without AST parsing them
    for f in files:
        if f.startswith("tests/") and f.endswith(".py"):
            modules_nt[f] = {"lines": 0, "doc": "", "top": [], "methods": {}}

    print(f"Non-test AST parse: {t_ast_nt:.1f} ms | Graph+PR: {t_pr:.1f} ms | INFO TOC: {t_toc:.1f} ms | End-to-end: {t_total:.1f} ms")
    for b in (4000, 5000, 6000, 7000, 8000):
        txt, st = render_tiered_map(modules_nt, file_rank, sym_rank, churn, info_toc, budget=b)
        print(f"Budget {b}: {st['chars']} chars, {st['lines']} lines, {st['prod_files']} modules, {st['syms']} symbols across {st['files_with_syms']} modules")
    print()
    sample, st = render_tiered_map(modules_nt, file_rank, sym_rank, churn, info_toc, budget=6000)
    print(f"=== SAMPLE FORMAT D AT 6,000 CHARS ({st}) ===")
    print(sample)


if __name__ == "__main__":
    main()
