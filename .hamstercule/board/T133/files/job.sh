#!/bin/sh
# T133: the test suite, then replay on the real history (HEAD 1667ea0) with the old and the new seed.py.
F=$PWD/.hamstercule/board/T133/files
O=$F/out
mkdir -p $O
{ echo "host $(hostname), $(nproc) cores"; python3 --version; git --version; } > $O/env.txt 2>&1
python3 tests/run.py -j 16 > $O/tests.log 2>&1; echo "tests exit $?" >> $O/env.txt
T=$(mktemp -d); git clone -q $F/in/repo.bundle $T/r
B=$F/in/board
run() { name=$1; shift; s=$(date +%s); "$@" > $O/$name.json 2> $O/$name.err; echo "$name exit $? in $(( $(date +%s) - s ))s" >> $O/env.txt; }
(cd $F/in/old && run old_plain python3 -m hamstercule.seed replay --repo $T/r --board $B) &
(cd $F/in/old && run old_4500 python3 -m hamstercule.seed replay --repo $T/r --board $B --pack 4500 --out $O/old_4500_full.json) &
run new_plain python3 -m hamstercule.seed replay --repo $T/r --board $B &
run new_4500 python3 -m hamstercule.seed replay --repo $T/r --board $B --pack 4500 --out $O/new_4500_full.json &
run new_after python3 -m hamstercule.seed replay --repo $T/r --board $B --pack 4500 --after 85058f3 &
run new_bm25 python3 -m hamstercule.seed replay --repo $T/r --board $B --pack 4500 --after 85058f3 --select bm25 &
run new_badsha python3 -m hamstercule.seed replay --repo $T/r --board $B --after 0000000 &
wait
for x in plain 4500; do cmp $O/old_$x.json $O/new_$x.json && echo "stdout $x byte-identical" >> $O/env.txt; done
cmp $O/old_4500_full.json $O/new_4500_full.json && echo "--out 4500 byte-identical" >> $O/env.txt
cat $O/env.txt; tail -n 5 $O/tests.log; cat $O/new_badsha.err
python3 -c "
import json; r=json.load(open('$O/new_bm25.json')); p=r['pack']
print('after', r['after'], 'eval_ids', r['eval_ids']); print('eval', r['eval'])
print('pack.eval', p['eval']); print('cand.eval == eval', p['cand']['eval']==p['eval'])
for s, v in p['paired'].items(): print('paired', s, v)
a=json.load(open('$O/new_after.json'))['pack']['eval']; print('pack.eval same without select', a==p['eval'])
"
rm -rf $T
