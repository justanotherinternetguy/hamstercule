# Loop 1 feedback

Loop 1 built all three tracks. All 6 planned builds landed on ham/main: T063 5a5c680, T064 a92090f and T065 c6163bd for measure; T061 49a0e4e for codemap; T059 a0e6879 and T060 d5c80e3 for task-seed. Every test verdict was 'partly', for one shared reason: the live half could not be measured. The worker nodes still run the T045 checkout (9e96d04) and do not update themselves (T067 C, T062 point 4, K047). So no heartbeat carries a `measure`: the event log has 0 agent_measure events. No task's AGENTS.md has had a code map, and this T068 prompt's AGENTS.md has none either. The seed is added by the hub, which does run new code, so it reached one live do prompt. T064's prompt had '## Where to start', and seed_scored (events.jsonl line 1322) gives recall5 1.0 and hit true. That is n=1. Offline, the instruments hold up. The classifier replays all 61 archived logs with call counts equal to T051's census and a low unknown share (claude 18.2%, codex 2.3%, agy 3.6%). The seed replay gives R@5 0.609 and hit@5 0.914 against 0.437 and 0.686 for the paths-named baseline (n=35). The code map is accurate (78/78 symbol lines, 19/19 INFO.md headings) and fast (293 ms median), but symbols run short below a 6000-char budget. The goal in problem.md needs before/after numbers per agent program with no more tasks sent back. We have no after numbers for any program, so the goal is not met.

## measure

Verdict: partly: the classifier and timing logic are right offline. The replay CLI gives the wrong Claude first edit because it passes no root. Nothing has been measured live, because the nodes run T045 code.

Evidence: .hamstercule/board/T067/report.md and files/summary.json, replay.jsonl, audit_result.json (job Ja6ec217eefbe, pve2-cpu, HEAD a92090f). (A) 61/61 logs replayed; kinds sum to calls; calls 886/352/606, a 0.0% gap to the census; 0 wrong kinds in 90 audited calls (the audit was not blind and the auditor is the same model family). Claude 'actual' agreement is 21/30, all misses left as unknown, mostly `python3 - <<EOF` edits. (B) Replay as shipped: T017 +35.6 s, T046 +113.3 s. With the worktree root: -0.49 s and -0.12 s. 7 Claude do logs have first_edit null, including T037, which landed d94714b (18 files) using only inline-script edits. (C) 0 agent_measure events and no per-program row in `ham metrics`. Replay baseline for claude (22 logs, with root): calls median 33.5, elapsed 266 s, first edit 176 s (n=9). Board: 50 completed, 8 sent back (14 to 16%).

Keep: ["stream.classify (CLASSIFIER=1) with separate unknown and mixed labels, and the rule that project edits leave out .hamstercule/ and /tmp (5a5c680)", "Per-run monotonic timing and the final measure snapshot (a92090f, node.py:1079 passes the root)", "Hub agent_measure intake and the `agents` section of ham metrics (c6163bd)", "The 61-log replay baseline in T067/files/summary.json, and T051/files/baseline-tables.md, as the 'before' numbers"]

Drop: ["Running `stream replay` with no root to time Claude first edits: it skips every absolute-path Write or Edit (K051)", "Taking any live per-program number while the nodes run T045 code: it reads 0 measures, not a real zero"]

## codemap

Verdict: partly: correct and fast. It misses the >=80-symbol target (78), and it drops to 53 lines at b=5000 because it keeps all docstrings. It has never reached a live agent, because the nodes build AGENTS.md from old code.

Evidence: .hamstercule/board/T062/report.md, files/results.json, files/codemap_6000.md (job J501d56746a80, pve2-cpu, 49a0e4e). 39 unit tests OK. 78/78 symbol lines and 19/19 INFO.md H2 headings are exact. 35/35 modules covered. cli.py ranks #4 and httpd.py #6. 0% stop-set noise. 293/323 ms median/P95. Budget sweep: 3000 gives 79 lines, 5000 gives 53, 6000 gives 79 (78 symbols), and plan.md takes 161 chars. live_post_codemap_tasks = 0. The T062 and T068 AGENTS.md files have only K entries and no map.

Keep: ["hamstercule/codemap.py: stdlib AST ranking (PageRank + churn + size), round-robin symbol allocation, a fresh build from each worktree (49a0e4e)", "instructions.py rule that trusted ledger and library entries come before the map, inside BUDGET 12000", "The T062 verify_codemap.py checks as a regression test for the next map change"]

Drop: ["Keeping every docstring until the whole map no longer fits (it starves symbols at b=5000)", "Spending map budget on secondary root docs such as plan.md"]

## task-seed

Verdict: partly: the offline replay beats the baseline and reproduces T059, but only just above its bar. It is the only track that reached a live prompt: 1 seeded do task (T064), recall5 1.0.

Evidence: .hamstercule/board/T066/report.md and files/out/replay.json, job2.log (job Jf1e70e1a5095, pve1-cpu, d5c80e3). Fused R@5 0.609, hit@5 0.914, MRR 0.713 (n=35), against the paths-named baseline at 0.437/0.686. On the first 32 tasks it gives 0.630, so the margin is shrinking. T061 gets 0.0 (the named instructions.py lost to hub-wide files). T015 and T049 also get 0 hits (prose only, no file names). Largest section 1460 bytes. test_seed passes 7/7. Since T066: .hamstercule/prompts/T064.do.md:86 has the section, and events.jsonl:1322 seed_scored T064 gives recall5 1.0 and hit true. seed_ab is off in config.toml.

Keep: ["hamstercule/seed.py and `python3 -m hamstercule.seed replay` as the offline score (a0e6879)", "The hub-side wiring in board.py/render.py, with seed_scored logged on landing (d5c80e3): it works without the nodes updating", "The 1500-byte cap"]

Drop: ["Pure RRF that can rank hub-wide files above a file the task names by path (T061 case)"]

## Lessons

[
  "Anything that runs on a worker node (stream.py, node.py, instructions.py/codemap.py) does not reach live tasks until the nodes restart on ham/main. Changes made by the hub (the seed) take effect at once. Check node code (K047) before planning a live measurement.",
  "A 'partly' that comes only from the live half going unmeasured is a deployment gap, not a design failure. Score it apart from offline defects.",
  "An offline replay must be fed what the live path is fed (the worktree root for stream replay, a full git bundle for codemap and seed): running it without these gave wrong numbers or needed a workaround.",
  "Claude often edits through `python3 - <<EOF` scripts, so a first edit timed only from Edit/Write calls is biased late, or null for whole landed tasks (T037).",
  "Codex and agy saved logs have no timestamps, so their 'before' timing can only come from hub agent_activity events, which T062 used: medians 212 s claude, 73 s codex, 344 s agy (coarse, from old node code).",
  "Seed recall drifts down as new tasks change files the history has not seen (0.630 to 0.609 over 3 tasks). Track it each loop.",
  "Code map symbol count depends on how much budget is left after the trusted entries, so test it at the budget it will really get (about 5000), not only at 6000."
]

## Next

[
  "First, a deployment step: get worker nodes onto ham/main and keep them there. Either restart them, or (better) have nodes self-update on a landing and send their code commit in each heartbeat, so that the hub can flag or reject beats from code too old to measure. Evidence: T067 C (0 measures; nodes started with PYTHONPATH at 9e96d04), T062 point 4, K047, no map in this T068 AGENTS.md. No 'after' number is possible without this.",
  "Measure live 'after' numbers for all three programs, with an A/B split. Turn on seed_ab (odd/even) and add a matching odd/even switch for the code map, so each do task is in one of 4 cells, and compare against the T067/T051 replay baseline and T062's activity medians. Success means lower median first-edit time and fewer reads before the first edit per program, with the sent-back rate not above 14 to 16%. Evidence: the 3 instruments exist and pass offline (T063 to T065, T061, T060). Nothing has been measured live (T067 C, T062, T066 part 2).",
  "Fix the measure instrument before it is used. Add `--root` to `stream replay`, or infer the root from Claude's init cwd or the .ham-node/wt/<task> prefix. Count `python3 - <<EOF` edits that use open(...,'w'), write_text or Path on a literal path as edit attempts (CLASSIFIER=2), or time the first change from git status at each beat. Also treat `ham` in a for loop as read and `ssh host 'cmd'` as its inner kinds. Evidence: T067 B (+35.6 s, +113.3 s), the 7 null-first-edit Claude logs, Claude unknown 18.2% and 70% actual agreement.",
  "Codemap: add an intermediate tier that shortens docstrings to about 45 chars or drops them when symbols would fall below about 30% of the budget, drop plan.md, and boost top-level classes and cmd_* handlers. Re-run verify_codemap.py at b=5000 and b=6000 (target >=80 symbols at both). Evidence: T062 budget sweep 53 lines at 5000, 78 symbols at 6000, and hub.py missing class Hub:306.",
  "Seed: put up to 2 files named by path above the RRF list, and try a word-to-module table built from module docstrings (or the codemap's one-line descriptions) for prose-only tasks. Accept the change only if the replay rises on T061, T015 and T049 without losing others. Evidence: T066 T061 at 0.0 vs baseline 1.0, T015/T049 hit 0, margin 0.009.",
  "Have each loop's test re-run the seed replay and the stream replay on the same inputs, so drift in the instruments shows up apart from agent behaviour. Evidence: R@5 went from 0.630 to 0.609 in one loop (T066)."
]

Continue: true

The goal is not met: it needs before/after numbers per agent program, and loop 1 produced only the 'before' side (replay baseline) plus one live seed sample. All three instruments and interventions have landed and pass offline, and the only thing that blocked the live measurement is known and fixable (worker nodes on T045 code). Loop 2 has a real chance to measure whether the seed and the map lower time to first edit and reads, if node deployment and the replay root/inline-edit fixes come first.
