## What changed

Trimmed board worker prompts to carry only what applies to the task at hand while keeping every hub-enforced hand-in rule and the run owner's compute-cluster rule:

- `hamstercule/prompts/board_frame.md`: condensed the opening and `## Rules`, defined `ham` once at the top, removed rules duplicated in `## Must / Must not` (protected files, push/publish), moved `ham work flag` out to tasks with checks, folded `ham notes` into the closing check line, and eliminated blank gaps from empty optional sections (`thread`, `rework`, `compute`, `closing`). Preserved prompt-injection and provisional-entry wording and kept `## The task` and its thread near the top while keeping everything before `## The task` shared for prompt caching.
- `hamstercule/prompts/board_do.md`, `hamstercule/prompts/board_research.md`, `hamstercule/prompts/board_intake.md`: tightened worker instructions (keeping T025's `ham copy` note in `board_do.md`), removed report path/section duplication with `Must` and `Output files`, replaced the full `_sources.md` table in `board_research.md` with a one-line `rsrc --help` pointer (leaving `_sources.md` intact for `board_scout.md`), and added `{{flag}}` to `board_intake.md` where checks are listed.
- `hamstercule/board.py`: `rules()` adds the push/publish rule once when `problem.md` omits it; `prompt()` omits empty optional blocks cleanly, uses a one-line `check_line` when a task has no check, puts `rework` after `thread`, and requests `compute_text(ws, full=...)` only for `gpu`/`cpu-heavy` tasks (and `plan_body` for `plan_architect`).
- `hamstercule/render.py`: shortened `compute_text` to a short paragraph requiring `ham compute run` for all runs plus `ham compute status` (listing machines only when `full=True`), omitted `(none are listed)` in `protected_rule` when `eval.protected` is empty, tightened `must_block` and `lessons_text` intros/schema, and capped lesson body snippets to 300 chars without repeating `summary`.
- `tests/test_handoffs.py`, `tests/test_prompts.py`: updated shared-prefix length assertions to check everything before `## The task` and updated the compute wording assertion in `test_prompts.py`.

### Before and after prompt sizes

Measured with the same workspace setup on the cluster (this run's 4-machine `cluster.json`, `problem.md` rules, 1,560-byte task body, and seeded matching lessons):

| Prompt | Before | After | Change | `## The task` offset (before -> after) |
| --- | ---: | ---: | ---: | ---: |
| `do` with check (`tests`) | 12,562 B (12.27 KB) | 5,946 B (5.81 KB) | -52.7% | 5,674 B -> 2,138 B |
| `do` without check | 12,376 B (12.09 KB) | 5,700 B (5.57 KB) | -53.9% | 5,592 B -> 1,996 B |
| `research` | 13,207 B (12.90 KB) | 5,299 B (5.17 KB) | -59.9% | 6,395 B -> 1,567 B |

## How it was checked

Ran all measurements and tests on the compute cluster (`pve2-cpu`, nothing executed locally):

- `ham compute run -- python3 -c ...` before edits (job `J0febe47b2930`) and `ham compute run --heavy -- sh -c ...` after edits (job `Jaaead9fc4e94`) to measure all three prompt variants and verify no unexpanded `{{...}}` placeholders remained.
- `ham compute run --heavy -- python3 tests/run.py -j 8 test_prompts test_handoffs test_provenance test_board_more test_compute_cluster test_fix_e test_board` (job `Jaaead9fc4e94`): 115 tests in 25s, `OK`.
