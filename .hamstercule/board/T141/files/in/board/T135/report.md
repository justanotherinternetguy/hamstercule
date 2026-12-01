# T135: AMEND record and the interim A/B mask in ham metrics

## What changed

hamstercule/metrics.py:
- `AMEND` comes right after `PREREG_DIGEST`. It has the eleven keys and the exact texts from the task, and `exposures` is a list of the five strings. `AMEND_DIGEST` is computed the same way as PREREG's and is **74bdf4b7a253**. `PREREG` is not changed: its digest is still fa555fc75447. A module constant `MASKED = "masked until final (AMEND 74bdf4b7a253)"` holds the mask text.
- `amend_commit()` works like `prereg_commit()`, with `lru_cache(maxsize=1)` and `git log --format=%h -S'AMEND = {' -- metrics.py`. It returns the oldest sha, or `unknown`.
- `mask(a)` makes a `copy.deepcopy` of the `agents()` dict. It sets `masked` on every block in `ab[prog][v]` (True when `status != "final"`) and on every block in `ab_pooled[v]` (always True). In a masked block, each effect that has a `ratio` key becomes `{'why': MASKED, 'n_on', 'n_off'}`. Effects that say `n too small` stay as they are. Every verdict becomes `MASKED`. Cells, SRM, balance, summary and guardrail do not change.
- `compute()` calls `out["agents"] = mask(out["agents"])` as its last step on the agents block, after `baseline()` has read the unmasked blocks. This means `ham metrics` and `ham metrics --json` both show the masked view. `agents()` still returns every number.
- `agent_lines`:
  - A new line under the PREREG line: `  A/B amended: AMEND <digest> (landed in <amend_commit()>); final_at: <AMEND['final_at']>`.
  - A per-program block's status line now reads `status: <final|interim> (n=N; AMEND <digest>: final at n>=16 with >=3 in every cell, or when the loop-4 ab-final test task opens; one look)`.
  - A pooled block (`label == "exploratory"`) prints `status: exploratory (n=N; unmasked when the A/B window ends)`. It never prints `final`.
- `window_end` and `sensitivity` are only stored as text. They are not implemented, as the task asked.

tests/test_metrics.py:
- New `test_amend_digest_is_pinned`. It pins `AMEND_DIGEST == "74bdf4b7a253"`, and its comment says the value may not change once landed. It also checks that `PREREG_DIGEST` is still fa555fc75447 and that `amend_commit()` returns a non-empty string.
- New `test_frozen_fixture_estimator_and_final_blocks_unmasked`. It builds the 20-unit fixture inline and checks the `ab_block` output exactly:
  - status `final`
  - seed: ratio 0.7, ci [0.6208, 0.7892], p 0.0004, verdict `success`
  - map: ratio 1.1, ci [0.9188, 1.3169], p 0.3818, verdict `not shown`

  Every number matched T124's values on the first run, so no expectation was changed. The test then puts the block into an `agents()`-shaped dict and checks that `mask()` keeps its effects and verdicts, sets `masked: False`, and leaves the input dict unchanged.
- `test_effects_need_five_a_side_and_the_p_value_is_fixed` (ev_for(5), interim): the assertion `seed first_edit_ms: ratio ` is replaced by masked assertions:
  - the effect line is masked, with on n=5 and off n=5
  - the verdict line is masked
  - the `A/B amended` line is printed
  - the pooled block prints `status: exploratory (n=10; ...)`
  - no `status: final` and no `: ratio ` appear anywhere in the text
  - the `--json` dict has no `ratio` key at any depth in `ab` or `ab_pooled`, and both blocks have `masked: True`
  - `agents()` itself still gives a seed ratio between 0.45 and 0.55
- `test_status_verdict_and_all_new_lines`: the status-line assertion now uses the new wording.

## How it was checked

- `ham compute run -- python3 tests/run.py -j 16` gave **558 tests OK** (log: `files/tests.log`).
- An earlier job printed `AMEND_DIGEST 74bdf4b7a253` and `PREREG_DIGEST fa555fc75447`, and ran test_metrics with a placeholder pin. Only the pin test failed, and the frozen-fixture test passed on that run.

## Worth knowing

- The test checks `: ratio ` and not the bare string `ratio ` that the task wrote. The `sample ratio (...)` SRM line and the `(untrusted: sample ratio mismatch)` verdict suffix contain `ratio ` legitimately, and the mask must keep them. `: ratio ` matches only the effect lines.
- In the same test, one more old assertion had to change. `assertIn("(model-based: the arms follow task-number bits)", out)` describes the pre-amendment output, because only an unmasked effect line prints that text. It is now `assertNotIn`, for the same reason the task gave for the `ratio` assertion. No other assertion was changed.
- The masked verdict replaces the whole verdict string, including any `(untrusted: sample ratio mismatch)` suffix. The SRM line still prints ` SRM: do not read the effects`, so that warning is still shown.
- `amend_commit()` returns `unknown` until the AMEND commit lands. After that, it returns the sha of the landing commit.
- The pooled block stays masked at all times for now. It can be unmasked only when `window_end` is implemented in a later build.
