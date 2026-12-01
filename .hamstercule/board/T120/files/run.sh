#!/usr/bin/env bash
set -uo pipefail

F=".hamstercule/board/T120/files"
OUT="$F/out"
mkdir -p "$OUT"

echo "=== Host and environment ==="
hostname
uname -a
python3 --version
nproc

TMP="$(mktemp -d -t t120.XXXXXX)"
trap 'rm -rf "$TMP"' EXIT

echo "=== Cloning repo.bundle (full git history at HEAD) ==="
git clone -q "$F/repo.bundle" "$TMP/repo"
HEAD_SHA="$(git -C "$TMP/repo" rev-parse HEAD)"
echo "Cloned HEAD: $HEAD_SHA"
git -C "$TMP/repo" log --format='%H %h %ai %s' -S'PREREG = {' -- hamstercule/metrics.py

echo "=== (1) Full test suite: python3 tests/run.py -j 16 ==="
(cd "$TMP/repo" && python3 tests/run.py -j 16) > "$OUT/suite.txt" 2>&1
SUITE_RC=$?
echo "suite exit: $SUITE_RC"
tail -n 10 "$OUT/suite.txt"

echo "=== (2) ham metrics with PYTHONHASHSEED=0,1,2 (from cloned repo with .git) ==="
ORIG="$PWD"
METRICS_RC=0
for s in 0 1 2; do
  (cd "$TMP/repo" && env -u HAM_ROOT PYTHONHASHSEED="$s" python3 -m hamstercule -C "$ORIG/$F/ws" metrics) > "$OUT/metrics.$s.txt" || METRICS_RC=$?
  (cd "$TMP/repo" && env -u HAM_ROOT PYTHONHASHSEED="$s" python3 -m hamstercule -C "$ORIG/$F/ws" metrics --json) > "$OUT/metrics.$s.json" || METRICS_RC=$?
done
echo "metrics exit: $METRICS_RC"

echo "=== (2b) Diagnostic: prereg_commit() without .git (unpacked compute dir) ==="
env -u HAM_ROOT python3 -m hamstercule -C "$F/ws" metrics | grep "A/B pre-registered:" || true

echo "=== (3) Replay determinism on saved Claude do logs (T075 corpus fallback) ==="
REPLAY_RC=0
if ls "$F/saved/"*.json >/dev/null 2>&1; then
  PYTHONPATH="$TMP/repo" python3 -m hamstercule.stream replay claude "$F/saved/"*.json > "$OUT/replay.a.jsonl" || REPLAY_RC=$?
  PYTHONPATH="$TMP/repo" python3 -m hamstercule.stream replay claude "$F/saved/"*.json > "$OUT/replay.b.jsonl" || REPLAY_RC=$?
  echo "replay exit: $REPLAY_RC"
else
  echo "no saved logs in $F/saved/"
fi

echo "=== (4) Running check.py ==="
PYTHONPATH="$TMP/repo" python3 "$F/check.py"
CHECK_RC=$?
echo "check.py exit: $CHECK_RC"

echo "=== (5) sha256sum of F/out/* ==="
sha256sum "$OUT"/* > "$TMP/sha256sums.txt"
mv "$TMP/sha256sums.txt" "$OUT/sha256sums.txt"
cat "$OUT/sha256sums.txt"

echo "=== Summary of exit codes ==="
echo "suite=$SUITE_RC metrics=$METRICS_RC replay=$REPLAY_RC check=$CHECK_RC"
if [ "$SUITE_RC" -ne 0 ] || [ "$METRICS_RC" -ne 0 ] || [ "$REPLAY_RC" -ne 0 ] || [ "$CHECK_RC" -ne 0 ]; then
  exit 1
fi
exit 0
