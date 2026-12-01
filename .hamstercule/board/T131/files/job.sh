#!/bin/sh
# T131 check: the census unit tests, then the CLI twice on real logs with every input (byte-identical), once bare.
F=.hamstercule/board/T131/files
mkdir -p $F/out
python3 tests/run.py -j 4 test_census 2>&1 | tail -15
I=$F/in
run() { python3 -m hamstercule.census $I/streams/*.json --prompts $I/prompts --repo $I/repo.bundle --state $I/state.json --events $I/events.jsonl; }
run > $F/out/full1.jsonl 2> $F/out/full1.err; echo "full exit $?"
run > $F/out/full2.jsonl 2> $F/out/full2.err; echo "full2 exit $?"
cmp $F/out/full1.jsonl $F/out/full2.jsonl && echo "byte-identical"
python3 -m hamstercule.census $I/streams/*.json > $F/out/bare.jsonl 2> $F/out/bare.err; echo "bare exit $?"
git worktree list | wc -l
ls /tmp | grep -c census- || true
cat $F/out/full1.err | tail -20
python3 - <<'PY'
import json
F = ".hamstercule/board/T131/files/out/"
last = json.loads(open(F + "full1.jsonl").read().strip().split("\n")[-1])
s = last["summary"]
print("tasks", s["tasks"], "skipped", len(last["skipped"]), "agree", last["replay_agreement"]["same"], last["replay_agreement"]["n"])
for k in ("module_reads", "module_reads_seeded_tasks", "tasks_at_base", "distinct_read_bytes_per_task", "module_read_shape", "tests_read_shape", "harness_bytes_per_task", "first_edit", "answered"):
    print(k, json.dumps(s.get(k)))
print("bytes median", {c: v["median"] for c, v in s["bytes_per_task"].items()})
for k, v in last["splits"].items():
    print("split", k, v["tasks"], json.dumps(v["module_reads"]), "distinct", json.dumps({c: x["median"] for c, x in v["distinct_read_bytes_per_task"].items()}))
rows = [json.loads(l) for l in open(F + "full1.jsonl").read().strip().split("\n")[:-1]]
for r in rows:
    if "error" in r: print("ERR", r); continue
    print(r["task"], "base", (r["base"] or "")[:8], "arms", r["arms"], "seed", r["seed_on"], "map", r["map_on"], "dist", r.get("distinct_read_bytes"), "read_before", r["first_edit_file_read_before"])
bare = json.loads(open(F + "bare.jsonl").read().strip().split("\n")[-1])
print("bare module_reads", bare["summary"]["module_reads"], "tasks_at_base", bare["summary"]["tasks_at_base"], "splits", {k: v["tasks"] for k, v in bare["splits"].items()})
PY
