#!/bin/sh
# T121 part 1: the full suite once, then test_node_update five times.
echo "== host $(hostname) python $(python3 --version 2>&1) nproc $(nproc)"
echo "== full suite"; date +%s
python3 tests/run.py -j 16; echo "full suite exit $?"
for i in 1 2 3 4 5; do
  echo "== test_node_update run $i"; date +%s
  python3 tests/run.py -j 4 test_node_update; echo "test_node_update run $i exit $?"
done
