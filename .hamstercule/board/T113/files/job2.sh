#!/bin/sh
# T113: today's seed text and plain replay, old code (53bc0b3, the bundle) against the new seed.py.
set -e
IN=.hamstercule/board/T113/files/_in
OUT=.hamstercule/board/T113/files/out
TMP=$(mktemp -d)
mkdir -p $OUT
git -c advice.detachedHead=false clone -q $IN/repo.bundle $TMP/old
git -c advice.detachedHead=false clone -q $IN/repo.bundle $TMP/r
PYTHONPATH=$TMP/old python3 -I -c "import sys; sys.path.insert(0, '$TMP/old'); sys.argv = ['x', '$TMP/r', '$IN/board', '$OUT/same_old.json']; exec(open('.hamstercule/board/T113/files/same_text.py').read())"
python3 -I -c "import sys; sys.path.insert(0, '.'); sys.argv = ['x', '$TMP/r', '$IN/board', '$OUT/same_new.json']; exec(open('.hamstercule/board/T113/files/same_text.py').read())"
python3 - <<PY
import json
o, n = json.load(open("$OUT/same_old.json")), json.load(open("$OUT/same_new.json"))
print("old", o["seed_file"]); print("new", n["seed_file"])
print("tasks", len(o["texts"]), len(n["texts"]))
print("texts identical:", o["texts"] == n["texts"])
print("plain replay identical:", o["replay"] == n["replay"])
PY
rm -rf $TMP
