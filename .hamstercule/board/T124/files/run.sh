#!/usr/bin/env bash
# T124: clone repo.bundle (1667ea0), print ham metrics on the staged workspace, then analyze.py.
set -uo pipefail
F=".hamstercule/board/T124/files"
mkdir -p "$F/out"
TMP="$(mktemp -d -t t124.XXXXXX)"; trap 'rm -rf "$TMP"' EXIT
git clone -q "$F/repo.bundle" "$TMP/repo"; git -C "$TMP/repo" log -1 --format='%H %s'
ORIG="$PWD"
(cd "$TMP/repo" && env -u HAM_ROOT PYTHONHASHSEED=0 python3 -m hamstercule -C "$ORIG/$F/ws" metrics) > "$F/out/metrics.txt" 2>&1; echo "metrics rc=$?"
(cd "$TMP/repo" && PYTHONPATH="$TMP/repo" python3 "$ORIG/$F/analyze.py" "$ORIG/$F") 2>&1 | tee "$F/out/analysis.txt"
echo "analyze rc=${PIPESTATUS[0]}"
echo "--- without .git:"; cp -r "$TMP/repo" "$TMP/nogit"; rm -rf "$TMP/nogit/.git"; (cd "$TMP/nogit" && env -u HAM_ROOT python3 -m hamstercule -C "$ORIG/$F/ws" metrics 2>&1 | grep "A/B pre-registered") || true
