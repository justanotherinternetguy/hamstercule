# T087: codemap docstring ladder, INFO.md only, container classes and entry points

## What changed

All in `hamstercule/codemap.py`, ported from the T072 prototypes (`_docs_v2`, `_parse_python_v2`, `_symbols_v2`,
`sanitize_word_boundary`, `build_codemap_refined`), not imported:

1. `_docs`: skips `SKIP_DOCS = OWN_DOCS | {plan.md, PLAN.md, CHANGELOG.md, HISTORY.md}` and returns at most
   `MAX_DOCS = 1` doc, `INFO.md` first. `_index` uses the same function, so it also lists one doc at most.
2. `_sanitize_line`: a line longer than `limit` is cut at the last space at or after `limit // 2` (else hard-cut),
   `rstrip(" ,;:-")`, then `…`. The result stays <= `limit`. The first-sentence rule and the marker and heading
   neutralisation are unchanged.
3. `_parse_python`: stores `raw_doc` (the full module docstring) and `class_methods` (public method count per
   class). `defines` is split into `defines_top` and `defines_method`. A bare `ast.Name` matches top-level defines
   only. A bare `ast.Attribute` matches a top-level define at 0.7x, or a method at 0.5x when `len(ident) >= 5`, and
   only when `dst` is one of the modules this file imports. Qualified references through import aliases are
   unchanged (their `ndef` is the union of both tables, as before).
4. `_symbols`: a public class scores `max(own, best method) + (0.05 if >= 3 public methods else 0.005)`. `main`
   gets +0.02 and `cmd_*` gets +0.01.
5. `build()`: `render(n, doc_limit=...)` sanitizes `raw_doc` to `doc_limit`, or shows no docstring at 0.
   `DOC_RUNGS = (70, 45, 30, 0)`, `MIN_SYM_SHARE = 0.33`, `MIN_SYM_FLOOR = 80`, `MIN_SYM_FLOOR_BUDGET = 4_500`.
   Each rung binary-searches the largest `n`. The first rung that meets the acceptance rule in the task is taken.
   The fallbacks are unchanged: no TOC, then no tests line, then a truncated module list, all `<= budget`.

`tests/test_codemap.py`: three new methods at the end of `class CodeMap` (plus `import re`), covering (a), (b)
and (c) from the task. The existing tests are unchanged.

## How it was checked

One `ham compute run` on pve2-cpu (job J8df7f1ffd64a, log in `files/run1.log`):
`python3 -m unittest tests.test_codemap -v` ran 7 tests and all passed (the 4 existing ones and the 3 new ones),
followed by `files/measure.py` on this worktree:

| budget | len | symbols | docstrings (max chars) | plan.md | INFO.md | class Hub / class Node | Hub.cfg / Node.unlink | cli main / cmd_* |
|---|---|---|---|---|---|---|---|---|
| 3000 | 2998 | 51 | 0 | no | yes | yes / yes | no / no | yes / yes |
| 4000 | 3997 | 125 | 0 | no | yes | yes / yes | no / no | yes / yes |
| 5000 | 4988 | 126 | 34 (29) | no | yes | yes / yes | no / no | yes / yes |
| 6000 | 5997 | 159 | 34 (44) | no | yes | yes / yes | no / no | yes / yes |

Before this change, budget 5000 gave 5 symbols and budget 6000 gave 78 (task text). At 5000, `cli.py` now shows
`cmd_init, cmd_compute, cmd_cluster, main`. `hub.py` shows `class Hub:342` and `node.py` shows `class Node:181`.

The full `python3 tests/run.py -j 16` was not run here: the worker instructions leave that check to the hub.

## Worth knowing

- With the ladder, at 4000 the 30-char rung does not reach a 33% symbol share, so the docstrings are dropped
  completely (125 symbols). From 4500 up, the floor rule applies (80 symbols or all of them).
- The new synthetic test fails on the old code: with 75-char docstrings and two TOCs, about 56 of the 80
  required symbols fit. I estimated this by hand and did not run it.
