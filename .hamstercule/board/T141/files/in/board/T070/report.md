# Loop 2 `node-update`: Research Report

## Short answer

Extend Hamstercule's existing `selfupdate.Keep` + `Follow.bundle()` lifecycle from compute executors (`executor.py`) to standing worker nodes (`ham agent`), with four targeted additions required by worker-node topology and Loop 1's failure modes:

1. **Shared-clone-safe self-update (`selfupdate.py`, `node.py`, `cli.py`)**: Keep each node's provisional state machine marker in its private `.ham-node/host/selfupdate.json` (never agent-writable `var/`), coordinate in-place fast-forwards/rollbacks on `HERE` across co-located worker processes (`claude`, `codex`, `agy` sharing one clone) via a POSIX `flock` reader/writer barrier (`LOCK_SH` held while tasks run, `LOCK_EX` taken to fetch/merge/reset) plus a `moved_head` guard and audit-first rollback error preservation, refuse self-update when `HERE` is dirty or is the joined project clone itself (`HERE == self.proj`), and re-raise first-cycle exceptions in `Node.serve()` while `selfupdate.starting()` is true so broken code actually rolls back instead of being swallowed by `node.py:1025`.
2. **Member bundle endpoint & commit propagation (`hub.py`, `httpd.py`)**: Expose `GET /v1/code` (authenticated to any valid member token, streaming `Follow.bundle()`) and return `"code": {"commit": follow.offer}` on `on_want`, `on_beat`, and `GET /v1/tasks` so both busy and idle nodes notice landings within seconds.
3. **Commit reporting & stale-node visibility (`node.py`, `hub.py`, `httpd.py`, `cli.py`)**: Have nodes report `code = keep.report()` (plus `draining` and `unmovable` reasons) on `register`, `want`, `beat`, and `ping`, stored in unpublished `.hamstercule/local/node_code.json` (zero extra `ham/state` commits, no collision with task-keyed `live.json`). Surface commit, draining, update failure, and `stale` status in `/v1/status`, HTML dashboard (Members table and Agent cards), `ham status`, and a deduplicated `node_stale` event.
4. **Preventing stale prompt overwrites & silent telemetry loss (`hub.py`, `node.py`)**: (a) On `on_want`, include `"hub_paths": {"root", "ham"}` so `Node.prepare()` localizes the hub-rendered `.hamstercule/prompts/<tid>.md` for board tasks by rewriting only those two paths outside `<task-text>` instead of regenerating the prompt with stale templates (zero edits outside track scope—`board.py` and `render.py` stay untouched for `context-v2`); (b) in `on_want`, withhold new leases from a self-update-capable node that is behind `follow.offer` (triggering immediate update before taking work), prefer up-to-date nodes over stale/unmovable nodes when up-to-date nodes are online, and add an opt-in hub floor (`ham hub require-code <sha|hub|off>`) to hard-block legacy pre-`node-update` nodes (like T045) once at least one updated node is live.

One manual pull-and-restart of the existing T045 (`9e96d04`) worker nodes is unavoidable for initial cutover because T045 has no self-update client; after that restart, every subsequent landing reaches clean worker nodes automatically, and any stale or dirty node is immediately visible on the hub rather than misread as zero telemetry.

---

## Prior art

### What this run already built and tried

*Verified from the repository and library (`ham recall`, `.hamstercule/library/INDEX.md`, `.hamstercule/ledger.md` — ledger is currently empty):*

- **Hub & compute-executor self-update (`80cc7f6`, T017; `7b28732`, T041; `K015`)**:
  - `hamstercule/selfupdate.py` (406 lines) implements `Follow` (hub side) and `Keep` (executor side). On a run whose project is Hamstercule itself (`MARKERS = ("hamstercule/hub.py", "bin/ham")`, `[team] self_update = true` default in `ws.py:46`), `Follow.poll()` fetches `refs/heads/ham/main` into `HERE`, verifies `unmovable(HERE)` and `follows(HERE, old, new)`, runs `trial(HERE, new)` in an unpacked temporary directory (importing every submodule and running `cli.main(["--help"])`), then at a safe point (`hub.busy.acquire(blocking=False)` in `httpd.py:1147`) stops serving, publishes, calls `switch()` (`git merge --ff-only`, writes `local/selfupdate.json` with `phase="switching"`, calls `os.execv` via `exec_again()`). On boot (`cli.py:744`), `boot()` transitions `switching -> starting`; if the process exits or raises before `follow.served(None)` calls `healthy()`, `boot()` or `crashed()` calls `back()` (`git reset --keep old` and `exec_again()`).
  - `hamstercule/executor.py` (lines 140–244) and `cli.py:190–209` reuse `Keep` for compute executors: `beat()` reports `code: self.keep.report()` and `draining: self.draining`; `hub.py:2038–2048` returns `code: {"commit": follow.offer}` on `/v1/compute/beat` and serves `follow.bundle()` on `POST /v1/compute/code` (restricted to `self.compute.executor_of(node)` — returns HTTP 403 for worker nodes). `compute.py:330–339` and `httpd.py:422–428` display each executor's commit, draining status, and update failure on the dashboard.
  - **`K015` (T032, adopted; fixed in T041 `7b28732`)**: Confirmed that `selfupdate.unmovable()` intentionally refuses to fast-forward a dirty checkout (the owner's hand hotfix during T028), records the failure in `selfupdate.json`, shows the banner via `httpd.code_line()`, and automatically recovers once the checkout is clean and a newer commit lands. T041 fixed the cosmetic path-truncation bug in `unmovable()` (`ln.split(None, 1)[-1]`).
  - **`bin/ham` (`80cc7f6`)**: Launches Python with `-c 'import runpy, sys; ...'` and `PYTHONPATH="$root"` (stripping `sys.path[0] == ""`) so `ham` never imports from `cwd`. `selfupdate.argv()` uses `sys.orig_argv` so `os.execv` preserves `-c` and `PYTHONPATH`.
- **Why Loop 1 returned `partly` across all three tracks (`K047`, `K044`, `K050`, `K053`)**:
  - `K047` (T067/T062) and `K050` (T067) documented that worker nodes (`ham agent`) never call `selfupdate.boot()` or `Keep`. All three laptop worker nodes (`claude`, `codex`, `agy`) were started with `PYTHONPATH=/home/thinkies/NewGit/hamstercule` at `9e96d04` (T045), sharing one clone on disk.
  - Because they stayed on T045, `events.jsonl` received 0 `agent_measure` events (T064), live `AGENTS.md` files contained no code map (T061), and `node.py:726` (verified in `git show 9e96d04:hamstercule/node.py` and still present in `HEAD:hamstercule/node.py:712–726`, introduced in `645515e`) unconditionally re-rendered `.hamstercule/prompts/<tid>.md` locally via `self.prompt(...)`, overwriting the hub's T060 `## Where to start` seed section on live tasks.
  - `K053` (Loop 1 feedback, Next #1 and Lessons #1–#2) identified worker-node self-update and heartbeat commit visibility as the #1 prerequisite for Loop 2.

### External literature and production systems

*Research note: `rsrc` is not installed in this environment (`which rsrc` returned not found), and `ham search` (DuckDuckGo) hit a bot check on its third query; all external evidence below comes from arXiv (`ham search --arxiv`, `ham fetch arxiv:ID`), built-in web search, and direct `ham fetch` of primary PDFs and upstream source files.*

1. **Empirical study of distributed upgrade failures — Zhang et al. (SOSP '21, `K062`)**:
   - Analyzed 123 real-world upgrade failures across 8 distributed systems (Cassandra 44, HDFS 38, HBase 13, Mesos 8, YARN 8, Kafka 7, ZooKeeper 4, MapReduce 1).
   - **Verified numbers (read in full, Sections 1–6)**:
     - **67% (82/123)** of upgrade failures are catastrophic (vs 24% of ordinary bugs); **28% (34/123)** brought down the whole cluster; **63% (70/112)** escaped into production before being caught.
     - **63% (77/123)** are caused by incompatible cross-version interaction (60% persistent data, 40% network messages; ~2/3 syntax, ~1/3 semantics). Roughly **2/3 of semantic incompatibilities (16/27)** stem from incomplete version checking and handling.
     - **33%** are broken upgrade operations (unexpected interaction between upgrade and live operations, such as upgrade latency exceeding heartbeat windows or synchronous cleanup colliding with active work).
     - **100%** of studied upgrade failures trigger with `<= 3` nodes (**57%** with 1 worker node loading persistent state across versions; **43%** with 2 nodes exchanging cross-version messages).
   - **Direct lessons for Hamstercule**: Carry a distinct version identifier (the exact git commit SHA) on *every* cross-version message (`register`, `want`, `beat`, `ping`), keep every new wire field optional so old nodes and new hubs interoperate cleanly, do not rely on a stale worker to re-interpret/re-render hub-owned schema additions (such as prompts), and write 2-node rolling-upgrade tests (`old node <-> new hub`, `draining node -> exec -> new node`) in `tests/test_node_update.py`.
2. **Audit-first rollback semantics & provisional state machines — Qin, Luan, Yang, & Li (2026, arXiv:2609.00406v1, `K063`)**:
   - Formalizes deployment pipelines into *committed* states (where live state and recorded status agree) and *provisional* states (active-but-not-yet-promoted, carrying an explicit rollback closure and a bounded deadline).
   - **Verified numbers (read in full, Sections 1–9 & Appendix A)**: Across 1,200 fault-injection trials (12 injection points spanning metrics/poll crashes, rollback-internal errors, and store/race failures × 50 trials × 2 postures), audit-first rollback achieves **100% audit/live-state coherence (600/600, Wilson 95% CI [0.994, 1.000], p95 <= 335 ms)** vs **33% (200/600, 95% CI [0.297, 0.372])** for fail-open.
   - **Direct lessons for Hamstercule (verified against `selfupdate.py` and `node.py`)**:
     - Exposes a real coherence bug in `selfupdate.back()` (`selfupdate.py:180–185`): when `git reset --keep old` fails (`rc != 0`), `back()` still writes `phase="ok"` and stores only the original `why` in `failed`, omitting the rollback failure; worse, `Keep.report()` (`selfupdate.py:367`) hides `failed` whenever `failed["commit"] == self.commit`, which is true when rollback failed! Live state is still on `new`, while status hides the error (Qin et al.'s Failure Mode B).
     - Exposes a bounded-deadline violation in `Node.serve()` (`node.py:1025–1027`): `except Exception` catches and retries forever every 15 s, meaning a newly restarted node whose first serve pass raises `AttributeError`/`TypeError` would dwell in `phase="starting"` indefinitely instead of rolling back (Failure Mode A).
3. **GitHub Actions Runner self-update (`actions/runner`: `SelfUpdater.cs`, `SelfUpdaterV2.cs`, `update.sh.template`, `Runner.cs`, read in full)**:
   - Uses control-plane-driven refresh messages (`AgentRefreshMessage` / `RunnerRefreshMessage`), downloads and unpacks into versioned sibling directories (`bin.<ver>`, `externals.<ver>`), drains active jobs (`await jobDispatcher.WaitAsync(token)`), spawns an out-of-process shell script (`update.sh.template`) that waits for the runner PID to exit (`/proc/$pid`), swaps directory symlinks (`./bin -> bin.<ver>`), keeps 1 old version as backup (`_numberOfOldVersionsToKeep = 1`), and restarts.
   - Notably, `update.sh.template` has extensive platform-specific complexity (PID polling, symlink/junction replacement, macOS Node fallback repair, `.succeed`/`.failed` sentinel logs) specifically because Windows cannot overwrite running executables in place and `.NET` services exit-and-relaunch rather than `os.execv`.
4. **Gunicorn graceful `reexec` (`gunicorn/arbiter.py`, read `reexec`/`reload` in full)**:
   - Demonstrates the Unix Python `os.execvpe` reload pattern: restore clean original environment (`env_orig`), preserve working directory, flush/manage descriptors, and re-exec the Python interpreter in place.
5. **Distributed worker version-skew handling (Temporal Build IDs, Buildkite agent health checks, GitLab Runner `unhealthy_requests_limit` — web search summaries only)**:
   - Production orchestrators avoid silent mixed-version corruption by attaching explicit worker version/build IDs to heartbeats and task-poll RPCs, surfacing stale workers in health/status UIs, and routing or gating task queues by worker version rather than letting stale workers silently drop new fields.

---

## Approaches compared

### Dimension A: Code update & process restart mechanism for worker nodes

| Criterion | A1: Direct `Keep` in-place `HERE` (exact copy of `executor.py`, no shared-clone lock) | A2: Shared-clone-safe `Keep` in-place `HERE` (`LOCK_SH`/`LOCK_EX` barrier + per-node `host/selfupdate.json` + `moved_head`) | A3: Per-node immutable release cache (`.ham-node/host/code/<sha>` + atomic symlink + `PYTHONPATH` re-exec) | A4: External supervisor / cron `git pull` + `systemctl restart` |
|---|---|---|---|---|
| **Evidence / precedent** | Already proven for single-process `executor.py` (`80cc7f6`, `test_compute_cluster.py:352`) | Extends `selfupdate.py` + POSIX `flock` + Qin et al. (`K063`) audit-first rollback | GitHub Actions `bin.<ver>` (`SelfUpdater.cs`, `update.sh.template`) + POSIX atomic symlink swap | Standard ops pattern (`deploy/README.md` manual command) |
| **Multi-node on one laptop (`claude` + `codex` + `agy` sharing `HERE`, `K047`/`K050`)** | **Fails**: First idle node mutates `HERE` under busy siblings' feet (lazy imports & `prompts/*.md` template reads split-brain); concurrent `git fetch`/`merge` hit `index.lock`; second node sees `head(HERE) == want` and overwrites `from = want` breaking rollback; shared marker collides on `switching -> starting` | **Safe**: Active tasks hold `LOCK_SH`; all co-located nodes on the Hamstercule run drain simultaneously; first idle node acquires `LOCK_EX`, moves `HERE` once (`moved_head=True`), and `exec_again()`s; siblings acquire `LOCK_EX`, see `head(HERE) == want`, keep `from = self.commit` (`moved_head=False`), and `exec_again()` cleanly | **Safe (best isolation)**: Each process runs from its own immutable `<sha>` tree; zero cross-process wait even if one sibling runs a 40-min task | **Fails / disruptive**: Restarts interrupt active tasks unless integrated with node drain API; does not handle plain background processes or macOS uniformly |
| **Interactive CLI (`ham status`, `ham metrics`)** | Updates `~/hamstercule` automatically | Updates `~/hamstercule` automatically (fixes K050 where laptop `ham metrics` was stuck on T045) | **Leaves `~/hamstercule` stale** unless `bin/ham` is modified to follow a symlink/pointer (outside track scope) | Updates `~/hamstercule`, but requires manual setup per host |
| **Service managers (`systemd`, `launchd`, `service.py` `agent.pid`)** | `os.execv` preserves PID & `/proc/<pid>/stat` `starttime`; works with all 3 | Same: `os.execv` preserves PID & `starttime`; `systemd`/`launchd` crash-loop restarts trigger `boot()` rollback | **Breaks cold-start rollback** unless `bin/ham` reads active slot: after `systemd` restart, `bin/ham` boots `HERE` instead of `<sha>`, bypassing `boot()` | Requires separate systemd timer / cron / launchd plist per OS |
| **Dirty / developer checkouts (`K015`)** | Respects `unmovable(HERE)` | Respects `unmovable(HERE)` **and** `HERE == self.proj` (prevents mutating a developer's joined project repo) | Would silently diverge from a developer's local edits in `HERE` unless gated by `unmovable(HERE)` anyway | Fails on dirty checkouts with noisy cron errors |
| **Implementation cost & scope fit** | Small (~120 LOC), in scope | Moderate (~250–350 LOC across scoped files, stdlib-only, zero `bin/ham` edits) | Large (~500+ LOC, needs `bin/ham` changes outside scope, cache GC, `0700` permission care for child `ham` commands) | Out of scope (external deploy scripts, non-portable across laptop setups) |
| **Main failure mode** | Corrupts co-located multi-agent laptops (`claude`+`codex`+`agy`) | **Cross-project starvation**: if another `ham agent` process on the *same* `HERE` works a *non*-Hamstercule project with continuous back-to-back tasks (`parallel >= 2`), its `LOCK_SH` can delay `LOCK_EX` until it hits an idle gap (mitigated by clear status reporting + bounded wait/retry) | Cold-start mismatch with `bin/ham` + stale interactive CLI + cache accumulation | Kills in-flight agents or never triggers on unmanaged terminals |

**Verdict on Dimension A:** **A2** is the clear winner for Hamstercule. A1 is unsafe on the exact 3-node laptop topology (`claude`, `codex`, `agy` sharing `~/NewGit/hamstercule`) documented in `K047`/`K050`. A3 has strong theoretical isolation (and is worth keeping in mind if multi-project `LOCK_SH` contention ever becomes a real problem), but breaks cold-start rollback and leaves interactive `ham` stale unless `bin/ham` (outside track scope) is rewritten. A2 stays 100% inside the track scope, reuses `selfupdate.py` + `Follow.bundle()`, keeps interactive `ham` current, and closes every shared-`HERE` race condition.

### Dimension B: Stale-node handling & prompt-overwrite prevention

| Criterion | B1: Visibility-only (passive warning on hub) | B2: Hard commit-equality gate (hub rejects `on_want` if `commit != hub`) | B3: Tiered gate + `node.py` hub-prompt localization (Recommended) |
|---|---|---|---|
| **Stops stale self-update-capable nodes from taking tasks before updating?** | No — an idle node can grab a 30-min task on the same `want` reply that tells it to update | Yes | **Yes** — `on_want` returns `leases=[]` + `code={"commit": follow.offer}` whenever a node reports a clean, non-failed commit behind `follow.offer` |
| **Respects dirty developer checkouts (`K015`) & avoids self-host deadlock?** | Yes | **No** — locks out developers with local edits and deadlocks the entire run if all nodes are T045 or if an update fails `trial()` | **Yes** — nodes reporting `unmovable` or `failed` for `follow.offer`, or legacy T045 nodes (unless strict floor enabled), are NOT deadlocked; hub prefers up-to-date nodes when available and exposes opt-in `ham hub require-code` to block legacy nodes once an updated node is live |
| **Prevents future stale/dirty nodes from overwriting hub-rendered prompts (`node.py:726`)?** | No | Only by banning stale/dirty nodes altogether | **Yes** — `on_want` returns `hub_paths: {root, ham}`; `Node.prepare()` localizes the hub's `.hamstercule/prompts/<tid>.md` in place for board tasks (outside `<task-text>`) instead of re-rendering with stale local `board.py`/`render.py` |
| **Scope fit** | In scope (`hub.py`, `httpd.py`, `cli.py`) | In scope | **100% in scope** (`hub.py`, `node.py`, `httpd.py`, `cli.py` — zero edits to `board.py`, `render.py`, or `ws.py`, avoiding any conflict with `context-v2`) |
| **Evidence** | Fails Loop 1 feedback Next #1 (stale nodes still silently run tasks without measures) | Violates `K015` dirty-checkout invariant and Zhang et al. (`K062`) rolling-upgrade availability | Combines Zhang et al. (`K062`) version-checked routing + optional wire fields with zero-deadlock rolling cutover |

**Verdict on Dimension B:** **B3** solves all three operational cases cleanly: (1) clean nodes update *before* leasing new work, (2) dirty/developer nodes keep working without silently wiping hub-rendered prompts and are flagged clearly on the dashboard, and (3) legacy T045 nodes are flagged immediately on dashboard/`ham status`/`events.jsonl` and can be hard-gated via `ham hub require-code` once updated nodes are up.

---

## Recommendation

Build **Approach A2 + B3**: shared-clone-safe `selfupdate.Keep` for standing worker nodes, member bundle serving on `GET /v1/code`, unpublished per-node commit tracking and stale-node visibility on the hub, hub-prompt localization in `Node.prepare()`, and tiered stale-node gating in `Hub.on_want()`.

### Concrete design by file (all within track scope)

#### 1. `hamstercule/selfupdate.py`
- **Clone-level coordination locks (using `git rev-parse --git-common-dir`)**:
  - Add helper `_git_common(d) -> Path | None` to locate the clone's git common directory.
  - Add `active_lock(d)` (context manager / acquire-release helper): opens `<git-common-dir>/ham-selfupdate-active.lock` and holds `fcntl.flock(fd, LOCK_SH)` while a worker process has active tasks (`pool.used > 0`), releasing on idle.
  - Add `clone_lock(d, blocking=True)` on `<git-common-dir>/ham-selfupdate.lock`: taken with `LOCK_EX` around `git fetch`, `git merge --ff-only`, and `git reset --keep` in `Follow.poll()`, `Keep.take()`, `switch()`, and `back()` so co-located hubs/nodes never collide on `.git/index.lock`.
  - Add `try_exclusive_active(d) -> fd | None`: tries `LOCK_EX | LOCK_NB` on `ham-selfupdate-active.lock` before mutating `HERE` in `switch()` / `back()`. If `BlockingIOError`, a sibling process on the same `HERE` still has an in-flight task — return a transient `"another ham process in <d> is finishing a task"` message WITHOUT calling `fail()` (so the node stays `draining`, takes no new tasks, and retries in a few seconds).
- **Safe `Keep` enhancements (backward-compatible with `executor.py`)**:
  - Add optional `proj=None` parameter to `Keep.__init__(self, workdir, d=HERE, out=print, proj=None)`.
  - Add `Keep.why_unmovable() -> str`: checks `unmovable(self.d)`, and if `self.proj` is set and `self.d.resolve() == Path(self.proj).resolve()`, returns `f"{self.d} is the joined project clone itself"`.
  - Update `Keep.report()` to include `"unmovable": why or None` alongside `"commit"` and `"failed"`.
  - **Audit-first rollback coherence (`K063`)**:
    - In `switch(path, new, d=HERE, running=None)`: accept `running` (the commit this process actually started on, `self.commit`). Under `clone_lock(d)`: read `cur = head(d)`.
      - If `cur == new` (a sibling or hub already fast-forwarded `d` to `new`): do NOT run `git merge --ff-only`; write `path` with `{"phase": "switching", "from": running or cur, "to": new, "moved_head": False, "at": ...}`, release lock, and call `exec_again()`.
      - Otherwise: verify `unmovable(d)` and `follows(d, cur, new)`, run `git merge -q --ff-only new`, write `path` with `{"phase": "switching", "from": cur, "to": new, "moved_head": True, "at": ...}`, release lock, and call `exec_again()`.
    - In `back(path, why, d=HERE, out=print, restart=True)`:
      - Read `moved = m.get("moved_head", True)` (default `True` for backward compatibility with existing hub/executor markers).
      - Only run `git reset -q --keep old` when `moved` is `True` and `old` is present and `head(d) == new` (under `clone_lock(d)` and after checking no active sibling holds `LOCK_SH`).
      - If `git reset` fails (`rc != 0`) or rollback was skipped because another process moved `HERE`, record `failed={"commit": new, "why": f"{why} (rollback failed: {err})"[:600], "at": now, "rollback_failed": True}` in `path` *after* the git attempt (audit-first).
      - In `Keep.report()` and `Follow.status()`: do NOT suppress `failed` when `failed.get("rollback_failed")` is True, even if `failed["commit"] == self.commit`.
- **`Follow.bundle_path()` helper**:
  - Factor out bundle creation in `Follow.bundle()` into `Follow.bundle_path() -> Path` (creating/caching `local/code-<offer[:12]>.bundle` under `self.bundling` lock) so `httpd.py` can stream it cleanly with `shutil.copyfileobj` while `Follow.bundle() -> bytes` remains unchanged for callers/tests.

#### 2. `hamstercule/hub.py`
- **Unpublished per-node code tracking (`local/node_code.json`)**:
  - Add `Hub.node_codes() -> dict` and `Hub.record_code(node, code, draining=None, now=None)`:
    - Validates `code` defensively (optional dict with `commit` matching `HEX40` or `None`, optional `unmovable` str `[:300]`, optional `failed` dict `{commit, why, at, rollback_failed}`), plus `draining: bool`, `t: now`.
    - Stored in `local/node_code.json` (never published, zero `ham/state` commits, never touches task-keyed `local/live.json`). Write only when the node's `(commit, draining, unmovable, failed)` changes (or periodically), keeping disk I/O tiny.
  - Call `self.record_code(node, body.get("code"), body.get("draining"), now)` in `on_register`, `on_want`, `on_beat`, and `on_ping` whenever `isinstance(body.get("code"), dict)` (older T045 nodes omit `"code"` and remain absent/`commit=None` in `node_code.json`, immediately distinguishing them as pre-selfupdate).
  - Add `Hub.code_offer() -> str | None`: returns `follow.offer` if `getattr(self, "follow", None)` has `offer`, else `None`.
  - Add `Hub.node_stale(node, codes=None) -> tuple[bool, str]`:
    - Compares node's reported `commit` against `want = self.code_offer()` (or `selfupdate.head()` when running a Hamstercule repo, and against any configured `min_code_commit` in `local/policy.json` or `ws.cfg["team"].get("min_node_commit")`):
      - If `commit is None`: returns `(True, "no code commit reported (pre-selfupdate node)")` whenever `want` or a floor is active.
      - If `commit == want`: returns `(False, "")`.
      - If `want` is an ancestor of `commit` (`selfupdate.follows(selfupdate.HERE, want, commit)` when `commit` exists locally): returns `(False, "")` (developer checkout *ahead* of hub is not stale).
      - Otherwise: returns `(True, f"running {commit[:10]}, hub runs {want[:10]}")`.
    - Emit a deduplicated `node_stale` event (at most once per `(node, reported_commit, want)` in memory / `local/node_code.json`, formatted in `log_line()`) when an online node is stale so `events.jsonl` and the hub log surface it immediately.
- **Propagate hub commit and hub paths in envelope replies**:
  - In `on_want` (`hub.py:1147`):
    - Include `"code": {"commit": want}` when `want = self.code_offer()` is truthy.
    - Include `"hub_paths": {"root": shlex.quote(str(self.root)), "ham": shlex.quote(str(render.HAM))}` (two small optional strings for `Node.prepare()` prompt localization; ignored by older nodes, never written to `prompts/<tid>.json`).
  - In `on_beat` (`hub.py:1391`):
    - Include `"code": {"commit": want}` when `want = self.code_offer()` is truthy.
  - In `on_ping` (`hub.py:1455`):
    - Include `"code": {"commit": want}` when `want` is truthy.
- **Tiered stale-node lease handling in `on_want`**:
  1. **Self-update-capable lagging node (fast path)**: If `want` is set AND `node` reported `code` with `commit` present AND `stale` is True AND `not code.get("unmovable")` AND not `(failed and failed.get("commit") == want)`: return `{"ok": True, "leases": [], "reason": f"updating to hub commit {want[:10]}", "status": turn.status(), "qualified": bool(member.get("qualified")), "code": {"commit": want}}` immediately (do not lease a new task that would run for 30 min on old code).
  2. **Strict floor (`local/policy.json` `min_code_commit` via `ham hub require-code`, default off)**: If a floor is explicitly set (`"hub"` meaning `self.code_offer()`, or a 40-char SHA) and the node does not meet it (`commit is None` or not descendant of floor): return `leases=[]` with a clear `reason` (`"this node runs stale code; pull and restart onto <sha>"`).
  3. **Up-to-date scheduling preference**: When `node` is stale (e.g., dirty checkout or legacy T045 with strict floor off), add a `better` preference in `on_want` (alongside existing owner/family/hardware preferences at `hub.py:1091–1131`) preferring online, idle, non-stale nodes for `spread_seconds`.

#### 3. `hamstercule/httpd.py`
- **Member code bundle endpoint (`do_GET`)**:
  - Add `GET /v1/code` (authenticated via `self.node()` — accepts any member token, not just cluster executors): if `follow is None or not follow.offer`, return `404`; otherwise stream `follow.bundle_path()` with `Content-Type: application/octet-stream` and `Content-Length` using `shutil.copyfileobj` (same pattern as `/v1/blob/` at lines 874–884).
- **Idle-node update discovery (`GET /v1/tasks`, lines 888–905)**:
  - Include `"code": {"commit": want}` in the `/v1/tasks` JSON response when `want = hub.code_offer()` is truthy so idle nodes waiting in `Node.idle()` notice a hub update within one long-poll cycle (`<= 25 s`) even when the board has zero open tasks!
- **Dashboard & JSON visibility (`status_json`, `agents_now`, `status_html`, `agent_card`)**:
  - In `status_json()` (`members[n]`) and `agents_now()` (`agents[i]`): include `"code": info` (short commit or `None`, `draining`, `unmovable`, `failed`, `stale: bool`, `stale_why: str`).
  - In `status_html()`:
    - Add a `code` column to the **Members** table (`httpd.py:447–453`) mirroring the Compute cluster table (`compute.code_of` style): short commit SHA (or `unknown` for pre-selfupdate nodes), with a warn/bad pill (`stale`, `draining -> <sha>`, `dirty: <why>`, or `failed <sha>: <why>`).
    - In `agent_card()` (`httpd.py:488–518`): show a compact badge on any online agent card that is `stale`, `draining`, or has an update failure.
    - If any *online* member is stale, show a concise warning note right under `code_line(s["code"])` (e.g. `"2 online worker node(s) run stale code (claude-laptop: unknown, ...): restart or check dirty checkout"`).

#### 4. `hamstercule/node.py`
- **Attach `Keep` cleanly without breaking `Node.__new__` tests**:
  - Initialize `self.keep = None`, `self.draining = False`, `self.well = False`, `self.tried = 0.0`, `self._want_code = None`, `self._hub_paths = None` in `Node.__init__` (and handle missing attrs via `getattr` so `tests/test_agents.py:1467` `Node.__new__` tests continue working unchanged).
  - Add `Node.code_report() -> dict`: returns `self.keep.report()` when `self.keep` is set, else `{"commit": selfupdate.head()}` (cached once per process) so even non-self-updating nodes (`ham work`, `ham up`) report their commit to the hub!
  - Send `"code": self.code_report()` (and `"draining": bool(getattr(self, "draining", False))`) in `register()` (`node.py:507`), `ask()` (`node.py:661`), and `beat()` (`node.py:1170`).
  - Add `Node.get_code() -> bytes` (fetches `GET /v1/code` with bearer auth and `timeout=600`, same style as `get_blob()`).
- **Hub-rendered prompt localization (`Node.prepare()`, lines 711–726)**:
  - Save `self._hub_paths = reply.get("hub_paths")` in `Node.ask()` when present.
  - Add helper `_localize_prompt(hub_text, hub_paths, local_root, local_ham) -> str`:
    - Only runs for board tasks (`"item" in rec`) when `path.exists()` and `hub_paths` has valid non-empty `"root"` and `"ham"` strings.
    - Splits `hub_text` around `<task-text>...</task-text>` (using `re.split(r"(<task-text>.*?</task-text>)", hub_text, flags=re.S)`) and replaces `hub_paths["ham"]` -> `shlex.quote(str(local_ham))` and `hub_paths["root"]` -> `shlex.quote(str(local_root))` ONLY in the non-`<task-text>` segments (never modifying untrusted task text!).
    - Falls back to `self.prompt(ws, st, task, rec, rec.get("errors", []))` if `hub_paths` is absent (older hub), `path` does not exist, or it is a round task (`"item" not in rec`, which needs local `draft_trees`).
  - In `Node.reprompt()` (local validation failure): if `path.exists()` and `"item" in rec` and `self._hub_paths`, append/update the `## This is a retry` section on the localized hub prompt rather than discarding hub-rendered sections.
- **Drain, health, and self-update loop in `Node.serve()` (lines 865–1031)**:
  - Add `Pool` coordination hooks (`pool.want_update(commit, node)` / `pool.updating` / `pool.active_lock` for `HERE`) so multi-project `ham agent DIR1 DIR2` drains ALL nodes in the process together before `exec_again()`, and `pool.take()`/`pool.give()` acquires/releases `selfupdate.active_lock(HERE)` (`LOCK_SH`) on the `0 -> 1` and `1 -> 0` transitions!
  - Extract `want = (reply.get("code") or {}).get("commit")` from `ask()` replies, `beat()` replies, and `idle()` (`/v1/tasks`) replies!
    - In `idle()` (`node.py:645–650`): if `now.get("code")` names a commit that `keep.wants(want)` accepts, return `True` immediately so `serve()` exits `idle()` and enters the drain/update path within seconds.
  - **First-cycle health & rollback safety (`K063`)**:
    - Once the first hub round-trip in `serve()` succeeds (`ask()` or `beat()` without exception), set `self.well = True` and call `selfupdate.healthy(keep.path, keep.d)`.
    - In `except Exception as e:` (`node.py:1025`): if `keep` is set and `not self.well` and `selfupdate.starting(keep.path)`, **re-raise `e`** instead of sleeping and looping forever so `cmd_agent`'s `selfupdate.crashed()` rolls back cleanly! (If `self.well` is True or `keep` is None, keep the existing resilient retry loop—preserving `tests/test_agents.py:1465`.)
  - **Drain & switch**:
    - Whenever `keep` is set and `keep.wants(want)` is True: set `self.draining = True` (and mark `pool` draining so no node in this process calls `ask()` for new tasks).
    - While `busy` is non-empty: keep beating (`beat()` reports `draining=True`), do not call `ask()`, wait briefly (`stop.wait(2)`).
    - Once `pool.room() == pool.slots` (zero tasks running in this process):
      - Try `selfupdate.try_exclusive_active(keep.d)`. If busy (a sibling `ham agent` process on the same `HERE` is finishing a task), log once (`"waiting for another ham process in <HERE> to finish its task before updating to <sha>"`) and wait 3 s before retrying.
      - Once exclusive lock is held (and respecting a 60 s retry cooldown on transient network/fetch errors, just like `executor.py:238`): call `keep.take(want, self.get_code)`.
      - If `take()` returns (failed permanently, e.g. `trial` failed or `unmovable`): release lock, clear `draining` if `not keep.wants(want)` so the node resumes work immediately and reports the failure in its next `ask()`/`beat()`.

#### 5. `hamstercule/cli.py`
- **`cmd_agent` (`cli.py:1816–1876`)**:
  - Add `--no-self-update` flag (and honor `HAM_SELF_UPDATE=0`).
  - Before instantiating `Node` (or immediately after resolving `dirs` and `mark = dirs[0] / ".ham-node" / "host" / selfupdate.MARK`), call `selfupdate.boot(mark, out=emit)` when self-update is enabled.
  - Wrap `Node(...)`, `n.use(...)`, `n.ready()`, and thread execution in `try ... except KeyboardInterrupt: selfupdate.interrupted(mark) ... except nodemod.Unauthorized: selfupdate.interrupted(mark) ... except Exception as e: selfupdate.crashed(mark, e, out=emit); raise` (never roll back code on `Unauthorized` or `KeyboardInterrupt`!).
  - Propagate any unhandled exception from a `Node.serve()` thread (when `starting` fails on cycle 1) back to the main thread so `cmd_agent` triggers `selfupdate.crashed(mark, err, out=emit)`!
  - Print the running commit at startup just like `cmd_executor` (`cli.py:201`): e.g. `(code a92090f; follows hub)`.
- **`cmd_up` (`cli.py:468`)**: Keep `keep=None` (explicitly no self-update in single-process local mode).
- **`cmd_status` (`cli.py:613–636`)**:
  - When showing members (from `status_json` on hub or `/v1/status` via HTTP when joined), display each member's reported commit and `(stale)` / `(draining)` / `(dirty)` / `(update failed)` tag so `ham status` surfaces stale nodes at a glance.
- **`ham hub require-code <sha|hub|off>` (`cmd_hub`)**:
  - Optional small hub-side subaction writing `local/policy.json` (`{"min_code_commit": ...}`) so an operator can hard-block legacy T045 nodes once updated nodes are running, without editing protected `config.toml`.

### What to measure to verify it works (`tests/test_node_update.py` + live verification)

1. **Automated unit & integration tests (`tests/test_node_update.py`, run on cluster via `ham compute run`)**:
   - **Full node self-update lifecycle**: Hub on `C1` lands `C2`; standing worker node finishes its in-flight task while `draining=True` (takes no second task), fetches bundle from `GET /v1/code`, runs `trial()`, fast-forwards `HERE`, writes `host/selfupdate.json` (`moved_head=True`), invokes `exec_again` (mocked via `SystemExit`), runs `boot()`, completes first serve cycle, calls `healthy()`.
   - **Failed boot rollback & audit-first coherence (`K063`)**:
     - Crash during `starting` (`boot()` called twice -> rolls back `HERE` to `C1`, records `failed`, skips `C2`, accepts `C3`).
     - First-cycle exception inside `Node.serve()` while `starting` -> re-raised (not swallowed by `node.py:1025`), triggers `crashed()` rollback.
     - Simulated `git reset --keep` failure (`rc != 0`) -> `failed` retains `rollback_failed=True` and is NOT hidden by `Keep.report()`.
     - `Unauthorized` or `KeyboardInterrupt` during `starting` -> does NOT trigger rollback.
   - **Shared-clone multi-process safety**: Two simulated nodes sharing one `HERE` clone (`claude` + `codex`): `codex` holds `LOCK_SH` while busy; `claude` drains and waits without mutating `HERE` or marking `C2` failed; once `codex` finishes and releases `LOCK_SH`, `claude` moves `HERE` (`moved_head=True`), then `codex` sees `head(HERE) == C2` (`moved_head=False`, preserves `from = C1`) and `exec_again()`s without error; neither corrupts the other's `host/selfupdate.json`.
   - **Dirty & developer checkout guards (`K015`)**: Tracked uncommitted edit in `HERE`, unlanded local commit in `HERE`, and `HERE == self.proj` all leave `HERE` untouched, do not drain/loop, and surface `unmovable` in `Keep.report()` and hub `/v1/status`.
   - **Idle-node discovery**: Idle node waiting on `GET /v1/tasks` wakes on `code.commit` even with 0 open tasks.
   - **2-node rolling-upgrade compatibility (`K062`)**:
     - Legacy node (omitting `code` in `register`/`want`/`beat`) is accepted without error, flagged `stale: True` in `/v1/status` and HTML dashboard, emits deduplicated `node_stale` event, loses scheduling tie-break to an updated node, and is rejected with a clear message when `min_code_commit` is enabled.
     - Lagging self-update-capable node calling `want` receives `leases=[]` + `code={"commit": C2}` instead of grabbing a stale lease.
   - **Prompt preservation (`node.py:726`)**: Hub renders a board task prompt containing an extra hub-only section (e.g. `## Where to start` seed or a synthetic future section `## Future Hub Section`); a node running `prepare()` with `hub_paths` preserves that section verbatim while localizing `root` and `ham` paths (including paths with spaces) and leaving `<task-text>` untouched.
2. **Live verification after landing & one-time T045 restart**:
   - Before restarting T045 nodes: `/v1/status` and `ham status` immediately flag all 3 live laptop nodes (`claude`, `codex`, `agy`) as `stale (no code commit reported)` and log `node_stale`.
   - After one manual pull & restart of the 3 nodes: all 3 report `commit == hub_commit` on `/v1/status` (`stale: false`), `AGENTS.md` contains the code map, `do` prompts retain `## Where to start`, and `events.jsonl` records `agent_measure` events.
   - On the next landing (`measure-v2` or `context-v2`): all 3 nodes drain in-flight work, self-update onto the new commit automatically without manual intervention, and report the new commit within one task duration + 60 s.

### Verified facts vs. inferences & gaps

- **Verified directly**: All file paths, line numbers, code behavior (`selfupdate.py`, `executor.py`, `node.py`, `hub.py`, `httpd.py`, `cli.py`, `board.py`, `render.py`, `service.py`, `bin/ham`, `deploy/ham-agent@.service`, `test_compute_cluster.py`, `test_agents.py`, `test_rounds.py`), `git show 9e96d04:hamstercule/node.py`, `git show 80cc7f6`, `git show 645515e`, repo pack size (`5.65 MiB` via `git count-objects -vH`), library entries `K015`/`K044`/`K047`/`K050`/`K053`, and full texts of Zhang et al. (`K062`), Qin et al. (`K063`), and `actions/runner` `SelfUpdater.cs`/`update.sh.template`.
- **Inferences**: Cross-project `LOCK_SH` contention behavior on a shared `HERE` clone is reasoned from POSIX `flock` semantics and `Pool` structure, not benchmarked live; plain-background-process `agent.pid` preservation across `os.execv` relies on Linux `execve(2)`/`proc(5)` semantics (should be exercised in `tests/test_node_update.py` on Linux).
- **Could not inspect**: Live running processes on the owner's laptop (not inspected outside worktree), and X/HN/Reddit/YouTube threads (`rsrc` is not installed here).

---

## Sources

- **Zhang, Y., Yang, J., Jin, Z., Sethi, U., Rodrigues, K., Lu, S., & Yuan, D. (2021).** *Understanding and Detecting Software Upgrade Failures in Distributed Systems.* SOSP '21. https://yonglezh-purdue.github.io/files/sosp21-upgrade.pdf — **Read in full** (Sections 1–6 via `ham fetch`; shared as `K062`).
- **Qin, X., Luan, S., Yang, C., & Li, Z. (2026).** *Audit-First Rollback Semantics for Safety-Critical Deployment Pipelines.* arXiv:2609.00406v1. https://arxiv.org/abs/2609.00406v1 — **Read in full** (Sections 1–9 and Appendix A via `ham fetch`; shared as `K063`).
- **GitHub Actions Runner (`actions/runner`).** `SelfUpdater.cs` (https://raw.githubusercontent.com/actions/runner/main/src/Runner.Listener/SelfUpdater.cs), `SelfUpdaterV2.cs` (https://raw.githubusercontent.com/actions/runner/main/src/Runner.Listener/SelfUpdaterV2.cs), `update.sh.template` (https://raw.githubusercontent.com/actions/runner/main/src/Misc/layoutbin/update.sh.template), and `Runner.cs` (https://raw.githubusercontent.com/actions/runner/main/src/Runner.Listener/Runner.cs) — **Read in full** (`SelfUpdater.cs`, `update.sh.template`) and relevant self-update sections (`SelfUpdaterV2.cs`, `Runner.cs`) via `ham fetch`.
- **Gunicorn (`benoitc/gunicorn`).** `gunicorn/arbiter.py` (https://raw.githubusercontent.com/benoitc/gunicorn/master/gunicorn/arbiter.py) — **Read `reexec()` and `reload()` sections** via `ham fetch`.
- **Internal Hamstercule library & repository**: `K015` (T032), `K044` (T062), `K047` (T067/T062), `K050` (T067), `K053` (T068 Loop 1 feedback), `.hamstercule/board/T069/brainstorm.json`, and commits `80cc7f6` (T017), `645515e`, `7b28732` (T041), `9e96d04` (T045) — **Read in full**.
