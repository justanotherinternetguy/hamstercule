#!/bin/sh
# T126 pilot, one compute job from the job root (the worktree at 1667ea0). Outputs in files/out/.
F=.hamstercule/board/T126/files
mkdir -p $F/out
export PYTHONPATH="$PWD"
{ echo "host $(hostname), $(nproc) cores"; python3 --version; git --version; echo "start $(date -u +%FT%TZ)"; } > $F/out/env.txt 2>&1
s=$(date +%s)
python3 $F/pilot.py > $F/out/pilot.log 2>&1
echo "pilot exit $? in $(( $(date +%s) - s ))s" >> $F/out/env.txt
cat $F/out/env.txt
tail -n 60 $F/out/pilot.log
