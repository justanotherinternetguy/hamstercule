#!/bin/sh
# T017: the touched tests, on this change merged onto ham/main (b1d05ca), unpacked from merged.tar.
here=$(cd "$(dirname "$0")" && pwd)
d=$(mktemp -d); tar -xf "$here/merged.tar" -C "$d"; cd "$d" && git init -q && git add -A >/dev/null 2>&1
python3 -m py_compile hamstercule/*.py && echo "compile ok"
cd tests
for t in test_compute_cluster test_fix_f test_http test_security test_agents; do
  echo "-- $t"; python3 -m unittest "$t" 2>&1 | grep -v "^ok$" | tail -15
done
