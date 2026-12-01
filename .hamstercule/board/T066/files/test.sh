#!/bin/sh
# T066: task-seed track test. (1) offline replay, (2) live check from copied workspace data, (3) test_seed.
F=.hamstercule/board/T066/files
mkdir -p $F/out
echo "== host $(hostname) commit $(git rev-parse HEAD 2>/dev/null) python $(python3 --version 2>&1)"
echo "== (1) replay"
python3 -m hamstercule.seed replay --repo $F/_in/repo.bundle --board $F/_in/board --out $F/out/replay.json; echo "replay exit $?"
echo "== (2) live"
python3 $F/live.py $F/_in $F/out/live.json; echo "live exit $?"
echo "== (3) test_seed"
python3 tests/run.py -j 16 test_seed; echo "test_seed exit $?"
