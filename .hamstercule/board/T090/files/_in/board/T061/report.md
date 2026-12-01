## What changed

- New `hamstercule/codemap.py` (stdlib only): `build(wt, budget=6000)` returns a factual Markdown code map. It finds files with `git ls-files -z`, or walks the tree when there is no git. It skips hidden, `.hamstercule/`, venv, `node_modules` and `compute-out` paths, symlinks, and anything that resolves outside the worktree. It parses production `.py` files with `ast` to get exact 1-based lines for top-level defs, classes and public `Class.method`s. It builds a reference graph from imports (relative ones too), module-qualified `alias.fn` and `from .m import fn` references, and bare identifiers, leaving out names private, builtin or in the container/IO stop-set. Modules are ranked by 0.45·PageRank + 0.40·git churn (last 100 commits) + 0.15·size. Symbols are handed out round-robin, at most 0, 4 or 8 per module. The map ends with test stems and the H2 TOC of large root docs (INFO.md first; fenced blocks skipped). A binary search on the symbol count keeps the result within the budget. When even no symbols do not fit, it drops docstrings, then docs and tests, then the tail modules (`- … and N more modules`). `_sanitize_line` turns every docstring and heading into one line and neutralises `<!-- hamstercule`. Small repos (<5 modules and <500 lines) get `""`, or a directory index when they have ≥10 files.
- `hamstercule/instructions.py`: adds `MAP_BUDGET = 6_000`, `MIN_MAP_HEADROOM = 800` and the import of `codemap`. `section(ws, wt=None)` renders the trusted records first (the old body, now `_trusted`). It then adds the map in the room left inside `BUDGET`, if that room is at least 800 characters. A crash in the map gives no map; the task still starts. `write` calls `section(ws, wt=wt)`. The docstring is updated. One-argument `section(ws)` behaves as before.
- `tests/test_codemap.py`: the 4 tests the task asked for.

## How it was checked

- `ham compute run -- env -u HAM_ROOT python3 tests/run.py test_codemap test_skills test_fix_d test_prompts`: 39 tests, OK (pve2-cpu).
- `codemap.build(Path('.'))` on this repo (pve2-cpu): 5995 chars, 77 lines, 301 ms. It lists all 34 package modules, cli.py and httpd.py included, 2–3 symbols each, the test stems, and the INFO.md and plan.md H2 sections with line numbers.
- I did not run the whole suite (`tests/run.py`); the hub runs it.

## Worth knowing

- Bare method names (e.g. `tail`, `line`, `p`) still collect references through `obj.attr` calls, so some symbols chosen on this repo are generic. A larger stop-set or a minimum identifier length would tighten them.
