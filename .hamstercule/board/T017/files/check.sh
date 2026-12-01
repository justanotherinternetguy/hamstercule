#!/bin/sh
# T017: the checks run for this change, on the cluster.
set -u
cd "$(dirname "$0")/../../../.." || exit 1
py=python3
$py --version; git --version
echo "== compile"; $py -m py_compile hamstercule/*.py && echo ok
echo "== bin/ham never imports from the working directory"
d=$(mktemp -d); mkdir "$d/hamstercule"
printf 'raise SystemExit("imported the working directory copy")\n' > "$d/hamstercule/__init__.py"
here=$(pwd)
(cd "$d" && "$here/bin/ham" --help >/dev/null && echo "ok: --help from a dir with a broken hamstercule/") || echo FAIL
(cd "$d" && "$here/bin/ham" hub --help | head -2)
(cd "$d" && PYTHONSAFEPATH=1 "$here/bin/ham" --help >/dev/null && echo "ok with PYTHONSAFEPATH=1") || echo FAIL
rm -rf "$d"
echo "== tests touched by the change"
cd tests
for t in test_compute_cluster test_fix_f test_http test_security; do
  echo "-- $t"; $py -m unittest "$t" 2>&1 | tail -4
done
