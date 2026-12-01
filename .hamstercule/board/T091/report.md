# T091: Loop 2 node-update, test

## Results

I changed no code. Both jobs ran with `ham compute run --heavy` and were placed on **pve2-cpu** (Python 3.12.3, 20 cores). They ran on the integration branch at **53bc0b3** (T084, the track's last landing). All five build tasks T081–T085 landed.

### 1. Test suites (`files/suite.sh`, log `files/suite.log`, job J5538787a40f1)

- `python3 tests/run.py -j 16`: **506 tests in 49 s, OK** (exit 0).
- `python3 tests/run.py -j 4 test_node_update`, run 5 times: **22 tests OK each time, 5/5** (5–7 s per run).

### 2–4. End-to-end scratch run (`files/rolling.py`, log `files/rolling-job1.log`, everything else in `files/scenario/`, job Jbd3324f7003b, 215 s)

**Setup.** `rolling.py` builds the commits it needs:

- **C0** is the tree of 9e96d04 (T045).
- **C1** is the tree of 53bc0b3, committed on top of C0.

The job gets no `.git`, so I shipped both trees as `git archive` tarballs in `files/in/`. I deleted them after the run. To make them again: `git archive --format=tar.gz -o files/in/c1.tar.gz 53bc0b3` and the same for 9e96d04 as `legacy.tar.gz`.

The script then sets up:

- **The run:** a scratch project clone `proj` at C1, with `ham init --mode none`, `allow_unverified = true`, `ham hub init --no-mirror` and a password.
- **The hub:** `ham hub serve --every 1`, run from a separate clean code clone `hubcode`. Its log says "running Hamstercule 60ac54e2ce … it follows ham/main", so Follow was on.
- **Nodes a and b:** joined from two clones (owners a and b). Both run `ham agent --parallel 1` from **one shared code clone `nodecode`**.
- **The agent:** `--agent-cmd` runs `tests/fake_agent.py` behind a 20 s sleep. Every agent start and end is logged in `agents.jsonl`.
- **Monitoring:** a poller read `/v1/status` every 0.5 s (`status_samples.jsonl`). Every node and hub output line has a timestamp (`a.log`, `b.log`, `hub.log`, …).
- **Landing a commit:** the script commits in a separate clone and runs `git update-ref refs/heads/ham/main` in `proj`.

All tasks were research tasks. A do task's landing moves ham/main, and the hub treats that as new code.

**Two deviations from the blueprint:**

- Everything ran on one machine, over loopback. The blueprint's "two-machine" upgrade is two worker clones sharing one code clone, and that does not need a second machine.
- I ran parts 3 and 4 **before** C3. After C3 the hub offers C3 and no node is on it, so there would be no up-to-date node for the gating check.

#### Part 2a: C1 → C2 (a comment-only change) while tasks run

C2 = 0090f9cef5 landed at t=0, while T001 (a) and T002 (b) were running with 14.7 s left.

| measure | value | criterion |
|---|---|---|
| hub restarts onto C2 ("restarting onto 0090f9cef5"), offer on /v1/status | +1.2 s / +1.7 s | – |
| b reports C2 | **+17.4 s** | ≤ 14.7 + 60 = 74.7 s ✓ |
| a reports C2 | **+41.6 s** | ≤ 74.7 s ✓ |
| leases after the offer to a node running C1 | **0** (T003, T004 both to b on 0090f9cef5) | 0 ✓ |
| running tasks interrupted, released or failed | **0** (no lease_released/expired/task_failed, no "handed back" line, every agent start has an end; T001–T004 completed) | 0 ✓ |
| `moved_head: true` markers | **1 of 2** (b true, a false: "from 60ac54e2ce", running 0090f9cef5) | exactly 1 ✓ |
| HEAD of the shared clone | 0090f9cef5 = C2 (hub's clone too) | C2 ✓ |

Timeline from `a.log` and `b.log` (t from landing):

- Both nodes hand in at 15.3 s and hear C2 at 16.8 s.
- b moves HEAD and restarts at 17.2 s, then is leased T003 at 17 s.
- a logs "waiting for another ham process in …/nodecode to finish its task before updating" from 16.8 s to 41.1 s. HEAD was already at C2, so a was only waiting to restart onto it. a sat idle for 24 s and T004 waited for b (leased at 40 s).

#### Part 3: a legacy node (9e96d04 tree) and a dirty node (C2 plus an uncommitted edit to `hamstercule/gitio.py`)

The legacy 9e96d04 `ham join` and `ham agent` worked against the new hub (`join-legacy.txt`, `legacy.log`).

| where | legacy | dirty |
|---|---|---|
| `/v1/status` members | `stale: true`, `stale_why: "no code commit reported (pre-update node)"` ✓ | `unmovable: "…/dirtycode has uncommitted changes (hamstercule/gitio.py)"`, `stale: false` ✓ (dirty shown) |
| dashboard (`dashboard.html`) | "Online members running stale code: legacy-… (no code commit reported (pre-update node))", "stale code" pill, feed line ✓ | members table pill "dirty: …/dirtycode has uncommitted changes" ✓ (the agent card has no badge) |
| `ham status` on the hub (`ham-status-hub.txt`) | `member legacy-82a05ffd: …, owner owner-c`, with **no mark at all** ✗ | `code 0090f9cef5 (dirty)` ✓ |
| `ham status` in a joined clone (`ham-status-node-a.txt`) | `… owner owner-c (stale)`: stale but no reason, not "unknown" (partly) | `code 0090f9cef5 (dirty)` ✓ |

- **`node_stale` events:** 7 keys in the whole run, **exactly 1 event each**: (a, C1, C2), (b, C1, C2), (legacy, –, C2), and after C3 (a, C2, C3), (b, C2, C3), (legacy, –, C3), (dirty, C2, C3) ✓.
- **Gating with a and b idle and online** (T005, T006 posted): T005 went to **dirty** (0 s) and T006 to a (0 s). **b was idle and got nothing.** The legacy node got nothing ✓, but the dirty node was given work while an up-to-date node was idle ✗. Cause: `Hub.node_stale` (hub.py:1575) counts only commits. A node on the offer commit is never stale, dirty or not, so `lagging` is false for it.
- **Alone, with a and b stopped** (T007, T008): dirty took T007 after 1 s and legacy took T008 after 21 s (spread_seconds = 15 plus the 20 s idle poll). Both completed ✓.

#### Part 4: a hub-only prompt section

- I posted T009 with every node stopped.
- I appended `## Future Hub Section` to the hub's `proj/.hamstercule/prompts/T009.do.md`, then posted T010 so that the change was published.
- I started a, and it was leased T009.
- `prompt.diff` (hub against worker): **2 changed lines (4 diff lines)**, the `` `ham` = `…/hubcode/bin/ham` `` line and the `Root: `…/proj`` line, now `…/nodecode/bin/ham` and `…/a/.ham-node/wt/T009.do` ✓.
- `## Future Hub Section` is in the worker's prompt, byte-identical ✓.
- The `<task-text>` block is byte-identical ✓.

#### Part 2b: C3 imports, but `Node.serve` raises in its first cycle

C3 = 985232ebf8 is C2 with `raise RuntimeError("T091 C3: …")` at the top of the serve loop when `self.keep` is set.

- The hub restarted onto C3 and offered it 1.4 s after landing (the hub does not run `Node.serve`).
- **b:** moved HEAD to C3, restarted, logged "985232ebf8 failed while starting: RuntimeError … Back on 0090f9cef5", and reported `commit=C2, failed=C3` **2.4 s** after landing.
- **a:** a few seconds later, **a moved HEAD to C3 again** (its marker also says `moved_head: true`, at +15 s), failed the same way, went back, and reported C2/failed=C3 at **16.5 s**.
- **Both back on C2 with failed=C3: 17.0 s** after landing (≤ 120 s ✓). Both processes stayed alive (exit codes None, and 0 at the final SIGTERM). The shared clone ended on C2.
- **Next tasks:** T011 was leased to and completed by a, and T012 by b ✓. Both nodes were then stale against the C3 offer (`stale_why "running 0090f9cef5, hub runs 985232ebf8"`), and the gate let them work because their `failed` commit is the offer.

## Verdict

**partly.** The core of the track works on real processes:

- **The C2 rolling upgrade met every number.** Both nodes reported C2 within 41.6 s against a 74.7 s limit, with 0 leases on old code, 0 interrupted tasks, exactly one `moved_head`, and the shared clone on C2.
- **The C3 rollback met every number.** Both nodes were back on C2 with failed=C3 in 17 s against a 120 s limit, and each completed its next task.
- **The hub-rendered prompt survived intact.** Only the two path lines differed.
- **The suites passed.** 506/506, and test_node_update 5/5.

Part 3 misses two parts of its criterion:

1. **The hub's own `ham status` does not show the legacy node at all.** That command reads `local/node_code.json` raw (cli.py:639), and a node that never reported has no record there. In a joined clone, `ham status` says only "(stale)", without "no code commit reported" or "unknown".
2. **A dirty node on the hub's commit is not held back.** It took T005 while up-to-date b was idle. `node_stale` (hub.py:1575) never counts a node on the offer commit as stale, so the lagging rule never applies to it. The blueprint's criterion, and the comment in `on_want` ("A node on stale code (dirty, …)"), expect it to be held back.

The dirty node is shown as dirty on `/v1/status`, the dashboard table and both `ham status` outputs, and node_stale fired exactly once per (node, commit, offer). The legacy node is held back while up-to-date nodes are idle, and both lagging nodes still get work when alone.

## What to change

- **A sibling should not wait to restart onto a HEAD that is already moved.** In part 2a, node a idled 24 s ("waiting for another ham process … to finish its task") although HEAD was already at C2. a only needed to exec, which does not need the exclusive Active lock. With real 30–45 min tasks, a would idle for a whole task of b's. It could also starve, since b takes a new task about 1 s after each one ends; a got in only by racing between T003 and T004. In `Node.move` (node.py ~1240), when `selfupdate.head(HERE) == want`, call `Keep.take`/`switch` (whose `moved_head: False` path merges nothing) without `try_exclusive_active`. Test: two nodes, the second idle while the first works on the new code; the second restarts at once.
- **Share a failed commit between siblings.** After b found C3 broken and rolled back, a moved HEAD onto C3 again, failed again and rolled back again. Broken code was checked out into the shared clone twice, and each sibling pays one failed start. Keep a failure record in the shared clone (in the git common dir, beside the locks): any process on that clone treats the commit as failed and reports `failed=C3` without trying it.
- **Hold back a dirty node.** Either make `node_stale` (or the `lagging` test in `on_want`) count `unmovable` as lagging, or decide that dirty-at-offer is fine and change the comment and the blueprint. Test: a, b and a dirty node all idle; post 2 tasks; they go to a and b.
- **Fix `ham status` on the hub.** It should render code through `Hub.code_view` (as `/v1/status` does), so that members without a record show "unknown / no code commit reported". `_code_mark` should print `stale_why`, not just "(stale)".
- **Keep:** the Follow-and-offer path (hub on the new commit in under 2 s), the `code_gate` hold on lagging nodes (0 leases on C1), the `moved_head` marker, first-cycle rollback, and prompt localization. All behaved exactly as designed on live processes.
- **Keep `files/rolling.py` as the harness for the next loop's test.** It sets everything up from two tarballs in under 2 s, and the whole scenario takes 215 s on pve2-cpu.
