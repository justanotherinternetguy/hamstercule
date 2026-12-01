set -x
python3 --version
python3 tests/run.py -j 8 test_census test_stream
B=.hamstercule/board/T130/files
python3 -m hamstercule.census $B/in/*.json > $B/out1.jsonl; echo exit $?
python3 -m hamstercule.census $B/in/*.json > $B/out2.jsonl; echo exit $?
cmp $B/out1.jsonl $B/out2.jsonl && echo IDENTICAL
tail -1 $B/out1.jsonl | python3 -m json.tool | head -120
