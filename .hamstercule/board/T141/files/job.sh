#!/bin/sh
# T141: score simtask vs today's pack on E (T129 blueprint test). Run from the job root; inputs in files/in.
F=.hamstercule/board/T141/files
mkdir -p $F/out
export PYTHONPATH="$PWD"
{ echo "host $(hostname), $(nproc) cores"; python3 --version; git --version; echo "job root HEAD: $(git rev-parse HEAD 2>/dev/null)"; echo "start $(date -u +%FT%TZ)"; } > $F/out/env.txt 2>&1
TMP=$(mktemp -d)
git clone -q $F/in/repo.bundle $TMP/r && git clone -q $F/in/repo.bundle $TMP/head
git -C $TMP/r checkout -q --detach 1667ea0
echo "eval repo HEAD $(git -C $TMP/r rev-parse HEAD); bundle HEAD $(git -C $TMP/head rev-parse HEAD)" >> $F/out/env.txt
echo "seed.py sha1 $(sha1sum hamstercule/seed.py)" >> $F/out/env.txt
for B in 4500 6000; do for S in 1 2; do
  s=$(date +%s)
  PYTHONHASHSEED=$S python3 -m hamstercule.seed replay --repo $TMP/r --board $F/in/board --pack $B --after 85058f3 --select simtask --out $F/out/simtask.$B.h$S.json > $F/out/simtask.$B.h$S.log 2>&1
  echo "simtask $B h$S exit $? $(( $(date +%s) - s ))s" >> $F/out/env.txt
done; done
python3 -m hamstercule.seed replay --repo $TMP/r --board $F/in/board --pack 4500 --out $F/out/plain.4500.json > $F/out/plain.4500.log 2>&1
echo "plain exit $?" >> $F/out/env.txt
for B in 4500 6000; do cmp $F/out/simtask.$B.h1.json $F/out/simtask.$B.h2.json && echo "h1==h2 at $B" >> $F/out/env.txt || echo "h1!=h2 at $B" >> $F/out/env.txt; done
python3 $F/readunits.py $TMP/r $F/in/board $F/in/t099_units.jsonl t099 > $F/out/reads_t099.json 2> $F/out/reads_t099.err; echo "reads t099 exit $?" >> $F/out/env.txt
python3 $F/readunits.py $TMP/head $F/in/board $F/in/t125_claude_logs.jsonl t125 85058f3 > $F/out/reads_t125_fresh.json 2> $F/out/reads_t125.err; echo "reads t125 exit $?" >> $F/out/env.txt
# optional step 5 (reported only): bundle HEAD, tasks landed after 1667ea0
python3 -m hamstercule.seed replay --repo $TMP/head --board $F/in/board --pack 4500 --after 1667ea0 --select simtask --out $F/out/simtask.head.after1667ea0.4500.json > $F/out/head.log 2>&1
echo "head after1667ea0 exit $?" >> $F/out/env.txt
echo "end $(date -u +%FT%TZ)" >> $F/out/env.txt
cat $F/out/env.txt; tail -n 5 $F/out/*.err
