#!/bin/sh
# T063: the stream tests, then every saved log of the three programs replayed
F=.hamstercule/board/T063/files
python3 tests/run.py -j 16 test_stream > $F/tests.txt 2>&1; echo "tests exit $?" >> $F/tests.txt
for p in claude agy codex; do
  python3 -m hamstercule.stream replay $p $F/samples/$p/*.json > $F/replay-$p.jsonl; echo "replay $p exit $?" >> $F/tests.txt
  python3 -m hamstercule.stream replay $p $F/samples/$p/*.json --calls > $F/trace-$p.jsonl
done

