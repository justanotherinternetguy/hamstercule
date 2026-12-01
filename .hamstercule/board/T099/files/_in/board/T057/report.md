## What changed

- `hamstercule/cli.py` `cmd_join`: a key given with HAM_KEY/--key that differs from the token in `.ham-node/node.json` now wins. Join takes the key path (which needs `--name`, as before), says "using the key given with HAM_KEY/--key, not the one saved in .ham-node/node.json", and `node.join` rewrites node.json with the new name and token.
- When join does reuse the saved token, it now prints "reusing the key saved in .ham-node/node.json for NAME (if the hub refuses it, pass a new key with HAM_KEY and --name, or log in again with --new)".
- `tests/test_team.py` `CommandLine.test_from_the_password_to_a_finished_run` gets a few more steps. A third clone (carol) joins with the password. Its agent is revoked with `ham hub revoke`. `ham hub key carol` makes a new key, and join runs again with `HAM_KEY` and `--name`. The test checks the exit code, the message, and that node.json now holds the new token and name. Then it revokes carol again so the rest of the run goes on as before. The test change is outside the declared scope (cli.py), but the task text asks for this test.

## How it was checked

- `ham compute run --heavy -- python3 tests/run.py test_team.CommandLine test_agents` on pve2-cpu: `55 tests in 13s ... OK` (files/test-run.txt).
- The same CommandLine test, run with the old `cli.py` swapped back in, fails with `ham: hub answered 401: {"error": "missing or unknown bearer token"}` (files/test-run-before-fix.txt). The new test therefore catches the bug.
