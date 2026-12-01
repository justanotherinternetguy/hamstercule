# T074: stream replay infers each log's root, reports root, root_source and rules_digest

## What changed
All in `hamstercule/stream.py` (node.py untouched):
- `RULES_DIGEST` (module constant, defined after `shell_kinds`): the first 16 hex characters of a sha256 over `json.dumps` (sort_keys, sets sorted) of the listed classifier tables plus the `inspect.getsource` of `_classify`, `_scan`, `_commands`, `_program`, `_stage`, `_merge`, `shell_kinds` and `_python_effects` if it exists (`''` when there is no source). Current value: `09e030b15ddeb55b`.
- `Stream.on_claude`: when a `system/init` event has an absolute string `cwd` and `activity.root is None`, it sets `activity.root` and `self.root`. Live runs already have a root, so they are unchanged.
- `replay(program, logs, calls=False, out=sys.stdout, root=None)` and `--root DIR`. The root comes from, in order: `arg`; `init` (a pre-scan finds a Claude init event with an absolute cwd, which the Stream then applies); `path` (the longest match of T067's regex `(/[^"\s\\]*?/\.ham-node/wt/T\d+\.\w+(?:\.\d+)?)` in the log text, set on `Activity(root=...)` and `Stream(root=...)` before feeding); otherwise `none`, which keeps today's behaviour. Each JSON line now carries `root`, `root_source` and `rules_digest`.

Tests in `tests/test_stream.py` (Measure):
- `test_replay_finds_each_logs_root_from_claudes_init_or_a_worktree_path` covers (a) to (c). With no root given, the init log has `root_source` "init" and the same non-null `first_edit_ms` as with `root=` (`arg`). A log with an init event that has no cwd gives "path". A log with neither gives "none".
- `test_the_classifiers_rules_are_pinned` covers (d): `PINNED = {1: "09e030b15ddeb55b"}`. Its failure message says to bump CLASSIFIER and add a pin.

## How it was checked
Through `ham compute run` on pve2-cpu, all of `tests/test_stream.py` ran: 28 tests, OK. The CLI was also run on a one-line init log, once with `--root /r` (gave `root_source` "arg") and once without (gave "init" and root `/x/.ham-node/wt/T9.do`). Output is in `files/check.log`. The full `python3 tests/run.py -j 16` was not run here; the hub runs it.

## Worth knowing
- When a root is set, `--calls` trace lines show paths relative to the root (brief() already did this when given a root). For "init", this starts only after the init event.
- The digest uses the source text of the functions, so a change to a comment or whitespace inside them also changes it.
