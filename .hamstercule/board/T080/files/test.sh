#!/bin/sh
# T080: loop 2 test of track `measure-v2` (blueprint .hamstercule/board/T073/blueprint.json), one job.
# Run from the worktree root: sh .hamstercule/board/T080/files/test.sh
# Inputs staged in F before the job: raw/{claude,codex,agy}/ (the 61 logs of manifest.json), stream_v1.py
# (`git show a92090f:hamstercule/stream.py`), t051_baseline.json (T051's census), ws/ (a copy of T067's ws).
# Everything the job writes goes to F/out/.
set -u
F=.hamstercule/board/T080/files
O=$F/out
mkdir -p $O
unset HAM_ROOT
echo "== host $(hostname)  python $(python3 -V 2>&1)"
echo "== v2 classifier $(python3 -c 'import hamstercule.stream as s; print(s.CLASSIFIER, s.RULES_DIGEST)')"
echo "== stream.py sha256 $(sha256sum hamstercule/stream.py | cut -c1-16)  metrics.py $(sha256sum hamstercule/metrics.py | cut -c1-16)"

# (1) v1: a92090f's stream.py, as the blueprint writes it
for p in claude codex agy; do python3 $F/stream_v1.py replay $p $F/raw/$p/*.json --calls; done > $O/replay-v1.jsonl
# (2) v2: the landed stream.py, no --root, twice
for p in claude codex agy; do python3 -m hamstercule.stream replay $p $F/raw/$p/*.json --calls; done > $O/replay-v2.jsonl
for p in claude codex agy; do python3 -m hamstercule.stream replay $p $F/raw/$p/*.json --calls; done > $O/replay-v2b.jsonl
echo "== (2) sha256 of the two v2 replays:"
sha256sum $O/replay-v2.jsonl $O/replay-v2b.jsonl | tee $O/replay-v2.sha256
if cmp -s $O/replay-v2.jsonl $O/replay-v2b.jsonl; then echo "   byte-identical: yes"; else echo "   byte-identical: NO"; fi
rm -f $O/replay-v2b.jsonl

# (0), (3), (4)
python3 $F/analyze.py $F

# (5) ham metrics on a copy of T067's workspace with the v2 replay as its frozen baseline. ws.p("measure",
# "baseline.jsonl") is <ws>/.hamstercule/measure/baseline.jsonl (the blueprint writes F/ws/measure/: that folder
# is not where metrics.py looks, so the file goes where it reads).
mkdir -p $F/ws/.hamstercule/measure
cp $O/replay-v2.jsonl $F/ws/.hamstercule/measure/baseline.jsonl
env -u HAM_ROOT python3 -m hamstercule -C $F/ws metrics > $O/metrics.txt 2> $O/metrics.err; echo "== metrics exit $?"
env -u HAM_ROOT python3 -m hamstercule -C $F/ws metrics --json > $O/metrics.json 2>> $O/metrics.err; echo "== metrics --json exit $?"
echo "== ham metrics, Agents block:"
sed -n '/^Agents/,$p' $O/metrics.txt
echo "== metrics stderr:"
cat $O/metrics.err
echo "== done"
