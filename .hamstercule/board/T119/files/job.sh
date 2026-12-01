#!/bin/sh
# 1. The whole suite, as the `tests` check runs it (this cluster has no bubblewrap).
echo "=== full suite, no bwrap ==="; which bwrap || echo "no bwrap on PATH"
python3 tests/run.py -j 16 2>&1 | tail -25
# 2. With bubblewrap from Debian's package, unpacked for this user only.
d=$(mktemp -d); (cd "$d" && apt-get download -q bubblewrap >/dev/null 2>&1 && dpkg -x bubblewrap_*.deb x)
export PATH="$d/x/usr/bin:$PATH"
echo "=== with bwrap: $(which bwrap) ==="
python3 .hamstercule/board/T119/files/smoke.py .
python3 tests/run.py -j 8 test_agents test_join_summary test_join_choice test_fix_f test_stream 2>&1 | tail -8
# The one-machine runs of test_team with their agents in the sandbox (no --no-sandbox): real agents run `ham` there.
sed 's/, "--no-sandbox"//' tests/test_team.py > tests/test_team_boxed.py
python3 tests/run.py -j 3 test_team_boxed.OneMachine 2>&1 | tail -40
rm -f tests/test_team_boxed.py
