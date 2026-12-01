#!/bin/sh
# T117: the whole test of the evidence pack as one compute job, run from the job root (the worktree at HEAD 85058f3).
# 1. the full suite; 2. verify_pack.py (replays, byte identity, AST exactness, budget table). Exit codes kept in env.txt.
F=.hamstercule/board/T117/files
mkdir -p $F/out
export PYTHONPATH="$PWD"
{ echo "host $(hostname), $(nproc) cores, $(free -g | awk '/Mem/{print $2}') GB"; python3 --version; git --version;
  echo "start $(date -u +%FT%TZ)"; } > $F/out/env.txt 2>&1
s=$(date +%s)
python3 tests/run.py -j 16 > $F/out/suite.txt 2>&1
echo "suite exit $? in $(( $(date +%s) - s ))s" >> $F/out/env.txt
s=$(date +%s)
python3 $F/verify_pack.py > $F/out/summary.txt 2>&1
echo "verify exit $? in $(( $(date +%s) - s ))s" >> $F/out/env.txt
cat $F/out/env.txt
tail -n 15 $F/out/suite.txt
cat $F/out/summary.txt
