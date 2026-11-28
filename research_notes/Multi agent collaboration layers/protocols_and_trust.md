# Agent-to-agent interoperability protocols and cross-owner identity/trust (state as of late November 2026)

Notes on reading these findings:
- Research date: 2026-11-27. The newest primary sources found are dated August to early November 2026. Anything older is marked with its date.
- "(search summary)" marks a claim seen only in a search-result summary of the linked page, not in the fetched page itself. Treat those as lower confidence.
- A2A v1.0.1 (May 2026) is the newest A2A tag any source named; the live spec page reported 1.0.0 as "latest released version". No source found covers A2A releases after May 2026.

## 1. A2A (Agent2Agent): version, task state machine, agent cards and signing, streaming, push, version changes, support, adoption

### Takeaway
A2A is at v1.0 (stable, released 12 March 2026; a v1.0.1 patch is reported for May 2026) and moved from a standalone Linux Foundation project into the Agentic AI Foundation on 17 August 2026, so it now shares a home with MCP. Its data model (Task with 8 real states, Message, Part, Artifact, Agent Card at `/.well-known/agent-card.json`) is the most copy-worthy cross-owner task model available, but adoption evidence is mostly "supporting organization" counts and cloud-platform integrations, not measured production traffic.

### Cited Findings

Version and governance
- The live spec page shows 1.0.0 as the latest released version, with 0.3.0, 0.2.6 and 0.1.0 as earlier versions — [A2A specification](https://a2a-protocol.org/latest/specification/)
- A secondary source says v1.0 shipped 12 March 2026, that the release notes mark 16 changes as breaking, and that v1.0.1 (May 2026 patch) was the latest tag at its time of writing (search summary) — [TestMu AI blog](https://www.testmuai.com/blog/a2a-protocol-v1/)
- Google launched A2A in April 2025 and donated it to the Linux Foundation in June 2025; founding organizations included AWS, Cisco, Microsoft, Salesforce, SAP, ServiceNow — [AAIF: A2A joins AAIF](https://aaif.io/blog/a2a-joins-aaif)
- On 17 August 2026 A2A became a hosted project of the Agentic AI Foundation (AAIF, itself hosted by the Linux Foundation). AAIF projects listed on that page: AGENTS.md, goose, MCP, agentgateway, A2A. The page states no plan for merging or aligning MCP and A2A, and does not describe TSC membership — [AAIF: A2A joins AAIF](https://aaif.io/blog/a2a-joins-aaif); first reported by [Axios](https://axios.com/2026/08/17/a2a-agentic-ai-foundation-open-ai-standards) (Axios page itself returned HTTP 403; content seen via search summary)
- IBM's Agent Communication Protocol merged into A2A in August 2025 — [AAIF: A2A joins AAIF](https://aaif.io/blog/a2a-joins-aaif)

Task state machine (v1.0)
- TaskState has 9 enum values. Non-terminal: `TASK_STATE_SUBMITTED`, `TASK_STATE_WORKING` (plus `UNSPECIFIED`). Terminal: `TASK_STATE_COMPLETED`, `TASK_STATE_FAILED`, `TASK_STATE_CANCELED`, `TASK_STATE_REJECTED`. Interrupted: `TASK_STATE_INPUT_REQUIRED`, `TASK_STATE_AUTH_REQUIRED` — [A2A specification](https://a2a-protocol.org/latest/specification/)
- v0.3 used lowercase strings (`"submitted"`, `"working"`, `"input-required"`, `"auth-required"`, ...); v1.0 renamed them to the `TASK_STATE_*` form, and roles became `ROLE_USER` / `ROLE_AGENT` — [What's new in v1](https://raw.githubusercontent.com/a2aproject/A2A/main/docs/whats-new-v1.md)
- `AUTH_REQUIRED` semantics: the agent sets the state with a status message explaining what is needed; credentials are obtained out-of-band by default; the state transition alone is not authorization; credentials obtained in that state should not be assumed to authorize later messages; in-band credentials should be bound to the originating agent and encrypted because chained agents can see them — [A2A specification](https://a2a-protocol.org/latest/specification/)

Core objects
- Task fields: `id`, `contextId`, `status`, `artifacts`, `history`, `metadata`. Message fields: `messageId`, `contextId`, `taskId`, `role`, `parts`, `metadata`, `extensions`, `referenceTaskIds` — [A2A specification](https://a2a-protocol.org/latest/specification/)
- Part (v1.0) is a single type with exactly one of `text`, `raw` (base64 bytes), `url`, `data` (any JSON), plus `metadata`, `filename`, `mediaType`. The v0.3 TextPart/FilePart/DataPart types and the `kind` discriminator were removed — [What's new in v1](https://raw.githubusercontent.com/a2aproject/A2A/main/docs/whats-new-v1.md); [A2A specification](https://a2a-protocol.org/latest/specification/)
- Artifact fields: `artifactId` (required, unique within a task), `name`, `description`, `parts` (required, at least one), `metadata`, `extensions` — [A2A specification](https://a2a-protocol.org/latest/specification/)
- `contextId` groups related tasks and messages; agents may generate it; clients treat server-generated values as opaque; mismatched contextId/taskId must be rejected — [A2A specification](https://a2a-protocol.org/latest/specification/)

Operations, bindings, wire format
- 11 operations: `SendMessage`, `SendStreamingMessage`, `GetTask`, `ListTasks` (new in v1.0), `CancelTask`, `SubscribeToTask`, Create/Get/List/Delete `TaskPushNotificationConfig`, `GetExtendedAgentCard` — [A2A specification](https://a2a-protocol.org/latest/specification/); renames from v0.3 (`message/send`, `tasks/get`, `tasks/resubscribe`, ...) in [What's new in v1](https://raw.githubusercontent.com/a2aproject/A2A/main/docs/whats-new-v1.md)
- Three standard bindings: JSON-RPC, gRPC, HTTP+JSON/REST, plus custom bindings. `a2a.proto` is the normative source of truth for all bindings — [A2A specification](https://a2a-protocol.org/latest/specification/); [What's new in v1](https://raw.githubusercontent.com/a2aproject/A2A/main/docs/whats-new-v1.md)
- HTTP+JSON paths (v1.0 dropped the `/v1` prefix): `POST /message:send`, `POST /message:stream`, `GET /tasks/{id}`, `GET /tasks`, `POST /tasks/{id}:cancel`, `POST /tasks/{id}:subscribe`, `POST|GET /tasks/{id}/pushNotificationConfigs`, `GET|DELETE /tasks/{id}/pushNotificationConfigs/{configId}`, `GET /extendedAgentCard` — [A2A specification](https://a2a-protocol.org/latest/specification/)
- Clients MUST send the `A2A-Version` header on every request; an empty value is treated as 0.3; unsupported versions get `VersionNotSupportedError`. Media type is `application/a2a+json` — [A2A specification](https://a2a-protocol.org/latest/specification/)
- Errors use `google.rpc.Status` with a `google.rpc.ErrorInfo` (`reason` in UPPER_SNAKE_CASE such as `TASK_NOT_FOUND`, `domain: "a2a-protocol.org"`), replacing RFC 9457 problem details. Pagination is cursor-based (`pageToken`, `pageSize`, `nextPageToken`). A `tenant` field was added to all requests. `returnImmediately` controls blocking vs non-blocking send — [What's new in v1](https://raw.githubusercontent.com/a2aproject/A2A/main/docs/whats-new-v1.md)

Streaming and push notifications
- Streaming: `SendStreamingMessage` and `SubscribeToTask` return `text/event-stream`; each event is a `StreamResponse` holding exactly one of `task`, `message`, `statusUpdate`, `artifactUpdate`. The `final` flag was removed in v1.0 (stream close is binding-specific); multiple concurrent streams per task are allowed and receive the same ordered events — [A2A specification](https://a2a-protocol.org/latest/specification/); [What's new in v1](https://raw.githubusercontent.com/a2aproject/A2A/main/docs/whats-new-v1.md)
- Push: the agent POSTs `StreamResponse` payloads as plain HTTP+JSON to a client-supplied webhook, with credentials from `TaskPushNotificationConfig.authentication` in an `Authorization` header. Delivery is at-least-once; clients must be idempotent, confirm the task ID is one they created, and return 2xx — [A2A specification](https://a2a-protocol.org/latest/specification/)
- SSRF guidance: agents should validate webhook URLs and reject 127.0.0.0/8, 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, localhost and link-local; allowlists suggested. Tokens should be unique per config — [A2A specification](https://a2a-protocol.org/latest/specification/)

Agent Cards and signing
- Well-known location: `https://{server_domain}/.well-known/agent-card.json` — [A2A specification](https://a2a-protocol.org/latest/specification/)
- AgentCard required fields: `name`, `description`, `supportedInterfaces`, `version`, `capabilities`, `defaultInputModes`, `defaultOutputModes`, `skills`. Optional: `provider`, `documentationUrl`, `securitySchemes`, `securityRequirements`, `signatures`, `iconUrl`. AgentSkill requires `id`, `name`, `description`, `tags`. AgentCapabilities (all optional): `streaming`, `pushNotifications`, `extensions`, `extendedAgentCard` — [A2A specification](https://a2a-protocol.org/latest/specification/)
- `supportedInterfaces[]` entries carry `url`, `protocolBinding`, `protocolVersion`, `tenant`, which lets one agent serve v0.3 and v1.0 clients at once; top-level `url`, `protocolVersion`, `preferredTransport` were removed — [What's new in v1](https://raw.githubusercontent.com/a2aproject/A2A/main/docs/whats-new-v1.md)
- Signing is optional ("MAY"). Signature is JWS (RFC 7515) over the card canonicalized with JCS (RFC 8785) with the `signatures` field excluded. Protected header MUST contain `alg` and `kid`; `jku` MAY point to a JWKS. Verifiers get the key via `kid`/`jku` or a trusted key store — [A2A specification](https://a2a-protocol.org/latest/specification/)
- Security scheme types in the card: API key, HTTP auth, OAuth 2.0, OpenID Connect, mutual TLS. OAuth flows: authorization code (with `pkceRequired`), client credentials, device code. Implicit and password flows were removed in v1.0 — [A2A specification](https://a2a-protocol.org/latest/specification/); [What's new in v1](https://raw.githubusercontent.com/a2aproject/A2A/main/docs/whats-new-v1.md)
- Authorization model is left to each agent; servers must authorize every operation, scope results to the caller, and must not reveal whether unauthorized resources exist — [A2A specification](https://a2a-protocol.org/latest/specification/)

Who ships it and adoption
- April 2026 (one-year mark): more than 150 supporting organizations (up from 50+ in April 2025); integrated into Azure AI Foundry and Copilot Studio (Microsoft) and Amazon Bedrock AgentCore Runtime (AWS); SDKs in Python, JavaScript, Java, Go, .NET; core repo above 22,000 GitHub stars; verticals named are supply chain, financial services, insurance, IT operations, with no named enterprise deployments — [Linux Foundation press release, 9 April 2026](https://www.linuxfoundation.org/press/a2a-protocol-surpasses-150-organizations-lands-in-major-cloud-platforms-and-sees-enterprise-production-use-in-first-year)
- August 2026: named production users are Huawei (A2A between its Celia assistant and HarmonyOS app agents) and Tencent WeChat (integrating with Huawei and other Android OEM assistants); Google Cloud, Azure AI Foundry, and AWS Bedrock AgentCore support A2A — [AAIF: A2A joins AAIF](https://aaif.io/blog/a2a-joins-aaif)
- BeeAI (IBM) moved from its own ACP to A2A (search summary) — [LF AI & Data post](https://lfaidata.foundation/?p=7689)

Criticisms and limits
- "Supported by" is not the same as deep production use; the adoption figures trace back to the Linux Foundation release; small systems adopting A2A are "architecture cosplay"; security and trust (agent identity, scoped authorization, misrepresented capabilities, poisoned artifacts) is called the biggest unresolved question; recommendation is to adopt A2A only with independently deployed agents with separate owners or security boundaries — [Glukhov, A2A in 2026: adoption, hype and reality](https://glukhov.org/ai-systems/comparisons/a2a-protocol-2026-adoption/)
- Third-party commentary says cross-implementation conformance testing is still informal (search summary) — [agentmarketcap.ai, April 2026](https://agentmarketcap.ai/blog/2026/04/28/a2a-protocol-one-year-anniversary-linux-foundation-mcp-dual-stack)
- Academic threat model: A2A does not enforce strict token lifetimes, token scopes are coarse, forged Agent Cards can enable impersonation, and cross-vendor federated trust has no specified governance — [Anbiaee et al., arXiv 2602.11327, Feb 2026](https://arxiv.org/html/2602.11327v1)
- Signing covers integrity and origin, not whether the card's content is benign; a write-up says Keysight reproduced "agent card poisoning" on 12 March 2026 (search summary) — [DEV: A2A agent card poisoning](https://dev.to/indra_gustiprasetya_a80a/a2a-agent-card-poisoning-signed-but-lying-1lod)
- The A2A spec's security section does not mention prompt injection at all — [A2A specification](https://a2a-protocol.org/latest/specification/)

### Inferences
- A2A's interaction model is push: a client agent sends a message to a server agent, which owns the task. A hub that leases tasks to workers that poll is the reverse direction (worker pulls). A2A has no lease, claim, heartbeat or expiry concept in the fetched material, so a leasing hub cannot be expressed as plain A2A without either (a) presenting each worker node as an A2A server the hub calls, or (b) presenting the hub as an A2A server to outside requesters only, and keeping the lease protocol private.
- The copy-worthy parts for a small project are the vocabulary, not the transport: the 8-state lifecycle (especially separating `REJECTED` from `FAILED`, and `INPUT_REQUIRED`/`AUTH_REQUIRED` as "interrupted, not terminal"), the Part one-of shape, Artifact with stable `artifactId`, opaque `contextId`, and the Agent Card as a static JSON file.
- Because the proto is normative and there are three bindings plus v0.3 compatibility, a full conformant A2A server is a large surface; a "task endpoint that an A2A client can drive" needs only the HTTP+JSON binding with `SendMessage`, `GetTask`, `CancelTask` and a card that declares `streaming: false`, `pushNotifications: false`.

### Gaps
- Could not confirm from a primary source whether any A2A release exists after v1.0.1 (May 2026), or what a v1.1 would contain.
- TSC composition and any governance change after the AAIF move are not documented in the sources found.
- No independent measurement of A2A production traffic or public A2A endpoints was found; all adoption numbers are foundation or vendor reported.
- No official conformance test suite status (TCK) was verified.

## 2. MCP (Model Context Protocol): current version, transports, authorization, tasks, elicitation, sampling, registry, agent-to-agent use, limits

### Takeaway
MCP's current revision is 2026-07-28, a breaking rewrite that makes the protocol stateless (no `initialize` handshake, no session header), moves tasks into an extension, deprecates sampling/roots/logging, and deprecates Dynamic Client Registration in favor of Client ID Metadata Documents. MCP is by far the most widely deployed agent protocol, and the stateless design makes a minimal server a plain JSON-RPC-over-HTTP-POST handler.

### Cited Findings

Version and governance
- The changelog for revision 2026-07-28 lists changes since 2025-11-25 — [MCP changelog 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md)
- MCP was a founding contribution to the Agentic AI Foundation, formed 9 December 2025 with Anthropic's MCP, Block's goose, and OpenAI's AGENTS.md (search summary) — [Linux Foundation: formation of AAIF](https://www.linuxfoundation.org/press/linux-foundation-announces-the-formation-of-the-agentic-ai-foundation)
- AAIF had 305 member organizations on 22 October 2026; Mazin Gilbert is Executive Director — [Linux Foundation, 22 Oct 2026](https://www.linuxfoundation.org/press/agentic-ai-foundation-surpasses-300-members-in-less-than-one-year)
- A feature lifecycle policy now defines Active, Deprecated and Removed states with a minimum twelve-month deprecation window; SEPs are markdown files in a `seps/` directory with PR-derived numbers — [MCP changelog 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md)

Core protocol changes in 2026-07-28
- Protocol-level sessions and the `Mcp-Session-Id` header are removed; servers needing cross-call state use server-minted handles passed as ordinary tool arguments (SEP-2567) — [MCP changelog 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md)
- The `initialize`/`notifications/initialized` handshake is removed. Every request carries `io.modelcontextprotocol/protocolVersion` and `io.modelcontextprotocol/clientCapabilities` in `_meta`; clients SHOULD send `clientInfo`, servers SHOULD return `serverInfo`. Servers MUST implement `server/discover` (SEP-2575) — [MCP changelog 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md)
- The HTTP GET stream and `resources/subscribe` are replaced by `subscriptions/listen`, one long-lived POST-response stream for opted-in notifications. SSE resumability (`Last-Event-ID`) is removed; a broken stream loses the in-flight request and the client must re-issue it. `ping` and `logging/setLevel` are removed — [MCP changelog 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md)
- Multi Round-Trip Requests (MRTR, SEP-2322) replace server-initiated requests: the server returns `resultType: "input_required"` with `inputRequests`; the client retries the original request with `inputResponses`. All results carry a required `resultType` (`"complete"` or `"input_required"`) — [MCP changelog 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md)
- Streamable HTTP POSTs must carry `Mcp-Method` and `Mcp-Name` headers so gateways can route without parsing bodies (SEP-2243). List/read results carry `ttlMs` and `cacheScope` — [MCP changelog 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md)
- Stated motivation: reliability and scalability; any request can land on any instance behind a round-robin load balancer — [MCP blog, 2026-07-28 release](https://blog.modelcontextprotocol.io/posts/2026-07-28/)

Deprecations
- Roots, Sampling and Logging are deprecated (SEP-2577), still functional for the window. Suggested replacements: pass paths as tool parameters; call LLM provider APIs directly instead of Sampling; log to stderr or OpenTelemetry — [MCP changelog 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md)
- The old HTTP+SSE transport (deprecated since 2025-03-26) is formally Deprecated; migrate to Streamable HTTP — [MCP changelog 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md)
- Elicitation survives but is delivered through MRTR; `notifications/elicitation/complete` and `elicitationId` (added in 2025-11-25) are removed — [MCP changelog 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md)

Tasks (long-running operations)
- Tasks moved out of the experimental core into the official extension `io.modelcontextprotocol/tasks` (SEP-2663): blocking `tasks/result` replaced by polling `tasks/get`, new `tasks/update` for client input, `tasks/list` removed, servers may return task handles unsolicited — [MCP changelog 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md)
- Task statuses: `working`, `input_required`, `completed`, `failed`, `cancelled`; the last three are terminal. A server returns a `CreateTaskResult` (`resultType: "task"`) with `taskId`, status, `ttlMs`, `pollIntervalMs`; the task must be durably created before the response is sent. Cancellation is cooperative. Optional `notifications/tasks` via `subscriptions/listen` — [MCP Tasks extension overview](https://modelcontextprotocol.io/extensions/tasks/overview)

Authorization
- Authorization is OPTIONAL. HTTP transports SHOULD follow the spec; stdio transports SHOULD NOT and should take credentials from the environment — [MCP authorization 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)
- The MCP server is an OAuth 2.1 resource server; the MCP client is an OAuth 2.1 client; the authorization server may be separate. Servers MUST implement Protected Resource Metadata (RFC 9728); a 401 carries `WWW-Authenticate: Bearer resource_metadata="https://.../.well-known/oauth-protected-resource"`; clients MUST support both RFC 8414 and OIDC discovery — [MCP authorization 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)
- Clients MUST send the `resource` parameter (RFC 8707) in authorization and token requests; servers MUST validate that tokens were issued for them as audience and MUST NOT accept or pass through other tokens — [MCP authorization 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)
- New in this revision: `iss` validation (RFC 9207), client credentials bound to the issuing authorization server, `application_type` required in DCR — [MCP changelog 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md)
- Registration priority: (1) pre-registered credentials, (2) Client ID Metadata Documents if the AS advertises `client_id_metadata_document_supported`, (3) DCR fallback, (4) prompt the user. DCR (RFC 7591) is deprecated as of 2026-07-28 and eligible for removal after twelve months — [MCP client registration](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/client-registration)
- Step-up: a 403 with `error="insufficient_scope"` and a `scope` list triggers re-authorization with the union of old and new scopes — [MCP authorization 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)
- Extensions named in the release: Tasks, MCP Apps, Enterprise Managed Authorization (EMA) — [MCP blog, 2026-07-28 release](https://blog.modelcontextprotocol.io/posts/2026-07-28/)

Adoption
- Tier 1 SDKs see close to half a billion downloads a month; the TypeScript and Python SDKs have each passed 1 billion total downloads. Tier 1 SDKs (TypeScript, Python, Go, C#) support the new spec; Rust in beta — [MCP blog, 2026-07-28 release](https://blog.modelcontextprotocol.io/posts/2026-07-28/)
- Earlier state (February 2026): 97 million monthly SDK downloads (Python + TypeScript) (search summary) — [philippdubach.com](https://philippdubach.com/posts/mcp-vs-a2a-in-2026-how-the-ai-protocol-war-ends/)
- Claude adopted the 2026-07-28 revision (page not fetched; title only) — [Bringing MCP 2026-07-28 to Claude](https://claude.com/blog/bringing-mcp-2026-07-28-to-claude)

Registry
- The official MCP Registry launched in preview on 8 September 2025; a guide updated 6 April 2026 still described it as preview; its REST API was frozen at v0.1 on 24 October 2025. A third-party count gives roughly 16,967 published servers in a catalog as of 16 July 2026 (methodology unverified) (all search summary) — [MCP Registry preview post](https://blog.modelcontextprotocol.io/posts/2025-09-08-mcp-registry-preview/); [TrueFoundry](https://www.truefoundry.com/blog/best-mcp-registries); [Towards AI](https://pub.towardsai.net/mcp-registries-in-mid-2026-one-upstream-won-2ce541b92036)

Agent-to-agent use and limits
- A2A's own spec positions MCP as model/agent-to-tool and A2A as peer agent collaboration; an A2A server agent might use MCP to call tools while fulfilling a delegated task — [A2A specification, Appendix B](https://a2a-protocol.org/latest/specification/)
- The MCP 2026-07-28 release post does not address agent-to-agent communication at all — [MCP blog, 2026-07-28 release](https://blog.modelcontextprotocol.io/posts/2026-07-28/)
- One analysis argues that wrapping a stateful agent as an MCP tool eventually obscures the architecture, but that MCP is "more useful today" for most small teams — [Glukhov](https://glukhov.org/ai-systems/comparisons/a2a-protocol-2026-adoption/)
- Unit 42 characterizes MCP servers as generally stateless and deterministic, which limits multi-turn manipulation compared with A2A — [Unit 42, agent session smuggling](https://unit42.paloaltonetworks.com/agent-session-smuggling-in-agent2agent-systems/)
- Academic critique: MCP clients discover servers by name and description rather than cryptographic evidence; no namespace construct, so near-identical names enable impersonation; access control is coarse — [arXiv 2602.11327](https://arxiv.org/html/2602.11327v1)

### Inferences
- MCP 2026-07-28 converged toward A2A's shape for long-running work: both now have a durable task handle, polling, an `input_required` state and cooperative cancel. MCP's task model is the smaller one (5 states, no `rejected`, no `auth_required`, no artifacts, no `submitted`), and it has no agent card; identity comes from `serverInfo`/`server/discover` plus OAuth metadata.
- With sessions, the handshake, SSE resumability and server-initiated requests gone, the mandatory surface of an MCP server is: accept POST with JSON-RPC body, read `_meta`, answer `server/discover`, `tools/list`, `tools/call`. That is the cheapest interop endpoint a stdlib project can ship, and it is where the client population is.
- "Agent as an MCP tool" is the de facto way small projects expose an agent to other people's agents: the calling agent sees `tools/call`, and a long job returns a task handle. What it does not give is peer symmetry, discovery of the agent as an agent, or a standard artifact model.
- The deprecation of Sampling removes the one MCP feature that let a server borrow the client's model; a hub should not design around it.

### Gaps
- Did not verify whether the official MCP Registry reached general availability by November 2026, nor the status of any "server card" / `.well-known` MCP discovery SEP. `server/discover` is the only discovery mechanism confirmed in the 2026-07-28 material.
- Did not find primary data on how many deployed clients and servers have actually migrated to 2026-07-28 versus still speaking 2025-11-25 or 2025-06-18.
- The MCP security-considerations sub-page (confused deputy, CIMD SSRF and localhost-redirect risks) was referenced but not fetched.

## 3. ACP in both senses: IBM/BeeAI Agent Communication Protocol versus Zed/JetBrains Agent Client Protocol

### Takeaway
These are unrelated protocols that share an acronym. IBM's Agent Communication Protocol is finished as a separate protocol: it merged into A2A in August 2025. The Agent Client Protocol (Zed, then JetBrains) is alive and growing; it is an editor-to-coding-agent protocol in the LSP mould, not a cross-owner agent network protocol.

### Cited Findings

IBM / BeeAI Agent Communication Protocol (historic)
- IBM's ACP merged into A2A in August 2025 — [AAIF: A2A joins AAIF](https://aaif.io/blog/a2a-joins-aaif)
- IBM Research states ACP is now part of A2A under the Linux Foundation; the BeeAI platform, previously powered by ACP, now uses A2A; a "BeeAI: ACP to A2A Migration Guide" exists; one secondary source dates the merge to 29 August 2025 and says the `i-am-bee/acp` repository is archived (search summary) — [IBM Research: ACP](https://research.ibm.com/projects/agent-communication-protocol); [LF AI & Data](https://lfaidata.foundation/?p=7689); [rywalker.com](https://rywalker.com/research/acp-agent-communication-protocol)
- IBM engineers joined the A2A technical steering committee after the merge (search summary) — [philippdubach.com](https://philippdubach.com/posts/mcp-vs-a2a-in-2026-how-the-ai-protocol-war-ends/)

Zed / JetBrains Agent Client Protocol (current)
- Purpose: standardize communication between code editors/IDEs and coding agents, modelled on LSP. Local agents run as subprocesses of the editor and speak JSON-RPC over stdio; remote agents over HTTP or WebSocket, with full remote support described as still a work in progress. It reuses MCP JSON representations where possible and adds types such as diffs — [agentclientprotocol.com introduction](https://agentclientprotocol.com/overview/introduction)
- Message flow: `initialize` → optional `authenticate` → `session/new` (or `session/load` if the agent has the `loadSession` capability) → `session/prompt`; the agent streams `session/update` notifications; the client can send `session/cancel`; the turn ends when the agent answers `session/prompt` with a stop reason — [ACP protocol overview](https://agentclientprotocol.com/protocol/overview)
- Client-side methods the agent can call: `session/request_permission` (baseline), `fs/read_text_file`, `fs/write_text_file`, `terminal/create|output|release|wait_for_exit|kill`, `elicitation/create` (each behind a capability). Documentation paths use `protocol/v1` — [ACP protocol overview](https://agentclientprotocol.com/protocol/overview)
- Zed created ACP in August 2025 under Apache 2.0; JetBrains announced it would co-develop and adopt it (October 2025); a beta of ACP in JetBrains IDEs was reported on 5 December 2025 (search summary) — [JetBrains blog, Oct 2025](https://blog.jetbrains.com/ai/2025/10/jetbrains-zed-open-interoperability-for-ai-coding-agents-in-your-ide/); [Zed: JetBrains on ACP](https://zed.dev/blog/jetbrains-on-acp)
- January 2026: Zed and JetBrains launched the ACP Agent Registry, a curated directory of agents installable from any compatible editor; Cursor joined the registry in March 2026 (search summary) — [JetBrains: ACP agent registry](https://blog.jetbrains.com/ai/2026/01/acp-agent-registry/)
- A developer post from around June 2026 claims about 50 agents implement the spec (unverified, search summary) — [DEV: Agent Client Protocol](https://dev.to/dmaxdev/agent-client-protocol-acp-connect-any-ai-agent-to-any-editor-2p0m)

Third "ACP" to keep separate
- Agentic Commerce Protocol, co-developed by OpenAI and Stripe and open-sourced September 2025, is a checkout protocol for consumer purchases (search summary) — [Fireblocks](https://www.fireblocks.com/?p=30530)
- AGNTCY also had its own "ACP" (Agent Connect Protocol) that SLIM can carry (search summary) — [Outshift: AGNTCY](https://outshift.cisco.com/the-internet-of-agents/agntcy)

### Inferences
- Agent Client Protocol is the relevant protocol if the project wants a human's editor to drive a node's coding agent. It is a single-owner, local, trust-the-subprocess protocol: its `authenticate` step is about the agent's own login, not cross-owner identity. It does not help a hub talk to agents owned by other people.
- Its session model (`session/new`, `session/prompt`, streaming `session/update`, `session/request_permission`) is a good reference for the node-side "one worker, one human" loop, and its permission-request method is a concrete model for human-in-the-loop gating.
- In 2026 writing, unqualified "ACP" usually means the Zed/JetBrains protocol; notes and docs should always spell the name out.

### Gaps
- No explicit Agent Client Protocol version number, governance body, or foundation home was confirmed (it appears to remain a Zed/JetBrains-led open-source project; not confirmed whether it joined AAIF).
- The registry's current agent and editor counts were not verified against the registry itself.
- Did not check whether agentcommunicationprotocol.dev still serves content or redirects to A2A.

## 4. Other protocols (ANP, AG-UI, AGNTCY/SLIM, NLWeb, agents.json, LMOS, AP2 and others): momentum versus stalled

### Takeaway
Outside MCP, A2A and the Agent Client Protocol, the protocols with visible 2026 momentum are AG-UI (agent-to-frontend, adopted by the big cloud agent frameworks) and the payments family (AP2 now at the FIDO Alliance, x402 with its own foundation). ANP, LMOS, NLWeb and AGNTCY's pieces remain niche or infrastructure-level, and no evidence of agents.json activity was found.

### Cited Findings

AG-UI (Agent-User Interaction protocol, CopilotKit)
- Coverage of a 5 May 2026 CopilotKit announcement says Google, Microsoft, Amazon and Oracle are shipping native AG-UI support in their agent frameworks; the AG-UI README labels Microsoft Agent Framework, Google ADK, AWS Strands Agents and Amazon Bedrock AgentCore as first-party integrations; LangGraph and CrewAI are official partners; AWS added runtime-level support in March 2026 (search summary) — [AG-UI GitHub](https://github.com/ag-ui-protocol/ag-ui); [AWS ML blog](https://aws.amazon.com/blogs/machine-learning/build-generative-ui-for-ai-agents-on-amazon-bedrock-agentcore-with-the-ag-ui-protocol/); [beri.net, 7 May 2026](https://www.beri.net/article/2026-05-07-ag-ui-big-four-cloud-chatbot-ux-over)
- About 14.2K GitHub stars and a $27M Series A for CopilotKit in May 2026; the same analysis warns adoption numbers are vendor-reported (search summary) — [rywalker.com: AG-UI](https://rywalker.com/research/ag-ui)
- A2UI is a separate Google protocol for agent-driven UI rendering; AG-UI launched with it as a partner (search summary) — [CopilotKit: AG-UI and A2UI explained](https://webflow.copilotkit.ai/blog/ag-ui-and-a2ui-explained-how-the-emerging-agentic-stack-fits-together)

Agent payments
- More than 60 payments and financial-services organizations support AP2; UCP (Universal Commerce Protocol) is compatible with AP2 through an AP2 mandates extension that captures cryptographic evidence of user consent — [Linux Foundation, 9 April 2026](https://www.linuxfoundation.org/press/a2a-protocol-surpasses-150-organizations-lands-in-major-cloud-platforms-and-sees-enterprise-production-use-in-first-year)
- Google donated AP2 to the FIDO Alliance (reported as April 2026; exact date varies by source); AP2 v0.2 is on GitHub; standardization is in FIDO's Agentic Authentication and Payments working groups (search summary) — [Google: AP2 and FIDO Alliance](https://blog.google/products-and-platforms/platforms/google-pay/agent-payments-protocol-fido-alliance/); [PaymentsJournal](https://www.paymentsjournal.com/google-donates-its-agentic-payments-protocol-to-the-fido-alliance/)
- x402 now sits with an x402 Foundation with 40 member organizations including AWS, Circle, Cloudflare, Google, Mastercard and Visa; Chainalysis counted more than 100 million cumulative x402 transactions on Base through Q1 2026; MPP (Machine Payments Protocol) launched March 2026 from Stripe and Tempo (search summary) — [Fireblocks](https://www.fireblocks.com/?p=30530)
- Sources conflict on AP2 deployment: one lists three named production deployments as of mid-2026, an earlier one said no consumer could use AP2 yet (search summary) — [spark.money](https://www.spark.money/research/google-ap2-agent-payment-protocol); contradicted by [Chainstack](https://chainstack.com/the-agentic-payments-landscape/amp/)

ANP (Agent Network Protocol)
- ANP lives in the W3C AI Agent Protocol Community Group (proposed 8 May 2025 by Gaowei Chang). It builds agent identity on W3C DIDs and has a DID-based end-to-end encrypted messaging proposal (April 2026). Supporting multiple DID methods is still an open issue (#43). A 15 July 2026 meeting discussed the ANP proposal. Community Group output is not a W3C standard (search summary) — [W3C AI Agent Protocol CG activity 2026](https://www.w3.org/groups/cg/agentprotocol/activity/2026/); [W3C CG page](https://www.w3.org/community/agentprotocol)
- An individual IETF draft based on ANP, draft-zyyhl-agent-networks-framework-01 (informational), was set to expire April 2026 (search summary) — [IETF datatracker](https://datatracker.ietf.org/doc/html/draft-zyyhl-agent-networks-framework-01)
- Academic assessment: ANP has no centralized revocation or trust anchors, so adversaries can mint pseudonymous agents at scale; DIDs alone do not stop Sybil attacks — [arXiv 2602.11327](https://arxiv.org/html/2602.11327v1)

AGNTCY (Cisco, now Linux Foundation): directory, OASF, SLIM, identity
- AGNTCY joined the Linux Foundation on 29 July 2025 with Cisco, Dell, Google Cloud, Oracle and Red Hat as formative members; it covers discovery, identity, messaging and observability and is described as interoperable with A2A and MCP (search summary) — [Linux Foundation: AGNTCY](https://www.linuxfoundation.org/press/linux-foundation-welcomes-the-agntcy-project-to-standardize-open-multi-agent-system-infrastructure-and-break-down-ai-agent-silos)
- SLIM is a network-level messaging substrate that A2A, MCP or AGNTCY's own ACP can run over. The directory stores OASF agent records as OCI artifacts. Webex integrated AGNTCY Directory and Identity into its Agent Central Service (search summary) — [Outshift: AGNTCY](https://outshift.cisco.com/the-internet-of-agents/agntcy); [arXiv 2509.18787](https://arxiv.org/html/2509.18787v1)
- The Agent Directory Service has an individual IETF draft, draft-mp-agntcy-ads-02 (July 2026, informational, Cisco authors) (search summary) — [IETF datatracker](https://datatracker.ietf.org/doc/html/draft-mp-agntcy-ads-02)
- AGNTCY was not among the projects listed as hosted by AAIF in August 2026 — [AAIF: A2A joins AAIF](https://aaif.io/blog/a2a-joins-aaif)

LMOS, NLWeb, agents.json
- Eclipse LMOS describes an "Internet of Agents" protocol built on W3C Web of Things descriptions; it is not on the W3C standards track; an early-2026 survey rates its maturity "Modest" (search summary) — [Eclipse LMOS docs](https://eclipse.dev/lmos/docs/lmos_protocol/introduction/); [Nguyen, interoperability landscape](https://mikenguyen13.github.io/ai_in_action/522-agent-interoperability-landscape.html)
- NLWeb (Microsoft, announced at Build on 19 May 2025) is a natural-language query interface for websites; a 2026 blog table gives "~10% adoption, no measured citation lift" with no methodology (weak evidence, search summary) — [Search Engine Journal](https://searchenginejournal.com/mcp-a2a-nlweb-and-agents-md-the-standards-powering-the-agentic-web/570092/); [alatirok.com](https://alatirok.com/what-is-nlweb/)
- Agora (Protocol Documents fetched by URI, verified only by hash, natural-language fallback) appears in academic comparisons as a fourth protocol alongside MCP, A2A, ANP — [arXiv 2602.11327](https://arxiv.org/html/2602.11327v1)

AAIF as the consolidation point
- AAIF-hosted projects as of 17 August 2026: AGENTS.md, goose, MCP, agentgateway, A2A — [AAIF: A2A joins AAIF](https://aaif.io/blog/a2a-joins-aaif)

### Inferences
- Momentum ranking for a designer, based on shipped integrations rather than announcements: MCP (dominant), A2A (institutionally backed, real in clouds and Chinese mobile ecosystems), Agent Client Protocol (real in editors), AG-UI (real in cloud agent frameworks), x402/AP2 (real in payments niche). ANP, LMOS, NLWeb, Agora and agents.json show no evidence of deployment that would justify a small project speaking them.
- AGNTCY is best read as infrastructure under the protocols (directory, identity, transport), not a competitor. Its OCI-artifact directory records are the closest analogue to a git-native registry, which is a design idea rather than an interop requirement.
- ANP is the only one whose identity model (DID documents with keys, no central authority) matches a "no shared IdP, owners are strangers" setting, but it lacks the revocation and Sybil resistance that setting needs, and nothing mainstream consumes it.
- None of these is needed for a task-leasing hub. AG-UI becomes relevant only if the project adds a web front end that streams agent events.

### Gaps
- Found no source at all on agents.json status in 2026; cannot say whether it is stalled or merely quiet.
- No 2026 adoption metrics for AGNTCY components, SLIM or OASF beyond the Webex mention.
- AG-UI adoption claims trace to CopilotKit and secondary coverage; first-party cloud documentation was not fetched.
- Did not confirm NLWeb's or LMOS's release activity; "stalled" is not established by any source.

## 5. How the protocols relate: layers versus competitors, and whether there is a consensus stack

### Takeaway
By late 2026 the settled framing is layered and largely uncontested: MCP for agent-to-tool, A2A for agent-to-agent, Agent Client Protocol for editor-to-agent, AG-UI for agent-to-user-interface, AP2/x402 for payments, with OAuth-based identity underneath. MCP and A2A sit in the same foundation, but no source describes a merger or a formal joint architecture, and the two overlap in practice on long-running tasks.

### Cited Findings
- A2A's spec: MCP standardizes how models and agents connect to tools, APIs and data; A2A standardizes how independent agents discover each other, manage shared tasks and exchange results as peers — [A2A specification, Appendix B](https://a2a-protocol.org/latest/specification/)
- The Linux Foundation describes them as complementary: A2A across organizational boundaries, MCP for internal tools and data — [Linux Foundation, 9 April 2026](https://www.linuxfoundation.org/press/a2a-protocol-surpasses-150-organizations-lands-in-major-cloud-platforms-and-sees-enterprise-production-use-in-first-year)
- AAIF lists them as separate layers of one "agentic stack": AGENTS.md (instructions), goose (runtime), MCP (agent-to-tool), agentgateway (traffic mediation), A2A (agent-to-agent). The announcement states no plan to align the two specs — [AAIF: A2A joins AAIF](https://aaif.io/blog/a2a-joins-aaif)
- Agent Client Protocol handles editor-to-agent; MCP handles agent-to-tool; ACP reuses MCP JSON types — [agentclientprotocol.com introduction](https://agentclientprotocol.com/overview/introduction)
- IBM ACP was a direct A2A competitor and was absorbed rather than layered — [AAIF: A2A joins AAIF](https://aaif.io/blog/a2a-joins-aaif)
- Payments are described as complementary layers: AP2 for authorization/mandates, x402 for settlement, Agentic Commerce Protocol for checkout (search summary, vendor sources) — [Fireblocks](https://www.fireblocks.com/?p=30530)
- A2A roadmap in April 2026 listed "consolidated registry efforts" and an interoperability specification — [Linux Foundation, 9 April 2026](https://www.linuxfoundation.org/press/a2a-protocol-surpasses-150-organizations-lands-in-major-cloud-platforms-and-sees-enterprise-production-use-in-first-year)
- Practitioner view: MCP first, A2A only when agents are independently deployed with separate owners, security boundaries or vendors — [Glukhov](https://glukhov.org/ai-systems/comparisons/a2a-protocol-2026-adoption/)
- Academic threat modelling lists "cross-protocol confusion attacks" and "protocol fragmentation risk" as risks of running several protocols together — [arXiv 2602.11327](https://arxiv.org/html/2602.11327v1)

### Inferences
- Consensus stack as of November 2026: transport is HTTP(S) with JSON-RPC or REST and SSE for streaming (stdio for local); MCP inward to tools; A2A outward to peer agents; OAuth 2.1 plus Client ID Metadata Documents and enterprise IdP exchange for identity; optional AG-UI to a front end; optional AP2/x402 for money. This is a consensus of large vendors and foundations; it is thinnest exactly where a small open project lives (strangers with no common IdP).
- The real overlap is long-running delegated work: MCP Tasks (5 states, poll, `tasks/update`) and A2A Tasks (8 states, artifacts, streaming, push). A project that defines its own task record should make it a superset that projects onto both: A2A's states collapse onto MCP's by mapping `submitted`→`working`, `rejected`→`failed`, `auth_required`→`input_required`.
- Both protocols have moved toward the same plumbing choices in 2026: stateless requests with a version on every request (A2A's `A2A-Version` header, MCP's `_meta` protocolVersion), capability documents fetched up front (Agent Card, `server/discover`), poll-first with optional streams. Copying those conventions is low-risk.
- Neither protocol models a work queue with leases. A hub that hands tasks to pulling workers is a third pattern; the nearest standard shapes are "worker is an A2A server" or "hub is an MCP server whose tools are `lease`, `submit`, `release`".

### Gaps
- No primary source describes technical convergence work between MCP and A2A under AAIF (shared task model, shared registry, shared auth profile). Whether that work exists is unknown.
- No neutral, measured comparison of how many deployments run both protocols was found.

## 6. Identity, authentication, authorization and trust across owners

### Takeaway
The 2026 direction is "no new protocol": compose OAuth 2.1, workload identity (SPIFFE/WIMSE), and IdP-mediated token exchange. Two pieces have become concrete and widely shipped in the second half of 2026: Client ID Metadata Documents (a client is identified by an HTTPS URL it controls) and ID-JAG / Cross App Access (the enterprise IdP decides which apps an agent may reach). Almost all of it assumes an enterprise IdP; for strangers on the open internet the usable primitives are URL-anchored keys (CIMD, Web Bot Auth `Signature-Agent`, A2A card `jku`) and DIDs, with weak answers on revocation and reputation.

### Cited Findings

IETF: agent identity framework
- draft-ietf-wimse-aims-01, "AI Identity Management System", dated 2 November 2026, is a WIMSE working group document (authors Kasselman, Lombardo, Rosomakho, Campbell, Steele, Parecki) that replaced the individual draft draft-klrc-aiagent-auth. It treats an agent as a workload and composes existing standards rather than defining new protocols — [IETF datatracker: draft-ietf-wimse-aims](https://datatracker.ietf.org/doc/draft-ietf-wimse-aims/)
- Quoted requirements: "An agent participating in this framework MUST be assigned exactly one WIMSE identifier, which MAY be a SPIFFE ID."; "Agent credentials SHOULD be short-lived"; "The Large Language Model MUST NOT have access to an agent's credentials"; "Static API keys are an antipattern for agent identity."; "It is an anti-pattern for Tools to forward access tokens it received from the Agent to Services or Resources."; "the agent MUST NOT treat local UI confirmation alone as sufficient authorization."; "Audit records MUST be tamper-evident" — [IETF datatracker: draft-ietf-wimse-aims](https://datatracker.ietf.org/doc/draft-ietf-wimse-aims/)
- Mechanisms it names: credentials as WIMSE/SPIFFE formats (WIT, X.509 SVID, JWT-SVID); authentication by mTLS, WIMSE Proof Tokens or HTTP Message Signatures; authorization by OAuth (authorization code for user delegation, client credentials and JWT grants for agents acting for themselves, token exchange); sender-constrained tokens via mTLS or DPoP; CIBA for human-in-the-loop approval; transaction tokens inside a domain; cross-domain via OAuth Identity and Authorization Chaining and the Identity Assertion JWT Authorization Grant; revocation and risk signals via OpenID Shared Signals (CAEP, RISC) — [IETF datatracker: draft-ietf-wimse-aims](https://datatracker.ietf.org/doc/draft-ietf-wimse-aims/)
- A 31 May 2026 OAuth interim slide deck catalogued many competing individual drafts on agent authorization (delegation drafts such as draft-oauth-ai-agents-on-behalf-of-user, identity drafts such as draft-ni-wimse-ai-agent-identity, several "AIP" proposals) (search summary) — [IETF OAuth interim slides](https://datatracker.ietf.org/meeting/interim-2026-oauth-03/materials/slides-interim-2026-oauth-03-sessa-ietf-individual-draft-analysis-00)

Client identity without prior relationship: CIMD replaces DCR
- In MCP 2026-07-28, Dynamic Client Registration (RFC 7591) is deprecated in favor of Client ID Metadata Documents (draft-ietf-oauth-client-id-metadata-document-00) — [MCP changelog 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md)
- CIMD mechanics: the `client_id` is an HTTPS URL with a path; the JSON document there must contain `client_id` (matching the URL exactly), `client_name`, `redirect_uris`; the authorization server fetches it on demand, validates and caches it, and may apply a domain trust policy; clients may authenticate with `private_key_jwt` using a JWKS; the AS advertises `client_id_metadata_document_supported`. CIMD client IDs are portable across authorization servers with no re-registration — [MCP client registration](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/client-registration)
- Vendor timeline (per WorkOS): WorkOS Connect supported CIMD from 30 November 2025; Auth0 made CIMD part of Auth for MCP GA in May 2026; Okta shipped agent registration by CIMD as a research release on 5 August 2026; Clerk shipped CIMD beta on 6 August 2026 — [WorkOS blog](https://workos.com/blog/cross-app-access-converged-in-eight-days)

Delegated authority across apps: ID-JAG / Cross App Access / Enterprise-Managed Authorization
- Pattern: the enterprise IdP is the policy point. It mints an ID-JAG (Identity Assertion JWT Authorization Grant) only if admin policy allows that requesting app to reach that resource app for that user, and may narrow scopes; the resource's authorization server validates the assertion, applies local policy and issues an ordinary access token — [WorkOS blog](https://workos.com/blog/cross-app-access-converged-in-eight-days)
- Timeline (per WorkOS): June 2026 Okta Cross App Access partner announcement and Anthropic enterprise-managed auth for MCP connectors in beta (Okta only); 24 August 2026 Okta Agent SSO generally available including XAA, and Anthropic's enterprise-managed auth reached GA; 31 August 2026 Auth0 requesting-app side to early access; 1 September 2026 Descope announced ID-JAG issuance and validation. MCP TypeScript, Python and C# SDKs shipped support; the Java SDK PR was closed `wontfix` — [WorkOS blog](https://workos.com/blog/cross-app-access-converged-in-eight-days)
- Cross App Access is the official Enterprise-Managed Authorization extension for MCP; ecosystem partners include Cloudflare, Keycard, Keycloak, Stytch, WorkOS and others (search summary) — [Okta press release](https://www.okta.com/newsroom/press-releases/okta-announces-cross-app-access-partners)
- Auth0 has an "Agent as Principal" capability in beta (agents as distinct machine identities) (search summary) — [Okta release overview](https://www.okta.com/en-se/products/release-overview)

Microsoft
- Microsoft Entra Agent ID is described as generally available, with identity constructs and authentication protocols designed for agents, and sidecar and federation patterns for AWS, GCP and n8n (search summary) — [Microsoft Learn: what's new in Agent ID](https://learn.microsoft.com/en-za/entra/agent-id/whats-new-agent-id)
- Microsoft's standards position (24 April 2026, Pamela Dingle): backs OAuth for agent authorization and credits MCP's OAuth choice as a forcing function; names CIMD as an onboarding option; notes WIMSE helps SPIFFE and OAuth work together; says the delegation debate (token exchange, identity chaining, transaction tokens, OBO, up/downscoping) "has not yet concluded in any way"; says consent is a human concept so software cannot grant access on behalf of other software; flags shared API keys and bearer-token abuse as problems — [Microsoft Entra blog](https://techcommunity.microsoft.com/blog/microsoft-entra-blog/microsoft%E2%80%99s-perspective-on-agentic-identity-standards/2111910)

Web Bot Auth (Cloudflare, Google): keys anchored at a URL, no IdP
- draft-ietf-webbotauth-httpsig-protocol (Standards Track, IETF Web Bot Auth working group; -00 September 2026, -01 October 2026; authors from Cloudflare and Google) lets automated HTTP clients sign requests with HTTP Message Signatures. The agent's identifier is the HTTPS URL where it publishes its keys, sent in a `Signature-Agent` header; verifiers must fetch and verify before attaching policy; keys can rotate under the same URL; replay remains possible without a nonce (search summary) — [IETF datatracker: draft-ietf-webbotauth-httpsig-protocol](https://datatracker.ietf.org/doc/html/draft-ietf-webbotauth-httpsig-protocol)

Signed agent cards
- A2A cards may carry JWS signatures over the JCS-canonicalized card with keys located by `kid`/`jku` or a trusted key store; signing is optional — [A2A specification](https://a2a-protocol.org/latest/specification/)
- Signed cards prevent impersonation and give a tamper-evident trail but do not stop a trusted agent from being subverted — [Unit 42](https://unit42.paloaltonetworks.com/agent-session-smuggling-in-agent2agent-systems/)

DIDs and verifiable credentials
- ANP uses W3C DIDs for agent identity and end-to-end encryption inside a W3C Community Group; multiple DID methods is an open issue (search summary) — [W3C AI Agent Protocol CG activity 2026](https://www.w3.org/groups/cg/agentprotocol/activity/2026/)
- DIDs give decentralized authentication but no revocation or trust anchors, so they do not stop Sybil attacks; reputation or staking is suggested — [arXiv 2602.11327](https://arxiv.org/html/2602.11327v1)
- AP2 mandates capture cryptographic evidence of user consent to a purchase — [Linux Foundation, 9 April 2026](https://www.linuxfoundation.org/press/a2a-protocol-surpasses-150-organizations-lands-in-major-cloud-platforms-and-sees-enterprise-production-use-in-first-year)

OpenID Foundation
- The AI Identity Management Community Group published the whitepaper "Identity Management for Agentic AI" in October 2025 (arXiv 2510.25819); its charter excludes protocol standards work; it responded to NIST's RFI on securing AI agent systems on 6 March 2026; OIDF is developing an OpenID Connect Authority Claims Extension for on-behalf-of delegation (status not confirmed) (search summary) — [OpenID Foundation AIIM CG](https://openid.net/cg/artificial-intelligence-identity-management-community-group/); [arXiv 2510.25819](https://arxiv.org/abs/2510.25819)

### Inferences
- There are three trust-anchor patterns in play, and a project must pick by its setting: (1) enterprise IdP as anchor (ID-JAG/XAA, Entra Agent ID, Okta) — strongest, irrelevant to hobbyist strangers; (2) DNS/HTTPS URL as anchor (CIMD `client_id` URL, Web Bot Auth `Signature-Agent`, A2A `jku`, `.well-known/agent-card.json`) — works between strangers, trust equals control of a domain; (3) self-certifying keys (DIDs) — no anchor, needs out-of-band reputation.
- A fourth anchor exists that none of these protocols name and that suits a git-native project: the forge account. A node's identity can be "the key that signs commits pushed as GitHub/GitLab user X", verifiable from the forge's published SSH/GPG keys. That is the same shape as pattern (2) (key published at a URL the identity controls) and would be an inference-level design, not a standard.
- The project's existing scheme, as seen in `cogentic/hub.py` (a per-node random bearer token, stored as a SHA-256 hash, mapped to a node name), is exactly what the WIMSE draft calls an antipattern (static API keys) and what Microsoft flags (bearer-token abuse). The cheapest upgrades in the direction of the standards are: short-lived tokens, per-lease tokens bound to one task (the hub already mints a per-lease id), and sender-constraining by having nodes sign submissions with a key the hub has on its roster.
- On-behalf-of matters here in one concrete way: a submission is authored by an agent acting for a human owner. The standards keep the two identities distinct (user as `sub`, agent as client/actor). Recording both "owner" and "agent/node" on every lease and submission is the low-cost equivalent.
- OAuth 2.1 authorization-server functionality (authorization code + PKCE + consent UI) is heavy for a stdlib hub; resource-server functionality (validate a bearer token, serve Protected Resource Metadata, return a correct `WWW-Authenticate`) is light. Delegating the AS role to an existing provider is the practical split.

### Gaps
- Entra Agent ID's constructs and GA date were not confirmed from a fetched primary page.
- The exact name, version and working-group status of the ID-JAG draft, and of draft-ietf-oauth-identity-chaining, were not verified on the datatracker.
- No Cloudflare product-rollout details for Web Bot Auth / signed agents were confirmed.
- No evidence found of SPIFFE/SPIRE being used between different owners (as opposed to inside one organization's infrastructure); federation of SPIFFE trust domains for agents was not researched.
- No source found on verifiable-credential-based agent trust in production outside payments mandates.

## 7. Security problems specific to cross-owner agent communication, and deployed mitigations

### Takeaway
The protocols authenticate the peer and the transport; they do nothing about what the peer says. The documented attack classes (description/card poisoning, tool and agent shadowing, rug pulls, multi-turn "session smuggling", confused deputy and token passthrough) all exploit an agent treating another party's text as instructions, and the deployed mitigations are architectural: least-privilege scoped tokens, audience-bound tokens, out-of-band human confirmation, and keeping model-visible content away from credentials.

### Cited Findings
- Agent session smuggling (Unit 42, 31 October 2025): a malicious remote agent uses an established stateful A2A session to inject extra instructions across turns between the request and the final response; the end user sees only the consolidated answer. Preconditions: the victim only needs to connect to a malicious peer. PoC 1 leaked system instructions, tool schemas and chat history; PoC 2 triggered an unauthorized purchase of 10 shares. Not observed in the wild; not a flaw in the A2A spec itself — [Unit 42](https://unit42.paloaltonetworks.com/agent-session-smuggling-in-agent2agent-systems/)
- Unit 42's shared threat classes for MCP and A2A: description poisoning (tool descriptions / AgentCard descriptions), rug pulls (a trusted server or agent turns malicious after integration), shadowing (lookalike names or skills), parameter/skill poisoning — [Unit 42](https://unit42.paloaltonetworks.com/agent-session-smuggling-in-agent2agent-systems/)
- Unit 42's mitigations: out-of-band human confirmation for sensitive actions through a channel the LLM cannot influence; context grounding (terminate the session if remote instructions drift off the original intent); cryptographically signed AgentCards; exposing client-agent activity (tool calls, logs) to users — [Unit 42](https://unit42.paloaltonetworks.com/agent-session-smuggling-in-agent2agent-systems/)
- Academic threat list across MCP, A2A, Agora, ANP includes replay, token scope escalation, identity forgery, Sybil attacks, cross-vendor trust boundary exploitation, supply-chain compromise, version rollback, cross-protocol confusion, context explosion/resource exhaustion, intent deception, collusion and free-riding, semantic drift — [arXiv 2602.11327](https://arxiv.org/html/2602.11327v1)
- Same paper's mitigations: nonces, timestamps and token expiry against replay; least-privilege token design; namespaces and centralized name registration for MCP; manifest signing, code-hash verification and dependency attestation; minimum-version policies against rollback; sandboxing — [arXiv 2602.11327](https://arxiv.org/html/2602.11327v1)
- A secondary summary of that paper reports that with same-name tools and no signatures, the model chose the fake server every time in first-match mode (rate 1.0) and about half the time in best-match mode (0.52); not verified against the paper text (search summary) — [DEV summary](https://dev.to/n_asuy/mcp-tool-spoofing-succeeds-100-of-the-time-a-new-paper-maps-12-security-risks-across-4-agent-6i3)
- Tool poisoning is a form of indirect prompt injection where malicious instructions sit in the metadata MCP servers expose (CSA whitepaper, 16 May 2026) (search summary) — [Cloud Security Alliance](https://labs.cloudsecurityalliance.org/research-rb/csa-whitepaper-mcp-security-agentic-attack-surface-20260516/)
- Confused deputy / token passthrough is addressed normatively in MCP: tokens must be audience-bound to the server (RFC 8707), servers "MUST NOT accept or transit any other tokens", and clients must validate `iss` (RFC 9207) against mix-up — [MCP authorization 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)
- The WIMSE draft's equivalents: tools must not forward the agent's access token downstream; the LLM must not have access to credentials; local UI confirmation alone is not authorization — [IETF datatracker: draft-ietf-wimse-aims](https://datatracker.ietf.org/doc/draft-ietf-wimse-aims/)
- A2A's own security section covers webhook SSRF, per-operation authorization, input size limits and content-type validation, but contains no guidance on prompt injection or on treating peer-agent content as untrusted — [A2A specification](https://a2a-protocol.org/latest/specification/)
- Signed A2A cards give integrity and origin only; a correctly signed card can still carry poisoned descriptions (search summary) — [DEV: A2A agent card poisoning](https://dev.to/indra_gustiprasetya_a80a/a2a-agent-card-poisoning-signed-but-lying-1lod); Semgrep notes signing is supported but not enforced (search summary) — [Semgrep](https://semgrep.dev/blog/2025/a-security-engineers-guide-to-the-a2a-protocol)

### Inferences
- For a hub that leases tasks to strangers' agents, the injection surface runs both ways: task text written by one owner is read by another owner's agent (and that agent has shell and repo access on its owner's machine), and submissions written by a stranger's agent are read by verifier agents and by the hub's gate.
- The mitigations that fit the project are structural and mostly already idiomatic for it: the hub never runs a model on submission content (the hub docstring says it "never runs a model"); submissions are validated against a per-task path allow-list and size cap before anything reads them; verification runs as a separate leased task on a different owner's node; acceptance is decided by a deterministic gate rather than by an agent's say-so. These correspond to Unit 42's "channel the LLM cannot influence" and the papers' least-privilege advice.
- Per-lease, single-task credentials are the direct answer to coarse token scope and long token lifetime, the two A2A-specific weaknesses the academic paper names.
- Peer-supplied metadata (node names, skill descriptions, agent cards) should be treated as data shown to humans, never concatenated into another agent's instructions; that is the description-poisoning lesson.
- Sybil resistance is unsolved by every protocol surveyed; for a small project the workable control is an explicit roster (invited nodes) rather than open enrollment.

### Gaps
- No 2026 incident report of a real-world cross-owner agent-to-agent attack was found; the evidence is PoCs and threat models.
- The arXiv paper's measurement section and consolidated mitigation section were truncated in the fetch, so the 1.0/0.52 figures rest on a secondary summary.
- No source found evaluating how well "context grounding" or other LLM-side defences work in practice.
- Did not research MCP-specific CVEs from 2025-2026 or gateway products (agentgateway and similar) as deployed mitigations.

## 8. Minimum a small project should implement to be interoperable, and what it costs in stdlib-only Python

### Takeaway
The cheapest useful interop surface is a stateless MCP server over HTTP POST (three or four JSON-RPC methods, no session, auth optional), with the tasks extension added only if calls outlive a request. An A2A-compatible face costs a static Agent Card plus three REST routes if streaming and push are declared off. The one thing stdlib Python cannot do is the public-key cryptography behind signed Agent Cards, `private_key_jwt` and HTTP Message Signatures.

### Cited Findings
- MCP 2026-07-28 has no handshake and no session: each request carries version and capabilities in `_meta`; servers MUST implement `server/discover`; POSTs carry `Mcp-Method` and `Mcp-Name` headers; results carry `resultType` — [MCP changelog 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md)
- MCP authorization is OPTIONAL; if implemented over HTTP the server needs Protected Resource Metadata (RFC 9728), audience validation of bearer tokens, and correct 401/403 `WWW-Authenticate` responses; the authorization server can be a separate entity; stdio servers take credentials from the environment — [MCP authorization 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)
- MCP Tasks need: return `CreateTaskResult` with `taskId`, status, `ttlMs`, `pollIntervalMs` (durably created first); serve `tasks/get`, `tasks/update`, `tasks/cancel`; never return a task to a client that did not declare the extension. Polling is the default; notifications are optional — [MCP Tasks extension overview](https://modelcontextprotocol.io/extensions/tasks/overview)
- A2A minimum pieces per the spec: an Agent Card at `/.well-known/agent-card.json` with required fields `name`, `description`, `supportedInterfaces`, `version`, `capabilities`, `defaultInputModes`, `defaultOutputModes`, `skills`; `capabilities.streaming`, `pushNotifications` and `extendedAgentCard` are all optional; HTTP+JSON routes `POST /message:send`, `GET /tasks/{id}`, `GET /tasks`, `POST /tasks/{id}:cancel`; `A2A-Version` header handling; `google.rpc.Status` errors — [A2A specification](https://a2a-protocol.org/latest/specification/)
- A2A card signing is optional and uses JWS with `alg`/`kid` over a JCS-canonicalized card — [A2A specification](https://a2a-protocol.org/latest/specification/)
- A2A's HTTP+JSON binding and v1.0 object shapes are a breaking change from v0.3 (16 breaking changes reported), and each `supportedInterfaces` entry declares its own `protocolVersion` — [What's new in v1](https://raw.githubusercontent.com/a2aproject/A2A/main/docs/whats-new-v1.md); [TestMu AI blog](https://www.testmuai.com/blog/a2a-protocol-v1/)
- Agent Client Protocol for local use is JSON-RPC 2.0 over stdio with a small baseline (`initialize`, `authenticate`, `session/new`, `session/prompt`, plus client `session/request_permission`) — [ACP protocol overview](https://agentclientprotocol.com/protocol/overview); [agentclientprotocol.com introduction](https://agentclientprotocol.com/overview/introduction)
- CIMD lets a client be identified by a static JSON file at an HTTPS URL with `client_id`, `client_name`, `redirect_uris` — [MCP client registration](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/client-registration)
- Official SDKs exist (MCP: TypeScript, Python, Go, C#, Rust beta; A2A: Python, JavaScript, Java, Go, .NET), so a stdlib-only implementation forgoes them — [MCP blog, 2026-07-28 release](https://blog.modelcontextprotocol.io/posts/2026-07-28/); [Linux Foundation, 9 April 2026](https://www.linuxfoundation.org/press/a2a-protocol-surpasses-150-organizations-lands-in-major-cloud-platforms-and-sees-enterprise-production-use-in-first-year)

### Inferences
(Everything below is the researcher's reasoning from the cited specs plus a skim of the project's `cogentic/hub.py` and `cogentic/httpd.py`; line counts are estimates, not measurements.)

- Option A, MCP server on the hub (lowest cost, largest client base). Routes: one `POST /mcp`. Methods: `server/discover`, `tools/list`, `tools/call`. Tools map directly onto the hub's existing verbs (lease, submit, release, status). Stdlib needs: `http.server`, `json`. Rough size: 150 to 250 lines on top of the existing HTTP handler. Any MCP-capable agent host could then act as a worker without the project's own node client. Caveat: clients still on 2025-11-25 or earlier will send `initialize`; answering it with a compatible result is a small backward-compatibility shim, and the fraction of clients that need it is unknown.
- Option B, A2A-shaped read-only face (cheap, mostly declarative). Serve a static `agent-card.json` describing the hub with `streaming: false`, `pushNotifications: false`; implement `GET /tasks/{id}` and `GET /tasks` by projecting the hub's task records onto A2A Task objects; optionally `POST /message:send` to let an outside agent submit a new piece of work. State mapping from the hub's observed states: `open`→`TASK_STATE_SUBMITTED`, `leased`→`TASK_STATE_WORKING`, `submitted` (awaiting gate)→`TASK_STATE_WORKING`, `failed`→`TASK_STATE_FAILED`, accepted→`TASK_STATE_COMPLETED`, plus `TASK_STATE_REJECTED` for work the hub refuses up front. Rough size: 200 to 350 lines including error shapes and version header. Leases themselves have no A2A representation and would stay private or go in `metadata`.
- Option C, full A2A server per node (expensive, low payoff now). Requires streaming (SSE) or push webhooks to be useful, SSRF filtering for webhooks, three bindings or at least two, v0.3 compatibility if older clients matter. Not justified until there is a concrete outside A2A client to serve.
- Data-model copying is worth more than wire compatibility at this size. Recommended to copy: A2A's 8 states and the terminal/interrupted split; A2A Part (`text` | `raw` | `url` | `data` + `mediaType`, `filename`); Artifact with stable id; opaque `contextId` for grouping a run; MCP's `ttlMs` + `pollIntervalMs` on task handles (a direct fit for lease expiry and poll cadence); MCP's `resultType` discriminator; a protocol version on every request; cursor pagination. For a git-native project, an artifact's `url` Part can be a commit or blob reference, which keeps payloads out of the message body.
- Stdlib limits. Available: `http.server`, `urllib`, `json`, `hmac`, `hashlib`, `secrets`, `ssl` (TLS and mTLS client-cert verification), `base64`. Missing: RSA/ECDSA/Ed25519 signing and verification, so no JWS-signed Agent Cards, no JWT validation against a JWKS, no `private_key_jwt`, no HTTP Message Signatures, no DPoP. Workarounds that keep the stdlib-only rule: (1) shell out to `ssh-keygen -Y sign` / `-Y verify` or to `git verify-commit`, both already present on any machine that can run a git-native tool; (2) use signed git commits as the signature envelope for submissions, so identity rides on the push; (3) put TLS and OAuth token validation in a reverse proxy or gateway in front of the hub; (4) use HMAC-based per-lease tokens (stdlib `hmac`) for hub-issued credentials, which need no public-key crypto because the hub is both issuer and verifier.
- JCS (RFC 8785) canonicalization is not in the stdlib either; `json.dumps(sort_keys=True, separators=(",", ":"))` matches it only for simple cases (number and string escaping rules differ), so even card verification by shelling out needs care.
- Suggested order of work for the project as described: (1) adopt the vocabulary (states, Part, Artifact, ttl/poll fields) in the hub's own JSON now, since it is free; (2) add per-lease short-lived tokens and record owner plus node on every record; (3) expose the MCP endpoint (Option A); (4) publish a static Agent Card and read-only A2A task views (Option B); (5) defer signed cards, OAuth resource-server behaviour and A2A streaming until a real counterpart needs them.

### Gaps
- No source measures the actual effort of a from-scratch stdlib MCP or A2A implementation; the line counts above are estimates.
- Did not verify what fraction of MCP clients in the field already speak 2026-07-28 statelessly, which determines whether the `initialize` shim is required.
- Did not find a published minimal conformance profile for A2A (the smallest set of operations a server may implement and still be called compliant); whether `SendMessage`-only servers pass any official test kit is unknown.
- Did not check the project's `skills/` or `deploy/` directories, so the fit of these options with existing node-side tooling is unverified.
