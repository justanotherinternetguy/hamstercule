# T076: the CLASSIFIER=2 shell rules for ssh, control flow, cd, sort -o and uniq IN OUT

## What changed

`hamstercule/stream.py` (CLASSIFIER stays 2; the comment above it names the new rules):

- **ssh / autossh.** `_program` strips the options (the valued set `_SSH`; autossh also takes `-M`). The first operand is the host. The remaining words, joined with spaces, are classified with `shell_kinds(remote, depth+1)`. The result keeps that command's kinds, has no paths, and has the rule `shell.ssh`. With no remote command it is `other`. An unknown inner command stays unknown.
- **for / while / until / if.** New `_keywords(words, opened, names)` removes the keywords at the start of each stage and keeps a stack of the open structures. Keywords in the wrong order (a `done` with no loop, a `fi` before `then`) and a structure that is never closed give `unknown("shell.control-flow")`. The words of `for NAME in WORDS` are not a command, and NAME becomes a loop variable. Conditions and bodies are classified as ordinary stages and merged with `_merge`. A path that contains `$NAME` or `${NAME}` of a loop variable (or of a `read NAME`) is dropped. `read` is now in `_STRUCTURAL`. `case`, `select`, `function`, `{ }` and `coproc` stay unknown through `_CONTROL`. An operator `(`, `)` or `;;` (a subshell group, a `f()` definition, case arms) now makes the whole command `unknown("shell.control-flow")`. Before this change, `(` and `)` were treated only as separators.
- **cd / pushd / popd.** The T075 cd join now also handles `pushd`, and `popd` uses a stack of directories. `cd -`, `cd ~…`, `cd $X`, `pushd +N` and a bare `cd` are unresolved, so later relative paths are dropped. Before this change, `cd ~/x` was treated as known. A `cd` in a multi-stage pipeline does not change the directory, because it runs in a subshell. A `cd` inside a loop or a branch makes the directory unknown from then on. Absolute, `~` and `$` paths are not changed. The join also applies to inline-Python paths: `cd /tmp && python3 - <<EOF open('x','w')` gives the path `/tmp/x`.
- **sort -o / uniq IN OUT.** `sort -o F`, `-oF`, `-ro F`, `--output=F` and `--output F` give `edit [F]` with the rule `shell.sort-o`. The parser knows that `-k`/`-t`/`-S`/`-T` take the rest of their word, so `-to` is no output. `uniq IN OUT` gives `edit [OUT]` with the rule `shell.uniq-out`. `-`, `/dev/null` and the other `_NOWHERE` outputs stay reads.
- `_rules_digest` now also hashes `_FLOW`, `_SSH` and `_keywords`.

`tests/test_stream.py`:
- New test `test_ssh_loops_ifs_cd_and_disguised_writers`: 34 cases covering all the cases the task asks for, plus some edge cases (pushd/popd, `cd -`, `cd ~`, cd in a pipeline or in an `if`, `${f}`, unclosed loop, `done` alone, `echo done fi`, `( … )`, `f() { … }`, `select`). It also checks `project_edit` under root `/r` for the ssh edit, `cd /tmp`, `cd sub` and the `cd /tmp` + inline-Python case.
- The SHELL row `for f in *; do cat $f; done` changes from unknown to read, as rule 2 requires.
- The V1 list has 9 new commands with their v1 labels, taken from a run of the saved v1 classifier (`files/v1_labels.txt`). The new `V2_CHANGED` lists the only label changes from v1: `sort -o out.txt in.txt` and `uniq a b`, read → edit. A comment says that the two `cd` cases keep their label `edit` and change only their paths.
- The v2 pin is now `1ae79961fc0320d9`, with a comment that says this is the final v2 rule set.

## How it was checked

`ham compute run` on pve2-cpu, job J581222d643a2: `python3 tests/run.py test_stream test_metrics test_security test_fix_c` gave 70 tests, OK (`files/run.log`). These are the test files that use the stream module. I did not run the full `python3 tests/run.py -j 16`; the hub runs it. Job J5f316b351436 ran `files/check.py`. It printed the v2 digest and compared the labels of the saved v1 classifier (`stream_v1.py` from T071) with v2 for the new commands (`files/v1_labels.txt`).

## Worth knowing

- `( … )` is now always unknown. Before, a command such as `(cd x && make)` was classified as its parts.
- `while read l; do echo $l; done < f` is `other`, not `read`. The `< f` is on `done`, and `read` is structural.
- For an unknown ssh command, the rule `shell.ssh` hides the inner reason (for example `shell.unrecognised:foo`). This is what the task asks for.
