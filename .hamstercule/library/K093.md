# T098: Loop 3 node-fixes, research

## Short answer

Build four small changes. Build (2) first, because (1) reads what (2) writes.

1. **(2) A per-clone commit record in the git common dir.** Add `ham-selfupdate-commits.json` beside the two lock files, with one state per commit: `trying`, `ok` or `failed`. Write it under `clone_lock` from `switch` (trying), `healthy` (ok), `back` (failed, before the reset) and `Keep.take`'s trial failure (failed). Read it in `Keep.wants` and in `switch`. **The trap:** a process that skips a commit because a sibling found it broken must copy that failure into its own marker (`fail(self.path, …)`). Otherwise `Keep.report` sends `failed: None`, `Hub.code_gate` keeps saying "updating to the hub's code", and the node idles forever.
2. **(1) Follow a sibling without the exclusive lock, but only onto a commit the record says is `ok`.** In `Node.move`, when `head(HERE) == want`:
   - **`ok`:** exec at once through a no-merge `switch` (`moved_head: False`).
   - **Fresh `trying`:** the sibling is still in its first cycle. Wait, and say so once.
   - **No record, or a `trying` older than a grace period:** take today's exclusive path.

   The plain "skip the lock when HEAD == want" that T091 proposed opens a canary window. A sibling would exec onto a commit that is still starting. If that commit is broken, the sibling fails as a non-mover. `back()` then marks `rollback_failed` and does not restart, so `ham agent` exits.
3. **(3) Hold back a dirty node at the offer.** `Hub.node_stale` should return `(True, "uncommitted changes on <sha>")` for a node whose report says its clone is dirty. Add a structured `dirty` flag to `Keep.report`, and fall back to the `unmovable` text for 53bc0b3 nodes. `code_gate` already skips `unmovable` nodes, so a dirty node is never refused. The node is only deferred for `spread_seconds` while a clean, idle, up-to-date node exists. That is what the `on_want` comment and the T085 test docstring already say.
4. **(4) The hub's `ham status`.** Build a `Hub` with a read-only `selfupdate.Follow` (that is where the offer comes from) and render each member through `Hub.code_view(..., tell=False)`. Add the `tell` flag so that a CLI process never writes `node_stale` events. `_code_mark` should print `stale: <stale_why>`.

Each fix is shown by one change to T091's `rolling.py`, and one unit test in `tests/test_node_update.py` (see Recommendation).

## Prior art

**What the run has (read in full: T091/report.md, its logs and markers; K091; the code at 53bc0b3):**

- **Loop 2 built the node-update path:**
  - fcfe193 (T081): flock barrier, `moved_head` marker, audit-first rollback.
  - 16ec5ef (T082): offer and bundle, `node_code.json`, `node_stale` events.
  - b52df53 (T083): node drain, then bundle, exec and first-cycle rollback.
  - 9b8daff (T085): `code_gate`, preference for up-to-date nodes, code floor.
  - 53bc0b3 (T084): prompt localization.
- **T091 tested it on live processes** (jobs J5538787a40f1 and Jbd3324f7003b, pve2-cpu) and found the four gaps this track closes. K091's feedback lists (1) and (2) under **Drop**.
- **K071** (verified, 5 helped): per-node markers in `.ham-node/host/`, and `LOCK_SH`/`LOCK_EX` "active" locks in the git common dir. This design builds on it. The commit record goes in the same place.
- **K090** (provisional, from T091): siblings wait on each other although HEAD has already moved. Each sibling also tries a broken commit once.
- **K089** (provisional): `rolling.py` from two `git archive` tarballs as a single-job end-to-end harness (215 s).
- **K087:** fixture nodes always report code, so a legacy-node test must register without `code`.
- **K070:** `Node.serve` re-raises only while starting. This is why a non-mover sibling that fails its first cycle ends the process (see (1)).
- **K062** (Zhang et al., SOSP 2021): the run's summary says upgrade failures trigger with three or fewer nodes. That supports small multi-process tests like `rolling.py`. I did not re-read this paper.
- **K063** (Qin et al., arXiv 2609.00406): audit-first rollback. I read its abstract and introduction (see Sources). The live state must be put back to agree with the record before any terminal state is written.

**What I checked in the code (53bc0b3, this worktree):**

- **`Node.move`, node.py:1238-1265.** It releases its own `Active`, then calls `try_exclusive_active`. On `None` it says "waiting for another ham process" and returns 3, and it does this even when `head(HERE) == want`. `switch` (selfupdate.py:286) handles `cur == new` correctly without merging. Only the lock in front of it is the problem.
- **The failure record is per process.** `Keep.path = <workdir>/selfupdate.json` (selfupdate.py:527). `Keep.wants` reads only that file (:553), and `back` writes only that file (:338-345). No other process sees a failure.
- **What T091 logged for C3** (from `scenario/b.log` and `a.log`):
  - b moved at 179.45, started at 179.55, failed and reset at 179.61. Its whole canary window was 0.16 s.
  - a heard C3 at 193.67 (14.7 s later), moved HEAD onto C3 again at 193.94, and failed at 194.10.
  - Both markers say `moved_head: true`.
- **What T091 logged for C2:** a was waiting from 28.36 to 52.70, so 24.3 s idle.
- **`Hub.node_stale`, hub.py:1576-1595.** It looks only at `commit` against `ahead_of(want, …)`, so a dirty node on the offer is "not stale". Three places assume otherwise:
  - the comment in `on_want` (hub.py:1103): "A node on stale code (dirty, failed to update, or from before code reports)";
  - the `StaleNodeGating` docstring (tests/test_node_update.py:631): "dirty, failed-update and legacy nodes still get work, after up-to-date idle nodes had the spread window";
  - `test_c`, which passes only because its `DIRTY` record is also *behind* (commit `b*40`).
- **`cmd_status`, cli.py:612-645.** On the hub it reads `local/node_code.json` raw. It never builds a `Follow`, so even its `--json` path (`httpd.status_json(Hub(ws.root))`) has no offer, and every member shows `stale: false`.
  - With a code floor set, that `--json` path already calls `node_stale`. A fresh `Hub` has an empty `_stale_told`, so it can append `node_stale` events from the CLI process. This is inference from the code; I did not run it.
  - `_code_mark` (cli.py:648) prints `(stale)` without the reason.

**What I could not find outside:** no paper or post on "several processes run from one checkout and restart onto it". The closest practice is phased or canary rollouts with health gates (Meta, Kubernetes readiness and `minReadySeconds`), and flock semantics (the Linux man page). `rsrc` is not installed here, so I read no X, HN or Reddit posts. `ham search --arxiv` worked, but the queries returned mostly unrelated papers. The two relevant hits are below.

## Approaches compared

### (1) Sibling idles while HEAD already equals the offer

| approach | evidence | cost here | how it fails |
|---|---|---|---|
| **A. Skip the exclusive lock when `head == want`** (T091's proposal) | T091 2a: a would have restarted about 2-3 s after hearing C2 instead of 24.3 s. Safe for HERE: an exec changes no file, and `switch` re-checks HEAD under `clone_lock`. | about 8 lines in `Node.move` | **Canary window.** If a hears a commit while b is in its first cycle, a execs onto it too. If the commit is broken, a fails as a non-mover: `back()` writes `rollback_failed` and does not restart, so `_serve_nodes` re-raises and the process exits (K070). In T091 the window was 0.16 s. A commit that fails at its first hub round trip instead of at the top of the loop has a window of seconds. There is also a smaller race: `switch` on a HEAD that moved again would *merge* without the exclusive lock. So a lock-free call must never take the merge branch. |
| **B. A plus a health gate: follow only a commit the per-clone record says is `ok`; wait while it is `trying`; old path otherwise** (recommended) | Same gain as A for the common case (b healthy after its first round trip, about 1 s). This is phased rollout with a health gate at the phase boundary, as Meta describes (later phases are exposed only after the canary passes its checks). | about 25 lines in selfupdate.py (record, read, no-merge switch) and about 10 in node.py. Needs (2)'s record. | If a sibling's start hangs (hub out of reach: `serve` loops on `HamError` and never reaches `reached()`), `trying` never turns `ok`. After a grace period (suggest 300 s) it falls back to A's old path, which is today's behaviour. A HEAD moved by hand or by the hub with no record also takes the old path. |
| **C. Turn the shared lock into an exclusive one in place** (flock upgrade) | flock(2): conversion is not atomic. The old lock is dropped first, and a pending request may be granted between the two steps. | small | Does not address the cause. The exec does not need exclusivity at all, and the waiting is for a sibling's *task*, which an upgrade would still wait on. |

### (2) A broken commit is checked out once per sibling

| approach | evidence | cost | how it fails |
|---|---|---|---|
| **A. A shared failed-only file in the git common dir** (T091's proposal) | T091 2b: a moved onto C3 14.7 s after b had already rolled back. With the record, `Keep.wants(C3)` is False when a hears it, and a never touches HEAD. | about 20 lines | **If a copies nothing into its own marker,** `Keep.report` sends `failed: None` while a stays on C2. `code_gate` (hub.py:1513) then refuses a with "updating to the hub's code" (stale, clean, failed ≠ offer), and a refuses to move. Both wait forever. In T091 a got work only because its own marker said `failed=C3`. |
| **B. A plus states `trying`/`ok`, and the copy into the own marker** (recommended) | The same record serves (1)'s gate. Writes happen under `clone_lock` (selfupdate.py:149), so `switch`'s re-check under the same lock closes the race where a reads `wants()` just before b's `back()`. | about 35 lines in total, with (1)'s reader | A first-cycle failure that is about one project, not the code, blocks the commit for every sibling until the next landing. Today it already blocks the failing process until the next landing, so this widens a known rule; it does not create a new one. Keep only the 20 newest commits. |
| **C. One shared marker for all siblings** | K071 says this breaks `boot()` (it reads a sibling's `starting` as its own crash) | – | Rejected by loop 2 already. |

### (3) A dirty node at the offer takes work while a clean node idles

| approach | evidence | cost | how it fails |
|---|---|---|---|
| **A. Count dirty as stale in `node_stale`** (recommended) | T091 part 3: T005 went to the dirty node while b was idle. Every consumer already does the right thing with `stale`: the `lagging` defer in `on_want`, the alternative test `not stale(n)` (so dirty nodes are never "better"), the `node_stale` event, the stale list on `/v1/status`, and the dashboard. `code_gate` checks `not rec.get("unmovable")` before it calls `node_stale`, so a dirty node is never refused, only deferred for `spread_seconds` (15 s). | about 10 lines in hub.py, plus about 3 in `Keep.report` and `record_code` for a `dirty` boolean | **Text matching.** Live nodes at 53bc0b3 do not send `dirty`. Fall back on `"uncommitted changes" in unmovable`, which is the wording of `selfupdate.unmovable` (selfupdate.py:98). Do not count "is the joined project clone itself": that clone is clean and its commit is known. |
| **B. Declare dirty-at-offer fine, and change the comment and the docstring** | – | 2 lines | It goes against the track's goal. A dirty node's live measures come from code nobody can name, and the A/B wants attributable samples. Rejected. |
| **C. Refuse dirty nodes outright** (`code_gate`) | – | small | A developer running from a working clone would never get work, even alone. T085 chose "defer, never refuse" on purpose. |

### (4) `ham status` on the hub

| approach | evidence | cost | how it fails |
|---|---|---|---|
| **A. Build `Hub` plus a read-only `Follow` in the CLI, and render `code_view(…, tell=False)`** (recommended) | `Follow.__init__` (selfupdate.py:404-412) only reads: `head`, `off()`, `unmovable`. Its `offer` is what the serving hub computes at start, from the same `HERE`. With an offer, `node_stale` gives the legacy member "no code commit reported (pre-update node)" with no record needed. | about 15 lines in cli.py and a `tell=True` keyword on `node_stale` and `code_view` | The offer can be wrong in two cases. (a) `ham status` is run from another Hamstercule install than the hub's. (b) It runs in the seconds between the hub's merge and its exec. Both are rare and show for one call only. Without `tell=False`, every `ham status` would add `node_stale` events from a second process that writes the hub's event log. |
| **B. The serving hub writes its offer to `local/`, and the CLI reads it** | exact in case (a) | about 10 more lines | A stale file after the hub stops. Worth adding only if (a) turns out to matter. |
| **C. The CLI calls the hub's own `/v1/status`** | exactly what the dashboard shows | needs the hub URL and a token on the hub side | Fails when the hub is down, which is when `ham status` is most wanted. |

## Recommendation

Four do tasks, in this order: **R** (the record and fix 2), then **F** (fix 1), then **D** (fix 3) and **S** (fix 4). D and S are independent of R, F and each other.

### R: the per-clone commit record (fix 2)

**Where:** hamstercule/selfupdate.py, and node.py for the `copy into own marker` caller.

- **The file:** `COMMITS = "ham-selfupdate-commits.json"` in `git_common(d)`.
  - Its form is `{sha: {"state": "trying"|"ok"|"failed", "why": str, "at": int, "pid": int}}`.
  - Write it with tmp plus `os.replace` in the same directory, and keep the 20 newest.
  - Helpers: `commit_state(d, sha) -> dict|None` (no lock: the replace is atomic), and `_put_commit(d, sha, **kw)`. The caller must hold `clone_lock`, which is not reentrant (selfupdate.py:151), so call it only from inside existing `with clone_lock` blocks, or take the lock in the caller.
- **Writers:**
  - `switch`, merge branch (moved_head True): `trying`, under the lock it already holds, before the exec.
  - `back`: `failed` with `why`, inside its `clone_lock` block, before `git reset`. This is audit-first: the record says failed before HEAD goes back, so no sibling sees "HEAD old, offer new, no record". Write it also when `moved` is False, because the code failed on this clone either way.
  - `healthy`: `ok` for `head(d)`, only when the phase was `starting`. That covers the node (`reached`), the hub (`Follow.served`) and the executor (executor.py:219) without changing them.
  - `Keep.take`: `failed` only when `trial()` failed. Do not record a failed fetch or "does not follow": those are about the process, not the commit.
- **Readers:**
  - `Keep.wants(want)`: when the record says `failed`, call `fail(self.path, want, f"another ham process on {d} found it broken: {why}")` once, then return False. Now `report()` sends `failed=want`, and the hub's `code_gate` exemption (`failed.get("commit") != offer`) applies.
  - `switch`: under `clone_lock`, if the record says `new` failed, return why, through `fail()`.

**Unit test** (tests/test_node_update.py, next to `test_a_sibling_finds_the_clone_moved…`):

1. Two `Keep`s on one clone; `first.take(c2)` with `exec_again` patched; then `back(first.path, "boom")` resets.
2. Assert `second.wants(c2)` is False.
3. Assert `second.report()["failed"]["commit"] == c2`.
4. Assert `switch(second.path, c2, …)` returns a reason without merging, and HEAD stays at c1.

### F: lock-free follow onto an `ok` HEAD (fix 1)

**Where:** `Node.move` (node.py:1238), plus a no-merge entry in selfupdate.py.

1. Add `selfupdate.join(path, new, d, running) -> str`. Under `clone_lock`: if `head(d) != new`, or `commit_state(d, new)` is not `ok`, return why, **without** calling `fail()`, because the next pass retries. Otherwise write the marker `{phase: switching, to: new, from: running, moved_head: False}` and `exec_again()`. It never merges, so it needs no exclusive lock.
2. In `Node.move`, after the `pool.moving` and room checks, before `try_exclusive_active`:

   ```python
   if selfupdate.head(self.keep.d) == want:
       st = selfupdate.commit_state(self.keep.d, want) or {}
       if st.get("state") == "ok":
           why = selfupdate.join(self.keep.path, want, self.keep.d, running=self.keep.commit)
           ...say why once, return 2
       if st.get("state") == "trying" and time.time() - st.get("at", 0) < SIBLING_GRACE:   # 300 s
           ...say "waiting for a sibling process to finish starting <want>" once (pool.waiting), return 2
       # no record, or a stale `trying`: today's exclusive path
   ```

**Unit tests:**

- **A sibling holds `Active` and HEAD is at c2 with the record `ok`.** This is the reverse of `test_a_sibling_process_at_work_holds_the_move_off_without_failing_it`. Expect: `exec_again` is called within 2 passes, the marker says `moved_head: False`, and no "waiting for another ham process" line.
- **The same with the record `trying`.** Expect no exec and one "finish starting" line.
- **The same with the record `trying` and `at` 301 s old.** Expect the old "waiting for another ham process" line.

### D: dirty at the offer is lagging (fix 3)

**Where:** `Keep.report` (selfupdate.py:544), `Hub.record_code` and `Hub.node_stale` (hub.py), and the comment at hub.py:1103.

- `Keep.report` adds `"dirty": bool`, true when `git status --porcelain --untracked-files=no` in `self.d` is non-empty. Reuse the call `unmovable()` already makes, for example by splitting out a `dirty_paths(d)` helper that both use, so there is one git call. The point is a boolean on the wire.
- `record_code` keeps `dirty = code.get("dirty") is True or (isinstance(unmovable, str) and "uncommitted changes" in unmovable)`, and adds it to `key`.
- `node_stale`: after the commit checks, `if rec.get("dirty"): why = f"uncommitted changes on {commit[:10]}"` and return `(True, why)` through the same event path. The event key `(node, commit, want)` stays.
- Rewrite the `on_want` comment to say exactly this, and keep the class docstring of `StaleNodeGating` as it is (it already agrees).

**Unit test** in `StaleNodeGating`:

- Add `DIRTY_AT = {"commit": OFFER, "failed": None, "unmovable": "/x has uncommitted changes (hamstercule/gitio.py)"}`.
- With alice `UP` pinged online, carol `DIRTY_AT` gets no lease within `spread_seconds`, then alice gets it.
- With alice offline, carol gets one lease.
- `/v1/status` shows carol with `stale: true` and `stale_why` starting "uncommitted changes on".

### S: the hub's `ham status` (fix 4)

**Where:** cli.py `cmd_status` (:612) and `_code_mark` (:648), plus a `tell=True` keyword on `Hub.node_stale` and `code_view`.

- Add `_status_hub(ws)`: `h = hubmod.Hub(ws.root); h.follow = selfupdate.Follow(h, out=lambda *_: None); return h`. Use it for both the `--json` path and the text path.
- In the text path: `codes = {k: h.code_view(k, seen, now, tell=False) for k in members}`.
- `status_json` gets a `tell` argument too, or the CLI sets `h._stale_told` so that nothing is told. The keyword is cleaner.
- `_code_mark`: `("stale: " + c["stale_why"]) if c.get("stale") and c.get("stale_why") else "stale"`. The joined-clone path gets the reason from `/v1/status` with no other change.

**Unit test:**

- Set up a `BoardTeam` hub with a legacy member (registered without `code`, see K087) and a `DIRTY_AT` member.
- Patch `selfupdate.Follow` to return `SimpleNamespace(offer=OFFER)`, as `StaleNodeGating.setUp` does for `hub.follow`.
- Assert that `ham status` prints `(stale: no code commit reported (pre-update node))` for the legacy member, and the dirty reason for the other.
- Assert that the number of `node_stale` events is unchanged after two `ham status` calls.

### What to measure: rolling.py, changed and rerun once after all four land

Run it with `ham compute run --heavy`, from T091's harness (K089). Ship `git archive` tarballs of the new ham/main and of 9e96d04.

| fix | change to the scenario | criterion | T091 baseline |
|---|---|---|---|
| 1 | Part 2a as is, and a variant where b's fake agent sleeps 120 s, so that b's task outlasts a's by far | a reports C2 at most 5 s after it is idle and HEAD is at C2. No "waiting for another ham process" line in a.log for C2. a's marker says `moved_head: false`. Exactly one `moved_head: true`. 0 leases to C1. | a idle 24.3 s (28.36 → 52.70) |
| 1 (hazard) | C3' raises after the first hub round trip plus `sleep 5`, so the canary window is wide; both nodes idle when it lands | a never logs `running <C3'>`. a's marker has `failed=C3'` copied from the record. a takes the next task. The a process is alive at the end. | (new: under fix A alone, a would exec onto C3' and exit) |
| 2 | Part 2b as is | Exactly one "moving to 985…" line across a.log and b.log (T091: 2). a reports `failed=C3` within one poll of hearing C3. The record in `<common>/ham-selfupdate-commits.json` says C3 `failed`. Both complete their next task. | C3 checked out twice, both `moved_head: true` |
| 3 | Part 3 with a and b idle, post 2 tasks | T005 and T006 go to a and b; 0 to dirty within `spread_seconds`. Alone, dirty takes T007 within 15 s + 20 s idle poll. One `node_stale` event for (dirty, C2, C2). `/v1/status` dirty `stale: true`. | T005 → dirty while b idle |
| 4 | Part 3 `ham-status-hub.txt` | The legacy line ends `(stale: no code commit reported (pre-update node))`. The dirty line shows its reason. `node_stale` events counted before and after the two `ham status` calls are equal. | legacy line has no mark |

Also rerun `tests/run.py -j 16` (T091: 506 OK) and `test_node_update` five times.

### Verified vs inferred

- **Verified:**
  - Line numbers, code paths and lock semantics in this worktree at 53bc0b3.
  - The T091 timings and markers quoted above (read from its logs).
  - flock conversion is not atomic (man page).
  - Python's close-on-exec releases the locks on `exec_again` (selfupdate.py:169-170 says so; man7 says flock locks survive `execve` only while an fd refers to them).
- **Inferred, not run:**
  - The canary-window failure of fix A.
  - The `code_gate` deadlock without the marker copy.
  - `ham status --json` writing `node_stale` events when a floor is set.
  - Every effort estimate.

  I ran no code: this task changes nothing, and the scenario reruns belong to the build and test tasks.
- **Remaining gap, outside this track:** siblings serving *different hubs* from one clone. One process's drain does not stop the other's tasks, so the exclusive path can still starve. Also, `agent_measure` events do not say the node's `dirty` state. The live-ab track may want to stamp `code_view` onto them, so that dirty-node samples can be excluded even when a dirty node works alone.

## Sources

- T091 report, `files/rolling.py`, `files/scenario/{a,b}.log`, `selfupdate-{a,b}.json`, `node_code.json`, `ham-status-hub.txt`. Read in full or the relevant parts, in this workspace.
- K091 Loop 2 feedback (`ham read K091`), read in full. K090, K089, K071, K087, K070, K062, K063, through `ham read` and `ham recall`, read in full as library entries.
- Code at 53bc0b3: hamstercule/selfupdate.py (read in full), node.py:50-100, 540-560, 750-770, 1015-1265, hub.py:346-400, 775-800, 1077-1172, 1478-1605, cli.py:590-655, 1880-1980, httpd.py:160-200, 1130-1225, and tests/test_node_update.py:100-160, 460-495, 620-760.
- flock(2) Linux manual page, https://man7.org/linux/man-pages/man2/flock.2.html. I read the relevant sections through `ham fetch`: lock conversion is not atomic; locks belong to the open file description and survive `execve` only through an inherited fd.
- KL, Korenkov, Thakore, Hegre, "Making Deployments Safe at Meta: Health Checks for Continuous Change-Safety", arXiv:2608.20513, https://arxiv.org/abs/2608.20513v1. I read the first 20 000 of 49 079 characters (abstract, introduction, tiered and phased rollouts: a small canary phase must pass health checks before the next phase, which bounds the blast radius). Text in `files/meta-healthchecks.txt`.
- Qin et al., "Audit-First Rollback Semantics for Safety-Critical Deployment Pipelines", arXiv:2609.00406, https://arxiv.org/abs/2609.00406v1 (K063). I read the abstract and introduction: revert live state to the record's last consistent point before writing any terminal record. Text in `files/audit-first.txt`.
- Kubernetes, "Update a Deployment Without Downtime", https://kubernetes.io/docs/tasks/run-application/update-deployment-rolling/. Search summary only, not read: a new pod must pass its readiness check before old pods go. I cite it only as the general pattern behind the health gate.
- Zhang et al., SOSP 2021 (K062), https://yonglezh-purdue.github.io/files/sosp21-upgrade.pdf. Only the library entry's summary, not re-read.
- `rsrc`: not installed here, so I read no X, HN, Reddit or YouTube posts. `ham search --arxiv` worked; 4 queries gave mostly unrelated results (plasma physics, metastable failures) besides the two papers above.
