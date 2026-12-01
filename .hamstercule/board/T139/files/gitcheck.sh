#!/bin/sh
# Rebuild a git clone from the bundle, apply the change, run test_metrics there so test (b) runs against git.
set -e
D=$(mktemp -d)
B=$(find "$PWD" -name repo.bundle -path '*T139*' | head -1)
P=$(dirname "$B")/change.patch
git clone -q "$B" "$D/r"
cd "$D/r"
git apply "$P"
python3 -m unittest -v tests.test_metrics 2>&1 | grep -E "landing|^Ran|^OK|FAIL|Error" 
python3 -c "from hamstercule import metrics as m; print(m.prereg_commit(), m.amend_commit())"
