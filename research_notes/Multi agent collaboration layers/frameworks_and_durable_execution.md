# Multi-agent orchestration frameworks and durable-execution engines (state as of 27 November 2026)

Conventions used in these notes:

- "Registry check 2026-11-27" means I queried the PyPI, npm or GitHub public API directly on that date. Version and star numbers from those checks are first-hand. Stars and downloads are a rough adoption signal only.
- "Vendor" marks a claim from the party that sells or maintains the thing. "Independent" marks a third party. "Secondary, unverified" marks a blog or aggregator claim I could not confirm against a primary source.
- "Earlier state" marks sources older than 2026.
- Several facts reached me through search-result summaries, not a full page read. Those are flagged "(search summary)".

## 1. LangGraph and LangGraph Platform: graph + checkpointer model, durable execution, interrupts, multi-agent patterns, status

### Takeaway
LangGraph is still the most-cited "production default": a state graph whose shared state is checkpointed at each super-step into SQLite/Postgres, with interrupts for human input and resume by thread ID. It is actively maintained (1.2.24), but independent voices in 2026 say checkpointing is not full durable execution, and Thoughtworks moved it from Adopt to Trial because one global shared state is not always the right model.

### Cited Findings
**Version and maintenance**
- `langgraph` is at 1.2.24, released 2026-11-20; `langgraph-checkpoint` is at 4.3.2 (2026-11-14); JS `@langchain/langgraph` is at 1.7.5 (2026-11-17). Registry check 2026-11-27. — [PyPI langgraph](https://pypi.org/project/langgraph/), [PyPI langgraph-checkpoint](https://pypi.org/project/langgraph-checkpoint/), [npm @langchain/langgraph](https://www.npmjs.com/package/@langchain/langgraph)
- 1.0 went GA in October 2025 with a no-breaking-changes pledge until 2.0. 1.2.0 (12 May 2026) added per-node timeouts, error handlers, graceful shutdown, a new channel type that reduces checkpoint overhead for long threads, and a v3 streaming API (search summary of the official changelog). — [LangChain changelog](https://docs.langchain.com/oss/python/releases/changelog/index.html)
- GitHub: 45,506 stars, last push 2026-11-26, not archived (registry check 2026-11-27). A March 2026 snapshot by an AWS author gave 26.1K. — [GitHub langchain-ai/langgraph](https://github.com/langchain-ai/langgraph), [AWS/Mike Chambers, March 2026](https://dev.to/aws/nine-agent-frameworks-compared-with-data-and-code-2imh)

**Coordination and state model**
- "A checkpointer saves a snapshot of graph state at each super-step, organized into threads." A super-step is one tick in which all scheduled nodes run, possibly in parallel. Resume and time travel are only possible from super-step boundaries. `thread_id` is the primary key. — [LangGraph checkpointers docs](https://docs.langchain.com/oss/python/langgraph/checkpointers)
- Three durability modes: `"exit"` (save only when the run ends, errors or interrupts; a mid-run crash leaves nothing), `"async"` (persist while the next step runs; small risk of a missing checkpoint on crash), `"sync"` (persist before the next step starts; most durable, slower). — [LangGraph checkpointers docs](https://docs.langchain.com/oss/python/langgraph/checkpointers)
- Partial-failure handling: if one node fails in a super-step, "LangGraph stores pending checkpoint writes from any other nodes that completed successfully at that super-step", so those nodes are not re-run on resume. Resume is `graph.invoke(None, config)`, which "Loads the latest checkpoint and retries unfinished work." — [LangGraph checkpointers docs](https://docs.langchain.com/oss/python/langgraph/checkpointers)
- Backends: in-memory, SQLite (`SqliteSaver`), Postgres, MongoDB, Azure Cosmos DB. Serializer is `JsonPlusSerializer` with optional pickle fallback and optional AES encryption. — [LangGraph checkpointers docs](https://docs.langchain.com/oss/python/langgraph/checkpointers)
- Two persistence layers: checkpointers are thread-scoped; a separate Store holds cross-thread key-value data ("user preferences, facts, and shared knowledge"). Each subgraph manages its own checkpoint namespace. Checkpoints accumulate and need pruning or a retention policy. — [LangGraph persistence overview](https://docs.langchain.com/oss/python/langgraph/durable-execution)

**Human-in-the-loop**
- A checkpointer is required for interrupts. `interrupt()` pauses; `graph.invoke(Command(resume=answer), config)` resumes, and "The interrupted node starts again from its beginning." Interrupts "are always re-triggered during replay." — [LangGraph checkpointers docs](https://docs.langchain.com/oss/python/langgraph/checkpointers)

**Multi-agent patterns**
- Current LangChain docs list five patterns: Subagents ("A main agent coordinates subagents as tools"), Handoffs, Skills, Router, and Custom workflow built on LangGraph. They say multi-agent is often unnecessary: "a single agent with the right (sometimes dynamic) tools and prompt can often achieve similar results." — [LangChain multi-agent docs](https://docs.langchain.com/oss/python/langchain/multi-agent)
- The same page publishes call counts: for a one-shot task Subagents costs 4 model calls against 3 for Handoffs, Skills and Router; on a multi-domain task Subagents and Router take 5 calls at about 9K tokens, Handoffs 7+ calls at about 14K+, Skills 3 calls at about 15K. (Vendor's own illustrative numbers.) — [LangChain multi-agent docs](https://docs.langchain.com/oss/python/langchain/multi-agent)
- The dedicated libraries look stale: `langgraph-supervisor` last released 0.0.31 on 2025-11-19 and `langgraph-swarm` 0.1.0 on 2025-12-04 (registry check 2026-11-27). — [PyPI langgraph-supervisor](https://pypi.org/project/langgraph-supervisor/), [PyPI langgraph-swarm](https://pypi.org/project/langgraph-swarm/)

**Independent and competitor criticism**
- Temporal (competitor, July 2026): "LangGraph checkpoints state, but checkpoints are not durable execution." "A LangGraph run lives in a single process, so if that process dies then the run dies with it." "The checkpoint preserves your data, not your execution." — [Temporal blog, 16 July 2026](https://temporal.io/blog/temporal-langgraph-plugin-durable-execution)
- HackerNoon crash test (independent, 24 Sept 2026): default durability is `async`, so under a hard crash the newest checkpoint may never reach Postgres; tool calls inside one node all re-run on resume; a checkpointer "holds state, it does not hold a schedule", so multi-day waits are a ceiling. The author's recommended default is still "build it as a graph, attach a Postgres checkpointer, set durability to sync, and move on." — [HackerNoon, Paolo Perrone](https://hackernoon.com/durable-execution-for-ai-agents-langgraph-dbos-inngest-and-temporal-compared)
- Thoughtworks Radar moved LangGraph from Adopt (Nov 2025) to Trial (April 2026). Reason given: modelling every multi-agent system as a stateful graph with one global shared state is not always the best fit; the alternative seen in Pydantic AI starts with simple agents that communicate through code and adds graph structure only when needed, so each agent sees only the state it needs. The page also notes the blip is no longer on the current Radar edition. — [Thoughtworks Radar: LangGraph](https://www.thoughtworks.com/radar/languages-and-frameworks/langgraph)

### Inferences
- The LangGraph model worth copying is small: a named thread, a checkpoint at every step boundary, "pending writes" so completed siblings are not re-run, and resume by re-invoking with the same ID. All of this fits in files on disk.
- The interrupt rule ("the interrupted node starts again from its beginning") means any side effect before the interrupt point runs twice. A small project should make the pause point the first thing a step does, or make the step idempotent.
- The stale supervisor/swarm packages plus the newer "subagents as tools" docs suggest LangChain has folded those patterns into the main `langchain` agent API. I did not find an explicit deprecation notice.
- LangGraph assumes one process owner per graph run. Nothing in the fetched docs covers agents owned by different people.

### Gaps
- LangGraph Platform naming and status: the server docs now live under a LangSmith path ([Agent Server changelog](https://docs.langchain.com/langsmith/agent-server-changelog)), which suggests the hosted product was rebranded under LangSmith. I did not read that page and cannot state the current product name, pricing or feature set.
- I could not fetch a LangGraph page that states its determinism and replay rules for the functional API (tasks); the durable-execution URL served the persistence overview instead.
- Whether the LangGraph server exposes A2A endpoints was not confirmed in any source I read.

## 2. Microsoft: AutoGen, the AG2 fork, and Microsoft Agent Framework

### Takeaway
Microsoft Agent Framework (MAF) is the current product (1.0 on 3 April 2026, now 1.26.0); AutoGen is finished and its repository is archived; Semantic Kernel still ships maintenance releases. AG2, the community fork run by AutoGen's original authors, is active and crossed its own 1.0 in 2026. The actor/event-driven idea lives on as MAF's graph Workflows plus named orchestration patterns.

### Cited Findings
**Microsoft Agent Framework**
- 1.0 for .NET and Python was announced 3 April 2026 (one source says 2 April). Stable parts: the single-agent abstraction and connectors (Foundry, Azure OpenAI, OpenAI, Anthropic, Bedrock, Gemini, Ollama), middleware, pluggable memory, a graph-based Workflows engine with branching, fan-out and convergence, checkpointing and hydration, and declarative YAML agents. — [Microsoft DevBlogs, MAF 1.0](https://devblogs.microsoft.com/agent-framework/microsoft-agent-framework-version-1-0/)
- Orchestration patterns carried over from AutoGen and Microsoft Research: sequential, concurrent, handoff, group chat and Magentic-One. "All patterns support streaming, checkpointing, human-in-the-loop approvals, and pause/resume for long-running workflows." (Vendor.) — [Microsoft DevBlogs, MAF 1.0](https://devblogs.microsoft.com/agent-framework/microsoft-agent-framework-version-1-0/)
- MCP is stable in 1.0. On A2A the post says "A2A 1.0 support coming soon." Still preview at 1.0: DevUI, hosting on Foundry or Azure Durable Functions, an "Agent Harness", and harnesses for the GitHub Copilot SDK and Claude Code SDK. — [Microsoft DevBlogs, MAF 1.0](https://devblogs.microsoft.com/agent-framework/microsoft-agent-framework-version-1-0/)
- `agent-framework` on PyPI is at 1.26.0 (2026-11-12). A separate `microsoft/agent-framework-go` repository exists (707 stars, pushed 2026-11-27). Registry check 2026-11-27. — [PyPI agent-framework](https://pypi.org/project/agent-framework/), [GitHub microsoft/agent-framework-go](https://github.com/microsoft/agent-framework-go)
- Durable Task extension: registering agents makes them "automatically durable with persistent sessions, built-in API endpoints, and distributed scaling"; each agent session is a durable entity; in a deterministic orchestration each agent call is checkpointed and completed calls are not re-executed on recovery. Hosting is Azure Functions or bring-your-own compute against a Durable Task Scheduler backend. Announced as public preview in December 2025; docs still use prerelease packages (search summary). — [Microsoft Learn: durable agents](https://learn.microsoft.com/en-us/azure/durable-task/sdks/durable-agents-microsoft-agent-framework), [Microsoft Tech Community](https://techcommunity.microsoft.com/blog/appsonazureblog/-/4467122)

**AutoGen**
- The repository is archived: GitHub API returns `archived: true`, last push 2026-11-12, last release `python-v0.7.5` on 2025-09-30 (registry check 2026-11-27). `autogen-agentchat` and `autogen-core` on PyPI are both stuck at 0.7.5 (2025-09-30). — [GitHub microsoft/autogen](https://github.com/microsoft/autogen), [PyPI autogen-agentchat](https://pypi.org/project/autogen-agentchat/)
- The README now states: "Microsoft is not providing bug fixes, security fixes, new features, or support for this project," and sends new users to Microsoft Agent Framework with a migration guide. This is stricter than the October 2025 wording reported by the press, when Microsoft said AutoGen and Semantic Kernel would keep receiving bug fixes and security patches (earlier state). — [GitHub microsoft/autogen](https://github.com/microsoft/autogen); earlier wording in [VentureBeat](https://venturebeat.com/ai/microsoft-retires-autogen-and-debuts-agent-framework-to-unify-and-govern)
- Core model, as the README still describes it: the Core API "implements message passing, event-driven agents, and local and distributed runtime for flexibility and power", with cross-language .NET and Python support; AgentChat is "a simpler but opinionated API for rapid prototyping" built on Core (two-agent and group chats); Extensions add model clients and code execution. — [GitHub microsoft/autogen](https://github.com/microsoft/autogen)
- AutoGen has 61,973 stars (registry check 2026-11-27), against 55.4K in March 2026. Stars keep rising on an archived repository, which shows how weak the signal is. The same March snapshot notes the 0.2 to 0.4 rewrite left outdated tutorials online. — [GitHub microsoft/autogen](https://github.com/microsoft/autogen), [AWS/Mike Chambers](https://dev.to/aws/nine-agent-frameworks-compared-with-data-and-code-2imh)

**Semantic Kernel**
- `semantic-kernel` is at 1.47.0 (2026-11-05) and the repository was pushed 2026-11-27 with 28,810 stars, so it is still shipping (registry check 2026-11-27). — [PyPI semantic-kernel](https://pypi.org/project/semantic-kernel/), [GitHub microsoft/semantic-kernel](https://github.com/microsoft/semantic-kernel)

**AG2**
- `ag2` is at 1.3.4 (2026-11-22); `ag2ai/ag2` has 5,092 stars and was pushed 2026-11-27 (registry check 2026-11-27). — [PyPI ag2](https://pypi.org/project/ag2/), [GitHub ag2ai/ag2](https://github.com/ag2ai/ag2)

### Inferences
- "Actor model" as a selling point has faded at Microsoft. MAF 1.0 leads with a graph workflow engine, checkpointing and named patterns; the distributed actor runtime of AutoGen Core is not listed among MAF 1.0's stable features in the announcement.
- Group chat (a manager picks the next speaker over a shared transcript) survives only as one pattern among five. For a hub that leases discrete tasks, group chat is the least relevant of them.
- The AutoGen history is a warning for integrators: 0.2 to 0.4 was a rewrite, then the project was superseded within about a year, then archived. Depending on a framework's internal abstractions is risky; depending on a wire protocol is less so.

### Gaps
- Whether MAF has shipped A2A 1.0 support since the April 2026 "coming soon" note: not confirmed.
- The main MAF repository: `api.github.com/repos/microsoft/agent-framework` returned "Not Found" on 2026-11-27, so I have no star count or activity date for it. It may have moved; I did not resolve this.
- Whether the Durable Task extension has left preview: not confirmed.
- AG2 details beyond the version: secondary guides surfaced in search say AG2 1.0.0 shipped 27 July 2026, was not a drop-in upgrade, and moved the classic API to a separate `ag2-classic` repository. I did not verify this against AG2 release notes. AG2's coordination model after 1.0 is therefore unconfirmed.

## 3. CrewAI, OpenAI Agents SDK and AgentKit, Google ADK, Pydantic AI, Mastra, LlamaIndex Workflows, smolagents, Agno, Strands, others

### Takeaway
Every active framework now pairs LLM-driven agents with a code-defined workflow or graph layer and some form of pause/resume. The notable 2026 events are ADK 2.0's rebuild around graph workflows, OpenAI's April harness-and-sandbox release plus the retirement of Agent Builder, and Pydantic AI's move to delegate durability to nine external engines.

### Cited Findings
**Current versions (registry check 2026-11-27)**

| Framework | Package and version | Released | GitHub stars | Source |
|---|---|---|---|---|
| CrewAI | `crewai` 1.15.45 | 2026-11-24 | 61,325 | [PyPI](https://pypi.org/project/crewai/), [GitHub](https://github.com/crewAIInc/crewAI) |
| OpenAI Agents SDK | `openai-agents` 0.26.0; `@openai/agents` 0.22.0 | 2026-11-24; 2026-11-12 | 30,900 | [PyPI](https://pypi.org/project/openai-agents/), [GitHub](https://github.com/openai/openai-agents-python) |
| Google ADK | `google-adk` 2.15.1 | 2026-11-25 | 22,368 | [PyPI](https://pypi.org/project/google-adk/), [GitHub](https://github.com/google/adk-python) |
| Pydantic AI | `pydantic-ai` 2.76.0 | 2026-11-27 | 21,427 | [PyPI](https://pypi.org/project/pydantic-ai/), [GitHub](https://github.com/pydantic/pydantic-ai) |
| Mastra | `@mastra/core` 1.86.0 | 2026-11-25 | 29,857 | [npm](https://www.npmjs.com/package/@mastra/core), [GitHub](https://github.com/mastra-ai/mastra) |
| LlamaIndex Workflows | `llama-index-workflows` 2.26.1 | 2026-10-21 | 53,024 (whole llama_index repo) | [PyPI](https://pypi.org/project/llama-index-workflows/), [GitHub](https://github.com/run-llama/llama_index) |
| smolagents | `smolagents` 1.26.0 | 2026-05-29 | 30,568 | [PyPI](https://pypi.org/project/smolagents/), [GitHub](https://github.com/huggingface/smolagents) |
| Agno | `agno` 3.2.1 | 2026-11-17 | 43,324 | [PyPI](https://pypi.org/project/agno/), [GitHub](https://github.com/agno-agi/agno) |
| Strands (AWS) | `strands-agents` 1.67.0 | 2026-11-25 | 9,300 | [PyPI](https://pypi.org/project/strands-agents/), [GitHub](https://github.com/strands-agents/harness-sdk) |

- The Strands repository `strands-agents/sdk-python` now redirects to `strands-agents/harness-sdk` (registry check 2026-11-27). — [GitHub strands-agents/harness-sdk](https://github.com/strands-agents/harness-sdk)
- smolagents has had no PyPI release since 2026-05-29, although the repository was pushed 2026-11-26. — [PyPI smolagents](https://pypi.org/project/smolagents/)

**CrewAI (role-based crews plus Flows)**
- CrewAI's own production guidance is Flow-first: "we recommend starting with a Flow." Flow state is a Pydantic model; crews are units of work called from flow methods with state passed explicitly. — [CrewAI production architecture](https://docs.crewai.com/en/concepts/production-architecture)
- `@persist` saves flow state to a database so execution can resume after a crash or while waiting for a human; `kickoff(inputs={"id": <uuid>})` resumes the same flow; `restore_from_state_id` forks a persisted flow into a new lineage. `kickoff_async` is recommended for long-running work. — [CrewAI production architecture](https://docs.crewai.com/en/concepts/production-architecture)
- Flows support human feedback through a `@human_feedback` decorator; the enterprise page says it needs CrewAI 1.8.0 or higher and applies to Flows, not Crews (search summary). — [CrewAI Flow HITL management](https://docs.crewai.com/en/enterprise/features/flow-hitl-management)
- Competitor critique (Diagrid): `@persist` writes state to SQLite after each successful method, and saving state alone does not resume execution (search summary). — [Diagrid on CrewAI durable execution](https://www.diagrid.io/learn/crewai-durable-execution)
- An AWS author's March 2026 comparison calls CrewAI's MCP and A2A support first-class. — [AWS/Mike Chambers](https://dev.to/aws/nine-agent-frameworks-compared-with-data-and-code-2imh)

**OpenAI Agents SDK and AgentKit**
- Core primitives: agents, "Agents as tools / Handoffs, which allow agents to delegate to other agents for specific tasks", and guardrails. Sessions are "A persistent memory layer for maintaining working context within an agent loop", with SQLAlchemy, SQLite, encrypted, Redis, MongoDB and Dapr backends. Tracing, human-in-the-loop (with a serialisable run state for interruptions) and MCP are built in. The docs front page does not mention A2A. — [OpenAI Agents SDK docs](https://openai.github.io/openai-agents-python/)
- 15 April 2026 update (vendor): a model-native harness with configurable memory, filesystem tools, skills, AGENTS.md, shell and apply-patch tools; native sandbox execution with a Manifest describing the workspace; harness kept separate from compute so credentials stay away from model-generated code. "When the agent's state is externalized, losing a sandbox container does not mean losing the run." Snapshot and rehydration let a run "continue from the last checkpoint if the original environment fails or expires." Python first; TypeScript planned. Sandbox partners: Blaxel, Cloudflare, Daytona, E2B, Modal, Runloop, Vercel. — [OpenAI, The next evolution of the Agents SDK](https://openai.com/index/the-next-evolution-of-the-agents-sdk/)
- The SDK is still pre-1.0 (0.26.0) despite being described as generally available. — [PyPI openai-agents](https://pypi.org/project/openai-agents/)
- Temporal's integration for the Python SDK went public preview in July 2025 and GA on 23 March 2026 (search summary; vendor). — [Temporal blog](https://temporal.io/blog/announcing-openai-agents-sdk-integration)
- Agent Builder (the visual canvas in AgentKit) is being retired: OpenAI's AgentKit page carries an update saying Agent Builder and Evals are being wound down and will no longer be available on the platform from 30 November 2026; OpenAI points code-based workflows to the Agents SDK (search summary of the official page). — [OpenAI, Introducing AgentKit](https://openai.com/index/introducing-agentkit/)

**Google ADK**
- ADK 2.0 adds a "structured workflow runtime and task-collaboration model" on top of v1: workflows are directed graphs whose nodes are LLM agent steps, tool calls or human-in-the-loop steps, with conditional edges; execution paths can use native Python control flow and asyncio; new Task and Single-turn modes give each agent only the context it needs. Stated motive: "For production-grade reliability, you need full deterministic control over your application flow." In 1.x, workflow agents could only express basic serial and parallel sequences. (Vendor, 1 July 2026.) — [Google Developers Blog, Why we built ADK 2.0](https://developers.googleblog.com/en/why-we-built-adk-20/)
- ADK 2.0 is available for Python, TypeScript and Go; sessions written by 2.0 are readable by 1.28+ but not older 1.x; the event schema gained `node_info` and `output` fields (search summary). — [ADK 2.0 docs](https://adk.dev/2.0/)
- Run state lives in the session: ADK Go 2.0 can reconstruct a paused workflow by scanning session history, so a workflow recovers after a restart; any node can pause and request input (search summary). — [Google Developers Blog, Announcing ADK Go 2.0](https://developers.googleblog.com/en/announcing-adk-go-20/)
- v1 primitives were `SequentialAgent`, `ParallelAgent`, `LoopAgent` and `LlmAgent`; the AWS author found session state management rough (March 2026, earlier state relative to 2.0). — [AWS/Mike Chambers](https://dev.to/aws/nine-agent-frameworks-compared-with-data-and-code-2imh)

**Pydantic AI**
- Now on a 2.x line (2.76.0). Durable execution is delegated to external engines through a "durability" capability: Temporal, DBOS, Prefect, Restate, AWS Lambda, Absurd, pgtask, Azure Durable Task and Apache Airflow. Only one engine can be attached per agent. — [Pydantic AI durable execution overview](https://pydantic.dev/docs/ai/capabilities/durable_execution/overview/)
- Caveats from the same page: a tool marked `durable=False` runs in workflow code and "re-runs on every replay", so it must be deterministic; changing a tool's placement breaks in-flight runs on every engine except DBOS; streaming behaves differently per engine. Engines keep a run alive through crashes; saving, resuming or forking runs is a separate `StepPersistence` feature in "Pydantic AI Harness". — [Pydantic AI durable execution overview](https://pydantic.dev/docs/ai/capabilities/durable_execution/overview/)
- Deployment trade-off stated in the production guide: DBOS runs in your process against Postgres or SQLite with no server; Temporal and Restate need a server your workers connect to (search summary). — [Pydantic AI production guide](https://pydantic.dev/docs/ai/production/)

**Mastra (TypeScript)**
- 1.0 stable on 20 January 2026 with locked APIs, server adapters (Express, Hono, Fastify, Koa), composite storage per domain, and a unified observability schema. Vendor-reported adoption at launch: over 300k weekly npm downloads, about 19.8k stars, production users named as Replit, PayPal, Sanity, Marsh McLennan. — [Mastra 1.0 announcement](https://mastra.ai/blog/announcing-mastra-1)

**LlamaIndex Workflows, smolagents, Agno, Strands**
- LlamaIndex multi-agent is described as agent handoff plus microservices with message queues; MCP support was "emerging/partial" in March 2026. — [AWS/Mike Chambers](https://dev.to/aws/nine-agent-frameworks-compared-with-data-and-code-2imh)
- smolagents is a code-generating agent framework; CVE-2025-9959 (sandbox escape) was fixed in 1.21.0; the comparison does not describe a multi-agent model for it. — [AWS/Mike Chambers](https://dev.to/aws/nine-agent-frameworks-compared-with-data-and-code-2imh)
- Strands offers Graph, Swarm and Workflow multi-agent patterns, a hook system for interception, and A2A support; the author (an AWS employee) cites 14 million SDK downloads with no measurement date. — [AWS/Mike Chambers](https://dev.to/aws/nine-agent-frameworks-compared-with-data-and-code-2imh)
- Agno's PyPI version (3.2.1) is ahead of what 2026 comparison blogs report (they cite 2.x), which shows how quickly secondary comparisons go stale. — [PyPI agno](https://pypi.org/project/agno/)

### Inferences
- "Role-based crew" is no longer CrewAI's own recommended top-level structure; a typed-state Flow is, with crews as callable units. This matches ADK 2.0 and MAF Workflows.
- OpenAI's April 2026 release and the retirement of Agent Builder point the same way: code-first SDK plus a sandboxed workspace, not a visual canvas. Microsoft ("Agent Harness"), Pydantic ("Pydantic AI Harness") and AWS (repository renamed `harness-sdk`) all adopted the word "harness" in 2026.
- For a stdlib-only project, none of these is a dependency candidate. They are candidates for what a worker runs internally. The hub should not care which one.
- Release cadence is very high (several packages released within three days of this check). Pinning to framework internals would mean constant churn.

### Gaps
- OpenAI server-side "Agents API": one secondary source says a hosted API handling sessions, compaction and subagent delegation went to public beta on 10 September 2026. Not verified against OpenAI documentation.
- ADK 2.0 Python GA date conflicts: Google's July 2026 post says Python workflows were available since March 2026; a secondary summary says Python 2.0 GA landed in May.
- I did not read primary docs for Agno, smolagents, LlamaIndex Workflows or Strands, so their state, HITL and failure models are not sourced here beyond the March 2026 comparison.
- Mastra workflow suspend/resume, snapshots, agent networks and A2A are not mentioned in the 1.0 post I read; unverified.
- CrewAI checkpointing behind `CREWAI_CHECKPOINT` (said to need 1.14+) comes only from a CopilotKit vendor post (search summary): [CopilotKit](https://www.copilotkit.ai/blog/crewai-is-fully-agui-compatible).
- A2A support in ADK, Pydantic AI and LangGraph's server is widely assumed but was not confirmed in any page I read.

## 4. Anthropic: Claude Agent SDK, Claude Code subagents, agent teams, background agents and workflows; published guidance

### Takeaway
Claude Code now has five distinct ways to run agents in parallel, and the agent-teams design is the closest published analogue to a file-based hub: a shared task list on disk claimed under a file lock, plus one JSON inbox file per agent. It is experimental, single-machine and single-session, and it does not use worktrees. Anthropic's own guidance remains "simplest thing first", with multi-agent justified for parallelisable, high-value work at roughly 15 times chat token cost.

### Cited Findings
**The five approaches (official comparison)**
- Subagents: delegated workers inside one session that return a summary. Agent view: one screen to dispatch and monitor background sessions (research preview). Agent teams: coordinated sessions with a shared task list and inter-agent messaging, managed by a lead (experimental, off by default). Projects: an ongoing conversation that starts parallel cloud sessions called threads (public beta). Dynamic workflows: a script that runs many subagents and cross-checks results. "In every approach the workers are Claude sessions. To involve a different tool, expose it to Claude as an MCP server." — [Claude Code docs: Run agents in parallel](https://code.claude.com/docs/en/agents)
- Choosing rule: who coordinates (Claude turn by turn, the user, a lead agent, or a script), whether workers must talk to each other, and whether tasks touch the same files. — [Claude Code docs: Run agents in parallel](https://code.claude.com/docs/en/agents)

**Agent teams: coordination mechanics**
- Enabled with `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`. Components: team lead, teammates (separate Claude Code instances), task list, mailbox. — [Claude Code docs: Agent teams](https://code.claude.com/docs/en/agent-teams)
- Task list: three states (pending, in progress, completed) plus dependencies; a blocked task is not self-claimed; dependents unblock automatically when a task completes. "Task claiming uses file locking to prevent race conditions when multiple teammates try to claim the same task simultaneously." Stored at `~/.claude/tasks/{team-name}/` and kept after the session ends. — [Claude Code docs: Agent teams](https://code.claude.com/docs/en/agent-teams)
- Mailbox: "Each agent's mailbox is a JSON file at `~/.claude/teams/{team-name}/inboxes/{agent-name}.json`." Entries are validated on read and malformed ones removed. A message is reported as sent only when the write to the recipient's file succeeds. There is no broadcast: "To reach everyone, send one message per recipient." — [Claude Code docs: Agent teams](https://code.claude.com/docs/en/agent-teams)
- Team config at `~/.claude/teams/{team-name}/config.json` holds a `members` array (name, agent ID, agent type) that teammates read to discover each other; it is runtime state and is removed when the session ends. — [Claude Code docs: Agent teams](https://code.claude.com/docs/en/agent-teams)
- Worktrees are not used by teams: "Agent teams don't isolate teammates in worktrees, so partition the work so each teammate owns a different set of files." "Two teammates editing the same file leads to overwrites." — [Claude Code docs: Run agents in parallel](https://code.claude.com/docs/en/agents), [Claude Code docs: Agent teams](https://code.claude.com/docs/en/agent-teams)
- This contradicts third-party write-ups that say teams isolate edits with git worktrees or keep the task list in the project directory. — [MindStudio (third party)](https://www.mindstudio.ai/blog/claude-code-agent-teams-shared-task-list); contradicted by [Claude Code docs: Agent teams](https://code.claude.com/docs/en/agent-teams)
- Trust rule for inter-agent messages: the receiver is told the message came from another Claude session, not the user. "A teammate can't approve a permission prompt or supply consent on your behalf, and a teammate that was denied an action can't relay it to another teammate to bypass the check." — [Claude Code docs: Agent teams](https://code.claude.com/docs/en/agent-teams)
- Quality gates are hooks: `TeammateIdle`, `TaskCreated`, `TaskCompleted`; exit code 2 blocks the transition and sends feedback. — [Claude Code docs: Agent teams](https://code.claude.com/docs/en/agent-teams)
- Stated limitations: no session resumption for in-process teammates; "Task status can lag: teammates sometimes fail to mark tasks as completed, which blocks dependent tasks"; one team per session; no nested teams; lead is fixed; teammates not spawned in non-interactive (`-p`) or Agent SDK sessions. Teammates "may stop after encountering errors instead of recovering." — [Claude Code docs: Agent teams](https://code.claude.com/docs/en/agent-teams)
- Sizing guidance: 3 to 5 teammates, 5 to 6 tasks each; tokens scale linearly with teammates. — [Claude Code docs: Agent teams](https://code.claude.com/docs/en/agent-teams)

**Dynamic workflows: a small replay-based durable runtime**
- "A dynamic workflow is a JavaScript script that orchestrates many subagents at once." Primitives: `agent()`, `pipeline()`, `parallel()`, `phase()`, `log()`. The script holds the loop, branching and intermediate results; only the final answer enters the main context. — [Claude Code docs: Dynamic workflows](https://code.claude.com/docs/en/workflows)
- Resume is replay with memoised results: "Claude Code replays the run in the order agents start, and each agent either returns its saved result or runs again." The first agent whose prompt differs from the previous run re-runs, and so does every agent after it. A failed agent in mid fan-out re-runs everything started after it. — [Claude Code docs: Dynamic workflows](https://code.claude.com/docs/en/workflows)
- Determinism is enforced: "Claude Code makes `Date.now()`, `Math.random()`, and a no-argument `new Date()` throw inside the script, so that a relaunched run repeats the same `agent()` calls." — [Claude Code docs: Dynamic workflows](https://code.claude.com/docs/en/workflows)
- Liveness: an agent whose output stops for the stall window restarts from the same prompt, at most five restarts, then fails; inside `parallel()`/`pipeline()` a failure becomes `null` and the run continues. Relaunch is refused while agents from the stopped run are still alive, "so a second copy of those agents can't run alongside them." — [Claude Code docs: Dynamic workflows](https://code.claude.com/docs/en/workflows)
- Limits: 16 concurrent agents by default (configurable 1 to 256), 4,096 items per fan-out call, 1,000 agents per run, no mid-run user input. Saved results live under the session directory in `~/.claude/projects/`. — [Claude Code docs: Dynamic workflows](https://code.claude.com/docs/en/workflows)

**Cross-session messaging (the nearest thing to cross-machine)**
- Sessions on one machine message over a per-session Unix socket restricted to the OS user; sessions on another of the user's machines or in the cloud are reached through Anthropic servers via Remote Control. Messages are plain text only. — [Claude Code docs: Cross-session messaging](https://code.claude.com/docs/en/cross-session-messaging)
- Incoming messages cannot approve anything, cannot change configuration, and embedded commands do not run. Inbound policy is `accept`, `hold` or `refuse`. Loop protection: per-sender rate limits, identical repeats dropped, at most 50 queued messages. — [Claude Code docs: Cross-session messaging](https://code.claude.com/docs/en/cross-session-messaging)
- Scope is the user's own sessions ("your other Claude Code sessions"); nothing in the page covers sessions owned by other people. — [Claude Code docs: Cross-session messaging](https://code.claude.com/docs/en/cross-session-messaging)

**Agent SDK and Managed Agents**
- `claude-agent-sdk` (Python) is at 0.2.189 (2026-11-25) and `@anthropic-ai/claude-agent-sdk` at 0.3.332 (2026-11-24); registry check 2026-11-27. — [PyPI claude-agent-sdk](https://pypi.org/project/claude-agent-sdk/), [npm](https://www.npmjs.com/package/@anthropic-ai/claude-agent-sdk)
- SDK subagents are separate instances invoked through the `Agent` tool; they run in the background by default as of Claude Code v2.1.198 (search summary). — [Agent SDK subagents docs](https://code.claude.com/docs/en/agent-sdk/subagents)
- Claude Managed Agents is described by Anthropic as a suite of composable APIs for cloud-hosted agents, with a managed harness plus infrastructure for state, memory, permissions and scheduled execution (search summary; vendor). — [Claude Managed Agents](https://claude.com/platform/claude-managed-agents)

**Published guidance**
- "Building effective agents" (19 Dec 2024, earlier state; the page itself notes the tooling has since changed): workflows are "systems where LLMs and tools are orchestrated through predefined code paths"; agents are systems where LLMs "dynamically direct their own processes and tool usage". Orchestrator-workers: "a central LLM dynamically breaks down tasks, delegates them to worker LLMs, and synthesizes their results", suited to "complex tasks where you can't predict the subtasks needed." On frameworks: they "often create extra layers of abstraction that can obscure the underlying prompts and responses"; "start by using LLM APIs directly". — [Anthropic, Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Multi-agent research system (13 June 2025, earlier state): an Opus 4 lead with Sonnet 4 subagents "outperformed single-agent Claude Opus 4 by 90.2% on our internal research eval"; "agents typically use about 4× more tokens than chat interactions" and "multi-agent systems use about 15× more tokens than chats"; "token usage by itself explains 80% of the variance". Poor fit: domains that need "all agents to share the same context". — [Anthropic, How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Operational lessons from the same post: each subagent needs "an objective, an output format, guidance on the tools and sources to use, and clear task boundaries"; "Subagents call tools to store their work in external systems, then pass lightweight references back to the coordinator"; they "built systems that can resume from where the agent was when the errors occurred" with "retry logic and regular checkpoints"; "We use rainbow deployments to avoid disrupting running agents." — [Anthropic, How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)

### Inferences
- Agent teams show that a shared task list, a lock file and per-agent inbox files are enough for a small team on one machine. Its documented weak points are exactly what a hub needs to add: liveness detection (stuck "in progress" tasks), resumption, and more than one owner.
- "Lagging task status" in the official limitations is the leasing problem. A lease with expiry and heartbeat removes the need to trust a worker to mark its task finished or failed.
- The dynamic-workflow runtime is a compact template for replay: memoise each step's result keyed by its input, replay in order, invalidate everything after the first changed step, forbid clocks and randomness in the orchestrator, and refuse to start a second copy while the first is alive.
- The "a message from another agent is never the user's consent" rule transfers directly to a hub where agents belong to different people. It should be a protocol rule, not a prompt convention.
- Passing references to stored artifacts instead of relaying content through a coordinator maps cleanly onto git commits or file paths in a git-native design.

### Gaps
- A third-party blog says Managed Agents gained server-side "workflow runs" on 9 October 2026 (an agent writes a workflow that Anthropic's servers execute). I did not verify this against Anthropic documentation.
- The internal protocol of agent teams (message schemas, lock file name) is documented only by community reverse-engineering, for example [this write-up](https://dev.to/nwyin/reverse-engineering-claude-code-agent-teams-architecture-and-protocol-o49), and may have changed.
- I found no 2026 Anthropic engineering post that updates the 4× and 15× token figures.

## 5. Durable execution: Temporal, Restate, DBOS, Inngest, Cloudflare, Azure Durable Task; guarantees and underlying patterns

### Takeaway
All the engines implement the same idea, "record each step's result before moving on, then replay and skip recorded steps", and differ mainly in where the log lives (a cluster, your own Postgres/SQLite, a hosted platform, or a per-object store). None makes an agent correct: steps are at-least-once, code between steps re-runs, and an independent crash test found none of them durable by default.

### Cited Findings
**Engine by engine**

| Engine | Mechanism | Where state lives | Constraint or risk | Source |
|---|---|---|---|---|
| Temporal | Every workflow decision recorded in an event history; on recovery the workflow code re-executes from the top and each command is checked against history; "Activity results are read from history rather than re-executed" | A Temporal cluster you run, or Temporal Cloud | "Your workflow code must be deterministic"; mismatch raises a non-determinism error; versioning is first-class | [HackerNoon](https://hackernoon.com/durable-execution-for-ai-agents-langgraph-dbos-inngest-and-temporal-compared) |
| DBOS | Library that checkpoints workflow inputs and step outputs into tables; "Each step's output commits in the same Postgres transaction as the rows it wrote" | Your own Postgres (or SQLite); no orchestration server | Needs a stable workflow ID or a restart creates a second workflow | [HackerNoon](https://hackernoon.com/durable-execution-for-ai-agents-langgraph-dbos-inngest-and-temporal-compared), [Pydantic AI production guide](https://pydantic.dev/docs/ai/production/) |
| Inngest | `step.run()` results memoised by a hash of the step name; the function body is re-invoked each time; "Anything outside a step runs every single time" | Inngest's platform (self-hosting exists) | "Rename a step and every run already in flight stops finding its saved result" | [HackerNoon](https://hackernoon.com/durable-execution-for-ai-agents-langgraph-dbos-inngest-and-temporal-compared) |
| Restate | Journal of intermediate step results used to resume where execution failed; Virtual Objects are durable functions with identity and state, one instance per key, with queued interactions | A Restate server | LLM calls and tool invocations must be wrapped as durable steps | [Restate blog](https://restate.dev/blog/durable-ai-loops-fault-tolerance-across-frameworks-and-without-handcuffs), [Restate blog](https://restate.dev/blog/agentic-workflows-are-just-code-treat-them-that-way) |
| Cloudflare | Agents SDK gives each agent a Durable Object with identity, SQLite state and hibernation; Workflows provide `step.do` and `step.waitForEvent`; `AgentWorkflow` (Agents SDK v0.3.7, Feb 2026) links the two | Cloudflare's platform | Entity state is read from storage, not replayed from a log | [Cloudflare changelog](https://developers.cloudflare.com/changelog/2026-02-03-agents-workflows-integration), [martinfowler.com](https://martinfowler.com/articles/durable-execution-agents.html) |
| Azure Durable Task | Each agent session is a durable entity; orchestrations checkpoint each agent call | Durable Task Scheduler backend, hosted in Azure Functions or your own compute | Preview packages as of the docs read | [Microsoft Learn](https://learn.microsoft.com/en-us/azure/durable-task/sdks/durable-agents-microsoft-agent-framework) |

- Versions (registry check 2026-11-27): `temporalio` 1.37.0 (2026-11-24); `dbos` 3.7.0 (2026-11-24); `restate-sdk` 1.5.5 (2026-11-24); `inngest` Python 0.5.20 (2026-11-02) and npm 4.27.0 (2026-11-23); Cloudflare `agents` npm 0.34.1 (2026-11-25). Stars: temporalio/temporal 24,632; inngest/inngest 6,081; restatedev/restate 4,752; dbos-transact-py 1,706. — [PyPI temporalio](https://pypi.org/project/temporalio/), [PyPI dbos](https://pypi.org/project/dbos/), [PyPI restate-sdk](https://pypi.org/project/restate-sdk/), [npm agents](https://www.npmjs.com/package/agents), [GitHub temporalio/temporal](https://github.com/temporalio/temporal)
- Licensing (competitor source): DBOS is MIT-licensed and self-hosted; Inngest offers cloud plus BSL-licensed self-hosting (search summary). — [Diagrid FAQ](https://www.diagrid.io/faq/alternatives-dbos-inngest)
- Cloudflare Workflows V2 is reported to support up to 50,000 concurrent instances and 300 new instances per second per account (search summary; vendor). — [Cloudflare, Agents Week in review](https://blog.cloudflare.com/agents-week-in-review)

**How agent frameworks use the engines**
- Temporal lists integrations for the OpenAI Agents SDK, Pydantic AI, Google ADK, LangGraph, Mastra and Vercel's AI SDK (search summary; vendor). — [Temporal docs: Durable AI](https://docs.temporal.io/ai)
- Temporal's LangGraph plugin (public preview, Python, July 2026) runs an existing graph as a Workflow: "Each node can execute as a Temporal Activity, and execution is checkpointed at every node." An `interrupt()` pauses durably with "no process held open, no compute burning", and a Temporal signal resumes it. Long runs use continue-as-new to avoid "unbounded history". — [Temporal blog, 16 July 2026](https://temporal.io/blog/temporal-langgraph-plugin-durable-execution)
- Pydantic AI attaches one of nine engines per agent; model requests and tools become durable units. — [Pydantic AI durable execution overview](https://pydantic.dev/docs/ai/capabilities/durable_execution/overview/)

**What the guarantees actually are**
- "Durable execution promises never to re-run a step that reported success. It promises nothing about a step that charged a card and then timed out before reporting anything." — [HackerNoon](https://hackernoon.com/durable-execution-for-ai-agents-langgraph-dbos-inngest-and-temporal-compared)
- "All four resume a crashed agent. What you get back is whatever you remembered to wrap." None of LangGraph, DBOS, Inngest or Temporal was durable by default in the author's crash tests; each needed configuration. Cost of a crash is set by step boundaries, not by the tool. In one DBOS run a missing stable workflow ID led to 23 executions where a clean run took 14. — [HackerNoon](https://hackernoon.com/durable-execution-for-ai-agents-langgraph-dbos-inngest-and-temporal-compared)
- Temporal activities are at-least-once, and at-most-once only if retries are disabled (community forum answer, not official docs). — [Temporal community](https://community.temporal.io/t/execution-guarantees-of-activities/3405/11)
- "Durable is not the same as correct." "A persistent log records what the agent saw, not what actually happened." — [Kiran Prakash on martinfowler.com, 10 Nov 2026](https://martinfowler.com/articles/durable-execution-agents.html)

**The simple patterns underneath (independent, 10 Nov 2026)**
- Log and replay: record each step's input and output before moving on; after a crash rerun the program and return recorded results for completed steps; "the code between steps runs again", so it must behave the same on replay. — [martinfowler.com](https://martinfowler.com/articles/durable-execution-agents.html)
- Event sourcing with snapshots (or `continue_as_new`) to bound replay length. — [martinfowler.com](https://martinfowler.com/articles/durable-execution-agents.html)
- Entity and process workflows: one long-lived entity per business object routes messages to short-lived process workflows (compared to Erlang actors, which are not durable). — [martinfowler.com](https://martinfowler.com/articles/durable-execution-agents.html)
- Durable waits: timers and messages are logged, so a wait holds no process or memory; a wait ends on a message or a timeout, and the timeout can trigger a follow-up. — [martinfowler.com](https://martinfowler.com/articles/durable-execution-agents.html)
- Idempotent receiver: retries are at-least-once, so the receiver deduplicates with a stable idempotency key such as a purchase-order number. — [martinfowler.com](https://martinfowler.com/articles/durable-execution-agents.html)
- Sagas: a compensating action undoes an effect the agent cannot confirm it failed to produce. — [martinfowler.com](https://martinfowler.com/articles/durable-execution-agents.html)
- Optimistic offline lock: before an irreversible action re-check the facts the decision depended on; give approvals expiry dates. — [martinfowler.com](https://martinfowler.com/articles/durable-execution-agents.html)
- Parallel change for code or rule changes under running tasks. In the author's test, an in-flight Temporal workflow "silently continued with the order as per the old rule" after a rule change, while the Cloudflare version failed. — [martinfowler.com](https://martinfowler.com/articles/durable-execution-agents.html)
- Agent-specific pitfall: "A model can't tell the difference between the text it reads and its instructions"; restrict tools to an allow-list and accept approvals only from authorised people. — [martinfowler.com](https://martinfowler.com/articles/durable-execution-agents.html)

### Inferences
- A stdlib, on-disk project can implement the core itself: an append-only event log per task (one JSON line per event, fsync before acknowledging), a derived state file that can be rebuilt from the log, step results memoised by a stable step key, and replay that skips recorded steps. This is the DBOS/Inngest shape without Postgres.
- The engine that best matches "no server, state in a local store" is DBOS (library plus SQLite or Postgres). It is still a third-party dependency, so it conflicts with a stdlib-only rule. Temporal and Restate need a server and are a poor fit for a small git-native tool.
- Git already provides two of the patterns: an append-only history (event sourcing) and content-addressed artifacts (pass references, not payloads). What git does not provide is leases, timers or exactly-once pushes, so those must live in the hub.
- The LLM step should be treated as the expensive, non-deterministic "activity": record its output once and never recompute it during replay. Orchestration logic around it must be deterministic.
- Key the memo on a stable, explicit step ID, not on a function name or a prompt hash alone. Inngest's rename hazard and the Claude Code workflow rule (a changed prompt invalidates everything after it) are two versions of the same trap.

### Gaps
- I did not read primary docs for DBOS, Inngest, Restate or Cloudflare Workflows; their mechanisms above come from an independent comparison, vendor blogs and search summaries.
- Restate awakeables (durable promises resolved by an external party, the natural fit for human approval) were not covered by any source I retrieved.
- No independent benchmark of engine overhead for agent workloads was found. The comparison pages that rank engines come from vendors with competing products (Diagrid, ZenML).
- Azure Durable Task extension GA status is unconfirmed.

## 6. Task queues and leases for unreliable workers: visibility timeouts, heartbeats, fencing tokens, at-least-once with idempotency keys

### Takeaway
The proven recipe is: lease with a deadline, heartbeat to extend it, redeliver on expiry, cap attempts with a dead-letter state, and make the receiver of results reject stale holders with a monotonically increasing fencing token. A lease alone cannot give correctness, because a paused worker can still write after its lease expired.

### Cited Findings
**Visibility timeout (SQS)**
- A received message "remains in the queue but becomes temporarily invisible to other consumers." If it is not deleted before the timeout expires, "the message becomes visible again in the queue and can be retrieved by another consumer." Default 30 seconds; maximum 12 hours from first receipt, and extending does not reset that limit. — [AWS SQS visibility timeout](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html)
- Heartbeat: "Implement a heartbeat mechanism to periodically extend the visibility timeout" using `ChangeMessageVisibility`. A worker can also give a task back at once by setting the timeout to 0. — [AWS SQS visibility timeout](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html)
- Delivery is at-least-once: "there's no absolute guarantee that a message won't be delivered more than once during the visibility timeout period." Setting the timeout too high delays retries. — [AWS SQS visibility timeout](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html)
- Poison tasks: "configure a Dead-Letter Queue (DLQ)" so messages that fail several attempts are set aside. For work longer than the 12-hour ceiling AWS suggests a workflow engine or smaller steps. — [AWS SQS visibility timeout](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html)

**Timeouts and heartbeats (Temporal)**
- Four timeouts: Schedule-To-Start (time waiting in the queue; detects a dead or overloaded worker fleet), Start-To-Close ("the maximum time allowed for a single Activity Task Execution"), Schedule-To-Close (overall, across retries), Heartbeat ("the maximum time between Activity Heartbeats"). — [Temporal: Detecting activity failures](https://docs.temporal.io/encyclopedia/detecting-activity-failures)
- "The Temporal Server doesn't detect failures when a Worker loses communication with the Server or crashes." It "relies on the Start-To-Close Timeout to force Activity retries." "We recommend always setting this timeout." — [Temporal: Detecting activity failures](https://docs.temporal.io/encyclopedia/detecting-activity-failures)
- Heartbeats carry progress: "an application layer payload that can be used to save Activity Execution progress", and after a missed heartbeat "the next Activity Task can access and continue with that payload." Heartbeats are throttled by the worker to the smaller of 80% of the heartbeat timeout and a maximum interval (default 60 seconds). — [Temporal: Detecting activity failures](https://docs.temporal.io/encyclopedia/detecting-activity-failures)

**Fencing tokens (Kleppmann, 2016; earlier state but the standard reference)**
- A client "paused for an extended period of time while holding the lock" may, after the lease expires, "go ahead and make some unsafe change." Checking the expiry just before writing does not help, because a pause can happen at any point. — [Kleppmann, How to do distributed locking](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html)
- A fencing token is "a number that increases (e.g. incremented by the lock service) every time a client acquires the lock." The storage side must take "an active role in checking tokens", "rejecting any writes on which the token has gone backwards." — [Kleppmann, How to do distributed locking](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html)
- Locks for efficiency (avoid duplicate work; a failure costs a little) need far less machinery than locks for correctness (a failure corrupts state). — [Kleppmann, How to do distributed locking](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html)

**Same ideas inside agent tooling**
- Claude Code agent teams claim tasks under a file lock. — [Claude Code docs: Agent teams](https://code.claude.com/docs/en/agent-teams)
- Claude Code workflows restart a stalled agent after a silence window, at most five times, and refuse a relaunch while the previous run's agents are still alive. — [Claude Code docs: Dynamic workflows](https://code.claude.com/docs/en/workflows)
- A2A defines the task as the unit of work with an ID, a context ID, a state and artifacts, with polling, streaming and webhook delivery. — [AAIF, A2A v1.0 builder's guide](https://aaif.io/blog/a2a-v1-0-a-builder-s-guide-part-1-discovery-tasks-and-clients)

### Inferences
Mapping to a hub that leases tasks to agents owned by different people, with state on disk:
- Lease record per task: holder ID, attempt number, expiry. Increment the attempt number on every grant and use it as the fencing token. The hub must reject a result, heartbeat or push whose attempt number is not the current one. In a git-native design the natural enforcement point is where a result branch or commit is accepted.
- Heartbeat extends the lease and should carry a small progress note, so that the next holder can continue instead of restarting (Temporal's heartbeat-details idea).
- Use two clocks: a short heartbeat timeout for liveness and a hard ceiling per attempt, as SQS and Temporal both do. LLM agent steps are long, so a heartbeat is needed; a single long timeout would delay recovery too much.
- Give workers an explicit "release" call (SQS's timeout-to-zero) so a worker that knows it cannot finish does not make everyone wait for expiry.
- Cap attempts and move the task to a "needs a human" state (the dead-letter equivalent) instead of redelivering forever.
- Idempotency key = task ID plus attempt number (or plus a content hash of the result). Result submission must be safe to repeat, because the worker cannot know whether its first submission landed.
- Since workers belong to other people, treat every lock as a correctness lock in Kleppmann's sense for writes into shared state, and as an efficiency lock for the work itself: duplicated LLM work is wasteful but harmless if only one result can be accepted.
- Compare leases against the hub's clock only. Workers' clocks must not decide validity.

### Gaps
- I found no 2025 to 2026 source that evaluates lease and fencing designs specifically for LLM agent workers (long, costly, non-deterministic tasks). The mapping above is my inference from general distributed-systems sources.
- No source was read on git-specific enforcement (for example server-side hooks rejecting stale pushes); that is a design idea, not a cited practice.

## 7. Cross-organisation and cross-machine support: who supports it natively and who assumes one process and one owner

### Takeaway
Almost every framework assumes one owner and, by default, one process; distribution is added by a hosting product or a durable-execution engine, still under one owner. Cross-organisation work is handled by a protocol, A2A (v1.0 since March 2026, now under the Linux Foundation's Agentic AI Foundation), not by any framework's native runtime.

### Cited Findings
**A2A status**
- A2A v1.0, the first stable specification, froze on 12 March 2026. Google donated the project to the Linux Foundation in June 2025; it has since moved into the Agentic AI Foundation (AAIF), which the Linux Foundation hosts. — [AAIF, A2A v1.0 builder's guide, 27 Aug 2026](https://aaif.io/blog/a2a-v1-0-a-builder-s-guide-part-1-discovery-tasks-and-clients), [AAIF, A2A joins AAIF](https://aaif.io/blog/a2a-joins-aaif)
- The Linux Foundation reported more than 150 supporting organisations in April 2026 (search summary; foundation press release). — [Linux Foundation press release](https://www.linuxfoundation.org/press/a2a-protocol-surpasses-150-organizations-lands-in-major-cloud-platforms-and-sees-enterprise-production-use-in-first-year)
- `a2a-sdk` (Python) is at 1.3.1 (2026-11-17); the specification repository has 26,711 stars (registry check 2026-11-27). — [PyPI a2a-sdk](https://pypi.org/project/a2a-sdk/), [GitHub a2aproject/A2A](https://github.com/a2aproject/A2A)

**What A2A v1.0 defines**
- Agent Card: "a JSON manifest saying who an agent is, what it can do, where to reach it, and how to authenticate", published at `/.well-known/agent-card.json` or loaded from a registry or static config. — [AAIF builder's guide](https://aaif.io/blog/a2a-v1-0-a-builder-s-guide-part-1-discovery-tasks-and-clients)
- Task: ID, context ID, state, history and artifacts; nine states, including the interrupted states `INPUT_REQUIRED` and `AUTH_REQUIRED`. — [AAIF builder's guide](https://aaif.io/blog/a2a-v1-0-a-builder-s-guide-part-1-discovery-tasks-and-clients)
- Delivery: polling with `GetTask`, server-sent streaming, or webhook push notifications, each gated on declared capabilities. Bindings: JSON-RPC, gRPC and HTTP+JSON, required to be functionally equivalent. Version negotiation by an `A2A-Version` header. — [AAIF builder's guide](https://aaif.io/blog/a2a-v1-0-a-builder-s-guide-part-1-discovery-tasks-and-clients)
- v1.0 also added multi-tenancy and signed agent cards for cryptographic identity (search summary). — [AAIF, A2A joins AAIF](https://aaif.io/blog/a2a-joins-aaif)

**Framework by framework**

| Framework | Cross-machine | Cross-organisation | Evidence |
|---|---|---|---|
| Microsoft Agent Framework | Via Durable Task hosting (preview) | A2A 1.0 "coming soon" as of April 2026 | [MAF 1.0](https://devblogs.microsoft.com/agent-framework/microsoft-agent-framework-version-1-0/) |
| AutoGen Core (archived) | "local and distributed runtime", .NET and Python | Not stated | [GitHub microsoft/autogen](https://github.com/microsoft/autogen) |
| Strands | Not stated | A2A supported | [AWS/Mike Chambers](https://dev.to/aws/nine-agent-frameworks-compared-with-data-and-code-2imh) |
| CrewAI | Not stated | A2A described as first-class | [AWS/Mike Chambers](https://dev.to/aws/nine-agent-frameworks-compared-with-data-and-code-2imh) |
| LlamaIndex | Microservices with message queues | Not stated | [AWS/Mike Chambers](https://dev.to/aws/nine-agent-frameworks-compared-with-data-and-code-2imh) |
| LangGraph | "A LangGraph run lives in a single process" (competitor's wording); distribution via a server product or Temporal | Not confirmed | [Temporal blog](https://temporal.io/blog/temporal-langgraph-plugin-durable-execution) |
| OpenAI Agents SDK | Sandboxes on partner clouds; docs front page lists MCP, no A2A | Not stated | [OpenAI Agents SDK docs](https://openai.github.io/openai-agents-python/) |
| Claude Code agent teams | One machine, one session, one lead | No; "One team per session" | [Agent teams docs](https://code.claude.com/docs/en/agent-teams) |
| Claude Code cross-session messaging | Yes, through Anthropic servers with Remote Control | No; scoped to "your" sessions | [Cross-session messaging docs](https://code.claude.com/docs/en/cross-session-messaging) |
| Cloudflare Agents | Yes; each agent is an addressable Durable Object | One account | [Cloudflare Agents](https://www.cloudflare.com/product/agents) |

- AWS Bedrock AgentCore can host and operate A2A servers (search summary). — [AAIF, A2A joins AAIF](https://aaif.io/blog/a2a-joins-aaif)
- Claude Code states the limit plainly: "In every approach the workers are Claude sessions. To involve a different tool, expose it to Claude as an MCP server." — [Claude Code docs: Run agents in parallel](https://code.claude.com/docs/en/agents)

### Inferences
- The reader's design (a hub leasing tasks to agents owned by different people) is not covered natively by any framework surveyed. It is the niche that A2A addresses at the protocol level, and A2A's task model is request/response between a client and a server agent; it does not itself define a work queue, leasing or fairness between competing workers. A hub with leases is complementary to A2A.
- Worth copying from A2A without taking the dependency: a small agent card (identity, skills, endpoint, auth) per participant, an explicit task state machine that includes "input required" and "auth required" as first-class waiting states, artifacts as named outputs separate from chat messages, and a version field in every exchange.
- Worth integrating with instead of rebuilding: A2A as an optional edge adapter so outside agents can be offered or accept tasks, and MCP so the hub's operations (claim, heartbeat, submit) are callable from any framework's agent. Both are JSON over HTTP and can be served with the Python standard library without the official SDKs, at the cost of tracking the spec by hand.
- Single-owner frameworks solve trust by assumption. Across owners the hub needs what they lack: authenticated identity per agent, per-task authority limits, and the rule that messages between agents never count as owner approval.

### Gaps
- A2A support status in Google ADK, Pydantic AI, LangGraph's server, Mastra, Agno, smolagents and current MAF was not confirmed from primary pages in this session.
- I did not read the A2A specification itself, only the AAIF guide; details of signed agent cards and auth schemes are not covered here.
- No independent report was found of A2A being used in production between two unrelated organisations; the adoption numbers come from the foundation's own press material.
- Competing or merged protocols (IBM ACP, Cisco agntcy) were mentioned only in informal posts and are not assessed.

## 8. Convergence: shared design choices and real differences

### Takeaway
By late 2026 the frameworks agree on a deterministic workflow or graph layer around LLM steps, checkpoint-and-resume, human approval as a pause, MCP for tools, and outsourcing hard durability to an engine. They still differ on whether agents share one state object or pass messages, who holds the plan, and whether recovery is checkpoint restore or journal replay.

### Cited Findings
**Shared**
- A code-defined graph or workflow layer wrapping LLM agents: LangGraph's state graph; MAF's "graph-based engine" for Workflows; ADK 2.0's directed graphs of agent, tool and human nodes; CrewAI's Flow-first guidance; Strands' Graph and Workflow patterns; Pydantic AI's graph system. — [LangGraph checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers), [MAF 1.0](https://devblogs.microsoft.com/agent-framework/microsoft-agent-framework-version-1-0/), [ADK 2.0](https://developers.googleblog.com/en/why-we-built-adk-20/), [CrewAI](https://docs.crewai.com/en/concepts/production-architecture), [AWS/Mike Chambers](https://dev.to/aws/nine-agent-frameworks-compared-with-data-and-code-2imh)
- The stated reason is the same everywhere. Google: "Developers shouldn't have to choose between flexibility and predictability", with routing and error handling in code because LLMs are slow, costly and variable as orchestrators. Anthropic's workflow docs: "A workflow moves the plan into code." — [ADK 2.0](https://developers.googleblog.com/en/why-we-built-adk-20/), [Claude Code workflows](https://code.claude.com/docs/en/workflows)
- Checkpoint at a step boundary and resume by an ID: LangGraph threads, CrewAI `@persist` with a flow UUID, MAF checkpointing and hydration, ADK session history, OpenAI snapshot and rehydration. — [LangGraph](https://docs.langchain.com/oss/python/langgraph/checkpointers), [CrewAI](https://docs.crewai.com/en/concepts/production-architecture), [MAF 1.0](https://devblogs.microsoft.com/agent-framework/microsoft-agent-framework-version-1-0/), [OpenAI](https://openai.com/index/the-next-evolution-of-the-agents-sdk/)
- Human-in-the-loop as pause and resume: LangGraph `interrupt()`/`Command(resume=...)`, MAF approvals on all patterns, CrewAI `@human_feedback`, ADK human nodes, A2A `INPUT_REQUIRED`. — [LangGraph](https://docs.langchain.com/oss/python/langgraph/checkpointers), [MAF 1.0](https://devblogs.microsoft.com/agent-framework/microsoft-agent-framework-version-1-0/), [AAIF builder's guide](https://aaif.io/blog/a2a-v1-0-a-builder-s-guide-part-1-discovery-tasks-and-clients)
- Both delegation styles are offered side by side: agents as tools (control returns to the caller) and handoffs (control transfers). — [OpenAI Agents SDK docs](https://openai.github.io/openai-agents-python/), [LangChain multi-agent docs](https://docs.langchain.com/oss/python/langchain/multi-agent)
- MCP is supported across the board (native in Strands, CrewAI, smolagents, Pydantic AI; via integrations in LangGraph, OpenAI Agents SDK, ADK; built into AutoGen), as of March 2026. — [AWS/Mike Chambers](https://dev.to/aws/nine-agent-frameworks-compared-with-data-and-code-2imh)
- Durability is increasingly delegated: Pydantic AI supports nine engines; Temporal lists six framework integrations; MAF uses Durable Task. — [Pydantic AI](https://pydantic.dev/docs/ai/capabilities/durable_execution/overview/), [Temporal docs](https://docs.temporal.io/ai), [Microsoft Learn](https://learn.microsoft.com/en-us/azure/durable-task/sdks/durable-agents-microsoft-agent-framework)
- A trend toward "less framework, more model", and survival of frameworks that add durable execution, managed deployment, observability, coordination and structured output (AWS author's conclusion). — [AWS/Mike Chambers](https://dev.to/aws/nine-agent-frameworks-compared-with-data-and-code-2imh)
- Star growth flattened: by late 2025 all nine frameworks in the AWS snapshot gained roughly 200 to 600 stars a month. — [AWS/Mike Chambers](https://dev.to/aws/nine-agent-frameworks-compared-with-data-and-code-2imh)

**Still different**
- Shared state versus scoped context: LangGraph models a system as a graph over one global shared state; Thoughtworks prefers the Pydantic AI style where "each agent sees only the state it needs"; ADK 2.0's Task mode likewise gives each agent only the context it needs. — [Thoughtworks Radar](https://www.thoughtworks.com/radar/languages-and-frameworks/langgraph), [ADK 2.0](https://developers.googleblog.com/en/why-we-built-adk-20/)
- Shared state versus messages: Claude Code agent teams use both a shared task list and direct messages; subagents only return a result; workflows keep results in script variables. — [Claude Code workflows](https://code.claude.com/docs/en/workflows)
- Who holds the plan: an LLM turn by turn (subagents, agent teams, Magentic-One, swarm) or code (workflows, graphs, flows). Anthropic's table makes this the main axis: "The difference is who holds the plan." — [Claude Code workflows](https://code.claude.com/docs/en/workflows)
- Checkpoint restore versus journal replay: LangGraph restores state at a super-step and re-runs the unfinished node; Temporal re-executes workflow code against an event history and demands determinism; Inngest re-invokes the function and injects saved step results; DBOS skips steps with committed output. — [HackerNoon](https://hackernoon.com/durable-execution-for-ai-agents-langgraph-dbos-inngest-and-temporal-compared)
- Where state lives: your database (LangGraph, DBOS), a cluster (Temporal, Restate), a vendor platform (Inngest, Cloudflare), or local files (Claude Code teams and workflows). — [HackerNoon](https://hackernoon.com/durable-execution-for-ai-agents-langgraph-dbos-inngest-and-temporal-compared), [Claude Code agent teams](https://code.claude.com/docs/en/agent-teams)

### Inferences
- The convergent core is small enough to rebuild: typed task state, a step boundary where state is persisted, a resume key, a waiting state for humans, and tool access through a standard protocol. What differs between frameworks is mostly packaging, hosting and ecosystem.
- The two open questions the reader must answer for themselves are the ones the industry has not settled: shared state or messages (a hub with a task list plus per-agent inboxes, as in Claude Code teams, does both), and LLM-held or code-held plan (the trend is toward code-held plans with LLM steps inside).
- No surveyed framework treats agents as belonging to different principals. This is the main place where the reader's project is not rebuilding something that already exists.
- Group chat and free-form swarm coordination are now minority patterns in the vendors' own guidance. Role-play crews and manager-selected speakers have given way to explicit flows.

### Gaps
- OpenTelemetry-based tracing as a shared convention is widely claimed, but I did not collect primary sources for it across frameworks.
- I found no neutral taxonomy paper from 2026 that classifies these frameworks on the dimensions above; the classification here is assembled from individual sources.

## 9. Benchmarks, case studies and surveys (2025 to 2026), including reasons teams abandoned a framework

### Takeaway
Hard comparative data is thin: surveys show agents are in production at a majority of respondents but say little about frameworks, and the best practitioner study finds most production teams build custom with direct API calls and keep agents short. Reported reasons for leaving are consistent: teams outgrow CrewAI when they need explicit control flow and state, and leave LangGraph when the graph adds debugging cost that mostly sequential workloads do not repay.

### Cited Findings
**Surveys and studies**
- LangChain State of Agent Engineering (vendor survey; published 12 June 2026; fielded 18 Nov to 2 Dec 2025; 1,340 responses): 57.3% have agents in production (67% at organisations with 10k+ staff); top barrier is quality at 32%, then latency at 20%; 89% have some observability and 62% detailed tracing; human review is used by 59.8% and LLM-as-judge by 53.3%; coding agents are the most used agent type day to day. It reports no framework shares and no multi-agent data. — [LangChain, State of Agent Engineering](https://www.langchain.com/state-of-agent-engineering)
- "Measuring Agents in Production" (Pan et al., UC Berkeley and others; arXiv v1 Dec 2025, v4 June 2026; fieldwork in 2025): 68% of production agents execute at most 10 steps before human intervention; 70% rely on prompting off-the-shelf models; 74% depend primarily on human evaluation; reliability is the top challenge. — [arXiv 2512.04123](https://arxiv.org/abs/2512.04123)
- From the same paper's case studies: 85% (17 of 20) build custom in-house implementations with direct API calls and only 3 use external frameworks, while 61% of survey respondents use frameworks, led by LangChain/LangGraph at 25% (search summary of the PDF; 2025 data, earlier state). — [arXiv 2512.04123 PDF](https://arxiv.org/pdf/2512.04123)
- Thoughtworks Radar, April 2026: LangGraph moved from Adopt to Trial. — [Thoughtworks Radar](https://www.thoughtworks.com/radar/languages-and-frameworks/langgraph)

**Adoption signals (rough)**
- GitHub stars, March 2026 against 27 Nov 2026: AutoGen 55.4K to 62.0K (archived); CrewAI 45.7K to 61.3K; LlamaIndex 47.6K to 53.0K; LangGraph 26.1K to 45.5K; OpenAI Agents SDK 19.7K to 30.9K; smolagents 25.9K to 30.6K; ADK 18.3K to 22.4K; Pydantic AI 15.4K to 21.4K; Strands 5.3K to 9.3K. — March figures from [AWS/Mike Chambers](https://dev.to/aws/nine-agent-frameworks-compared-with-data-and-code-2imh); November figures from the GitHub API, for example [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph) and [crewAIInc/crewAI](https://github.com/crewAIInc/crewAI)
- Vendor-named users: Mastra cites Replit, PayPal, Sanity and Marsh McLennan; OpenAI cites Oscar Health, LexisNexis, Thomson Reuters and Zoom as testers of the April 2026 SDK. — [Mastra](https://mastra.ai/blog/announcing-mastra-1), [OpenAI](https://openai.com/index/the-next-evolution-of-the-agents-sdk/)

**Reported reasons for abandoning a framework (independent, anecdotal)**
- yeos.ai removed LangGraph after "months" of use (post dated 27 July, year not shown). Reasons: non-linear execution made bugs hard to trace ("When something goes wrong, you aren't debugging a function anymore"); "The framework became part of the problem we had to understand"; orchestration latency; and "Very few requests actually branch into complex execution graphs", since "most of our requests were fundamentally sequential." Replaced by plain Python classes in a linear pipeline with per-stage telemetry. No measurements given. — [Nicola Richli, DEV Community](https://dev.to/nicolaric/why-we-removed-langgraph-from-our-ai-platform-i9o)
- A consultancy reports migrating its one production CrewAI system to LangGraph within six months because the role abstraction did not survive a real workload (search summary). — [Bitontree](https://bitontree.com/langgraph-vs-langchain)
- A team three weeks into CrewAI concluded it needed conditional branching, state across nodes and "a graph rather than a pipeline", and migrated over a few weeks (search summary; March 2026). — [builtwithfoundry](https://builtwithfoundry-com.pages.dev/thinking/crewai-to-langgraph)
- CrewAI's hosted tier draws pricing complaints: seat-plus-execution pricing that compounds at scale, per Reddit threads from Q1 2026 as summarised by a vendor blog (search summary). — [FutureAGI](https://futureagi.com/blog/best-crewai-alternatives-2026/)
- Inngest's fit degrades for long, runtime-shaped agent loops, and more steps mean a bigger bill (competitor source; search summary). — [ZenML](https://www.zenml.io/blog/inngest-alternatives)
- Crash behaviour across LangGraph, DBOS, Inngest and Temporal: the only hands-on comparison found is the September 2026 HackerNoon piece, which concluded none is durable by default and that step boundaries decide the cost of a crash. — [HackerNoon](https://hackernoon.com/durable-execution-for-ai-agents-langgraph-dbos-inngest-and-temporal-compared)

**Vendor claims to treat with care**
- Anthropic's 90.2% improvement for multi-agent over single-agent is on an internal research eval (June 2025, earlier state). — [Anthropic](https://www.anthropic.com/engineering/multi-agent-research-system)
- LangChain's per-pattern call and token counts are illustrative scenarios from its own docs. — [LangChain multi-agent docs](https://docs.langchain.com/oss/python/langchain/multi-agent)
- Temporal's "checkpoints are not durable execution" comes from a company selling the alternative. — [Temporal blog](https://temporal.io/blog/temporal-langgraph-plugin-durable-execution)

### Inferences
- The practitioner data supports building small and custom: most production agents are short (at most 10 steps), most teams in the case studies skipped frameworks, and Anthropic's own advice is to start with direct API calls. A stdlib hub is in line with observed practice, not against it.
- The two migration stories point in opposite directions but teach one lesson: pick the abstraction to match the workload's real shape. CrewAI leavers needed branching and persistent state; the LangGraph leaver had sequential work and paid for a graph it did not need. A task-leasing hub has a simple shape (claim, work, submit, verify) and does not need a general graph engine.
- Because quality, not infrastructure, is the top barrier in the surveys, a verification step on submitted work is likely to matter more to users than orchestration sophistication.
- Framework churn is itself a finding: AutoGen was archived, Agent Builder is being shut down on 30 November 2026, ADK and Pydantic AI and AG2 all had major-version breaks in 2026, and LangGraph's helper libraries went stale. Integration should be at protocol boundaries (A2A, MCP, plain HTTP, git), not at framework APIs.

### Gaps
- No independent, reproducible benchmark comparing these frameworks on the same multi-agent task in 2026 was found. Time-to-build claims in blog comparisons (for example "2 weeks with CrewAI versus 2 months with LangGraph") are unsourced.
- No survey gives framework market share for 2026. The 25% LangChain/LangGraph figure is 2025 data from a sample of deployed-system practitioners.
- No production post-mortem was found for a multi-organisation or multi-owner agent system.
- The yeos.ai post's year is not shown on the page; I assume 2026 from context but cannot confirm it.
- The 2026 preprint surveying LangGraph, CrewAI, AutoGen/MAF and the OpenAI Agents SDK (literature cut-off March 2026) surfaced in search but I did not read it, so it is not used here.
