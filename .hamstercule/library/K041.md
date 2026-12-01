## Short answer

Build a versioned, deterministic action classifier in `stream.py`, with one lifetime measurement record per **task attempt / lease / process run**, and aggregate those records in `ham metrics`. Classify full tool arguments before shortening them. Keep read, search, edit, run, other, unknown and mixed calls distinct; also expose overlapping “contains a read/search/edit/run” counts. Record monotonic elapsed times on the node and deliver an acknowledged final snapshot independently of capped heartbeat summaries.

The current four-file scope is insufficient: `hub.activity()` discards new fields, heartbeat events are capped, `Activity.take()` clears before delivery, and process start/exit belong to `drive.py`/`node.py`. Include small transport/lifecycle changes there. A stream-only implementation would appear to work locally while losing measurements at the hub.

Recovered baseline: **61 local historical logs, 1,844 normalized observed calls** across Claude/Codex/agy, plus hub activity and submission windows. Exact cross-program first-edit time is not recoverable retrospectively. The stated 425 s / 124 s figures are heartbeat receipt delays. Claude's corresponding first recognized edits occurred 391.906 s / 114.301 s after the first timestamped log event. Detailed per-log and per-lease tables are in `.hamstercule/board/T051/files/baseline-tables.md`; machine-readable evidence and input hashes are in `files/baseline.json` under the same task directory.

## Prior art

**Checked in this checkout**, revision `6cad19a5a8b8d698872cace284be976a4db5059c`:

- K001, read in full with `ham read`, describes the stdlib-only architecture and test conventions. It is provisional; the relevant module layout was checked directly. `library/INDEX.md` contains no earlier measurement implementation; `ledger.md` is empty. `ham recall 'first edit'` found T050 and this loop's tracks, not an independent validated baseline. An initial recall request returned HTTP 502; the later request succeeded.
- T050 and `problem.md` report T017: 903 s / 425 s, T046: 432 s / 124 s. Hub records reproduce those numbers, but their definitions need correction below. K010 warns of `HAM_ROOT` leaking into tests; use the existing test runner convention. K018/T048 describe repeated leases and takeovers; the event log confirms why task ID alone is an unsafe measurement key.
- `stream.Activity`: interval counters and last six calls; `take()` resets. Claude marks changed paths when Edit/Write **starts**, before success is known. agy counts steps but never marks changed paths. Codex `file_change` marks paths but returns without incrementing calls or checking patch status. Shell mutations do not become changed paths. Consequently, `files` is neither a complete nor a success-confirmed edit signal.
- `Stream.mark()` has a bounded cache; Claude uses pending-call presence for start deduplication, unlike the other adapters. Codex calls with missing IDs can collide on `('started', None)`. agy's parameters may exist only on ACTIVE, with DONE omitting them. Classification must retain bounded metadata until completion.
- `drive.run_task()` writes raw provider stdout and polls it every 0.5 s. It knows process launch and exit, but neither is a persistent metrics event. `node.headless()` reuses Activity by task; heartbeat `beat()` takes/reset summaries before sending. `hub.activity()` has an explicit allowlist; the default activity cap is 200 events per lease. `metrics.compute()` currently reports rework and ownership, not action timing. `tests/test_metrics.py` does not exist: current metrics coverage is distributed among `test_board.py`, `test_fix_d.py`, `test_rounds.py`, and others.

**Research evidence.** [Badertdinov and Golubev, November 2026](https://arxiv.org/abs/2611.17440v1), shared as **K019**, study 143,209 trajectories using rule-based action normalization. They report 82.4% primary-operation agreement against a six-model consensus on 500 actions, not human ground truth. Their codebook separates attempted calls, executed operations and uncertain writes. This supports deterministic classification with explicit uncertainty, not perfect semantic inference. Their [released repository](https://github.com/SWE-rebench/trajectory-analyzer) documents unreleased original corpus/audit inputs, changed parser results, and exclusion of normalized `file_change` events. It is a design reference, not a drop-in validated adapter.

[Lulla et al., revised March 2026](https://arxiv.org/abs/2601.20404v2), shared as **K020**, measure wall-clock time to final output and tokens for paired Codex runs on 124 small PR tasks in ten repositories. Median runtime is 98.57 s without AGENTS.md versus 70.34 s with it. Correctness was not comprehensively evaluated: 50 tasks received a manual nontrivial-output sanity check. Their paired setup is useful; the result does not establish fewer failed Hamstercule submissions. The paper's token table adds input and cached-input counts; do not copy that accounting without checking provider semantics.

### Recovered baseline and its limits

The census uses local node directories `/home/thinkies/NewGit/hamstercule-agents/{claude,codex,agy}/.ham-node/logs/`, restricted to T001–T049, and the task's snapshot of `.hamstercule/events.jsonl`. It includes retries, unfinished processes, intake/research work and overlapping tasks. Other members' node logs were not available here. Counts are attempts visible in those logs, not all hidden provider internals or successful effects.

| Program | Logs / distinct tasks | Observed calls | Read only | Search only | Edit only | Run only | Other only | Unknown only | Mixed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Claude | 22 / 19 | 886 | 129 | 21 | 94 | 0 | 3 | 221 | 418 |
| Codex | 26 / 20 | 352 | 51 | 24 | 56 | 18 | 27 | 27 | 149 |
| agy | 13 / 13 | 606 | 311 | 104 | 106 | 5 | 21 | 26 | 33 |

This is a **conservative research classifier**, not validated production accuracy. It unwraps `sh/bash/zsh -c/-lc`, classifies simple commands, and deliberately rejects heredocs, inline scripts, substitutions and control flow. Compound calls retain mixed labels. Thus Claude's zero *run-only* calls does not mean no runs: three calls contain a recognized run, with further runs potentially inside unknown commands. Calls containing reads (including mixed calls) are Claude 528, Codex 196, agy 342; these overlap other categories and must not be summed. The high uncertainty is itself a reason to audit the production shell rules before comparisons. The census includes 68 visible Claude child calls, separately recorded in JSON; the other streams exposed no child attribution in this census.

Direct tool identities are less inferential: Codex has 291 command items, **54 file-change items**, and seven web searches. agy has 275 `read_file`, 210 `run_command`, 90 `edit_file`, 16 `write_file`, four `update_steps`, and 11 `search_web` calls. These observed aliases differ from the advertised agy init tool list: support both actual emitted aliases and documented names.

| Program | Hub call sum | Retained recent-call samples | Median lease-to-submit, restricted cohort | Returns attributed to program |
|---|---:|---:|---:|---:|
| Claude | 809 | 517 | 139 s, n=16 | 3 |
| Codex | 204 | 168 | 120 s, n=14 | 3 |
| agy | 578 | 383 | 397 s, n=10 | 2 |

The timing cohort includes only task/node pairs with exactly one lease, exactly one submission and a positive interval. It excludes repeated-lease cases; it is descriptive, **not a ranking or causal baseline**. Hub totals and local log totals have different coverage and counting rules and are not directly subtractable as lost calls. Twenty Claude logs have provider `duration_ms`, median 210.048 s; Codex/agy have neither equivalent result durations nor top-level timestamp keys in these inputs. Their first-edit seconds remain unavailable, not zero. agy per-step durations cannot safely be summed into wall time when actions overlap.

Eight `task_sent_back` events occur in the snapshot: three conflicts (T004, T013, T026), four check failures (T021, T020, T034, T048), one empty submission (T029). Attribution uses the latest preceding `submitted` event for that task: Claude T020/T013/T048; Codex T004/T029/T034; agy T021/T026. This reconstruction is provisional where old events lack attempt/lease identity. A return is not necessarily a semantic coding failure: conflict and infrastructure/check reasons remain visible.

| Example process | Raw calls | Provider runtime | First recognized edit after first log timestamp | Hub lease → submit | First-files heartbeat after lease |
|---|---:|---:|---:|---:|---:|
| Claude T017.do.1 | 80 | 898.194 s | 391.906 s | 903 s | 425 s |
| Claude T046.do.1.2 | 38 | 429.069 s | 114.301 s | 432 s | 124 s |

T017's first native write targets `hamstercule/selfupdate.py`; T046's first native edit targets `hamstercule/httpd.py`. These are tool-request timestamps, not proof of a successful write or a correct change. The first log event also follows process creation. T046's earlier local run has 53 calls and no final result; its earlier heartbeat delay is 204 s. Do not combine the two runs into the quoted 432 s interval. A same-second T029 lease/submission produces a mechanically computed 0 s in the detailed table; this is an attribution ambiguity and is excluded from the timing cohort.

**Execution evidence:** census ran on pve2-cpu in job `Ja933454a24af`; timestamp-enriched final census in `Jed0cb95ac94f`; count invariants and aggregate summary in `J82deaacf5970`. The first census job `J3f5d86edf0fb` failed on an event with `task: null`; the research script was corrected and rerun. No project tests or implementation changes were made. Supporting files: `.hamstercule/board/T051/files/baseline.py`, `summarize.py`, `baseline.json`, `baseline-tables.md`, `summary.txt`, `events.jsonl`, and `team.json`. Raw copied transcripts are intentionally not handed in; JSON records their hashes, sizes and original log names for replay from the node archives.

To reproduce, stage those original logs into `files/raw/{claude,codex,agy}/`, preserve the included event/team snapshots, and run `python3 .hamstercule/board/T051/files/baseline.py` via `ham compute run --include .hamstercule/board/T051/files --output .hamstercule/board/T051/files/baseline.json --output .hamstercule/board/T051/files/baseline-tables.md -- ...`. Run `summarize.py` there afterward. Without the archived logs, raw-call counts cannot be independently reproduced from hashes alone. Final hand-in validation: `ham notes T051.do` reported no new notes; `ham check T051.do` printed `OK`.

## Approaches compared

| Approach | Evidence and fit | Cost here | Failure modes / decision |
|---|---|---|---|
| Classify existing heartbeat `recent` strings | Available immediately, reproduces the headline delays | Very low; stdlib | Six samples per beat, 100-character shortening, capped events, no edit success; unsuitable as the primary baseline |
| Replay complete node logs offline | This task recovered all three local formats and additional calls | Low CPU, no model; requires archive access | Old Codex/agy logs lack timestamps; task ownership/restarts can be ambiguous; useful backfill with coverage flags |
| Extend stream adapters + cumulative lifecycle metrics | Existing adapters already see full arguments; cross-stack rule parsing has published precedent | Moderate; small stdlib implementation plus node/hub plumbing | Shell semantics are incomplete; vendor formats drift; recommended with explicit unknowns and fixture audit |
| Vendor OTel / lifecycle hooks | [Claude documentation](https://code.claude.com/docs/en/monitoring-usage) exposes optional telemetry and tool detail gates | Collector/configuration on each owner's machine, vendor-specific mapping | Does not supply Hamstercule attempt identity or classification automatically; no verified agy parity; optional export later |
| Filesystem polling / git diff after every call | Independent evidence of actual working-tree changes | Potentially expensive on large repos; concurrent/background changes need attribution | Detects generated artifacts too, misses transient changes, cannot identify successful intent; use existing scan only as an auxiliary signal |
| Model-based trajectory labeling | Can infer intent from arbitrary scripts | Recurring model cost; violates no-model requirement for measurement | Nondeterminism, disclosure and changed labels across versions; reject |

A relevant [HN subthread](https://news.ycombinator.com/item?id=50151130) was read in full: CharlieDigital, displayed as 42 days before retrieval on 2026-12-01 (approximately October 20), advocates out-of-process OTel rather than a blocking proxy and links configurations and adapters; dinm describes an in-process proxy implementation. These are **unverified practitioner claims**, not controlled results. They help identify options; losing telemetry being acceptable for general observability is not sufficient for this loop's evidence requirement. Vendor documentation, not the thread, establishes the supported telemetry settings.

`rsrc` is not installed on this worker's PATH or the checked compute guest. Web searches covered HN, Reddit, X and YouTube; no directly useful X measurement thread or independently validated universal time-to-first-edit standard was found. Reddit/YouTube search hits were leads only, not evidence for the recommendation. No site-block bypass was attempted.

## Recommendation

### 1. Define a stable measurement contract first

Use schema/classifier version 1 and identify each record with task ID, board attempt, opaque lease identifier (not its bearer secret), node, program, process-run UUID and sequence. Capture program/model/version/effort when known, starting commit, task kind, intervention variant and a digest of the supplied map/seed. Do not infer historical program from family names: this run calls Codex's family `gpt`. Freeze program identity at launch rather than relying solely on the mutable team file.

Record these separate measures:

- `agent_elapsed_ms`: process launch to exit, using a monotonic clock on that node; includes waiting for tools/compute. Preserve exit reason and an incomplete/running flag. Hub `lease_to_submit_ms` and `lease_to_accept_ms` are separate durations, including worktree/setup/handoff/check delays. Do not sum simultaneous intervals into wall-clock time.
- `first_edit_attempt_ms`: first recognized mutation dispatch, with path scope `project`, `workspace/report`, `external` or `unknown`. This supports historical continuity but is not the success metric.
- `first_edit_observed_ms`: elapsed time when the first **reported successful project mutation** completes. Count source, tests, docs and configuration; exclude `.git`, `.hamstercule`, known build-output roots and external temporary paths. The metric is a proxy for a real change; a successful no-op command may still report success. Optional existing worktree-scan evidence can corroborate it separately. Never call this “first correct edit”; correctness is established only by the task's acceptance checks.
- `calls_total`, exclusive kind counts, overlapping `contains_*` counts, failures/denials, root/child split and `unclassified_calls`. A call is one visible invocation, not one file, shell subcommand, stream line or model token chunk. Include failed/denied attempts; report their outcomes separately. A completed-only Codex patch has no observable dispatch timestamp: record completion timing and mark attempt timing unavailable, rather than fabricating its start.
- `calls_before_first_edit` and category counts before that anchor: these directly test whether map/seed interventions reduce exploration. Define ordering by node observation sequence; concurrent calls may overlap. Missing/no-edit/canceled/unsupported are distinct states, never 0 s. Research/report tasks should be shown separately from code-changing tasks.

### 2. Normalize events and classify without executing input

Add a small `classify(name, args)` function returning a category set, bounded path metadata, rule ID and uncertainty. It receives original arguments before `brief()`/`scrub()`. Retain only these derived fields and a digest while a call is open; do not retain or export source contents, patches, full commands, secrets or outputs.

| Observable operation | Proposed mapping |
|---|---|
| Claude Read; agy `read_file`/`view_file`; `cat`, `head`, `tail`, bounded `sed -n` on files | read |
| Grep/Glob, agy grep/find tools, `rg`, `grep`, `find`, `fd`, `rg --files`, directory enumeration | search (with optional list/search subtype) |
| Edit/Write/MultiEdit/NotebookEdit; agy actual write/edit aliases and replacement tools; Codex file-change item | edit |
| `sed -i`, patch/apply_patch, file-writing redirection/tee, recognized literal Python write operations | edit attempt; successful effect requires separate outcome evidence |
| Tests, builds, installs and execution; `ham compute run -- …`, `pve-run -- …` | run, preserving test/build subtype when recognizable |
| git status/diff/show/log | read; git commit/branch operations are other |
| Polling, waits, planning, task messages | other, never additional execution of the polled tool |
| Unknown MCP tool or opaque script | unknown, not silently run |

For shell calls, tokenize quoting/operators with `shlex` and bounded scanning; do not split on semicolons inside quoted strings. Unwrap known shells (including absolute-path `zsh -lc`), `env`, timeout and project compute wrappers, with a depth limit. Treat `cd` and stdin-only formatting stages as structural: `rg pattern . | head` is one search, not a second file read. `cat a; rg x b; pytest` is one mixed call containing read/search/run. Export both the exclusive partition and overlapping presence counts, so their denominators are unambiguous.

Recognize output redirection only outside quotes; ignore fd duplication and `/dev/null` as source edits. A test writing `out.log` must not count as an early project code change. Parse literal Python snippets with stdlib `ast` only for a short, documented whitelist such as literal `Path(...).write_text` or `open(..., 'w')`; dynamic destinations, shell substitutions, unbounded scripts and uncertain control flow remain unknown. Never infer execution of a conditional branch merely because its text is present. Failed mixed commands can have partially applied edits: mark effect unknown unless a specific successful result establishes it.

Normalize Claude tool_use/tool_result by ID; preserve parent attribution. Normalize agy ACTIVE/DONE by conversation plus step index, retaining initial parameters. Count Codex command/MCP/search items once across started/completed, and **one patch call per file_change item**, irrespective of changed-file count. Check patch status before marking successful mutations. Known tools with absent IDs need occurrence-local fallback and reduced-confidence flags, not a shared None key. Account for duplicate/replayed events and IDs reused across fresh runs. Bounded-cache eviction, malformed JSON, oversized lines and pending-call overflow should increment coverage diagnostics.

### 3. Make delivery reliable before extending the report

Keep the existing interval Activity API for the dashboard, but add independent lifetime counters that `take()` never resets. In `drive.run_task()`, initialize the monotonic clock just before Popen and finalize after draining/closing the stream on every exit path. Timestamp at observation, documenting approximately one polling interval of collection delay and any provider buffering. A provider timestamp can be retained as auxiliary evidence; do not subtract wall clocks from different machines.

In `node.py`, bind measurement state to the lease/run, persist the latest cumulative snapshot atomically outside agent-writable files, and keep it until the hub acknowledges it. Send a final snapshot before submission/release removes activity; retry delivery idempotently. A resume creates a new process segment linked to the prior run; retain both and report retry effort separately. Do not reset a task-wide total just because a heartbeat was sent.

In `hub.py`, explicitly validate the new numeric/enumeration fields, reject booleans as counts, cap sizes and require the authenticated task/node/lease relationship. Deduplicate on run ID plus sequence. Periodic detail may remain capped, but the final cumulative record must have an uncapped, bounded-size acceptance path. Repeated delivery or out-of-order heartbeat snapshots must not inflate totals. Store the highest valid sequence per run, not the sum of cumulative records. Older nodes remain supported as `legacy_partial`; never mix delta and cumulative counters in one sum.

The metric source of truth can be a final `agent_measurement` event plus optional periodic snapshots. Keeping raw transcripts on their node preserves current privacy behavior; a separate exporter is unnecessary for loop 1.

### 4. Report per attempt, per task and per program

Extend `metrics.compute()` with an additive `agents` section and keep existing board rework fields intact. `ham metrics --json` already exists. Text output should put per-program medians and sample counts beside returned/accepted attempts, with a task table or optional task detail flag:

`task | attempt/run | program | observed first edit | elapsed | calls | read/search/edit/run | mixed/unknown | sent back reason | coverage`

For each program show eligible task count, complete/incomplete/legacy counts, no-edit count, median and p90 first-edit/runtime/calls, read/search counts before editing, classified coverage and returns. Show completed attempts and failed/canceled attempts separately; also report total retry effort per task. For cross-program tasks preserve attempt-level attribution rather than charging everything to the final successful program.

Use the same rework denominator as existing board metrics (`sent_back / (completed + sent_back)`) only when the cohort has settled and the outcomes are attributable; display its numerator and denominator, pending tasks and conflict/check/other reasons. New records should include attempt/run identity in submission/outcome linkage. Legacy joins, especially same-second events and repeated leases, stay flagged as ambiguous. Missing telemetry must not improve an aggregate.

### 5. Acceptance and feedback measurements

Add focused fixture tests to `tests/test_stream.py` for all three schemas, duplicate events, completed-only patches, failed/denied edits, missing IDs, agy final updates without parameters, timestamps across `take()`, mixed shell commands, quoting/redirection, unknown scripts and child calls. Inject the clock; do not sleep. Add small table-driven metrics tests (a new `tests/test_metrics.py` is reasonable) and extend the existing hub/node stream integration test to cover allowlist validation, a lost heartbeat, cap exhaustion, final flush, duplicate final delivery and lease/run separation.

Before trusting category improvements, audit a fixed, stratified sample of actual calls from each program against the written codebook, with enough heredocs/Python/compound commands to expose misses. Keep a held-out set; publish precision, coverage and disagreements, not just aggregate counts. Require count conservation for exclusive categories and verify successful edit timing cannot be advanced by denied writes or workspace-only report files. Replay identical fixtures through heartbeat batching patterns and require identical final measurements.

Run those tests on the compute cluster, using the project's test runner and its HAM_ROOT handling. No model, GPU or external dataset is required. The historical census used only Python stdlib. The full research parser is deliberately not proposed as a new dependency.

For loop feedback, freeze classifier version first, then compare map/seed/control on comparable code-changing tasks within each program, with fixed model/effort and recorded context version. Prefer paired replay on the same starting commits with randomized condition order; otherwise stratify by task difficulty/type and disclose the observational design. Report paired medians and task-level intervals when sample size permits. Require earlier successful edits and lower total time/calls/reads **alongside no increase in sent-back rate and no acceptance regression**. Small cohorts or missing outcomes warrant “inconclusive,” not improvement. Do not optimize first edit alone: an agent can game it by touching an irrelevant file.

## Sources

- [Interpreting Coding Agents Through Their Behavioral Trajectories, arXiv:2611.17440v1](https://arxiv.org/abs/2611.17440v1). Full paper including appendices read through paginated `ham fetch`; research claims not independently reproduced. Shared as K019. Found with the required `ham search --arxiv 'coding agent runtime trajectory measurement' --since 2024-01-01 -n 10`; both arXiv commands worked.
- [Trajectory analyzer repository](https://github.com/SWE-rebench/trajectory-analyzer) and [parser.py](https://raw.githubusercontent.com/SWE-rebench/trajectory-analyzer/main/parser.py). README read in full; parser normalization/classification/metric portions inspected, not every code line or released test. No upstream code executed. Release/data limitations materially affect recommendation.
- [AGENTS.md efficiency study, arXiv:2601.20404v2](https://arxiv.org/abs/2601.20404v2). Full five-page paper read, including metrics/results/limitations/references; shared as K020. [Online appendix](https://doi.org/10.5281/zenodo.18348507): landing page read, archive preview inaccessible via web tool; packaged wrapper code was not inspected or run. The report relies on the paper's metric definition, not an asserted reproduction.
- [OpenAI Codex item types](https://raw.githubusercontent.com/openai/codex/main/sdk/typescript/src/items.ts). Full source file read. Defines completed/failed patch items and command/MCP fields. [Noninteractive documentation](https://developers.openai.com/codex/noninteractive/) opened as supporting background; local raw logs and source types anchor adapter conclusions.
- [Claude monitoring documentation](https://code.claude.com/docs/en/monitoring-usage). Configuration/tool-detail sections read, not the entire long page. Supports optional telemetry and privacy gates, not a portable classification guarantee.
- [CharlieDigital's HN telemetry subthread](https://news.ycombinator.com/item?id=50151130). Entire returned subthread read in two fetches; parent 220-comment discussion sampled, not read in full. Practitioner claims unverified; linked implementation/configuration references are evidence offered by commenters, not benchmarks reproduced here.
- [SWE-agent, arXiv:2405.15793v3](https://arxiv.org/html/2405.15793v3). Abstract and initial interface-design sections read as background only; full appendix was not read, and no result from it is used to justify this recommendation.
- Local sources: `hamstercule/{stream,metrics,drive,node,hub}.py`, stream and existing metrics tests, README/INFO references, `.hamstercule/{problem.md,library/INDEX.md,ledger.md,events.jsonl,team.json}`, T050 brainstorm, K001/K010/K018 and local node stream logs. Code/records inspected; census and invariant checks ran only through `ham compute run`. Input log hashes and per-log results are preserved in `.hamstercule/board/T051/files/baseline.json`.
