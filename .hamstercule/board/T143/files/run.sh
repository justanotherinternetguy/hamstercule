#!/usr/bin/env bash
# T143 (loop 4 ab-final test): the T128 blueprint's test, adapted from T120/files/run.sh and T124/files/run.sh.
set -uo pipefail
F=".hamstercule/board/T143/files"
OUT="$F/out"
mkdir -p "$OUT"
ORIG="$PWD"
echo "=== host ==="; hostname; python3 --version; nproc; date -u

TMP="$(mktemp -d -t t143.XXXXXX)"; trap 'rm -rf "$TMP"' EXIT
git clone -q "$F/repo.bundle" "$TMP/repo"
git -C "$TMP/repo" log -1 --format='clone HEAD %H %s'

echo "=== (1) suite ==="
(cd "$TMP/repo" && python3 tests/run.py -j 16) > "$OUT/suite.txt" 2>&1
SUITE_RC=$?
echo "suite exit: $SUITE_RC"; tail -n 5 "$OUT/suite.txt"
(cd "$TMP/repo" && python3 -c 'from hamstercule import metrics; print(metrics.PREREG_DIGEST, metrics.AMEND_DIGEST)') | tee "$OUT/digests.txt"
grep -n 'AMEND_DIGEST, "' "$TMP/repo/tests/test_metrics.py"

echo "=== (2) ham metrics, PYTHONHASHSEED 0 1 2, text and --json ==="
METRICS_RC=0
for s in 0 1 2; do
  (cd "$TMP/repo" && env -u HAM_ROOT PYTHONHASHSEED="$s" python3 -m hamstercule -C "$ORIG/$F/ws" metrics) > "$OUT/metrics.$s.txt" 2> "$OUT/metrics.$s.err" || METRICS_RC=$?
  (cd "$TMP/repo" && env -u HAM_ROOT PYTHONHASHSEED="$s" python3 -m hamstercule -C "$ORIG/$F/ws" metrics --json) > "$OUT/metrics.$s.json" 2>> "$OUT/metrics.$s.err" || METRICS_RC=$?
done
echo "metrics exit: $METRICS_RC"
sha256sum "$OUT"/metrics.?.txt "$OUT"/metrics.?.json | tee "$OUT/sha256sums.txt"
echo "distinct text sums: $(sha256sum "$OUT"/metrics.?.txt | cut -d' ' -f1 | sort -u | wc -l)"
echo "distinct json sums: $(sha256sum "$OUT"/metrics.?.json | cut -d' ' -f1 | sort -u | wc -l)"
echo "'n/as' occurrences (all six outputs): $(cat "$OUT"/metrics.?.txt "$OUT"/metrics.?.json | grep -o 'n/as' | wc -l)"
echo "'masked until final' lines in text: $(grep -c 'masked until final' "$OUT/metrics.0.txt")"
grep -n 'masked until final' "$OUT/metrics.0.txt" | head -20

echo "=== (3) without .git ==="
cp -r "$TMP/repo" "$TMP/nogit"; rm -rf "$TMP/nogit/.git"
(cd "$TMP/nogit" && env -u HAM_ROOT PYTHONHASHSEED=0 python3 -m hamstercule -C "$ORIG/$F/ws" metrics) > "$OUT/metrics.nogit.txt" 2>&1
echo "nogit metrics exit: $?"
grep -E 'A/B pre-registered|A/B amended' "$OUT/metrics.nogit.txt"
echo "with .git:"; grep -E 'A/B pre-registered|A/B amended' "$OUT/metrics.0.txt"
echo "nogit vs git text identical: $(cmp -s "$OUT/metrics.nogit.txt" "$OUT/metrics.0.txt" && echo yes || echo no)"

echo "=== (4) AMEND landing commit ==="
git -C "$TMP/repo" log --format='%h %ct %s' -S'AMEND = {' -- hamstercule/metrics.py
git -C "$TMP/repo" log --format='%h %ct %s' -S'PREREG = {' -- hamstercule/metrics.py

echo "=== (4,5) analyze.py ==="
(cd "$TMP/repo" && PYTHONPATH="$TMP/repo" env -u HAM_ROOT PYTHONHASHSEED=0 python3 "$ORIG/$F/analyze.py" "$ORIG/$F" "$ORIG/$OUT") > "$OUT/analysis.txt" 2>&1
AN_RC=$?
echo "analyze exit: $AN_RC"; tail -n 3 "$OUT/analysis.txt"

echo "=== (5) A/B section of the metrics text (per program) ==="
sed -n '/A\/B pre-registered/,/task | program/p' "$OUT/metrics.0.txt" > "$OUT/ab_section.txt"
wc -l "$OUT/ab_section.txt"

echo "=== summary ==="
echo "suite=$SUITE_RC metrics=$METRICS_RC analyze=$AN_RC"
[ "$SUITE_RC" -eq 0 ] && [ "$METRICS_RC" -eq 0 ] && [ "$AN_RC" -eq 0 ]
