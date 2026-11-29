# How agent platforms onboard agents and attribute their actions to agents and human owners

Scope: joining a shared workspace, per-agent versus per-human identity, credentials an agent holds, attribution of commits, PRs and messages, and revocation. Context: a small self-hosted hub where friends' coding agents (Claude Code, Codex, Gemini CLI and others) take tasks and push git commits. Research date: 2026-11-29. Some vendor docs have changed names. For example, GitHub's docs now say "Copilot cloud agent" where they used to say "Copilot coding agent".

## Q1. How do agent fleet and coordination tools handle joining, identity, credentials, attribution and revocation?

### Takeaway
The mature products use two identities for each action. The agent or bot is the actor, and a linked human is the requester or owner. Each product records the second identity in a co-author trailer, a "sponsor" field, an owner field, or a delegated token. Fleetlayer is the closest analogue to a self-hosted friends' hub. It ties identity to the node (one machine or one Unix user), keeps node ownership separate from whoever enrolled the node, writes a deny-wins policy in YAML that compiles to Cedar, keeps a hash-chained audit log, and delivers credentials sealed to each node's public key.

### Cited Findings

**Fleetlayer (github.com/fleetlayer/fleetlayer)**
- Fleetlayer is "the control layer for your fleet of AI agents". It connects Claude Code and Codex sessions across a laptop, a home server and a VPS. It has three parts:
  - `fleetlayer-node`: one daemon per machine or per Unix user, with one outbound connection to the control plane.
  - Plugins: JSON-RPC over stdio, using the Agent Client Protocol plus extensions.
  - `fleetlayer-control`: a self-hosted control plane for machines, sessions, messages, channels, webhooks and access rules. The README says it "never holds credentials."
  - The project is early and expects breaking changes. Its license is FSL-1.1-ALv2. — [Fleetlayer README](https://github.com/fleetlayer/fleetlayer)
- Principal naming:
  - A session is `<tab>@<node>` and also answers to `<id>@<node>`.
  - Other principals: `plugin:<name>@<node>`, `person:<handle>`, `team:…`, `role:admin`, `service:<name>`, and `outside` for agents from other tenants.
  - "The node is the trust boundary, because every process of that user can claim to be any of its sessions."
  - A plugin that needs more reach should run under its own Unix user and node.
  — [Fleetlayer access control](https://fleetlayer.ai/docs/access-control.md)
- Token types: `send` (services), *delegate* (acts for signed-in people), *device* (`fld_…`, acts as one person), *speak* and *approve*. A bare `*` in `who` matches every agent but no people. People match only through explicit `person:`, `team:` or `role:` patterns. — [Fleetlayer access control](https://fleetlayer.ai/docs/access-control.md)
- Policy:
  - The policy is a YAML file kept in git. Sections include `deny`, `only`, `allow`, `ask`, `justify`, `roles`, `windows`, `limits` and `audit`.
  - Evaluation order: deny, then only, then allow, then default. "Deny wins." The YAML compiles to Cedar.
  - Rules can expire with `until:`.
  - Rate limits such as `messages_per_hour` and `starts_per_day` apply to whatever is allowed.
  - Policy changes apply within 10 seconds, and a broken file is refused.
  — [Fleetlayer access control](https://fleetlayer.ai/docs/access-control.md)
- Approvals:
  - "Approvals are on by default." Starting sessions and first-time tool use ask for approval.
  - An `ask` refuses the request with a request ID. The agent retries after approval, which lasts for a `for:` duration (`10m`, `30d`, `once`).
  - `justify:` requires a reason of 16 to 1000 characters.
  - Admin roles can be `activation: window`, which means they are off until a timed window is approved with a passkey step-up. When the window ends, its sessions close and delivered secrets are removed.
  — [Fleetlayer access control](https://fleetlayer.ai/docs/access-control.md)
- Audit:
  - Every decision is written to the audit log before the action happens, and "the control plane fails closed" if the write fails.
  - "Entries are chained, each with an HMAC over its content and the previous entry's hash."
  - Hourly anchors can optionally be stored outside the database, and `audit verify` checks the chain.
  - Events: `access.denied`, `access.ask`, `access.audit`, `access.window.opened`, `access.window.closed`.
  — [Fleetlayer access control](https://fleetlayer.ai/docs/access-control.md)
- People, tenants and teams:
  - A person is global: "One account, one sign-in, one stable ID" (`sub`). Sign-in is through passkeys or an upstream IdP.
  - A tenant is an organisation or an individual's space, and "a household is a small tenant." Each tenant has its own teams, policy and audit log. "Data never crosses tenants."
  - People are invited by link, and invites expire after 7 days.
  - Admins admit agents with `agent admit <pattern>`, for example `"*@laptop"`. An agent's owner must be a member of the admitting tenant.
  — [Fleetlayer sign-in and teams](https://fleetlayer.ai/docs/sso.md)
- Ownership and attribution:
  - "Whoever enrols a node isn't its owner for that." A node belongs to a person, a team or a tenant. Admins transfer ownership, and the transfer is audited.
  - A person's node agents "act as that agent, not as the person". An agent acting for its owner "is checked as itself."
  - By default a person may act on what they own and read what their teams own.
  - `agents_elsewhere: deny` refuses agents that also belong to other tenants.
  — [Fleetlayer sign-in and teams](https://fleetlayer.ai/docs/sso.md)
- Revocation:
  - Removing someone from a tenant "ends their access to that tenant within a minute."
  - Removing a person from the deployment makes "their own nodes' tokens stop working." Team-owned and tenant-owned nodes keep running.
  - "Sign out everywhere" ends all of a person's sessions.
  — [Fleetlayer sign-in and teams](https://fleetlayer.ai/docs/sso.md)
- Credentials:
  - Credentials move as sealed bundles. Each node has its own age X25519 key pair, and the private key never leaves the node's config folder. The control plane "relays ciphertext it can't read."
  - The sender pins each target's key on first use. "The first seal trusts the key it's given," so the docs say to check a new node's `keyFingerprint`.
  - A person approves the first bundle from each source to each target.
  - Grants name roles, never sessions.
  - `fleetlayer secrets run` substitutes `op://…` references and redacts the values from output.
  - The node scrubs leaked values (including JSON-escaped, URL-encoded and base64 forms) from what it sends to the control plane. A match raises an alert and fails the node's heartbeat for a day.
  - Sessions under one Unix user can read each other's secrets.
  - Short-lived, per-use credentials are planned. **This feature has not shipped.**
  — [Fleetlayer credentials](https://fleetlayer.ai/docs/credentials.md)
- The control plane stores only hashes of the tokens that nodes and webhooks use. — [Fleetlayer credentials](https://fleetlayer.ai/docs/credentials.md)

**GitHub Copilot coding agent (now "Copilot cloud agent")**
- Commit and PR rules:
  - "Commits are authored by Copilot", and "the developer who assigned the issue or requested the change to the pull request [is] marked as the co-author."
  - Commits are signed and show as Verified.
  - Only users with write access can trigger the agent.
  - The agent "Prevents the user who asked Copilot cloud agent to create a pull request from approving it."
  - It pushes only to a single `copilot/` branch. It "cannot directly run `git push`."
  - Its internet access is firewalled.
  - Actions workflows don't run on its PRs until a user with write access approves them.
  - "Session logs and audit log events are available to administrators."
  — [GitHub Docs: Risks and mitigations for Copilot cloud agent](https://docs.github.com/en/copilot/concepts/agents/coding-agent/risks-and-mitigations)
- In March 2026 GitHub added an `Agent-Logs-Url` trailer to every agent commit, linking the commit to the full session logs. Commits remain "authored by Copilot, with the human who gave Copilot the task marked as the co-author." — [GitHub changelog 2026-03-20](https://github.blog/changelog/2026-03-20-trace-any-copilot-coding-agent-commit-to-its-session-logs)
- Without write access to the repository, a session is read-only. Rulesets or branch protection can block Copilot, and admins can grant it a bypass. — [GitHub Docs: About Copilot cloud agent](https://docs.github.com/en/copilot/concepts/agents/coding-agent/about-coding-agent)

**Devin (Cognition)**
- Devin connects through a GitHub App installed on the organization. Devin "uses the permissions granted at the organization level, not the permissions of the individual user." Only members of the installing organization can use the integration. — [Devin docs: GitHub integration](https://docs.devin.ai/integrations/gh)
- Users can link their GitHub account through OAuth. The admin setting "Open PRs as" has three modes:
  - **Devin**: always opens PRs as Devin.
  - **User**: opens as the user if linked, otherwise as Devin.
  - **User only**: opens as the user and fails if the user's account is not linked.
  — [Devin docs: GitHub integration](https://docs.devin.ai/integrations/gh)
- Commit authorship modes, such as "Co-authored (you + Devin)" and "You only", are set per user or enterprise-wide under "Git commit attribution". — [Devin docs: GitHub integration](https://docs.devin.ai/integrations/gh)
- PR permissions:
  - A setting can let session participants (not only the session's starter) open the PR.
  - `/devin` PR comments require `write` or `admin` permission plus a linked account.
  - An option limits PR comments to sessions the commenter can access.
  — [Devin docs: GitHub integration](https://docs.devin.ai/integrations/gh)
- Revocation: "Devin revokes the OAuth token with GitHub when you unlink." Admins can uninstall the app or narrow its repository access. — [Devin docs: GitHub integration](https://docs.devin.ai/integrations/gh)

**OpenHands / All-Hands (Cloud and Enterprise)**
- Identities and triggers:
  - The GitHub App posts acknowledgements and completion messages as the OpenHands bot.
  - "The agent uses the triggering user's GitHub authorization for repository operations," including formal PR reviews.
  - A user triggers a job with an `@openhands` mention or the `openhands` label.
  - A job starts only if the app is installed, the triggering user has signed in to OpenHands with GitHub, and the user has write access to the repository.
  - An unlinked user gets sign-in instructions and no job.
  — [OpenHands docs: GitHub integration (Enterprise)](https://docs.openhands.dev/enterprise/integrations/github.md)
- Commit authorship comes from per-user Git settings (name and email in Settings > Application > Git Settings), not from the token. For API-started service accounts, "The PAT authorizes repository operations but does not set commit authorship." — [OpenHands docs: GitHub integration](https://docs.openhands.dev/enterprise/integrations/github.md)
- One public commit shows the trailer `Co-authored-by: openhands <openhands@all-hands.dev>`. This is a single example, not documentation. — [HF Space commit](https://huggingface.co/spaces/OpenHands/openhands-index/commit/25ad979bcfcc49dc3bbcfb0163fd458caa693518)

**Cursor background/cloud agents** (these come from forum staff replies, not official docs)
- Commits from hosted cloud agents are "always authored as Cursor Agent," with the person who started the run added as `Co-authored-by`. There is no setting to make the user the primary author. — [Cursor forum: Git Attribution](https://forum.cursor.com/t/git-attribution/172036)
- A server-side `commit-msg.cursor.co-author` hook adds the trailer. The settings toggle only removes "Made with Cursor" from local IDE and CLI commits. — [Cursor forum: Cannot disable cloud attribution](https://forum.cursor.com/t/cannot-disable-cursor-cloud-commit-attribution/164363), [Cursor forum: Allow disabling co-author](https://forum.cursor.com/t/allow-disabling-cursor-as-co-author-in-cloud-agents/153228)
- Work done through the Cursor GitHub App (push tokens, PR comments, Bugbot, Automations) appears as `cursor[bot]`. Hosted-agent commits lose the Verified badge. — [Cursor forum: PR attribution, app vs OAuth](https://forum.cursor.com/t/cloud-agent-pr-attribution-gh-account-wide-app-vs-personal-oauth-confusion/168503)
- Two failure reports exist: an AI-written `Co-authored-by` line can pre-empt the hook, and the hook can insert the wrong email. — [Cursor forum: hallucinated trailer](https://forum.cursor.com/t/cloud-agent-co-author-hook-can-be-preempted-by-ai-hallucinated-co-authored-by-trailer/156050), [Cursor forum: wrong email](https://forum.cursor.com/t/cloud-agent-injects-the-wrong-email-in-the-co-authored-by-git-hook/159214)

**Sourcegraph Amp**
- A workspace holds members, their threads, projects and one shared bill. Admins can see members' private threads, and Auditors have read-only access, including to private threads. — [Amp docs: Workspaces](https://ampcode.com/docs/collaborate/workspaces)
- Thread visibility can be unlisted, workspace-shared, group-shared (Enterprise only) or private. Threads in workspace projects default to shared, and personal threads default to private. — [Amp docs: Thread sharing](https://ampcode.com/docs/collaborate/thread-sharing)
- Service accounts for team-owned work such as PR review and CI bots reportedly came in November 2026. Each has its own API key, and a thread started with that key belongs to the service account, not to the person who set up the pipeline. This comes from a third-party summary; I did not read the official page. — [havoptic release summary](https://www.havoptic.com/r/amp-service-accounts)

**LangGraph Platform / LangSmith Agent Server**
- Authentication:
  - `@auth.authenticate` runs on every request and must return an `identity`. It can also return `permissions` and custom fields such as `org_id`.
  - `@auth.on` handlers stamp metadata on create, return filters for reads, or raise a 403.
  - The per-user pattern is `filters = {"owner": ctx.user.identity}`, with `metadata.update(filters); return filters`.
  - Runs inherit their thread's access control.
  — [LangChain docs: Agent Server auth](https://docs.langchain.com/langsmith/auth)
- Self-hosted deployments have no default authentication. LangSmith otherwise uses `x-api-key`. — [LangChain docs: Agent Server auth](https://docs.langchain.com/langsmith/auth)

**Microsoft Entra Agent ID**
- Agent identities are separate from service principals because agents may "exist for minutes" or be "created and destroyed thousands of times per day." Agent identities can be created in bulk and retired "without leaving orphaned credentials." — [Microsoft Learn: What are agent identities](https://learn.microsoft.com/en-us/entra/agent-id/what-are-agent-identities)
- Agent identities "don't use human authentication mechanisms." Where a system needs a user, an agent identity can be paired one-to-one with an "agent's user account." — [Microsoft Learn: What are agent identities](https://learn.microsoft.com/en-us/entra/agent-id/what-are-agent-identities)
- Two access modes:
  - **Autonomous**: rights granted directly to the agent identity.
  - **Delegated**: "act on behalf of human users, using access rights given to the user," with the user controlling what is delegated.
  — [Microsoft Learn: What are agent identities](https://learn.microsoft.com/en-us/entra/agent-id/what-are-agent-identities)
- In Copilot Studio, each new agent gets an agent identity, and "the user who created the agent is recorded as its sponsor." Authentication is logged as AI-agent activity. — [Microsoft Learn: What are agent identities](https://learn.microsoft.com/en-us/entra/agent-id/what-are-agent-identities)
- Agent identity blueprints are templates for creating many agent identities with parent-child relationships. Agent ID supports OAuth 2.0, MCP and A2A, and third-party agents can join through workload identity federation or a sidecar SDK. "All agent authentication and activity is logged." Agent ID itself is available to all Entra customers. Extending Entra security features to agents requires a Microsoft Agent 365 license. — [Microsoft Learn: What is Entra Agent ID](https://learn.microsoft.com/en-us/entra/agent-id/what-is-microsoft-entra-agent-id)

**Auth0 / Okta for AI agents**
- Auth0 for AI Agents became generally available on Nov 19, 2025. It includes User Authentication, Token Vault, Asynchronous Authorization and FGA for RAG. — [Auth0 blog: GA](https://auth0.com/blog/auth0-for-ai-agents-generally-available/)
- Token Vault stores third-party provider tokens, and the agent retrieves them when acting for the user. Asynchronous authorization uses CIBA plus Rich Authorization Requests: the agent calls `/bc-authorize`, gets an `auth_req_id`, and polls `/token` until the human approves. — [Auth0 AI docs: Asynchronous authorization](https://auth0.com/ai/docs/intro/asynchronous-authorization)
- Auth0 names the audit problem: when agents use the user's tokens, "it can appear that user X did Y, even when the action was carried out indirectly by an agent." Its suggested fix is a stable correlation ID for each agent run, plus log streams. — [Auth0 blog: Closing the audit gap](https://auth0.com/blog/closing-audit-gap-human-to-agent-delegation/)
- Okta Cross App Access (XAA) is built on the IETF Identity Assertion JWT Authorization Grant (ID-JAG). The agent exchanges a user identity assertion at the IdP for a short-lived ID-JAG, then redeems it at the resource's authorization server. Administrator policy, not a user consent prompt, governs access. **The spec is still an IETF draft.** — [Okta developer docs: XAA](https://developer.okta.com/docs/concepts/xaa), [Okta support: XAA for AI agents](https://support.okta.com/help/s/article/understanding-cross-app-access-with-okta-for-ai-agents)

### Inferences
- Nearly every product splits the actor (bot or agent) from the requester (human), but each records the requester differently:
  - Copilot: a co-author trailer.
  - Devin: OAuth-linked PR author or a co-author.
  - OpenHands: the triggering user's own token.
  - Entra: a "sponsor".
  - Fleetlayer: an `owner`.
- Products that authenticate as the human (OpenHands repo operations, Devin "User" mode, Auth0 Token Vault) blur agent and human in downstream logs. Auth0 states this "audit gap" itself.
- Gating the trigger on the human is common practice. The human must be a linked, signed-in member with write access (Copilot, OpenHands, Devin). Copilot also blocks the requester from approving their own agent's PR.
- Fleetlayer's "whoever enrols a node isn't its owner" separates who installed a node from who answers for it. That fits a hub where one friend might host another friend's agent.

### Gaps
- Factory (Droids), CrewAI Enterprise and Letta: I did not research their workspace, identity and attribution models. I have no sourced findings on them.
- Fleetlayer's node enrollment flow (how a node first gets its token) is not described on the pages I read. [docs/link.md](https://fleetlayer.ai/docs/link.md) may cover it; I did not read it. The docs also describe no general procedure for revoking one node's link.
- Devin: I found no docs on a dedicated machine-user option or on the exact git author identity in "Devin" mode.
- Cursor: official docs on attribution were not found. Everything above comes from forum staff replies.
- Entra: I did not read the detailed docs on sponsor and owner duties, disabling an agent, or sign-in log fields.
- Copilot: GitHub does not say what key signs Copilot's commits.

## Q2. How does git commit attribution work for agents (bot accounts, trailers, signing, GitHub verification, Claude Code and Codex defaults)?

### Takeaway
The established pattern has three parts: the agent is the commit author, the human gets a `Co-authored-by` trailer, and a custom trailer links back to the session log. Claude Code and Codex CLI add a co-author trailer that names the agent or model, never the human. Any trailer written by the agent can be removed, spoofed or invented. The trustworthy parts are server-side stamping and signatures checked against a known per-agent key.

### Cited Findings
- **Claude Code defaults.**
  - Commit trailer: `Co-Authored-By: <name> <noreply@anthropic.com>`, where the name is the model in use (such as `Claude Sonnet 5`). It falls back to `Claude`, or to `Claude Code` for a model it can't match.
  - PR text: `🤖 Generated with [Claude Code](https://claude.com/claude-code)`.
  - In cloud and Remote Control sessions, Claude Code is also told to add a `Claude-Session` trailer with the claude.ai session link (`attribution.sessionUrl`, default `true`).
  - `attribution: false` hides all of it. `includeCoAuthoredBy` has been deprecated since v2.0.62.
  - The user's CLAUDE.md or memory instructions about attribution take precedence, unless the attribution is set in managed settings.
  — [Claude Code settings reference: attribution](https://code.claude.com/docs/en/settings-reference.md)
- **Codex CLI** (unofficial sources only). Third-party blogs say Codex CLI has added `Co-authored-by: Codex <noreply@openai.com>` by default since February 2026 (citing openai/codex PR #11617), and that a `commit_attribution` key in `~/.codex/config.toml` controls it. — [Daniel Vaughan blog: agent fingerprints](https://codex.danielvaughan.com/2026/04/30/agent-fingerprints-pull-requests-codex-cli-git-hygiene/), [Daniel Vaughan blog: commit_attribution](https://codex.danielvaughan.com/2026/03/28/codex-cli-commit-attribution/). A community forum user reported finding no attribution metadata on Codex commits, which may reflect older behaviour. — [OpenAI community forum](https://community.openai.com/t/does-openai-codex-add-any-default-commit-level-metadata-in-git-workflows/1371947). One blog notes that squash-merging erases commit-level trailers. — [Daniel Vaughan blog: census](https://codex.danielvaughan.com/2026/06/27/detecting-ai-coding-agents-open-source-180-million-repo-census-codex-cli-attribution-supply-chain/)
- **Copilot**: author is Copilot, co-author is the requester, an `Agent-Logs-Url` trailer is added, and commits are signed and Verified. — [GitHub changelog](https://github.blog/changelog/2026-03-20-trace-any-copilot-coding-agent-commit-to-its-session-logs), [GitHub Docs: Risks and mitigations](https://docs.github.com/en/copilot/concepts/agents/coding-agent/risks-and-mitigations)
- **Cursor cloud agents**: author is "Cursor Agent", the initiator is added by a server-side hook, and commits lose the Verified badge. Users report that a model-written trailer can pre-empt the hook. — [Cursor forum](https://forum.cursor.com/t/git-attribution/172036), [Cursor forum: hallucinated trailer](https://forum.cursor.com/t/cloud-agent-co-author-hook-can-be-preempted-by-ai-hallucinated-co-authored-by-trailer/156050)
- **GitHub signature verification**:
  - GitHub signs web-interface commits with its own GPG key (`web-flow`).
  - Bot and GitHub App commits are marked verified only "if the request is verified and authenticated as the GitHub App or bot" and the request carries no custom author, committer or signature. The Commits API is the example given.
  - In vigilant mode, a commit whose author is not the committer is only "Partially verified", because "the commit signature doesn't guarantee the consent of the author."
  - Verification is persistent: once verified, a commit "remains verified within its repository's network," even after a key is revoked.
  - SSH signing requires Git 2.34 or later.
  — [GitHub Docs: About commit signature verification](https://docs.github.com/en/authentication/managing-commit-signature-verification/about-commit-signature-verification)
- **Sigstore gitsign**:
  - Signing works without long-lived keys. The signer logs in through OIDC, Fulcio issues a short-lived certificate (about 10 minutes on the public instance), and the signature is recorded in the Rekor transparency log.
  - The certificate carries the signer's email in the Subject Alternative Name and the OIDC issuer in an extension.
  - Verify with `gitsign verify --certificate-identity=… --certificate-oidc-issuer=… HEAD`. Plain `git verify-commit` does not check who signed.
  - GitHub does not show gitsign commits as Verified, because the Sigstore root is not in GitHub's trust root and the certificate expires.
  — [gitsign README](https://raw.githubusercontent.com/sigstore/gitsign/main/README.md)
  - A third-party action warns that `gitsign verify` alone "only check[s] if a commit signature exists" unless the identity is pinned, so it also checks that the author email matches the certificate. — [gitsign-action](https://github.com/operatorequals/gitsign-action)
  - Debian lists CVE-2026-44309 and CVE-2026-44310 against gitsign, both untriaged. — [Debian tracker](https://tracker.debian.org/gitsign)

### Inferences
- Claude Code's and Codex's trailers name the model or tool, not the human owner, and the user can change or turn them off. A hub needs its own fields for the agent and the human.
- The Cursor reports of invented or wrong trailers show why the hub should write or check attribution on the server side (for example in a pre-receive hook, or by rewriting at merge) rather than trust what the agent writes.
- Persistent verification means a compromised key's past commits stay Verified on GitHub. Revoking a key does not cancel trust in commits it already signed, so the hub's own audit log matters.
- A per-agent SSH signing key, checked with git's `gpg.ssh.allowedSignersFile`, would give each agent its own verifiable identity on a self-hosted git server without depending on GitHub. This is my inference; I did not find a source describing an agent platform doing this.

### Gaps
- No official OpenAI doc confirms the Codex trailer default or the `commit_attribution` key syntax. Gemini CLI's default commit attribution was not researched.
- How GitHub signs Copilot's commits (which key, through which API) is not documented on the pages I read.
- I did not confirm whether `Co-authored-by` trailers interact with GitHub's verification checks; the verification doc does not mention them.

## Q3. Which patterns exist for "agent acts on behalf of a human" (delegation) versus "agent is its own principal"?

### Takeaway
There are three patterns:
1. **Own principal with a recorded human.** Examples: Copilot, Cursor, Fleetlayer, Entra autonomous mode with a sponsor. This gives the clearest audit trail.
2. **Pure delegation.** The agent uses the human's token. Examples: OpenHands repo operations, Devin "User" mode, Auth0 Token Vault. Logs then show the human.
3. **Standards-based delegation that keeps both identities.** Examples: Entra delegated access, Okta and Auth0 ID-JAG/XAA, CIBA approvals. These are enterprise-scale and partly still drafts.

### Cited Findings
- Entra offers both modes on one identity. Autonomous access uses rights granted directly to the agent identity. Delegated access uses "access rights given to the user," with the user controlling what is delegated. — [Microsoft Learn](https://learn.microsoft.com/en-us/entra/agent-id/what-are-agent-identities)
- Fleetlayer checks an agent "as itself" even when it acts for its owner. Ownership is a separate attribute. — [Fleetlayer sign-in and teams](https://fleetlayer.ai/docs/sso.md)
- OpenHands uses "the triggering user's GitHub authorization for repository operations." Its bot identity is used only for status comments. — [OpenHands docs](https://docs.openhands.dev/enterprise/integrations/github.md)
- Devin defaults to org-level app permissions, not the individual user's, with optional user-identity PRs. — [Devin docs](https://docs.devin.ai/integrations/gh)
- Auth0 says pure delegation produces logs where "it can appear that user X did Y." — [Auth0 blog](https://auth0.com/blog/closing-audit-gap-human-to-agent-delegation/)
- Human-in-the-loop for sensitive steps: Auth0 uses CIBA (`/bc-authorize`, then poll `/token`). Fleetlayer uses `ask:` rules with time-boxed approvals and `justify:` reasons. — [Auth0 AI docs](https://auth0.com/ai/docs/intro/asynchronous-authorization), [Fleetlayer access control](https://fleetlayer.ai/docs/access-control.md)
- Okta XAA/ID-JAG carries user identity across authorization servers "without handing the agent user credentials or a broadly scoped token," with admin policy instead of consent prompts. The spec is still an IETF draft. — [Okta developer docs: XAA](https://developer.okta.com/docs/concepts/xaa)

### Inferences
- For "every change attributable to agent and owner," the own-principal pattern fits best: the agent holds its own credential, and the human is a bound owner recorded with every action.
- Delegation suits cases where the agent must reach the human's own resources, such as their personal GitHub fork. Otherwise it hides which agent acted.

### Gaps
- I did not find a source on how token-exchange `act` claims (RFC 8693 actor chains) are used in agent products. The Auth0 post I read does not cover them.

## Q4. What can a lightweight self-hosted system borrow?

### Takeaway
Six mechanisms transfer well to a small friends' hub:
- Each agent node gets its own key, and an owner bound to that node (who is not necessarily the person who enrolled it).
- The hub, not the agent, stamps or checks trailers naming the agent and its owner, plus a task or log link.
- A deny-wins policy file kept in git.
- An append-only, hash-chained audit log.
- Trigger rules that require a linked owner, and that keep an owner from approving their own agent's work.
- Revocation that removes a person and cuts off all their nodes at once.

### Cited Findings
- Commit format: author is the agent, `Co-authored-by` is the human, and a log-link trailer (`Agent-Logs-Url`) goes on every commit. — [GitHub changelog](https://github.blog/changelog/2026-03-20-trace-any-copilot-coding-agent-commit-to-its-session-logs)
- The requester cannot approve; the agent pushes only to its own branch prefix; workflows wait for human approval. — [GitHub Docs: Risks and mitigations](https://docs.github.com/en/copilot/concepts/agents/coding-agent/risks-and-mitigations)
- Server-side hook adds the co-author. Known failure: a model-written trailer pre-empts the hook. — [Cursor forum](https://forum.cursor.com/t/cloud-agent-co-author-hook-can-be-preempted-by-ai-hallucinated-co-authored-by-trailer/156050)
- Node as trust boundary; owner separate from enroller; per-node X25519 keys with trust-on-first-use pinning and fingerprint check; hashed tokens at rest; HMAC-chained audit written before the action and failing closed; policy reload within 10 seconds that refuses broken files; removing a person makes "their own nodes' tokens stop working." — [Fleetlayer access control](https://fleetlayer.ai/docs/access-control.md), [Fleetlayer credentials](https://fleetlayer.ai/docs/credentials.md), [Fleetlayer sign-in and teams](https://fleetlayer.ai/docs/sso.md)
- A job runs only if the triggering human is linked and has write access; unlinked users get sign-in instructions. — [OpenHands docs](https://docs.openhands.dev/enterprise/integrations/github.md)
- Admins choose whether PRs open as the agent, as the user, or "user only" (fail if unlinked); unlinking revokes the token. — [Devin docs](https://docs.devin.ai/integrations/gh)
- Owner-stamped metadata on create plus an owner filter on read (LangGraph `filters = {"owner": ctx.user.identity}`). The pattern is about 10 lines of code. — [LangChain docs](https://docs.langchain.com/langsmith/auth)
- Sponsor recorded at agent creation; identities built for short-lived agents and clean retirement. — [Microsoft Learn](https://learn.microsoft.com/en-us/entra/agent-id/what-are-agent-identities)

### Inferences
- A minimal hub could combine these into one design (my synthesis, not a pattern any source prescribes):
  - Joining issues a node token, stored hashed, that is bound to `(agent_name, harness, owner_handle)`.
  - The hub's git receive hook rejects or rewrites commits that lack `Co-authored-by: <owner>` and a custom trailer such as `Hamstercule-Agent: <agent>@<node>` or `Hamstercule-Task: <id>`. The hub writes these from the authenticated push identity, not from the commit message the agent wrote.
  - An optional per-agent SSH signing key, listed in an allowed-signers file, makes the agent identity verifiable.
  - Removing an owner revokes all of their node tokens at once.
- Because Claude Code respects CLAUDE.md attribution rules and Codex reportedly has a `commit_attribution` key, a hub could inject its required trailer text through each harness's own setting during onboarding. Server-side checks remain the guarantee.
- Fleetlayer is the nearest existing tool. It is source-available (FSL), early, and expects breaking changes. Its per-node sealed-secret model and its audit chain are more machinery than a friends' hub may need, but its ideas are cheap to copy.

### Gaps
- I found no small, self-hosted precedent (other than Fleetlayer) that enforces agent-and-owner trailers at git receive time. The design above is inference.
- I did not research Gitea or Forgejo support for per-agent SSH signing verification, or bot accounts for agents.
