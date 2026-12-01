#!/bin/sh
# One run of the census over three saved Claude logs with the hub's events.jsonl; the last line keeps only the new
# sections. Run from the worktree root.
F=.hamstercule/board/T132/files
python3 -m unittest tests.test_census 2>&1 | tail -3
python3 -m hamstercule.census $F/in/T0*.do.1.json --events $F/in/events.jsonl > $F/real.jsonl; echo "exit $?"
python3 - <<'PY'
import json
last = json.loads(open(".hamstercule/board/T132/files/real.jsonl").read().strip().split("\n")[-1])
print(json.dumps(last["replay_agreement"]))
for p, v in last["measures_before_edit"].items():
    print(p, "n", v["n"], "calls", v["calls"], "r+s", v["read_plus_search"], "window n", v["window"]["n"],
          "window calls", v["window"]["calls"], "window r+s", v["window"]["read_plus_search"])
print(json.dumps({k: v for k, v in last["heartbeats"].items()}, indent=1))
PY
