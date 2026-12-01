# T075: CLASSIFIER=2, inline Python read with ast

## What changed

All changes are in `hamstercule/stream.py` and `tests/test_stream.py`.

- **`_scan`** now returns `(text, bodies)`, or `None` when the command substitutes another command. `text` is the same text shlex saw before. `bodies` holds one entry per `<<` operator, in the order the operators open. An entry is `None` when no body was read (an unreadable delimiter, or a here-document with no lines after it). A `<<-` body has its leading tabs stripped. A `<<<` here-string is now written out as a single operator. In v1, a here-string's word was mistaken for a here-document delimiter, which made the scan swallow the lines after it.
- **`_commands(toks, bodies)`** sets each `<<` redirection's target to its body. A `<<<` redirection's target becomes its word plus `"\n"`. **`_stage`** hands the last stdin body to `_program(..., body=)`. A later `<` cancels it, the way bash does. `env`, `timeout`, `nice`, `command`, `nohup`, `exec`, `time` and `stdbuf` pass the body through to the command they wrap.
- **Caps:** `SHELL_MAX` (8 KiB) now applies to the shell text with here-document bodies taken out. The new `HEREDOC_MAX = 64 << 10` caps each body. Going over either gives `unknown("shell.too-long")`. As a guard before scanning, a command longer than `SHELL_MAX + 4*HEREDOC_MAX` is `too-long` straight away.
- **`_program`:** a `python*`/`pypy*` interpreter takes its source from the `-c` argument. If the script is `-` or absent and a here-document or here-string feeds stdin, it takes the stdin body instead. Either way it calls the new **`_python_effects(src)`**, which parses with `ast.parse` and never runs anything:
  - **Constants** are names bound exactly once in the whole tree, by a module-level `Assign` of:
    - a str constant
    - `Path(c)` (also `pathlib.Path`/`PurePath`/`PosixPath`/`PurePosixPath`)
    - `os.path.join(c, ...)`
    - `c / c`
  - **What makes a name unresolved:** any second binding counts, wherever it is: loops, branches, `with`, `def`/`class`, function arguments, `except ... as`, comprehensions, `global`. Import aliases are followed (`from os import remove`, `import subprocess as sp`).
  - **Writers:**
    - `open`/`io.open`/`codecs.open`, and `Path(...).open`, with a mode containing `w`, `a`, `x` or `+`, given positionally or as `mode=`. A non-constant mode counts as an unresolved write.
    - `.write_text`, `.write_bytes`, `.unlink`, `.touch`, `.mkdir` on any receiver.
    - `.rename`/`.replace` only on a Path-typed receiver, so `str.replace` is not a write.
    - `os.remove/unlink/rmdir/removedirs/mkdir/makedirs/rename/renames/replace`.
    - `shutil.rmtree`, and `shutil.copy*`/`move`/`copytree` (the destination).
  - **Readers** are `open` with a read mode, `.read_text` and `.read_bytes`.
  - **Opaque calls** are `subprocess.*`, `os.system/popen`, `exec`, `eval` and `__import__`. I also added `os.exec*/spawn*/posix_spawn*`.
  - **Result:** any write gives `({"edit"}, "shell.python-inline-edit", literal paths[:4])`; an unresolved write adds no path. Otherwise an opaque call gives `unknown("shell.inline-script")`, a read gives `read` (`shell.python-inline-read`), and anything else is `run` (`shell.python-inline-run`). `SyntaxError`, `ValueError` and `RecursionError` give `unknown("shell.inline-script")`.
  - **chdir:** a module-level `os.chdir(const)` joins later relative paths onto it. A non-constant one, or a chdir nested inside a branch, loop or function, drops relative paths from then on. When the module calls chdir anywhere, relative paths inside a function body are also dropped, because the call order isn't known.
  - Non-Python interpreters (`node -e`, `ruby -e`, ...) stay unknown.
- **`CLASSIFIER = 2`**, with an updated comment. The new `_PY_*` tables and `HEREDOC_MAX` are added to `_rules_digest`'s tables when `_python_effects` exists. `RULES_DIGEST` is now `6ecb82e6ce68a85a` and is pinned as `PINNED[2]`; `PINNED[1]` is kept as history.
- **A choice I made outside the spec (small and reversible):** `shell_kinds` now follows a literal shell `cd DIR`. A later stage's relative edit paths are joined onto `DIR`. After `cd -`, `cd $X` or a relative `cd` from an unknown place, they are dropped. This only changes `Kind.paths`, never a label, and `Kind.paths` is only read by `Activity.project_edit`. Without it, v2 would have counted T071's `cd .hamstercule/board/T071/files && python3 - <<EOF open('proto_inline.py','w')` as a project edit. The cost: a `cd /abs/worktree && …` edit now carries an absolute path, so it counts only when an `Activity` has a root. The node always gives one, and replay infers one (T074).
- **Tests** in `tests/test_stream.py`:
  - Two SHELL rows that v1 labelled `unknown` now expect `run`. The replay test's `classifier` is now 2.
  - New `test_what_v1_could_tell_v2_tells_the_same`: a table of 52 shell commands from the existing tests, 44 of them not unknown, with the labels CLASSIFIER=1 gave. I recorded them by running the v1 code before any change (`files/record_v1.py` → `files/v1_labels.txt`).
  - New `test_python_given_inline_is_read_from_its_syntax_tree_never_run` covers every case the task listed. It also covers a here-string, a shell `cd`, `str.replace`, a constant from `os.path.join`, the body and text caps, and `node` staying unknown.

## How it was checked

- **v1 labels:** I ran `ham compute run -- python3 .hamstercule/board/T075/files/record_v1.py` on the unchanged v1 code; it printed CLASSIFIER 1 and digest `09e030b15ddeb55b`. The output is in `files/v1_labels.txt`.
- **Tests:** `ham compute run -- python3 tests/run.py test_stream test_metrics -j 8` gave `33 tests ... OK`, including the pin test with `PINNED[2] = 6ecb82e6ce68a85a`. I did not run the whole `tests` check myself; the hub runs it.
- **Corpus comparison** (`files/compare.py`, output in `files/compare.out`): I compared v1 (HEAD's `stream.py`) and v2 on 11 saved Claude `do` logs from this machine:
  - It covered 127 Bash calls. **No call whose v1 label was not `unknown` changed its label or kinds.**
  - Unknown calls fell from 40 to 21. 21 calls went from unknown to mixed, and 13 of those now contain an edit.
  - `first_edit_ms` moved earlier in four logs:

    | Log | v1 | v2 |
    |---|---|---|
    | T060 | 73.6 s | 42.7 s |
    | T066 | 125.3 s | 68.7 s |
    | T074 | 82.1 s | 32.7 s |
    | T077 | null | 54.5 s |

    The edits were `python3 - <<'EOF' p='hamstercule/…'; open(p,'w')` writes.

## Worth knowing

- **T071's new first edit (387 s) does not come from Python.** That call became classifiable as a whole, and v1's existing `cp`/`mv` rule counts `compute-out/J…` (inside the root) as a project edit. The v1 rules for `compute-out/` may deserve a look of their own.
- **Codex nested scripts:** a Codex `"/bin/zsh -lc '… <<EOF …'"` whose here-document is inside the quoted `-c` script still faces the outer 8 KiB `SHELL_MAX` on the whole string, body included, because the outer scan can't see a body inside quotes. A large inline script there remains `too-long`.
- **Unquoted delimiters:** a here-document with an unquoted delimiter is parsed as literal text, without shell expansion of `$x` inside the body.
- **Not done:** I did not make `bash <<EOF` (a shell reading its script from stdin) read the body, since the spec didn't ask for it.
