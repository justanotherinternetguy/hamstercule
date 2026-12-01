## What changed

Changed the doctor status message in `hamstercule/cli.py` to concatenate two f-strings, keeping each expression on one line. This preserves the message and removes the Python 3.12 syntax requirement. No other package syntax incompatibilities were found by compiling all package files with Python 3.11.

## How it was checked

Reproduced the original `SyntaxError: unterminated string literal` at cli.py:307 using Python 3.11.18, located by `uv python find 3.11`.

After the change, ran that interpreter with `-m hamstercule --help`: it printed usage and the full command list and exited 0. Ran `-c 'import hamstercule.cli'`: it exited 0 without output. A short local script compiled and imported all 32 package Python files; `__main__` was imported with `--help` and its expected SystemExit(0) caught. The script finished in under two seconds and printed `PASS: all 32 package Python files compile and import (entry point exits 0 with --help).`

Full output is in `files/python311-check.txt`. `git diff --check` passed. No test suite was run and no tests were added.
