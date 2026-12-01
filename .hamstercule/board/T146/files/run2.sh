#!/usr/bin/env bash
# T146 follow-up: the AMEND-2 digest after the timing text changed, then test_metrics with it pinned.
set -uo pipefail
F=".hamstercule/board/T146/files"; OUT="$F/out2"; mkdir -p "$OUT"
D=$(python3 -c 'from hamstercule import metrics as m; print(m.AMEND2_DIGEST)'); echo "AMEND2_DIGEST $D" | tee "$OUT/digest.txt"
sed -i "s/\"@@AMEND2@@\"/\"$D\"/" tests/test_metrics.py
python3 tests/run.py -j 8 test_metrics > "$OUT/tests.txt" 2>&1; echo "test_metrics exit: $?"; tail -n 4 "$OUT/tests.txt"
env -u HAM_ROOT PYTHONHASHSEED=0 python3 -m hamstercule -C "$F/ws" metrics > "$OUT/metrics.txt" 2>&1; echo "metrics exit: $?"
grep -E 'A/B amended|frozen \(' "$OUT/metrics.txt" | cut -c1-160
