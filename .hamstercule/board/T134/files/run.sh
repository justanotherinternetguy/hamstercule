#!/bin/sh
# Real-history replay of the simtask selector at 4500 B on the eval slice after 85058f3, under two hash seeds.
set -e
F=.hamstercule/board/T134/files
mkdir -p $F/out
for hs in 1 2; do
  PYTHONHASHSEED=$hs python3 -m hamstercule.seed replay --repo $F/in/repo.bundle --board $F/in/board --pack 4500 \
    --after 85058f3 --select simtask --out $F/out/full$hs.json > $F/out/summary$hs.json
done
cmp $F/out/summary1.json $F/out/summary2.json && echo SUMMARY_SAME
cmp $F/out/full1.json $F/out/full2.json && echo FULL_SAME
cat $F/out/summary1.json; cmp -s $F/out/full1.json $F/out/full2.json && echo FULL_SAME_AGAIN
