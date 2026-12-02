#!/bin/sh
# T152: one job. Run from the worktree root: sh .hamstercule/board/T152/files/check.sh
set -u
ROOT=$(pwd)
F=.hamstercule/board/T152/files
O=$F/out
mkdir -p $O
unset HAM_ROOT
echo "== host $(hostname)  python $(python3 -V 2>&1)"
python3 -c 'import hamstercule.stream as s; print("== new CLASSIFIER", s.CLASSIFIER, "RULES_DIGEST", s.RULES_DIGEST)'
echo "== tests: test_stream test_metrics"
python3 tests/run.py -j 8 test_stream test_metrics 2>&1 | tail -60
echo "== compare"
python3 $F/compare.py $F
if [ "${SKIP_METRICS:-}" = 1 ]; then echo "== done"; exit 0; fi
echo "== ham metrics on a copy of this workspace: HEAD code (old), new stream + HEAD metrics (mid), new code (new)"
rm -rf $O/old $O/mid $O/metrics-*
mkdir -p $O/old $O/mid
cp -r hamstercule $O/old/ && cp $F/in/stream_v2.py $O/old/hamstercule/stream.py && cp $F/in/metrics_v2.py $O/old/hamstercule/metrics.py
cp -r hamstercule $O/mid/ && cp $F/in/metrics_v2.py $O/mid/hamstercule/metrics.py
for tag in old mid new; do
  if [ $tag = new ]; then PP=$ROOT; else PP=$ROOT/$O/$tag; fi
  (cd $F/in/ws && PYTHONPATH=$PP python3 -m hamstercule -C . metrics > $ROOT/$O/metrics-$tag.txt 2>&1; echo "   $tag text exit $?")
  (cd $F/in/ws && PYTHONPATH=$PP python3 -m hamstercule -C . metrics --json > $ROOT/$O/metrics-$tag.json 2>$ROOT/$O/metrics-$tag.err; echo "   $tag json exit $?")
done
python3 - $O <<'PY'
import json, sys
from pathlib import Path
O = Path(sys.argv[1])
def find(d, path=""):
    if isinstance(d, dict):
        for k, v in d.items():
            if k in ("ab", "ab_pooled", "ab_no_units", "ab_window_ended"):
                yield f"{path}/{k}", v
            else:
                yield from find(v, f"{path}/{k}")
j = {t: dict(find(json.loads((O / f"metrics-{t}.json").read_text()))) for t in ("old", "mid", "new")}
print("   A/B keys:", sorted(j["old"]))
for t in ("mid", "new"):
    same = j[t] == j["old"]
    print(f"   --json A/B blocks, {t} == old: {same}")
    if not same:
        for k in j["old"]:
            if j[t].get(k) != j["old"][k]:
                print(f"     differs at {k}")
PY
for t in mid new; do
  echo "   text diff old -> $t (lines):"
  echo "     differing lines: $(diff $O/metrics-old.txt $O/metrics-$t.txt | grep -c "^[<>]"); lines with (not pre-registered): $(grep -c "not pre-registered" $O/metrics-$t.txt) (old: $(grep -c "not pre-registered" $O/metrics-old.txt))"
done
rm -rf $O/old $O/mid $O/metrics-*
echo "== done"
