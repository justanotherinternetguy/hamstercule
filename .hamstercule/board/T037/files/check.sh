#!/bin/sh
set -u
HERE=$(pwd)
HAM="$HERE/bin/ham"
unset HAM_ROOT
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
S=$(mktemp -d)
echo "=== ham launch --no-start (scratch, empty folder)"
"$HAM" launch "$S/fresh" --prompt "A tiny calculator library that adds and multiplies numbers, with tests." --no-start 2>&1 | tail -8
echo "=== ham loop status (launched)"
(cd "$S/fresh" && "$HAM" loop status 2>&1)
echo "=== ham status (launched)"
(cd "$S/fresh" && "$HAM" status 2>&1 | head -5)
echo "=== ham adopt --no-start (scratch project)"
mkdir -p "$S/proj/tests" && cd "$S/proj" && git init -q && printf '# p\n\nA tiny calculator that adds numbers and will one day multiply them.\n' > README.md \
 && printf 'def add(a, b):\n    return a + b\n' > calc.py && git add -A && git commit -qm x
"$HAM" adopt --no-start 2>&1 | tail -5
echo "=== ham loop status (adopted)"
"$HAM" loop status 2>&1
echo "=== ham loop start --tracks 2 --max-loops 1 / stop / status (adopted)"
"$HAM" loop stop 2>&1; "$HAM" loop status 2>&1 | head -3; "$HAM" loop start --tracks 2 --max-loops 1 2>&1; "$HAM" loop status 2>&1 | head -3
cd "$HERE"
echo "=== pyflakes"
python3 -m pyflakes hamstercule/board.py hamstercule/loop.py hamstercule/cli.py hamstercule/adopt.py hamstercule/hub.py hamstercule/httpd.py hamstercule/hubs.py tests/fake_agent.py 2>&1 | head -30 || true
echo "=== full suite"
python3 tests/run.py -j 16 2>&1 | tail -40
