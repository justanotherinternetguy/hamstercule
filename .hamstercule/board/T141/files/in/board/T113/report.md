# T113: off-by-default function-level evidence pack and `seed replay --pack`

## What changed

Only `hamstercule/seed.py` and `tests/test_seed.py` changed. The pack is off unless `[board] seed_pack` is a positive number. With it off, every seed and prompt is byte-identical to before.

- **Constants:** `DEFAULT_PACK_BUDGET = 6000`, `PACK_CAP_LINES = 80`, `PACK_NAMED_MAX = 6`, `PACK_CUT = 72` and `PACK_HEADER`, all as the task specifies.
- **`rank()`** also returns `"order"`, a list of `[path, q, line, end]`:
  - First come up to 6 symbols in the chosen files that the task text names (`_named_first`). It uses the `MENTION_SYM` identifiers, matched against `q`, the last part of `q`, `stem.q` and `stem.last`.
  - Then every other real symbol in the chosen files with a positive score, in descending symbol-BM25 order. This comes from the loop `rank()` already runs.
  - `files`, `notes`, `ranked` and `named` are computed exactly as before.
- **`_read_texts(repo, sha, paths)`** reads all the files in one `gitio.read_blobs` call. It skips missing and binary blobs and decodes UTF-8 with `replace`.
- **`_missing_tests(...)`** links each seeded non-test `.py` file to a test file:
  - `tests/test_<stem>.py` if it exists;
  - otherwise the `tests/` file that references `<stem>` most (`\bstem\.` plus import lines), with ties going to the first path in sorted order. Those test files are read in one batch, and only when needed.
  - A pair is returned only when its test file is not already among the chosen files.
- **`pack(order, files_text, budget, *, files, tests)`** walks the order and skips any symbol whose lines are all already shown:
  - **Body:** a symbol of 80 lines or fewer goes in whole.
  - **Signature:** otherwise its signature goes in: the header lines up to the colon (at most 6, or 2 for non-Python files), the first docstring line, and for a class `# methods: name :line, ...` (up to 12 direct methods).
  - A signature records only `(line, shown_end)` as shown, so a long class does not block its own methods.
  - Test lines get only their exact bytes, capped at `min(budget // 5, budget - used)`.
  - Sizes are counted in UTF-8 bytes and include the header (measured with `00000000` as the commit) and every separator. The rendered section is therefore never larger than `budget`.
- **`pack_text(seed)`** renders the `## Code to start from` section, with the test lines grouped after a blank line.
- **`text(seed, cap)`** builds today's `## Where to start` section exactly as before. Only when `seed["pack"]` is non-empty does it add `"\n\n" + pack_text(seed)`. `cap` limits only the pointer section.
- **`choose()`** reads `seed_pack` from `getattr(ws, "cfg", None)`:
  - `bool` values and anything that is not a number count as 0.
  - Only when the budget is above 0 does it read blobs, link tests and set `res["pack"]`. If building the pack fails, the seed is kept without it.
- **`replay(repo, board, pack_budget=0)`** and `python3 -m hamstercule.seed replay --pack BUDGET`, ported from T099's `pack_eval.py` and `pack_stats.py`:
  - Helpers: `_hunks`, `_hunk_in`, `_overlaps`, `_is_func`.
  - Each task row gets `pack`: `bytes`, `hunks`, `hunks_covered`, `hunk_coverage`, `func_hit_at_1`, `func_hit_at_3`, `full`, `sig`, `tests`, plus `top` (the first 3 functions in pack order, to make diagnosis easier).
  - The result gets `res["pack"]` with the `budget` and three slices: `all`, `held_out` (> T072) and `post_t089`.
  - `max_text_bytes` is still measured on today's section alone.
- **Tests:** a new `EvidencePack` class in `tests/test_seed.py` with 7 tests:
  - the byte budget, swept from 0 to 6000 with multi-byte characters and a docstring containing triple backticks;
  - named-first order in three forms: a bare name, `Class.method` and `module.func`;
  - the 80-line ladder against `ast.parse`, including a function of exactly 80 lines, a long class's methods still packed whole, and a short class's methods skipped;
  - the conditional test link;
  - off by default (`seed_pack` unset, 0, False, None or "x") and on at 6000, through both `choose()` and a real `BoardTeam` do-task prompt;
  - `replay --pack` on a fixture repo with T001 and T075, via the function and via `main()`.

## How it was checked

Everything ran on the cluster; logs and outputs are in `files/jobs.log` and `files/out/`.

- **Tests (J1b6ace99895c):** `python3 tests/test_seed.py -v` ran 19 tests, all OK. These are the 12 existing tests in `Seed`, `BoardSeed` and `ABSplit`, unchanged, plus the 7 new ones. I did not run the whole `python3 tests/run.py -j 16`; the hub runs it.
- **Acceptance replay (same job):** `replay --pack 6000` over T099's bundle (53bc0b3, the same commit as this worktree's base) with the workspace's board records:

  | Slice | Tasks | Pooled hunk coverage | Mean pack | Max pack | Function hit@1 | Function hit@3 |
  |---|---|---|---|---|---|---|
  | Held out (> T072) | 13 | **0.329** (84/255) | 5,978.7 B | 6,000 B | **8/13** | 12/13 |
  | All | 52 | 0.189 | 5,973.2 B | 6,000 B | 25/52 | 36/52 |

  - The held-out numbers meet T099's acceptance bar (coverage ≥ 0.30, mean pack ≤ 6000 B, hit@1 ≥ 8/13). Coverage also matches T099's own 0.314–0.329.
  - `max_text_bytes` stayed at 1485 (≤ 1500).
  - `post_t089` has n = 0, because no task after T089 is in that history.
- **Byte-identical check (J3d3461772732):** I ran `files/same_text.py` once with the old `seed.py` (a clone of the bundle) and once with the new one:
  - `seed.text(...)` and the `rank()` dict (without `order`) were identical for all 53 landed tasks;
  - the plain `replay()` result was identical.
- **Rendered examples (Jc7d114b55780):** `files/out/example_T084.md` and `example_T088.md` show today's section followed by the pack. T084's pack starts with the named `Node.prepare` body, and `Node` is shown as its signature with `# methods:`.

## Worth knowing

- `choose()` drops `rank()`'s `order` after building the pack, so `rec["seed"]` in `state.json` keeps its current shape and does not grow by hundreds of entries. Replay keeps `order`. This is a small, reversible choice the task text left open.
- Lines are split with a `_lines()` helper that splits only on `\n` (and strips a trailing `\r`), not with `str.splitlines()`. `splitlines()` also splits at form feeds and other separators, which would shift line numbers away from `ast` and `git diff`.
- The fence is one backtick longer than the longest backtick run in the snippet, and never shorter than three. That is `````` ```` `````` whenever the snippet contains ```` ``` ````, as the task specified, and it stays correct if a snippet contains ```` ```` ````.
- The diff parser treats `---`/`+++` as file names only in a file's header. Otherwise a removed line beginning `-- ` would show up as `--- ` and be read as a file name.
- Turning the pack on adds up to the budget (6 KB) per open do task to `state.json` and to the prompt.
