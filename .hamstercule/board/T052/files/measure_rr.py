"""Format D-RR (Round-Robin Capped Tiered Map with class methods) sizing benchmark."""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from measure_map import (
    ROOT,
    build_graph_and_rank,
    first_sentence,
    git_churn,
    markdown_toc,
    parse_python_repo,
    tracked_files,
)


def render_rr_map(modules, file_rank, sym_rank, churn, info_toc, budget: int = 6000, doc_cap: int = 75, max_per_mod: int = 8):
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

    # Per-module ranked candidate symbols (top-level public defs/classes + public methods of large classes)
    per_mod_syms: dict[str, list[tuple[int, str]]] = {}
    for f in ordered:
        m = modules[f]
        cands = []
        for ln, kind, name, _ in m["top"]:
            if name.startswith("_"):
                continue
            label = f"class {name}" if kind == "class" else name
            score = sym_rank.get((f, name), 0.0) + (0.001 if kind == "class" else 0.0)
            cands.append((score, ln, label))
            if kind == "class":
                for mln, mname in m["methods"].get(name, []):
                    if mname.startswith("_"):
                        continue
                    mscore = sym_rank.get((f, mname), 0.0)
                    cands.append((mscore, mln, f"{name}.{mname}"))
        cands.sort(key=lambda x: (x[0], -x[1]), reverse=True)
        # Allow slightly more symbols for very large files (>800L), fewer for tiny (<150L)
        cap = 0 if m["lines"] < 50 else (4 if m["lines"] < 300 else max_per_mod)
        per_mod_syms[f] = [(ln, lbl) for _, ln, lbl in cands[:cap]]

    # Build round-robin schedule: slot k across all ordered modules (preferring bigger/higher-imp modules first)
    schedule = []
    for k in range(max_per_mod):
        for f in ordered:
            if k < len(per_mod_syms[f]):
                schedule.append((f, per_mod_syms[f][k]))

    def render_n(n: int) -> str:
        chosen: dict[str, list[tuple[int, str]]] = defaultdict(list)
        for f, item in schedule[:n]:
            chosen[f].append(item)
        lines = ["## Code map (derived from this commit; paths and line numbers are exact)", ""]
        for f in ordered:
            m = modules[f]
            doc = first_sentence(m["doc"], doc_cap)
            head = f"- `{f}` ({m['lines']}L)" + (f" — {doc}" if doc else "")
            if chosen[f]:
                syms = ", ".join(f"{lbl}:{ln}" for ln, lbl in sorted(chosen[f]))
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

    lo, hi = 0, len(schedule)
    best, best_n = render_n(0), 0
    while lo <= hi:
        mid = (lo + hi) // 2
        cand = render_n(mid)
        if len(cand) <= budget:
            best, best_n = cand, mid
            lo = mid + 1
        else:
            hi = mid - 1
    files_with_syms = len({f for f, _ in schedule[:best_n]})
    return best, {"chars": len(best), "lines": len(best.splitlines()), "syms": best_n, "files_with_syms": files_with_syms, "prod_files": len(prod_files)}


def main():
    files = tracked_files()
    non_test = [f for f in files if not f.startswith("tests/")]
    modules, defines, _, refs, imports_by_file, _, _, _ = parse_python_repo(non_test)
    file_rank, sym_rank, _ = build_graph_and_rank(modules, defines, refs, imports_by_file, exclude_tests=True)
    churn, _ = git_churn(100)
    info_toc, _ = markdown_toc(ROOT / "INFO.md", max_level=2)
    for f in files:
        if f.startswith("tests/") and f.endswith(".py"):
            modules[f] = {"lines": 0, "doc": "", "top": [], "methods": {}}

    for b in (5000, 6000, 7000, 8000):
        txt, st = render_rr_map(modules, file_rank, sym_rank, churn, info_toc, budget=b)
        print(f"Budget {b}: {st['chars']} chars, {st['lines']} lines, {st['prod_files']} modules, {st['syms']} symbols across {st['files_with_syms']} modules")
    print()
    sample, st = render_rr_map(modules, file_rank, sym_rank, churn, info_toc, budget=6000)
    print(f"=== SAMPLE FORMAT D-RR AT 6,000 CHARS ({st}) ===")
    print(sample)


if __name__ == "__main__":
    main()
