# T060: the seed in every do task's prompt, with an A/B switch, scored on landing

## What changed

- `hamstercule/board.py` `issue`: for `kind == "do"` only, `rec["seed"] = seed.choose(ws, st, title, body, seed_files, seed_symbols)`, read from `[board]` with defaults 5 / 3 / `seed_ab = False` (ws.py untouched). `seed_files = 0` gives `{}` (no section). With `seed_ab` and an odd item number, `rec["seed_off"] = True`; the seed is still computed. Any exception is swallowed (`rec["seed"] = {}`), so issuing never stops.
- `board.prompt` and the MCP prompt function pass `seed=rec.get("seed") if worker and not rec.get("seed_off") else None` to `render.closing`; they only render the stored record and never call `seed.choose`.
- `render.closing(..., seed=None)`: `seed.text(seed)` goes after the Must block and before the lessons.
- Hand-in of a do attempt keeps `item["seeded"] = {"files", "off"}` (it is cleared when there is no seed). On landing (the `completed` branch, not `already`), the new `board.seed_scored` pops it and diffs `landed^1..landed` with `--name-status`. It drops added files, `.hamstercule/` and `compute-out/`, then logs `ws.event("seed_scored", task, files, changed[:20], recall5, hit, off)`. `recall5` is None when nothing was changed. Everything inside it is wrapped in try/except, so a failure never stops the landing.
- `prompts/` left as they are.
- `tests/test_seed.py` has a new `BoardSeed` class with 3 tests: the section's position and that it contains `calc.py`, then the `seed_scored` event after landing (hit true, recall5 1.0); `seed_files = 0` gives no section; with `seed_ab` an odd task's prompt has no section but its record has a seed with `calc.py`.

## How it was checked

All run on the cluster through `ham compute run`, and all passed:
- `python3 -m unittest tests.test_seed tests.test_handoffs tests.test_prompts tests.test_mcp` ran 27 tests, OK.
- `python3 -m unittest tests.test_board tests.test_board_more` ran 59 tests, OK.

I did not run the full `tests/run.py` myself; the hub runs it.
