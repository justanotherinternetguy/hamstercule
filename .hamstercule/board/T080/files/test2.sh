#!/bin/sh
# T080 job 2: the hand audit against the key, and why the two v2 replays of job 1 were not byte-identical.
set -u
F=.hamstercule/board/T080/files
O=$F/out2
mkdir -p $O
unset HAM_ROOT
echo "== host $(hostname)  python $(python3 -V 2>&1)"
for i in 1 2; do
  for p in claude codex agy; do python3 -m hamstercule.stream replay $p $F/raw/$p/*.json --calls; done > $O/v2-$i.jsonl
  for p in claude codex agy; do python3 $F/stream_v1.py replay $p $F/raw/$p/*.json --calls; done > $O/v1-$i.jsonl
done
for p in claude codex agy; do PYTHONHASHSEED=0 python3 -m hamstercule.stream replay $p $F/raw/$p/*.json --calls; done > $O/v2-seed0.jsonl
echo "== sha256"
sha256sum $O/*.jsonl $F/out/replay-v2.jsonl
echo "== differing keys"
python3 $F/repro.py $O/v2-1.jsonl $O/v2-2.jsonl
python3 $F/repro.py $O/v1-1.jsonl $O/v1-2.jsonl
python3 $F/repro.py $F/out/replay-v2.jsonl $O/v2-1.jsonl
python3 $F/repro.py $O/v2-1.jsonl $O/v2-seed0.jsonl
rm -f $O/*.jsonl
echo "== (4) hand audit against the key"
python3 $F/audit.py $F
echo "== done"
