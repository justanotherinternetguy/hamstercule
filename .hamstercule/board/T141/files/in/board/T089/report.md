# T089: orthogonal 2x2 seed x code-map A/B split

## What changed

- `hamstercule/ws.py`: `DEFAULTS["board"]` gains `seed_files = 5`, `seed_symbols = 3`, `seed_ab = False`,
  `codemap = True`, `codemap_ab = False`. A new `explicit_keys(path)` reads config.toml again and returns
  `{section: set(keys)}`. It returns `{}` for a file it cannot read, and `load_config` is unchanged. `Workspace.__init__`
  stores the result as `self.explicit`, and `Workspace.explicit_key(section, key)` reads it.
- `hamstercule/board.py`: new `_ab_on(ws, st, key)`. It is True when `[board] key` is truthy, and False when
  config.toml set the key itself (an explicit `false` wins; read through `getattr(ws, "explicit_key", ...)`, so stubs
  work). Otherwise it is `loop.live(st)` and both `selfupdate.MARKERS` (`hamstercule/hub.py`, `bin/ham`) exist under
  `ws.root`. In `issue()`, for a do task: `num` comes from the item id. `seed_off` is set when
  `seed_files > 0`, `num & 1` and `_ab_on(seed_ab)`. `codemap_off` is set when `codemap` is on, `(num >> 1) & 1` and
  `_ab_on(codemap_ab)`. The seed is still chosen and kept for an off task, so `seed_scored` scores it. If the seed or
  the arm logic raises, the task is still issued. A do task's `task_open` event now has
  `arms={"seed": seed_enabled and not seed_off, "map": map_enabled and not codemap_off}`. Other kinds emit
  `task_open` as before.
- `hamstercule/instructions.py`: `section(ws, wt=None, with_map=True)` does not build the map when `with_map` is
  False. New `_map_enabled(ws, wt, tid=None)` is False when `[board] codemap` is false, or when the materialised
  `board/state.json` has `tasks[tid or Path(wt).name].codemap_off` set. It checks with `isinstance`/`hasattr`, and any
  error gives True. `write(wt, ws, tid=None)` passes the result to `section`. `node.py` is unchanged. It already
  materialises the hub's state into `wt/.hamstercule` and calls `instructions.write(wt, ws)` on `wt/<task id>`.
- `hamstercule/templates/config.toml`: the five keys are documented, commented out, under `[board]`, before
  `# [board.checks]`.
- `tests/test_seed.py`: a new class `ABSplit` (placed after `BoardSeed`; `Seed` is not touched) with three tests:
  - (a) T001–T004 with both splits on fall in the cells (seed, map) = (off,on), (on,off), (off,off), (on,on). Each
    has a seed, its `task_open` has the matching `arms`, and `metrics.arms_of` reads them back as on/off.
  - (b) `instructions.write` on a worktree whose `.hamstercule/board/state.json` marks the task `codemap_off`
    writes the trusted entry but no `## Code map`. Without the flag, it writes the map.
  - (c) `_ab_on` is True with a live loop and both markers. It is False without the markers, without a loop, with
    a done loop, or when `explicit_key` says the key was set. It is True anywhere when the config sets it true. A
    real `Workspace` with `codemap_ab = false` in config.toml reports that key as explicit, and `seed_ab` as not.

## How it was checked

- `ham compute run` (job J32f4cc2ba959, pve2-cpu): `tests/test_seed.py -v` ran 12 tests, all OK, among them
  `test_the_odd_half_has_a_seed_but_is_not_shown_it` unchanged. `test_fix_f.py` (template keys match `DEFAULTS`),
  `test_codemap.py` and `test_metrics.py` were OK as well. The job printed only four "Ran … OK" lines for five
  modules, so one of the last four modules has no summary line from that job. The full run below covers it.
- `ham compute run -- python3 tests/run.py -j 16` (job J6b5483c39a52, pve2-cpu): 493 tests, OK. The log is in
  `files/tests.log`.

## Worth knowing

- On this run, both splits switch on only when the hub's board has a live R&D loop (`st["loop"]` started, not
  done or stopped) and the hub's root has `hamstercule/hub.py` and `bin/ham`. A project without those files gets no
  `seed_off`/`codemap_off` unless its config.toml sets `seed_ab`/`codemap_ab = true`. Its do tasks still get `arms`
  (both true when seeds and the map are on).
- Map-off has an effect only on nodes whose `instructions.py` includes this change. Worker nodes do not
  auto-update (K047). Until they restart, `task_open.arms` says map off but an old node still writes the map.
  When you read the first `ham metrics` A/B numbers, check which node commits ran the tasks.
