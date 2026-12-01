## What changed

Only files under `tests/` changed. No hamstercule code changed.

- **c160054 changed the behaviour on purpose, so I changed the tests, not the code.** The commit message and the
  tests it edited (test_board StandingAgent, test_compute_cluster) describe the new rule: a busy node takes a
  second task only when no idle agent is around.
  - `test_team.Shared.test_one_owner_cannot_corner_the_tasks`: the clock now moves past `team.spread_seconds`
    before alice asks, so bob being idle no longer holds her to one task. The `max_leases` cap (4, then 4, then 6)
    is checked as before.
  - `test_team.Shared.test_a_round_and_the_board_share_one_table_and_one_way_of_working`: bob asks first and gets
    one review, `R001.survey.L001`. The rest is left to alice, who is idle. Her one request then gets work of
    both kinds: `R001.survey.L002` and `T001.do`.
- `test_provenance...fenced_with_who_wrote_them_and_their_trust` had two causes:
  - f9903d5 shortened the board prompt on purpose and dropped the "`confirmed` were checked by a person"
    sentence. The test now asserts the sentence that took its place: "an entry marked `provisional` is a claim to
    check first".
  - `ham read` from the hub's directory obeyed an inherited `HAM_ROOT`, so it read the live run, not the test's
    run. Agents the node starts always have `HAM_ROOT` set. The test's `ham()` now removes it from the
    environment.
- `tests/run.py` removes `HAM_ROOT` from each test process for the same reason. Under an agent, 4 command-line
  tests failed without this (test_team CommandLine and ServedCode, `test_board...from_the_command_line`,
  `test_rounds.Flow.test_cli`).
- `test_fix_e...reverts_nothing`: the test's own `git commit-tree` now gets the hub's identity
  (`gitio.IDENT`), so it works on a machine with no global `user.email`.
- `test_board...fails_the_check_goes_back_and_never_lands`: on pve1-cpu the result was
  `{'ok': False, 'exit': 143, 'tail': 'Terminated'}`. The test team runs checks inside the wrap `sh -c {cmd}`.
  Dash on those machines does not exec that inner `sh -c`, so `kill -TERM $$` killed only the inner shell, and
  the outer one exited 143. On my machine, `/bin/sh` is bash, which execs it, so the test passed here. The
  check is now `kill -TERM 0`, which signals the check's whole process group, as a stopping service does. It
  still asserts `(None, True)`.
- `test_board...serving_hub_answers_without_touching_git...`: this test was not on the list. It failed once at
  `-j 16` on pve2-cpu (30 git calls, limit 25), because the limit also counted the publisher thread. One
  publish is about 9 git calls, and a slow burst fits three publishes. The test now records which thread makes
  each git call. It asserts that the 60 requests make no git calls at all (stricter than before). It also
  asserts that the number of publishes is at most `burst / publish_seconds + 2`.

## How it was checked

- The five named tests: `python3 tests/run.py -j 5 <the five>` with `GIT_CONFIG_GLOBAL=/dev/null` printed OK
  locally. On pve1-cpu (24 cores, no global git email, dash) it also printed OK: `files/five-tests-pve1-cpu.log`.
  Before the fix, the same pve1-cpu job reproduced both hub-only failures.
- The full suite: `GIT_CONFIG_GLOBAL=/dev/null python3 tests/run.py -j 16` printed "422 tests ... OK".
  - Locally, with `HAM_ROOT` set: `files/suite-local.log`.
  - On pve2-cpu (20 cores, no global git email, dash), through `ham compute run --heavy`:
    `files/suite-pve2-cpu.log`.
- The serving-hub test ran 48 times, 16 at once, and printed OK 48 times.

## Worth knowing

- The scripts in `files/` (`suite.sh`, `hub-tests.sh`) run the suite or the five tests on a cluster machine with
  `ham compute run`.
- For a check on these machines, `/bin/sh` is dash. A test that depends on `sh -c` exec-ing its last command
  passes on Arch (bash) and fails there.
