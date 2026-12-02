# T152 cluster jobs (pve2-cpu, Python 3.12.3)

## Jaef1347a135b: check.sh, first version (inputs since deleted: 82 Claude logs, HEAD's stream.py and metrics.py, a copy of this workspace's events, state and board descriptors)

- `== new CLASSIFIER 3 RULES_DIGEST 2f8592fd6d8fa4aa`
- tests: 3 failures, all in my own test edits: replay pinned `"classifier": 2`, `(cat a; cat b) > out` expected
  `edit` (it is `mixed`: read + edit), and no pin for 3 yet. All three were fixed before the next job.
- compare.py stopped at once (`stream_v1` has no RULES_DIGEST), so the corpus comparison did not run.
- ham metrics on the workspace copy, three code trees:
  - old = HEAD (stream v2, metrics HEAD), mid = stream v3 + HEAD's metrics.py, new = this worktree.
  - text and --json exit 0 in all three.
  - `--json` A/B blocks (`/agents/ab`, `/agents/ab_pooled`, `/agents/ab_no_units`, `/agents/ab_window_ended`):
    **mid == old: False** (differs at /agents/ab and /agents/ab_pooled); **new == old: True**.
  - text diff old -> mid: every v2 block header gains "(not pre-registered)" and every verdict line becomes
    "not pre-registered" (agy, claude, codex and the pooled block).
  - text diff old -> new: **no differing line**.
  - (The verdict values are not copied here: K139.)

## J098c80781750: tests only (current code)

```
3 2f8592fd6d8fa4aa
68 tests in 6s on 8 workers ... OK
```
`python3 tests/run.py -j 8 test_stream test_metrics`. stream.py, metrics.py and test_stream.py have not changed since
this job, except one comment line in test_stream.py.

## Later uploads refused

Every later `ham compute run` (the corpus check with 1.7 MB, then 1.3 MB, 0.5 MB, 20 KB of inputs, and finally a bare
`echo ok`) was refused by the hub: `attachments would take more than team.blob_quota_mb (500 MB) on the hub`. So the
v2-vs-v3 replay of all Claude logs (compare.py, check.sh) never ran. To run it: put the inputs in `files/in/` as the
header of compare.py says and `SKIP_METRICS=1 sh .hamstercule/board/T152/files/check.sh`.
