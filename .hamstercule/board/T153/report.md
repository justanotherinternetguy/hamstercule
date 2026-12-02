# T153: codemap.build shows no fewer symbols at a larger budget, from 4,500 chars up

## What changed

- `hamstercule/codemap.py`: the docstring ladder in `build()` is now a nested function `ladder(budget)`. It returns the text and how many symbols the map shows. From `MIN_SYM_FLOOR_BUDGET` (4,500) up, it first works out the map at `budget - MONO_STEP` (`MONO_STEP = 500`, new constant). A docstring rung (70/45/30 chars) is taken only if it shows at least as many symbols as that smaller map. Before, the only bar was `MIN_SYM_FLOOR` (80). The bare rung (no docstrings) at the same budget always shows at least as many symbols as the smaller map did, so the count never falls from one step to the next. The recursion reuses the repository parse that is already done, and the work at the lower budgets is just extra renders. Nothing else changed: `DOC_RUNGS`, `MIN_SYM_SHARE`, the floor and the fallbacks are as they were.
  This is a version of K084's option 1 ("a rung must keep the next rung's count"). The comparison is against the map one step smaller, not against the bare rung at the same budget. That way docstrings still come back once symbols run out, or when they leave room. On this repository that happens from 7,000 chars.
- `tests/test_codemap.py`: new `test_symbol_count_never_falls_as_the_budget_rises_from_4500`. It uses a synthetic repo of 40 modules × 8 functions with long docstrings. For each budget from 4,500 to 12,000 in steps of 500 it checks that the symbol count is non-decreasing and the render is within budget. It also checks that there are at least 80 symbols at 5,000 and that docstrings come back at 12,000.

Limit: the count is guaranteed not to fall between budgets 500 or more chars apart (on or above 4,500). Between two budgets less than 500 apart it can still dip.

## How it was checked

All runs were on pve2-cpu through `ham compute run`.

- **K084 re-measured at HEAD 97b71af** (`files/measure.py`, log `files/measure.log`; the repository was rebuilt in the job from a git bundle, so churn is included; the bundle was deleted afterwards). K084's numbers (159→126 at 4500→5000) are out of date. At this commit 4500→5000 already rises (146→183). The drop is still there, one step later:
  - old code, symbols at 4,500…12,000: 146, 183, **146** (5,500), **143** (6,000), 180, 214, **196** (7,500), 230, then 233 from 8,500 up. **NOT monotone.**
  - new code: 146, 183, 216, 233, 233, then 233 all the way up. Docstrings return at 7,000. **Monotone.** Every render is within budget, INFO.md is the only doc listed, and class Hub, class Node, main and cmd_* are present at every budget. At 5,000 the map shows 183 exact symbols (at least 80 required).
- **Behaviour asked for:** at 5,000 the map lists at least as many symbols as at 4,500 (183 ≥ 146).
- **Tests** (`files/runtests.sh`, log `files/tests.log`): `tests.test_codemap` and `tests.test_prompts` ran 12 tests, all OK. This includes T087's `test_docstring_ladder_keeps_eighty_symbols_at_5000_and_6000_and_lists_info_md_only`, unchanged. With HEAD's `codemap.py` swapped back in, the new test fails with counts `[87, 105, 90, 107, 94, 112, …]`, so it catches the old drop.
- The full `tests` check was not run here; the hub runs it.
