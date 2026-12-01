#!/bin/bash
# T147: unit tests, then old vs new census over this node's saved Claude logs (run from the worktree root).
F=.hamstercule/board/T147/files
mkdir -p $F/out
python3 --version
echo "== test_census"; python3 tests/run.py -j 8 test_census 2>&1 | tail -5
echo "== provisional check: old census on the task's commands"
python3 - <<'PY'
import importlib.util, sys
sys.path.insert(0, ".")
spec = importlib.util.spec_from_file_location("hamstercule.census_old", ".hamstercule/board/T147/files/in/census_old.py")
old = importlib.util.module_from_spec(spec); sys.modules[spec.name] = old; spec.loader.exec_module(old)
from hamstercule import census as new
for cmd in ["H=.hamstercule; grep x $H/events.jsonl", "H=.hamstercule; cat $H/prompts/T066.do.md",
            "F=.hamstercule/board/T066/files; du $F/_in", "X=$(pwd); cat $X/a.py", "H=/p/bin/ham; $H notes T1"]:
    print(repr(cmd), "old", [(u.kind, old.targets(u)) for u in old.units("Bash", {"command": cmd}, "/r")],
          "new", [(u.kind, new.targets(u)) for u in new.units("Bash", {"command": cmd}, "/r")])
PY
echo "== new census twice, old census once"
python3 -m hamstercule.census $F/in/logs/*.json > $F/out/new1.jsonl 2> $F/out/new1.err; echo "rc=$?"
python3 -m hamstercule.census $F/in/logs/*.json > $F/out/new2.jsonl 2> $F/out/new2.err; echo "rc=$?"
cmp $F/out/new1.jsonl $F/out/new2.jsonl && echo "new: byte-identical"
mkdir -p /tmp/t147old/hamstercule && cp -R hamstercule/. /tmp/t147old/hamstercule/ && cp $F/in/census_old.py /tmp/t147old/hamstercule/census.py
W=$(pwd); (cd /tmp/t147old && python3 -m hamstercule.census $W/$F/in/logs/*.json > $W/$F/out/old.jsonl 2> $W/$F/out/old.err); echo "rc=$?"
echo "== summary lines differ?"; diff <(tail -1 $F/out/old.jsonl | python3 -m json.tool) <(tail -1 $F/out/new1.jsonl | python3 -m json.tool)
echo "== per-unit compare"; python3 $F/compare.py
rm -rf /tmp/t147old
