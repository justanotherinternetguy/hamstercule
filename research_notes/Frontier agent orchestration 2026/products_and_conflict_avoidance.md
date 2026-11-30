# Frontier agent orchestration 2026: product mechanisms and how concurrent coding agents are kept from conflicting

Researched 2026-11-30. Scope: concrete, documented mechanisms in shipping products as of late 2026, plus 2025–2026 research on concurrent agent edits. Earlier notes (`research_notes/Multi agent collaboration layers/coding_agent_fleets_and_products.md`) already cover the general product landscape; this file adds mechanism-level detail and does not repeat that survey. "Documented" means the vendor's own docs or repo; "claim" means vendor marketing or third-party reports.

## 1. What shipping products offer for multi-agent / parallel work (late 2026)

### Takeaway
Every major vendor now ships (a) a dispatcher that runs many sessions in the background, each in its own git worktree or VM, (b) a status board with a small, fixed set of session states, and (c) some lead/child or coordinator pattern. Within one product's own sessions the coordination primitives are a shared task list with file-locked claiming, mailboxes, idle notifications, and hooks that can refuse "task done". None of them coordinate across owners or across products. GitHub Agent HQ is the only one that hosts other vendors' agents, and it does not offer steering for them.

### Cited Findings

**Claude Code (Anthropic), v2.1.2xx–2.1.31x, docs current Nov 2026**
- Five documented ways to run agents in parallel: subagents, agent view (`claude agents`, research preview), agent teams (experimental, off by default), dynamic workflows (a script that runs many subagents and cross-checks results), and Projects (cloud "threads", public beta). In every approach the workers are Claude sessions; other tools come in only as MCP servers. — [Run agents in parallel](https://code.claude.com/docs/en/agents)
- `/batch` is a skill that splits one large change into 5–30 worktree-isolated subagents. — [Run agents in parallel](https://code.claude.com/docs/en/agents)
- **Agent view / background sessions:** a supervisor daemon hosts each background session as its own process. Sessions survive closing the terminal, are restarted if they exit unexpectedly, and are stopped after about 1 h unattended and idle (the conversation stays on disk). State is readable with `claude agents --json --all`, and `claude --bg --name X "..."` dispatches from a shell. Documented states: Working, Needs input, Idle, Completed, Failed, Stopped. List groups: Pinned, Ready for review, Needs input, Working, Completed. — [Agent view](https://code.claude.com/docs/en/agent-view)
- **Worktree-on-first-write:** before a dispatched session edits files, Claude Code moves it into a worktree under `.claude/worktrees/` and enforces that isolation for the session and its subagents. Parallel sessions can still read the shared checkout. It commits without asking, pushes if a remote exists, and opens a draft PR when the task calls for one. It never pushes to main/master, never force-pushes, never merges. `claude rm` refuses to delete a worktree with unpushed commits unless given `--discard-unpushed` (v2.1.260+). — [Agent view](https://code.claude.com/docs/en/agent-view)
- **PR status shown on each session row:** yellow = waiting on checks/review or checks failed, green = checks passed, purple = merged, grey = draft or closed. — [Agent view](https://code.claude.com/docs/en/agent-view)
- **Agent teams (experimental, `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`):**
  - A lead plus teammates share a task list. Tasks are pending, in progress or completed, and can depend on other tasks. "Task claiming uses file locking to prevent race conditions". Teammates self-claim "the next unassigned, unblocked task". Completing a task automatically unblocks the tasks that depend on it.
  - Each agent's mailbox is a JSON file at `~/.claude/teams/{team}/inboxes/{agent}.json`. A message counts as sent only if the write to that file succeeds.
  - An idle teammate automatically notifies the lead with its final answer, or with the error text if its turn ended on an API error.
  - Hooks: `TeammateIdle` (exit 2 keeps the teammate working), `TaskCreated` (exit 2 blocks creation) and `TaskCompleted` (exit 2 blocks completion and sends feedback).
  - Teams do not isolate teammates in worktrees; the docs say "Two teammates editing the same file leads to overwrites", so the work must be split by file.
  - Recommended size is 3–5 teammates, with 5–6 tasks per teammate.
  - Known limitations: task status can lag (blocking dependents), one team per session, no nested teams, and no teammates in `-p` mode.
  - Source for all of the above: [Agent teams](https://code.claude.com/docs/en/agent-teams)
- **Messages between agents carry no authority:** "A teammate can't approve a permission prompt or supply consent on your behalf". In auto mode a classifier reviews `SendMessage` content before delivery. — [Agent teams](https://code.claude.com/docs/en/agent-teams)

**OpenAI Codex (docs current Nov 2026; Hamstercule tested 0.172.0 live)**
- Codex app worktrees live in `$CODEX_HOME/worktrees`, in **detached HEAD** "so Codex can create several without cluttering your branches". "Create branch here" makes a `codex/`-prefixed branch. "Hand off" moves a chat and its code between Local and Worktree. `.worktreeinclude` copies gitignored files such as `.env`. The app keeps the 15 most recent managed worktrees by default, never deletes one tied to a pinned or in-progress chat, and snapshots a worktree before deleting it. — [Codex worktrees](https://learn.chatgpt.com/docs/environments/git-worktrees)
- Codex cloud best-of-N: `codex cloud exec --attempts N` runs parallel attempts in separate containers; you diff them and apply one. (Third-party guide; I found no official page giving the attempt limit.) — [Daniel Vaughan guide, 2026-04-01](https://codex.danielvaughan.com/2026/04/01/codex-cloud-exec-best-of-n-attempts/)
- Codex `review/start` (app-server) runs a reviewer against `uncommittedChanges`, `baseBranch`, `commit` or `custom` targets. For a separate review, fork or start a fresh thread first. — [Codex App Server](https://learn.chatgpt.com/docs/app-server.md)

**Cursor (2.0, 29 Oct 2025, onward)**
- Cursor 2.0 shipped native parallel agents: claimed up to 8 per prompt, each in its own worktree; "Background Agents" were renamed "Cloud Agents". (Third-party quotes of the changelog; I did not retrieve the changelog itself.) — [DEV/Medium guides](https://medium.com/towards-data-engineering/parallel-ai-agents-in-cursor-2-0-a-practical-guide-e808f89cffb9)
- `/best-of-n sonnet,gpt,composer` runs one task on several models, each in its own worktree, and a parent agent compares the results. A forum report says it falls back to a single agent in practice. — [Cursor forum bug report](https://forum.cursor.com/t/best-of-n-does-not-run-parallel-model-worktrees-falls-back-to-single-agent/156550)

**GitHub Copilot coding agent / Agent HQ**
- Agent HQ (announced at Universe, Oct 2025) is meant to run third-party agents (Anthropic, OpenAI, Google, Cognition, xAI) under one "mission control" with admin policy and audit logs; it launched first for Codex on Pro+. — [GitHub blog: Agent HQ](https://github.blog/news-insights/company-news/welcome-home-agents/)
- Mission control (changelog 2025-10-28/11-27) lets you assign, steer and track tasks; you steer through the chat input or a comment in the Files changed view. Tasks can be created from github.com, `/task` in chat, or Mobile. An "Agents" tab in each repository followed on 2026-01-26. — [Changelog: mission control](https://github.blog/changelog/2025-10-28-a-mission-control-to-assign-steer-and-track-copilot-coding-agent-tasks/); [Agents tab](https://github.blog/changelog/2026-01-26-introducing-the-agents-tab-in-your-repository)
- GitHub's docs, as quoted in search results (I did not open the page): steering is applied "after it finishes its current tool call", each steering message uses AI credits, and steering is not available for third-party coding agents. — [Track Copilot sessions](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/coding-agent/track-copilot-sessions)

**Google Antigravity / Jules**
- Antigravity's Agent Manager is "mission control for spawning, orchestrating, and observing multiple agents across multiple workspaces in parallel". Agents produce Artifacts (task lists, plans, screenshots, browser recordings), and users comment on them. Per a community summary, agents take in comments without pausing; per a talk by Kevin Hou, comments are collected and submitted as a batch, like a GitHub review. — [Google Developers Blog](https://developers.googleblog.com/build-with-google-antigravity-our-new-agentic-development-platform/); [AI Engineer talk](https://ai.engineer/talks/HN-F-OQe6j0-defying-gravity)
- A community playbook reports that parallel Antigravity agents "can overwrite each other's code or get stuck in write locks" unless their workspaces are isolated. This is a claim, not documentation. — [antigravity-agent-manager skill](https://raw.githubusercontent.com/sickn33/antigravity-awesome-skills/main/skills/antigravity-agent-manager/SKILL.md)
- Jules REST API v1alpha: sessions; `sessions/{id}:sendMessage`; `sessions/{id}:approvePlan` (needed only when the session was created with `requirePlanApproval: true`); `sessions/{id}/activities` (list/get); auth by `x-goog-api-key`, at most 3 keys; alpha, so it may change. — [Jules API sessions](https://developers.google.com/jules/api/reference/rest/v1alpha/sessions)

**Devin (Cognition) — "Devin can now manage Devins", 2026-03-19**
- A coordinator session scopes the work, launches child Devins (each in its own VM) with prompts, playbooks, tags and ACU (compute) limits, messages running children, watches each child's compute use, pauses or stops children, and schedules check-in messages to itself. Child sessions are auto-approved by default (a setting turns that off). The coordinator is woken when a child finishes or needs input, so it doesn't poll. — [Cognition blog](https://cognition.ai/blog/devin-can-now-manage-devins); [Devin advanced mode docs](https://docs.devin.ai/product-guides/advanced-mode)

**Factory Missions — "How Missions Work", 2026-04-10**
- The orchestrator first writes a **validation contract**: a finite checklist of testable behavioural assertions, written before features "so the implementation plan doesn't shape the success criteria". It then splits the work into features, each of which claims the assertions it will satisfy, and groups features into milestones.
- Shared state lives in files: `validation-contract.md`, `features.json`, `services.yaml` and `AGENTS.md`. Workers start with a fresh context holding only their feature spec, write tests first, and don't judge their own work.
- After each milestone, fresh "scrutiny" and "user-testing" validators run. Gaps they find become fix features.
- Reported numbers for a Slack-clone mission: 16.5 h total (60.5% implementing, 37.2% validating, 2.3% orchestrating); 185 agent runs (1 orchestrator, 63 workers, 27 validators, 94 subagents); 6 milestones, each converging in 2–4 validation rounds; 21 fix features against 40 original features; 89% statement coverage; 778.5M tokens, 744.9M of them cache reads.
- The post describes workers spawned "in order" and does not say how parallel workers avoid conflicts. Factory's marketing says Missions "coordinate work across agents to avoid conflicts".
- `droid exec --mission` runs a mission headless.
- Sources: [Factory: How Missions Work](https://factory.com/news/missions-architecture); [Missions reference](https://docs.factory.ai/missions/reference)

**Amp (Sourcegraph spin-off)**
- Amp replaced compaction with "handoff": a new thread drafted from the old one, with the relevant context and a stated goal, which the user can review before it starts. "Oracle" is a read-only subagent for deep reasoning, invoked on request (model has changed over time: o3, then GPT-5.x). — [Tessl, 2025-11-14](https://tessl.io/blog/amp-retires-compaction-for-a-cleaner-handoff-in-the-coding-agent-context-race); [Amp: oracle](https://ampcode.com/news/oracle)

**Kimi Agent Swarm (Moonshot)**
- K2.5 claimed up to 100 sub-agents and about 1,500 tool calls. K2.6 (open-sourced 2026-04-20) claimed up to 300 sub-agents and more than 4,000 tool calls. Only the orchestrator is trained with PARL (Parallel-Agent RL); a reward term penalises "serial collapse" (giving everything to one sub-agent) and fake parallelism. The ~4.5× speed-up is the company's own figure. The swarm now runs on K3. — [Kimi blog](https://www.kimi.com/en/blog/agent-swarm); [Kimi help](https://www.kimi.com/en/help/agent/agent-swarm)

**OpenHands Agent SDK**
- `openhands-agent-server` exposes the SDK over HTTP and WebSocket with an `X-Session-API-Key`. Swapping the workspace class moves a conversation from local to Docker or remote. Parallel runs are an `asyncio.gather()` pattern, not a built-in scheduler. — [OpenHands agent server](https://docs.openhands.dev/sdk/guides/agent-server/overview); [async conversations](https://docs.openhands.dev/sdk/guides/convo-async)

**Gas Town (Steve Yegge; Go, needs Beads ≥0.57)**
- Roles: Mayor (coordinator), Polecats (workers with persistent identity but sessions that end with each task), Refinery (merge queue for each repository), Witness (watches workers, detects stuck ones and starts recovery) and Deacon (patrols all repositories). `gt sling <bead> <rig>` assigns work.
- **Refinery:** a worker's `gt done` pushes its branch and files a merge-request bead. The Refinery **batches pending MRs, runs the checks on the merged stack, and if the batch fails, bisects** to find the failing MR and merges the rest. Workers never push to main.
- Presets exist for claude, gemini, codex, kiro, cursor, auggie, amp, opencode, copilot, pi and omp. On runtimes without hooks, a startup fallback runs `gt prime` and `gt mail check --inject`.
- Sources: [gastown README](https://raw.githubusercontent.com/steveyegge/gastown/main/README.md)
- Reception is mixed: reported costs of "thousands of dollars monthly", and a user who saw "the mayor is just doing all the work itself". — [search summary of HN/blog coverage](https://steveklabnik.com/writing/how-to-think-about-gas-town/)

### Inferences
- The products agree on a small set of primitives: worktree or VM per worker; a board of six or so session states with "needs input" shown prominently; the coordinator woken by events, never polling; a hook or gate that can refuse "done"; and the agent opening a PR but never merging it.
- Two newer ideas go beyond "one PR per agent": batch-and-bisect merge queues (Gas Town Refinery) and contract-first validation run by fresh agents that are not the author (Factory). Both fit a hub that already runs the checks.
- Cross-vendor hosting (Agent HQ) has arrived, but the steering and coordination features stay vendor-only. That is the gap a cross-owner hub fills.

### Gaps
- No official Cursor changelog was fetched; the "8 parallel agents" figure is from third-party quotes.
- I did not open Sculptor, Conductor, Crystal or Claude Squad pages this round (earlier notes cover them); no new mechanisms were checked for them.
- Copilot coding agent's own conflict handling (rebasing its PR on base-branch moves) was not found in the docs.
- Factory's handling of parallel workers (versus serial) is not documented.

## 2. How products and research keep concurrent agents from overstepping

### Takeaway
Shipping products rely almost entirely on isolation (worktree or VM per agent) plus "partition the work by file" advice; Claude Code's teams docs say outright that same-file edits overwrite each other. Merge-time detection is moving earlier: tools such as Clash run `git merge-tree` between every pair of live worktrees before an edit. Research from 2026 says textual conflicts are the smaller problem. The larger one is semantic interference, where each patch passes alone and the merge fails. Telling the agent about the concurrent change fixes most constructed cases (82%). Free agent-to-agent chat fixes little.

### Cited Findings

**Product mechanisms**
- Claude Code agent teams: file-lock claiming of tasks only; no file locks or worktrees for teammates. Advice: "Break the work so each teammate owns a different set of files." — [Agent teams](https://code.claude.com/docs/en/agent-teams)
- Claude Code cross-session messaging is documented for "Coordinate parallel worktrees: … Claude can tell the other sessions what landed". — [Cross-session messaging](https://code.claude.com/docs/en/cross-session-messaging)
- **Clash** (open source, MIT, 2026):
  - It finds every worktree, takes the merge base of each pair, and simulates a three-way merge with `git merge-tree` (via gix) without touching the repository.
  - `clash check <file>` checks one file against all other worktrees (exit 0 = clean, 2 = conflict, 1 = error, `--json`). `clash status` prints a pairwise conflict matrix. `clash watch` is a live view.
  - It ships a Claude Code `PreToolUse` hook on `Write|Edit|MultiEdit` that returns "ask" (not a block) on a conflict. Other agents get it through an instructions-file rule.
  - Source: [clash-sh/clash](https://github.com/clash-sh/clash)
- Grove, a related tool, claims to detect overlaps between parallel branches at the level of files, hunks, symbols, dependencies and schemas before merge. — [Grove listing](https://awesome.ecosyste.ms/projects/github.com%2Fnathandrake2406%2Fgrove)
- `git merge-tree --write-tree` needs Git ≥2.38. — [search summary](https://docs.bswen.com/blog/2026-03-12-git-worktree-merge-conflicts-agents)
- Gas Town Refinery: serialised merge queue with batch checks and bisection on failure (Section 1). — [gastown README](https://raw.githubusercontent.com/steveyegge/gastown/main/README.md)
- Devin's coordinator "resolves conflicts and compiles results"; the docs give no mechanism. — [Cognition blog](https://cognition.ai/blog/devin-can-now-manage-devins)

**Research (2025–2026 preprints; mostly single-group, peer review noted where known)**
- **AgenticFlict** (Ogenrwot & Businge; arXiv 2604.03551; AIware 2026): simulated merges of 107K+ agent-authored GitHub PRs (from 142K+ PRs in 59K+ repositories) found **27.67% conflicting** (29K+ PRs, 336K+ conflict regions), with "noticeable variation across agents". — [arXiv 2604.03551](https://arxiv.org/abs/2604.03551)
- **"Passes Alone, Fails Together"** (Xia, Wu, Park; arXiv 2609.25396, 2026-09-21; EXPRESS 2026 workshop):
  - Method: each patch and the combined patches run the same tests; only failures that appear on combination count.
  - On 417 pairs of real merged Django PRs, only 1 of 834 runs interfered once grading was fixed. On constructed tasks over 12 real Django helpers, 97% of runs interfered.
  - **A message describing the completed concurrent change recovered 82% of runs.**
  - The authors' reading: reviewed PRs rarely contain unresolved parallel changes, so 97% is not a real-world rate.
  - Source: [arXiv 2609.25396](https://arxiv.org/abs/2609.25396)
- **ParallACT** (Mediratta, Xiao, Stone, Biswas, Stengel-Eskin; arXiv 2611.00314, 2026-10-30): a benchmark with no orchestrator, framed as separate developers whose agents share one repository.
  - On contradictory tasks, Claude Code with Opus 4.8 fell from 62% (one agent given all tasks) to 16% (parallel agents); the merged code usually met only one of the specifications.
  - Telling an agent that a peer exists "does not significantly help". A communication channel "recovers only a small part" of the loss and adds token cost.
  - The same gap appeared in all six additional harness/model configurations.
  - Source: [arXiv 2611.00314](https://arxiv.org/abs/2611.00314)
- **MERGEGYM** (Subramanian, Xu, Karthik; arXiv 2610.04779, 2026-10-03), on 715 PR pairs:
  - 167 pairs had textual conflicts. **47.3% of those (79) occurred even though the two PRs touched disjoint file sets**; the authors trace this to PR diffs being measured against different bases.
  - Conflict prediction: a zero-shot LLM scored AUC 0.704 (0.740 with metadata). A lineage-union rule scored AUROC 0.877, logistic regression 0.882 and a random forest 0.902. Replaying the top-ranked third of pairs found about 82% of conflicts.
  - A scheduling gate removed a median 91.7% of scope collisions, at the cost of **65% longer total run time**.
  - Since `git merge-tree` replay takes a median 0.02 s, their advice is "verify everything" rather than predict.
  - Source: [arXiv 2610.04779](https://arxiv.org/abs/2610.04779)
- **CodeCRDT** (Pugachev; arXiv 2510.18893, 2025-10-18): agents edit one CRDT-backed shared file and coordinate by watching it. 600 trials: 100% convergence with zero merge failures, but 5–10% semantic conflicts; speed ranged from 21.1% faster to 39.4% slower depending on the task. — [arXiv 2510.18893](https://arxiv.org/abs/2510.18893)
- **AgentRoom** (Cho & Lee; arXiv 2608.23740; NeurIPS 2026): a CRDT-merged shared filesystem with file-level claim, status and broadcast operations exposed as MCP tools. "Coordination, not parallelism or CRDT-merge, is the key design choice". With 2 agents it abandoned fewer tasks than a single agent. The abstract gives no conflict rates. — [arXiv 2608.23740](https://arxiv.org/abs/2608.23740)
- **Aegis OS** (arXiv 2611.08516): writing straight to a shared file silently lost edits, while a three-way diff merge kept every feature in its test. — [search summary](https://arxiv.org/pdf/2611.08516)

### Inferences
- File-set disjointness, which is what declared scopes enforce, is necessary but not enough. MERGEGYM finds textual conflicts between disjoint file sets when bases differ, and the Django study finds semantic breakage across files. The cheap fix is to always rebuild on the current integration branch and re-run the checks, which Hamstercule already does.
- What Hamstercule lacks, going by this evidence, is *pushing a description of a landed change to agents still working on related code*. That is the intervention measured at 82% recovery, and it is a typed state signal, not free chat. This fits the earlier caution that chat between agents lowers success; ParallACT confirms that an open channel helps little.
- Scheduling around predicted conflicts has a real throughput cost (65% longer run time in MERGEGYM). Strict scope blocking should apply only to explicitly overlapping scopes, not to predicted ones.

### Gaps
- No product documents semantic-conflict detection (e.g. symbol-level or call-graph overlap) beyond Grove's README claims, which I did not verify.
- No public numbers on how often worktree-isolated product agents (Cursor, Codex app) hit conflicts at merge.

## 3. Task trackers designed for agents

### Takeaway
The agent-native trackers converge on: collision-free IDs, typed dependencies where only "blocks" gates readiness, a server-maintained "ready" set, an atomic claim that sets assignee and in-progress in one write, JSON output for agents, and deferral or wake dates. Linear adds a "delegate" distinct from the human assignee, plus session activity streams with a response-time limit.

### Cited Findings
- **Beads (`bd`, now at gastownhall/beads):**
  - IDs are hash-based (`bd-a1b2`) to "prevent merge collisions in multi-agent/multi-branch workflows". Epics use hierarchical IDs (`bd-a3f8.1.1`).
  - Dependency types are `blocks`, `related` and `parent-child`, plus graph links `relates-to`, `duplicates`, `supersedes` and `replies-to`.
  - `bd ready` lists issues with no open blockers. **The server maintains `is_blocked` on every write.** Deferring a parent hides its children from ready, and a dated deferral wakes the parent on that date.
  - `bd update <id> --claim` "Atomically claim[s] a task (sets assignee + in_progress)".
  - Storage is **Dolt** (SQL with cell-level merge and branches): embedded single-writer by default, `dolt sql-server` for many writers, or an experimental HTTP backend (`bd serve`/`bd connect`) with scoped credentials. Machines sync through `refs/dolt/data` on a git remote. `issues.jsonl` is an export, "not the source of truth".
  - Other features: a message issue type with threads, `bd remember`/`bd prime` for project memory, and "compaction" that summarises old closed tasks to save context.
  - Source: [beads README](https://raw.githubusercontent.com/gastownhall/beads/main/README.md)
- Beads' agent loop is `bd ready --json`, then `bd update --claim`, then work, then `bd close`; repositories add a line to AGENTS.md telling agents to use bd. — [beads README](https://raw.githubusercontent.com/steveyegge/beads/main/README.md)
- **Claude Code team task list:** pending / in progress / completed, with dependencies, blocked tasks never self-claimed, file-lock claim, automatic unblocking, `TaskCreated`/`TaskCompleted` hooks, stored at `~/.claude/tasks/{team}/`. — [Agent teams](https://code.claude.com/docs/en/agent-teams)
- **Linear agents (Agent Interaction SDK, guidelines 2025-07-30, current):**
  - Mentioning or delegating to an agent creates an `AgentSession`, and a `created` AgentSessionEvent webhook fires; the agent must answer within **10 s** or the session is marked unresponsive.
  - Agents emit typed activities (thought, action/tool call, elicitation, response, error). Linear derives the session's state from the last activity, and follow-ups are possible for 30 minutes before the session goes stale.
  - Assigning an issue to an app sets it as **delegate, not assignee**, so a human keeps ownership.
  - A `stop` signal on a prompt tells the agent to stop at once.
  - Sources: [Linear agent interaction](https://linear.app/developers/agent-interaction); [best practices](https://linear.app/developers/agent-best-practices)
- Factory Missions keeps its task graph in `features.json`, where each feature claims the validation assertions it will satisfy, grouped into milestones. — [Factory](https://factory.com/news/missions-architecture)

### Inferences
- Hamstercule's board (leases, deps, scopes) already has the core of this. Pieces worth adding: server-maintained `is_blocked`/ready computed on write; typed links (`supersedes`, `duplicates`) so agent-proposed tasks can be folded together; dated deferral/wake; a "delegate vs owner" split for cross-owner work; and Factory-style "assertions claimed" on a task, which ties the check to what the task promises.

### Gaps
- No source on how beads resolves two machines claiming the same issue offline before a Dolt merge (cell-level merge is documented, the claim-conflict policy is not).
- GitHub Issues' own agent-assignment data model (beyond assigning Copilot) was not researched.

## 4. Steering a running agent mid-task and showing progress live

### Takeaway
By late 2026 three of the CLIs Hamstercule drives expose a *native* mid-turn input path that an orchestrator can use without hooks: Claude Code's per-session inbox socket, Codex app-server's `turn/steer`, and Antigravity CLI's `--input-format stream-json`. Products also agree on two delivery modes, "steer" (folded into the current turn after the current tool call) and "queue" (next turn), and on streaming typed JSON events for live progress.

### Cited Findings
- **Claude Code cross-session messaging (v2.1.224+ on macOS/Linux):**
  - Each session binds a **Unix-domain inbox socket**. Its path is exported to hooks and Bash as `CLAUDE_CODE_MESSAGING_SOCKET`, with a per-session token in `CLAUDE_CODE_MESSAGING_TOKEN` (a first line `{"type":"auth","token":…}`; optional on Linux).
  - "The receiving Claude reads the message between tool calls during an active turn"; an idle session starts a new turn with the message.
  - **`claude -p` sessions bind the socket too, except under `--bare`.** To let a `-p` worker accept messages unattended, start it with `crossSessionInbound: "accept"` in `--settings`. Otherwise held messages expire after `dialogExpiry`, 5 minutes by default.
  - Messages from the session's own child processes (a hook or Bash command) are delivered when Claude Code can verify them: by process evidence on Linux, or by the token.
  - Limits: plain text only, about 1M characters per message, bursts throttled, identical repeats dropped, at most 50 queued.
  - Messages carry no authority: they cannot approve prompts or change config.
  - `notify_when_idle` gives the asker one notice when another session goes idle (v2.1.236+).
  - Source: [Cross-session messaging](https://code.claude.com/docs/en/cross-session-messaging)
- **Claude Code channels (research preview):** an MCP server declared with `--channels` pushes events into a running session; the model sees `<channel source=…>`. Uses include a CI webhook receiver and an optional permission relay. Only Anthropic-allowlisted plugins are accepted, unless `--dangerously-load-development-channels` is used. — [Channels](https://code.claude.com/docs/en/channels)
- **Claude Code `-p` streaming:**
  - `--output-format stream-json --verbose [--include-partial-messages]` streams NDJSON. The first event is `system/init`, which includes a `capabilities` array for feature detection, e.g. `interrupt_receipt_v1`. Other events: `system/api_retry` (attempt, delay, error category), `permission_denied`, and `result`.
  - Find each `result` by type, "because a message such as a task notification can follow a result and start another turn".
  - `--input-format stream-json` is the streaming-input mode.
  - SIGTERM exits 143 and leaves the turn unfinished; SIGINT ends the turn cleanly.
  - `--permission-prompts none` (v2.1.259+) denies anything that would otherwise wait for a prompt. With v2.1.302+, `-p` starts in Manual mode when nothing sets a permission mode.
  - `--bare` "will become the default for `-p` in a future release". It skips hooks, skills, plugins, MCP, CLAUDE.md and the inbox socket.
  - Source: [Headless](https://code.claude.com/docs/en/headless)
- **Codex app-server (JSON-RPC over stdio JSONL):**
  - Turn methods: `thread/start` / `thread/resume` / `thread/fork`, then `turn/start`.
  - **`turn/steer {threadId, input, expectedTurnId}` "append[s] user input to the currently in-flight turn without creating a new turn"**; `expectedTurnId` must match the active turn.
  - `turn/interrupt {threadId, turnId}` stops a turn.
  - Notifications: `item/started` and `item/completed` (authoritative), deltas (`item/agentMessage/delta`, `item/commandExecution/outputDelta`), `turn/diff/updated`, `turn/plan/updated`, and `turn/completed` with status completed, interrupted or failed.
  - Approvals arrive as server-to-client requests (`item/commandExecution/requestApproval`, `item/fileChange/requestApproval`), answered accept, acceptForSession, decline or cancel.
  - Sandbox policy is set per turn (`workspaceWrite` with `writableRoots` and `networkAccess`, or `externalSandbox`).
  - `codex app-server generate-json-schema` produces the schema for your installed version.
  - Source: [Codex App Server](https://learn.chatgpt.com/docs/app-server.md)
- **Antigravity CLI (`agy`):**
  - `--input-format stream-json` with `--output-format stream-json` reads `user` events from stdin, one `result` per turn. Unknown events are skipped; `control_request` events or slash commands exit 2.
  - Stream events: `init`, `step_update` (`step_type` user_input, agent_response, tool or checkpoint; state ACTIVE or DONE), and `result`.
  - Status values: SUCCESS, ERROR, CANCELED, INTERRUPTED, INVALID, WAITING, RUNNING.
  - Approvals that cannot be obtained headless are *soft-denied*: the run continues, **exits 0**, and writes a notice to stderr.
  - Source: [agy headless](https://antigravity.google/docs/cli/headless.md)
- **Copilot CLI:** a plain prompt typed while the agent works is *steering* ("considered in the context of the current task"); Ctrl+Enter or Ctrl+Q *queues* it for the next turn. — [Steering agents in Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/steer-agents). Remote steering of CLI sessions from web, mobile and VS Code became GA on 2026-05-18. — [Changelog](https://github.blog/changelog/2026-05-18-remote-control-for-copilot-cli-sessions-now-generally-available-on-mobile-web-and-vs-code/)
- **Devin:** the coordinator messages running children. **Jules:** `sendMessage`. **Linear:** prompted webhooks plus a `stop` signal. — sources in Sections 1 and 3.
- **Antigravity:** comments on Artifacts are submitted as a batch, and the agent decides how to apply them. — [AI Engineer talk](https://ai.engineer/talks/HN-F-OQe6j0-defying-gravity)

### Inferences
- Hamstercule's notes now reach a running agent through `PostToolUse` hooks (`additionalContext`), which works only after a tool call and only for programs with hooks. For Claude workers there is now a documented, hook-free push path, the inbox socket, but it is lost if Hamstercule moves to `--bare`. For Codex, the app-server's `turn/steer` is the native equivalent, though it means replacing `codex exec` with a long-lived JSON-RPC client.
- Every product separates "steer now" from "queue for next turn". Hamstercule notes could carry that flag: urgent notes such as "a dependency you use just changed" go to steer, informational ones to queue.

### Gaps
- I could not confirm whether Copilot CLI `-p` accepts `--resume <id>`, or what its JSONL event types are.
- No documentation found for Cursor CLI mid-run input (its headless page covers output only).
- Whether the Claude inbox socket is reachable from inside a bubblewrap sandbox depends on the bind mounts. The docs mention only Claude Code's own sandbox settings (`sandbox.network.allowUnixSockets`).

## 5. Cross-harness interoperability: instructions files, skills, headless/JSON modes, resume

### Takeaway
AGENTS.md and Agent Skills (SKILL.md) are both under the Linux Foundation's Agentic AI Foundation (AAIF) and widely read. Claude Code still reads CLAUDE.md rather than AGENTS.md (the workaround is an `@AGENTS.md` import). The headless JSON formats have converged on "init, then typed step/item events, then result", but field names differ per program, and several have traps: exit 0 on a soft-denied action, a result followed by more turns, and stdout dropped when not a TTY.

### Cited Findings
- **Agent Skills:** Anthropic published the standard in Dec 2025 and later donated it, with the agentskills.io domain, to the AAIF. Anthropic says 70+ platforms have integrated it, including ChatGPT, Cursor, GitHub Copilot and VS Code (a vendor claim). Codex docs added Skills by 2025-12-20. I found no Gemini or Antigravity confirmation in the search, though Hamstercule's harness table already lists `antigravity-cli/skills`. — [Anthropic: donating Agent Skills](https://www.anthropic.com/news/donating-agent-skills-to-the-agentic-ai-foundation); [Simon Willison 2025-12-19](https://simonwillison.net/2025/dec/19/agent-skills)
- **AGENTS.md:** contributed to the AAIF in Dec 2025, alongside MCP and goose. Third-party counts: over 60K repositories, read by more than 30 agents including Codex, Copilot, Cursor and Gemini CLI. Nested files: the nearest one to the edited code wins (two secondary sources, no spec text). Claude Code reads CLAUDE.md natively, not AGENTS.md. — [OpenAI: AAIF](https://openai.com/blog/agentic-ai-foundation); [AAIF blog](https://aaif.io/blog/writing-an-effective-agents-md); [Morph guide](https://morphllm.com/agents-md-guide)
- **ACP (Agent Client Protocol):** Gemini CLI was the first integration; Copilot CLI has ACP mode in public preview (2026-01-28); Goose and OpenCode are listed; Claude Code and Codex connect through adapters. Reported counts of 25–30+ agents conflict. — [Copilot changelog](https://github.blog/changelog/2026-01-28-acp-support-in-copilot-cli-is-now-in-public-preview/); [ACP agents list](https://agentclientprotocol.com/overview/agents)

**Headless reference for an orchestrator (as documented, Nov 2026):**

| Program | Headless call | Machine output | Resume | Mid-run input | Traps |
|---|---|---|---|---|---|
| Claude Code | `claude -p` | `--output-format json` (`result`, `session_id`, `structured_output` with `--json-schema`, `total_cost_usd`) or `stream-json` (`system/init` with `capabilities`, `system/api_retry`, `permission_denied`, `result`) | `--resume <id or .jsonl path>`, `--continue` | `--input-format stream-json`; inbox socket | a result can be followed by another turn; `--bare` drops hooks and the socket; Manual mode by default from v2.1.302; SIGTERM exits 143 |
| Codex | `codex exec` | `--json` JSONL: `thread.started`, `turn.started`, `turn.completed` (with `usage`), `turn.failed`, `item.*`, `error`; `-o` writes the final message; `--output-schema` | `codex exec resume --last` or `<SESSION_ID>` (put `-C`, `--sandbox`, `--add-dir` before `resume`) | `codex app-server` `turn/steer` | `--full-auto` no longer supported; `--ephemeral` saves no rollout; project config loads only for trusted projects (`--trust`) |
| Antigravity | `agy -p` | `json` envelope (`conversation_id`, `status`, `response`, `usage`, `num_turns`) or `stream-json` (`init`, `step_update`, `result`) | `--conversation <id>`, `-c` | `--input-format stream-json` | soft-deny exits 0; `--print-timeout` defaults to 0s (no limit); issue #76 reports no stdout when not a TTY (fix status unknown) |
| Gemini CLI | `gemini -p` | `json` (`response`, `stats`, `error`) or stream (`init`, `message`, `tool_use`, `tool_result`, `error`, `result`) | see CLI ref | — | exit codes 42 = input error, 53 = turn limit; replaced by agy for free/Google One users from 2026-06-18 |
| Cursor CLI | `agent -p` (also `cursor-agent`) | `json` (`.result`) or `stream-json` (`system/init`, `assistant`, `tool_call` started/completed, `result`) plus `--stream-partial-output` | not on the headless page | — | admins can disable headless mode (enforced only client-side); `CURSOR_API_KEY` env |
| Copilot CLI | `copilot -p` | `--output-format=json` is JSONL | `--resume` with `-p` unverified | ACP mode | `--allow-all-tools` required for programmatic use |

Sources: [Claude headless](https://code.claude.com/docs/en/headless); [Codex non-interactive](https://learn.chatgpt.com/docs/non-interactive-mode); [agy headless](https://antigravity.google/docs/cli/headless.md); [agy issue #76](https://github.com/google-antigravity/antigravity-cli/issues/76); [Gemini CLI headless](https://geminicli.com/docs/cli/headless/); [Cursor CLI headless](https://cursor.com/docs/cli/headless); [Copilot CLI reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference)

### Inferences
- An orchestrator should take per-program event parsing from the program's own published schema where one exists (`codex app-server generate-json-schema`, Claude's `system/init.capabilities`), not by comparing version strings.
- "Exit 0" is not "task done" for agy (soft-deny), and "first `result`" is not "run over" for Claude. Hamstercule should judge completion by its own hand-in call (`ham` submission), which it largely does already.

### Gaps
- Gemini CLI's exact `--output-format` value strings and resume flag were not on the headless page.
- OpenCode, Goose, Amp, Droid and Kimi CLI JSON event schemas were not re-verified this round.

## Implications for Hamstercule

Hamstercule already does several things most products do not. `board.merge` rebuilds each submission on the current `ham/main` with `git merge-tree --write-tree`, re-runs the check when main moves, and re-reviews when main changed files under an accepted change. Declared scopes keep overlapping tasks from running at once. Notes reach agents through a `PostToolUse` hook. The suggestions below build on that; each is small enough to implement in stdlib Python.

1. **Send "what landed" to related live tasks (highest evidence).** When a change lands on `ham/main`, compute the files it touched (`git diff --name-only old..new`). For every leased task whose scope, or whose current branch diff, touches those files or imports them, post a typed note: what changed, the commit id, and "rebase or re-check before handing in". This is the intervention measured at 82% recovery in [arXiv 2609.25396](https://arxiv.org/abs/2609.25396). Keep it a state signal, not chat ([ParallACT](https://arxiv.org/abs/2611.00314): an open channel helps little).
2. **Pairwise early-conflict check between in-flight branches (Clash-style).** On each push of a task branch (or every N minutes), run `git merge-tree --write-tree --name-only` of that branch against every other live task branch and against `ham/main` (0.02 s median per pair per MERGEGYM). Show conflicts on the board and send a note to both agents. Optionally make `ham-hook` a `PreToolUse` check for Claude/Codex that returns "ask" or a note when the file is in another live branch's diff. Do not use this to *schedule* tasks: MERGEGYM measured 65% longer run time for de-overlapping.
3. **Detect scope drift.** Compare the files a submission actually changed with its declared `--scope`. Flag or re-queue submissions that strayed outside it, since overlap blocking only works if scopes are honest. MERGEGYM's 47% of conflicts between disjoint file sets argues for keeping the always-rebuild-on-main step regardless.
4. **Batch-and-bisect in the merge queue when it backs up.** When several items are `checking`, merge them in sequence onto main and run the check once on the stack. If it fails, bisect (Gas Town Refinery). This cuts check runs in the sandbox from N to about log N on a green queue. Keep the single-item path for a short queue.
5. **Use native mid-turn input where it exists, and fall back to the hook.**
   - Claude workers: keep them out of `--bare` (or pass `--settings '{"crossSessionInbound":"accept"}'`), and have the daemon write urgent notes to the session's inbox socket (`CLAUDE_CODE_MESSAGING_SOCKET`, captured by a `SessionStart` hook). The socket must be bind-mounted into the bubblewrap sandbox. Messages arrive between tool calls, like the hook, but also wake an idle session.
   - Codex: consider a `codex app-server` driver using `turn/steer` with `expectedTurnId`. It also yields `turn/diff/updated` for live diffs.
   - agy: `--input-format stream-json`.
   - Give each note a `steer|queue` flag, as every product does.
6. **Live progress through stream formats.** Switch Claude, agy and Cursor from `--output-format json` to `stream-json` (and Codex is already `exec --json`) and forward a reduced event set to the hub's event log: tool started/completed, file changed, API retry, permission denied. That gives a board row the "Working / Needs input / Failed" states the products show. Parse `permission_denied` (Claude) and the stderr soft-deny notice (agy) into "needs input" instead of letting the task hand in incomplete.
7. **Completion gates as board rules.** Mirror Claude's `TaskCompleted` exit-2 pattern on the hub: a hand-in is refused, with feedback, unless the check passes and the declared assertions are addressed. Borrow Factory's validation contract: let a task carry a short list of testable assertions written when it is posted, and have the cross-owner reviewer judge against that list rather than against the author's own summary.
8. **Board data-model additions from beads and Linear.** Recompute `is_blocked`/ready on every write (not on read); add `supersedes`/`duplicates` links so the auto-approved agent proposals can be merged; add dated deferral that wakes a task; separate "owner" (the person) from "delegate" (the agent working the lease), as Linear does; give each task a hash-style id that cannot collide across owners.
9. **Resume on retry.** Store each attempt's session id (Claude `session_id`, Codex `thread.started` id, agy `conversation_id`) on the lease. A retried or expired lease can then resume with `--resume`, `codex exec resume <id>` or `--conversation <id>` instead of starting cold.
10. **Instruction-file hygiene across programs.** Write `AGENTS.md` as the single source of instructions and add a one-line `@AGENTS.md` import to `CLAUDE.md`, since Claude Code does not read AGENTS.md. Keep skills in SKILL.md form (`ham skills install` already does this).
11. **Harness traps to encode in `drive.py`.**
    - Claude: do not treat the first `result` as the end of the run. From v2.1.302, `-p` starts in Manual mode, so keep setting `--permission-mode` explicitly, and consider `--permission-prompts none`.
    - agy: exit 0 can mean an action was soft-denied. Set `--print-timeout`. Test piped stdout (issue #76).
    - Codex: `--full-auto` is no longer supported; project config needs `--trust`.
    - Copilot: needs `--allow-all-tools`; its JSON is JSONL.
