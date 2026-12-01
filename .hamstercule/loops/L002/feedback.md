# Loop 2 feedback

Loop 2 ran three tracks, and all 13 planned builds landed on ham/main: node-update T081 fcfe193, T082 16ec5ef, T083 b52df53, T085 9b8daff, T084 53bc0b3; measure-v2 T074 4503639, T075 c893218, T076 6f24ee7, T077 ee51576, T078 5075789; context-v2 T087 d6da3dc, T088 37ff5cd, T089 f42b17f. The tests give context-v2 'works' (T090) and node-update and measure-v2 'partly' (T091, T080). The main change since loop 1 is that the deployment gap is closed on the real run. The claude node's .ham-node/host/selfupdate.json says it moved HEAD itself from 9b8daff to 53bc0b3 (moved_head true, phase ok, at t=1796153529). The live node processes run PYTHONPATH=/home/thinkies/NewGit/hamstercule, which is at 53bc0b3. events.jsonl has node_stale events for every landing from b52df53 on. Live data now flows. 4 agent_measure v2 events exist (0 in loop 1). T084.do (claude) took 382 s, first edit at 83.4 s, 32 calls, 13 calls before the first edit. Do tasks now carry A/B arms: T092.do {seed:true,map:true} and T093.do {seed:false,map:true}. T093's prompt has no 'Where to start' section and T092's prompt has one. This task's AGENTS.md has a code map. The live seed hit@5 on all 9 landings since T076 (mean recall5 0.90). The goal is still not met. There is one live after number (n=1, Claude only). No A/B cell has a completed task. The Codex and agy accounts are out of usage (T094 lease_released events), so per-program results may only cover Claude for a while.

## node-update

Verdict: partly: the rolling upgrade, rollback, stale-node gating of commit-lagging nodes and prompt localization work, in the scratch run and live. Dirty-node gating, hub-side ham status and sibling coordination have gaps.

Evidence: T091/report.md (jobs J5538787a40f1, Jbd3324f7003b, pve2-cpu, at 53bc0b3): suites 506/506 OK, test_node_update 5/5 repeats. C1->C2: both nodes on C2 within 41.6 s (limit 74.7), 0 leases to old code, 0 interrupted tasks, 1 moved_head. C3 rollback: both back on C2 with failed=C3 in 17 s (limit 120). Hub prompt differs from the worker's only in its 2 path lines. Gaps: dirty node on the offer commit took T005 while up-to-date b sat idle (Hub.node_stale hub.py:1575 counts commits only). The hub's `ham status` omits a legacy node (cli.py:639 reads node_code.json raw). Sibling a idled 24 s waiting for the exclusive lock although HEAD was already C2 (K090). Both siblings checked out broken C3 one after the other. Live: .ham-node/host/selfupdate.json moved 9b8daff->53bc0b3; node_stale events at t=1796153047 and 1796153496 show 3 live nodes reporting b52df53 and then 9b8daff.

Keep: ["selfupdate.Keep on a shared clone: flock barrier, moved_head marker, audit-first rollback, refusal of the project clone and dirty clones (fcfe193)", "Hub offers its commit and bundle (GET /v1/code), node_code.json, one node_stale per (node, commit, offer) (16ec5ef)", "Node drain -> bundle -> exec -> first-cycle rollback (b52df53), and the code_gate that holds lagging nodes while up-to-date ones are idle (9b8daff)", "Prompt localization that keeps the hub-rendered prompt (53bc0b3)", "T091/files/rolling.py: a multi-process scenario harness with fake agents, 215 s on pve2-cpu, to reuse for node and hub changes"]

Drop: ["A sibling taking the exclusive Active lock only to exec onto a HEAD that has already moved (it idles for a whole task of its sibling and can starve)", "Each sibling trying a commit that another process on the same clone has already found broken"]

## measure-v2

Verdict: partly: CLASSIFIER=2 cuts Claude unknowns from 18.2% to 4.2% with exact new edit labels, and root inference fixes replay timing. Replay is not byte-reproducible, subshell groups lose v1 labels, and one real null first edit remains.

Evidence: T080/report.md (jobs J6da906fb6f75, J7035b6b070f3, pve2-cpu, at 6f24ee7, 61/61 logs sha-checked): (a) unknown claude 161->37, codex 2.3%->0.9%, agy 3.6%->3.1%. (b) kinds sum to calls 61/61 and equal T051's census. (c) without --root, T017 +1.36 s and T046 +0.14 s from T051 (loop 1: +35.6 s, +113.3 s). (f) blind audit: claude 29/30 (v1 24/30), 12/12 new edit labels correct, 0 false first edits in 10 checked against landed commits. (d) 7 nulls, but 6 are runs with no project edit; T041 (reassigned path name) is the real miss. (e) 5 `( … )` subshell calls go from a v1 label to unknown. (g) replays differ only in the uuid `run` key. (h) ham metrics runs, but 0 agent_measure events in the fixture, and an empty 'after - before:' header. Live: events.jsonl now has v2 agent_measure for claude T084/T091 and codex/agy T094.

Keep: ["Root inference from Claude init cwd / .ham-node/wt path, with root_source on each line (4503639)", "The ast-parsed inline-Python edit rule (c893218), ssh/for/if/cd rules (6f24ee7) and RULES_DIGEST 1ae79961fc0320d9 as the drift guard", "Version-split metrics and the 2x2 block (ee51576), and the baseline/drift lines (5075789)", "The v2 replay of 61 logs (T080/files/out/replay-v2.jsonl, summary.json) as the frozen 'before' baseline: claude median first edit 116183 ms over 22 logs"]

Drop: ["The blueprint claim that v1 left `( … )` groups unknown: it was false, so that rule broke the v1-subset invariant", "The '7 -> <=2 null first edits' criterion, which counts runs that never edited the project; count only logs with project edits (v1 7, v2 1)", "Comparing replays byte-for-byte while `run` is a random uuid"]

## context-v2

Verdict: works offline by its criteria; the live A/B has started but has no completed task in any cell; the codemap ladder is not monotonic.

Evidence: T090/report.md (job Jed061829ce02, pve2-cpu, clean clone of f42b17f): codemap b=5000 len 4988, 126 symbols (loop 1: 53 lines), 100% AST-exact, Hub/Node/cli main present. b=6000 159 symbols, all 19 INFO.md H2 with exact lines, median 330 ms. But b=4500 gives 159 symbols while b=5000 gives 126 (the 30-char docstring rung wins). Seed replay n=49: R@5 0.752, hit@5 0.980, MRR 0.813 (T066 on the same 35 ids: 0.609 -> 0.667). T049 and T061 0->1.0, T045 1.0->0.5, T015 still a miss. max_text_bytes 1485/1500. The weights were tuned on the same history. On 10 tasks after T072, fused R@5 0.98 = named-only 0.98. Suite 493 OK. Part (4): 0 do tasks at test time. Since then: events.jsonl task_open T092.do arms seed+map, T093.do arms map only, and the prompts agree. Live seed_scored T076..T084: 9/9 hit, recall5 mean 0.90.

Keep: ["codemap docstring ladder, INFO.md-only reference doc, container class / entry point anchors (d6da3dc)", "seed additive path prior and prose-only module list (37ff5cd)", "board.issue arms + instructions.write dropping the map when codemap_off (f42b17f): the only in-period control the run has", "T090/files/track_test.py part (4) as the arms check, re-run once do tasks land"]

Drop: ["The 30-char docstring rung, or any rung choice that gives fewer symbols at a larger budget", "Further seed tuning scored on tasks <= T072 (the tuning set): it shows only overfit gains"]

## Lessons

[
  "The deployment gap from loop 1 is closed. Live worker nodes now move to each landing themselves (selfupdate.json 9b8daff->53bc0b3), so node-side changes reach the next task. Loop 3 can measure live, and check K047 only to confirm.",
  "Test the multi-process code on one machine with fake agents (T091 rolling.py, 215 s). It found 4 coordination bugs that unit tests (506 OK) missed.",
  "Check a blueprint's claim about the old behaviour against an actual old-code replay before it becomes an invariant. The subshell rule broke 5 v1 labels because v1 was assumed, not run.",
  "Set a count target only after the denominator is defined from landed commits. '7 -> <=2' failed because 6 of the 7 runs never edited the project.",
  "Analysis outputs need deterministic ids. A random run uuid hid an otherwise deterministic replay.",
  "An offline score on the history its weights were tuned on overstates the gain. Score seed and map changes only on tasks landed after the tuning set (T072).",
  "Live heartbeats time every program with the node's clock (codex/agy T094 measures have elapsed_ms), but the saved Codex and agy logs have no timestamps (elapsed null 26/26, 13/13). Per-program 'before' numbers for Codex/agy cannot come from the replay baseline. Use the in-period A/B control cell.",
  "Agent-account usage limits are now the throughput limit. Codex and agy released T094 for 'out of usage', so live samples will come mostly from Claude."
]

## Next

[
  "Live measurement as a track. Run a batch of real do tasks (at least 12, about 3 per cell) through the 4 seed x map cells. Report per program: first edit, total time, calls and reads before the first edit, and the sent-back rate, with the seed-off/map-off cell as the control. Also compare with the frozen v2 replay baseline (claude median first edit 116 s, sent-back 14-16% in loop 1). Evidence: arms are emitted live (T092/T093 task_open), v2 measures flow (T084 claude 83.4 s first edit, n=1), and nodes run 53bc0b3. With small n, report the main effects (seed on vs off, map on vs off, each pooling 2 cells) and per-task spreads, not 4-cell significance.",
  "Node-update fixes, one small build each, tested with T091/files/rolling.py: (1) a sibling execs at once when HEAD already equals the offer, without the exclusive lock (T091 part 2a, 24 s idle, K090); (2) a shared failed-commit record in the git common dir (C3 was checked out twice); (3) decide on dirty-at-offer gating and make node_stale/on_want and the comment agree (T005 went to the dirty node); (4) the hub's `ham status` renders through Hub.code_view and prints stale_why (cli.py:639).",
  "Measure fixes needed for clean live numbers: a deterministic replay run id (T080 g), subshell groups classified as stages (5 calls, T080 e), flow-sensitive straight-line inline-Python names (T041), classify $(…) inner commands (28 of 37 remaining Claude unknowns), and print 'no live runs: not compared' instead of an empty header (T080 h).",
  "Codemap ladder monotonicity: pick a rung only if it keeps at least the next rung's symbol count minus a margin, or drop the 30-char rung (T090: b=4500 gives 159 symbols, b=5000 gives 126). AGENTS.md maps are live now, so this changes what the map cells see.",
  "Seed: evaluate only on tasks after T072 (n=10 so far, where fused = named-only), look at T045 (httpd.py displaced) and T015 (prose-only miss), and keep seed.text under the 1500-byte cap (now 1485). Lower priority than live measurement: live hit@5 is already 9/9."
]

Continue: true

The goal is not met. It asks for before/after per-program numbers that improve with no more tasks sent back, and the live data is one Claude run with no completed A/B cell. Loop 2 removed the blocker loop 1 named: live nodes now follow ham/main, do tasks carry arms, and heartbeats carry v2 measures. A measurement loop now has a real chance to give the answer, while three loops are left. The node-update and measure fixes are small, and the evidence says where each one goes.
