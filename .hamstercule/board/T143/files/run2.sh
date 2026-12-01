#!/usr/bin/env bash
set -uo pipefail
F=".hamstercule/board/T143/files"; ORIG="$PWD"
TMP="$(mktemp -d -t t143b.XXXXXX)"; trap 'rm -rf "$TMP"' EXIT
git clone -q "$F/repo.bundle" "$TMP/repo"; git -C "$TMP/repo" log -1 --format='clone HEAD %H'
(cd "$TMP/repo" && PYTHONPATH="$TMP/repo" env -u HAM_ROOT PYTHONHASHSEED=0 python3 "$ORIG/$F/frozen17.py" "$ORIG/$F" "$ORIG/$F/out") 2>&1 | tee "$F/out/frozen17.txt"
