#!/bin/sh
# T142: test of hamstercule/census.py (track read-census, blueprint T127) on the logs this node holds.
# Run from the worktree root (integration head 8b88075). Outputs go to files/out/.
F=.hamstercule/board/T142/files
I=$F/in
O=$F/out
mkdir -p $O
echo "== python"; python3 --version; hostname
echo "== unit tests"; python3 tests/run.py -j 8 test_census 2>&1 | tail -3

run() { python3 -m hamstercule.census $I/streams/*.json --prompts $I/prompts --repo $I/repo.bundle --state $I/state.json --events $I/events.jsonl; }
echo "== census, every log, run 1"; run > $O/census.jsonl 2> $O/census.err; echo "rc=$?"
echo "== census, every log, run 2"; run > $O/census2.jsonl 2> $O/census2.err; echo "rc=$?"
cmp $O/census.jsonl $O/census2.jsonl && echo "byte-identical"

# the logs that are also in T125's 36 (T057 T060 T061 T074 T077 are byte-identical to T099's _in copies; T081 is this node's)
mkdir -p $F/t125set
for t in T057 T060 T061 T074 T077 T081; do cp $I/streams/$t.do.1.json $F/t125set/; done
echo "== census, the T125-set logs only"
python3 -m hamstercule.census $F/t125set/*.json --prompts $I/prompts --repo $I/repo.bundle --state $I/state.json --events $I/events.jsonl > $O/census_t125set.jsonl 2> $O/census_t125set.err; echo "rc=$?"
echo "== bare census (no inputs)"; python3 -m hamstercule.census $I/streams/*.json > $O/bare.jsonl 2> $O/bare.err; echo "rc=$?"
echo "== --program agy on the claude logs (no agy logs exist on this node; shape check only)"
python3 -m hamstercule.census $F/t125set/T057.do.1.json --program agy > $O/agy_on_claude.jsonl 2> $O/agy_on_claude.err; echo "rc=$?"

# T125's prototype on the same 6 logs with the same inputs, for a same-input comparison
P=$F/proto; mkdir -p $P/in/streams
cp $I/t125_census.py $P/census.py
cp $F/t125set/*.json $P/in/streams/
cp -R $I/prompts $P/in/prompts; cp $I/events.jsonl $I/state.json $I/repo.bundle $P/in/
echo "== T125 prototype on the same 6 logs"; python3 $P/census.py > $O/proto.stdout 2> $O/proto.err; echo "rc=$?"
cp $P/out/summary.json $O/proto_summary.json; cp $P/out/claude_logs.jsonl $O/proto_rows.jsonl
rm -rf $P/in $F/t125set

echo "== compare"; python3 $F/compare.py 2>&1 | tee $O/compare.txt
rm -f $O/proto.stdout
