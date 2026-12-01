#!/bin/sh
# T067: loop 1 test of track `measure` (blueprint .hamstercule/board/T056/blueprint.json), one job.
# Run from the worktree root: sh .hamstercule/board/T067/files/test.sh
set -u
F=.hamstercule/board/T067/files
unset HAM_ROOT
echo "== host $(hostname)  commit $(git rev-parse HEAD 2>/dev/null || echo n/a)  python $(python3 -V 2>&1)"
echo "== classifier version: $(python3 -c 'import hamstercule.stream as s; print(s.CLASSIFIER)')"

# (A) the blueprint's replay command, as written
for p in claude codex agy; do python3 -m hamstercule.stream replay $p $F/raw/$p/*.json --calls; done > $F/replay.jsonl
echo "== replay lines: $(wc -l < $F/replay.jsonl)"

# (A, B, C-proxy) sums, hashes, census comparison, first edit, audit sample
python3 $F/analyze.py $F
echo "== hand audit (labels in audit_labels.json)"
python3 $F/audit.py $F

# (C) the landed `ham metrics` on the hub's event log as this task's lease saw it
env -u HAM_ROOT python3 -m hamstercule -C $F/ws metrics --json > $F/metrics_landed.json 2> $F/metrics_landed.err
env -u HAM_ROOT python3 -m hamstercule -C $F/ws metrics > $F/metrics_landed.txt 2>> $F/metrics_landed.err
echo "== landed ham metrics, Agents block:"
sed -n '/^Agents/,/Without measures/p' $F/metrics_landed.txt
cat $F/metrics_landed.err
echo "== done"
