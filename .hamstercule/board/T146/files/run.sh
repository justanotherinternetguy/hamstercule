#!/usr/bin/env bash
# T146: AMEND-2 checks. test_metrics with and without .git, ham metrics on T143's snapshot (PYTHONHASHSEED 0 1 2,
# text and --json, with and without .git), and check.py against T143's strict n=17 freeze.
set -uo pipefail
F=".hamstercule/board/T146/files"
OUT="$F/out"
mkdir -p "$OUT"
ORIG="$PWD"
echo "=== host ==="; hostname; python3 --version; date -u
TMP="$(mktemp -d -t t146.XXXXXX)"; trap 'rm -rf "$TMP"' EXIT
git clone -q "$F/in/repo.bundle" "$TMP/repo"
cp hamstercule/metrics.py "$TMP/repo/hamstercule/metrics.py"
cp tests/test_metrics.py "$TMP/repo/tests/test_metrics.py"
git -C "$TMP/repo" log -1 --format='clone HEAD %h %s'

echo "=== digests ==="
python3 -c 'from hamstercule import metrics as m; print(m.PREREG_DIGEST, m.AMEND_DIGEST, m.AMEND2_DIGEST)' | tee "$OUT/digests.txt"

echo "=== test_metrics without .git (this copy) ==="
python3 tests/run.py -j 8 test_metrics > "$OUT/tests.nogit.txt" 2>&1; T1=$?
tail -n 25 "$OUT/tests.nogit.txt"
echo "=== test_metrics with .git (clone) ==="
(cd "$TMP/repo" && python3 tests/run.py -j 8 test_metrics) > "$OUT/tests.git.txt" 2>&1; T2=$?
tail -n 25 "$OUT/tests.git.txt"

echo "=== ham metrics, PYTHONHASHSEED 0 1 2 (with .git) ==="
M=0
for s in 0 1 2; do
  (cd "$TMP/repo" && env -u HAM_ROOT PYTHONHASHSEED="$s" python3 -m hamstercule -C "$ORIG/$F/ws" metrics) > "$OUT/metrics.$s.txt" 2> "$OUT/metrics.$s.err" || M=$?
  (cd "$TMP/repo" && env -u HAM_ROOT PYTHONHASHSEED="$s" python3 -m hamstercule -C "$ORIG/$F/ws" metrics --json) > "$OUT/metrics.$s.json" 2>> "$OUT/metrics.$s.err" || M=$?
done
env -u HAM_ROOT PYTHONHASHSEED=0 python3 -m hamstercule -C "$F/ws" metrics > "$OUT/metrics.nogit.txt" 2>> "$OUT/metrics.nogit.err" || M=$?
env -u HAM_ROOT PYTHONHASHSEED=0 python3 -m hamstercule -C "$F/ws" metrics --json > "$OUT/metrics.nogit.json" 2>> "$OUT/metrics.nogit.err" || M=$?
echo "metrics exit: $M"
sha256sum "$OUT"/metrics.*.txt "$OUT"/metrics.*.json | tee "$OUT/sha256sums.txt"
echo "distinct text sums (3 seeds + nogit): $(sha256sum "$OUT"/metrics.*.txt | cut -d' ' -f1 | sort -u | wc -l)"
echo "distinct json sums (3 seeds + nogit): $(sha256sum "$OUT"/metrics.*.json | cut -d' ' -f1 | sort -u | wc -l)"
echo "stderr bytes: $(cat "$OUT"/metrics.*.err | wc -c)"
grep -E 'A/B pre-registered|A/B amended' "$OUT/metrics.0.txt" | cut -c1-140
grep -E 'status: |frozen \(|excluded: |verdict \(first edit\)|sample ratio' "$OUT/metrics.0.txt" | cut -c1-260
sed -n '/A\/B pre-registered/,/task | program/p' "$OUT/metrics.0.txt" > "$OUT/ab_section.txt"

echo "=== check.py ==="
(cd "$TMP/repo" && PYTHONPATH="$TMP/repo" env -u HAM_ROOT PYTHONHASHSEED=0 python3 "$ORIG/$F/check.py" "$ORIG/$F" "$ORIG/$OUT") 2>&1 | tee "$OUT/check.txt"; C=${PIPESTATUS[0]}
echo "=== summary ==="
echo "tests_nogit=$T1 tests_git=$T2 metrics=$M check=$C"
