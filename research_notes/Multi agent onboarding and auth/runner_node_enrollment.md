# How worker processes enroll with a central coordinator (CI runners, cluster nodes, workloads)

Scope: enrollment/bootstrap secrets, the credential a worker holds afterwards, shared vs per-worker secrets, attribution to the registering human/org, rotation/revocation, and incidents. Researched 2026-11-29 against current docs. Mechanisms that are deprecated are flagged.

## GitHub Actions self-hosted runners: registration tokens, JIT config, runner groups, attribution

### Takeaway
GitHub uses a short-lived (1 hour) registration token minted by an admin through the API, or a one-shot JIT config that pre-binds the runner to a name, group and labels and lets it run at most one job. The token is not per-runner: any number of runners can register with it until it expires, and GitHub offers no way to invalidate it early. Most real attacks go through whoever can mint tokens or push workflows, not through brute-forcing the token.

### Cited Findings
- Registration token endpoints: `POST /orgs/{org}/actions/runners/registration-token` and `POST /repos/{owner}/{repo}/actions/runners/registration-token`. "The token expires after one hour." The response has `token` and `expires_at`. It is used as `./config.sh --token TOKEN`. A matching `remove-token` endpoint (also 1 hour) is used for `./config.sh remove --token TOKEN`. — [GitHub REST: self-hosted runners](https://docs.github.com/en/rest/actions/self-hosted-runners)
- Minting a token needs admin access to the org or repo (classic PAT/OAuth scope `admin:org` for orgs, `repo` for repos). So the human who mints the token is an admin, but the runner record does not keep that admin's identity in the API schema. The runner object has `id, runner_group_id, name, os, status, busy, labels, ephemeral, version`. — [GitHub REST: self-hosted runners](https://docs.github.com/en/rest/actions/self-hosted-runners)
- JIT config: `POST .../actions/runners/generate-jitconfig` takes `name`, `runner_group_id` and `labels` (all required, 1–100 labels) plus an optional `work_folder`. It returns a `runner` object and `encoded_jit_config`. The server creates the runner record before the machine ever starts. — [GitHub REST: self-hosted runners](https://docs.github.com/en/rest/actions/self-hosted-runners)
- JIT runners "perform at most one job before being automatically removed from the repository, organization, or enterprise." You start one with `./run.sh --jitconfig ${encoded_jit_config}`. GitHub warns that "Re-using hardware to host JIT runners can risk exposing information from the environment." — [GitHub: Secure use reference](https://docs.github.com/en/actions/reference/security/secure-use)
- Runner groups "create boundaries" so you can "restrict what organizations and repositories can access runner groups". "Organization owners can choose which repositories are allowed to create repository-level self-hosted runners." — [GitHub: Secure use reference](https://docs.github.com/en/actions/reference/security/secure-use)
- Threat model: self-hosted runners "can be persistently compromised by untrusted code in a workflow". On public repos "any user can open pull requests against the repository and compromise the environment". At org level "GitHub can schedule workflows from multiple repositories onto the same runner", and "there is no way to guarantee that a self-hosted runner only runs one job" (non-JIT). — [GitHub: Secure use reference](https://docs.github.com/en/actions/reference/security/secure-use)
- Revocation gap: the philips-labs Terraform AWS runner advisory says the temporary registration token can leak through logging and during ephemeral runner startup, and that "GitHub does not provide any option to invalidate these tokens". The mitigations it gives are hardening the AMI and limiting sudo. — [GHSA-c7m9-5vcx-35m6](https://github.com/philips-labs/terraform-aws-github-runner/security/advisories/GHSA-c7m9-5vcx-35m6) (via search summary)
- Incident pattern, label hijacking: Synacktiv used a leaked GitHub App private key to mint an installation token with `organization_self_hosted_runners` write permission. With it they created an org-wide registration token, registered their own runner with labels that matched existing runners, and so took over jobs. — [Synacktiv: Hijacking GitHub runners](https://synacktiv.com/publications/hijacking-github-runners-to-compromise-the-organization) (via search summary)
- Incident pattern, scope bug: CVE-2026-24059 describes a registration-token-minting endpoint that was classed as read-only, so a leaked `read:user`-scoped token could mint a registration token and register a malicious runner with access to repo secrets and source. — [INCIBE CVE-2026-24059](https://www.incibe.es/en/incibe-cert/early-warning/vulnerabilities/cve-2026-24059) (via search summary; affected product not verified)
- In the wild: Sysdig's analysis of the Shai-Hulud worm says it requested registration tokens through the API to turn self-hosted runners into persistent backdoors. — [Sysdig](https://www.sysdig.com/blog/how-threat-actors-are-using-self-hosted-github-actions-runners-as-backdoors) (via search summary)
- Praetorian red-team example: a leaked classic PAT with `repo` scope was enough to edit a workflow so it ran on a pooled self-hosted runner. A detached Docker container outlived the job, and setting `RUNNER_TRACKING_ID=0` meant "the GitHub Actions runner will not attempt to clean up any child process". Their advice: do not share runners across repos of different sensitivity, recycle runners, allow-list egress, and log `org_credential_authorization.grant`. — [Praetorian: Self-hosted GitHub runners are backdoors](https://www.praetorian.com/blog/self-hosted-github-runners-are-backdoors/)
- Elastic ships a detection rule called "Remote GitHub Actions Runner Registration", which shows that rogue runner registration is a recognized attacker technique. — [Elastic prebuilt rule](https://www.elastic.co/docs/reference/security/prebuilt-rules/rules/cross-platform/execution_register_github_actions_runner)

### Inferences
- Attribution in GitHub follows the job, not the machine. A job is attributed to the workflow, repo and actor that triggered it. The runner is just an anonymous member of a group, identified by labels. Labels are claims the runner makes about itself, and that is why label hijacking works: any registrant can claim `ubuntu-latest` or `gpu`.
- JIT is the closest match to a "per-worker one-time token". The server pre-creates the identity (name, group, labels), the secret can be used for only one job, and the record removes itself afterwards. A hub could copy this: the server creates the worker record, the labels are set server-side, and the worker cannot choose them.

### Gaps
- I found no official doc for the long-lived credential a non-JIT runner stores after `config.sh`. My understanding is that it writes `.runner`, `.credentials` and `.credentials_rsaparams` (an RSA keypair used to obtain short-lived OAuth tokens), but my search did not turn up a citable source. Check against the `actions/runner` source.
- I did not verify the documented auto-removal of stale runners (my recollection: 14 days offline for persistent runners, 1 day for ephemeral ones).
- The REST page gives no TTL for an unused `encoded_jit_config`.
- I did not fetch John Stawinski's PyTorch self-hosted runner write-up, so it is not cited here.

## GitLab runners: from shared registration tokens to runner authentication tokens (glrt-)

### Takeaway
GitLab replaced the project/group/instance-wide registration token, which anyone holding it could use to create runners, with a flow where a signed-in user creates the runner record in the UI or API first and receives a `glrt-` authentication token tied to that record. Runner managers on each host get a `system_id`, the token can rotate automatically, and the runner is attributed to whoever created it. GitLab's public pages frame the change as preserving "ownership records" more than as a security fix.

### Cited Findings
- New flow: create the runner in the UI or with `POST /user/runners`. You receive a token "with the `glrt-` prefix" and pass it to `gitlab-runner register --token`. Tags, locked status and access level are set when the runner is created on the server, not in the command. — [GitLab: Migrating to the new runner registration workflow](https://docs.gitlab.com/ci/runners/new_creation_workflow/)
- Each runner manager gets a unique system ID when its process starts. One authentication token can be reused across hosts: "Runner managers registered in multiple hosts appear under the same runner in the GitLab UI." — [GitLab: new_creation_workflow](https://docs.gitlab.com/ci/runners/new_creation_workflow/)
- Status: "the legacy runner registration workflow can be disabled by instance administrators or group owners" (17.0). The legacy path then returns `410 Gone - runner registration disallowed`. A top-level group owner (GitLab.com) or an admin (Self-Managed) can re-enable it. Existing runners keep working. — [GitLab: new_creation_workflow](https://docs.gitlab.com/ci/runners/new_creation_workflow/)
- Deprecation milestones in the tracking issue: deprecated in Runner 15.6. 16.0 accepts auth tokens. In 17.0 the `enforce_create_runner_workflow` flag is on by default. The flag is "planned for removal in %18.0, together with support for registration tokens". The issue's metadata field says 17.0, which conflicts with the body. — [GitLab issue #380872](https://gitlab.com/gitlab-org/gitlab/-/issues/380872)
- Stated rationale: "preserving ownership records for runners, while minimizing the impact on users". The system ID lets the instance show which system ran a job. — [GitLab issue #380872](https://gitlab.com/gitlab-org/gitlab/-/issues/380872)
- Rotation: "To help prevent the token from being compromised, you can have the token rotate automatically at specified intervals." Runners request a new token before expiry, and "no running jobs should be affected". Admins set separate expirations for instance, group and project runners ("Leave a field empty for no expiration"). — [GitLab: Configure runners](https://docs.gitlab.com/ci/runners/configure_runners/)
- Revocation: for a possibly exposed token, delete the runner and create a new one. An exposed token could be used "to clone the runner". — [GitLab: Configure runners](https://docs.gitlab.com/ci/runners/configure_runners/)
- Known rotation bug: when several runner managers share one token, "only the first runner manager receives the new token". The others disconnect and must be updated by hand. The GitLab Operator also fails to update a token held in a referenced secret. — [GitLab: new_creation_workflow](https://docs.gitlab.com/ci/runners/new_creation_workflow/)
- GitLab's DAST and secret detection has a dedicated check, "Exposure of confidential secret or token GitLab runner registration token", which treats leaked registration tokens as a known exposure class. — [GitLab DAST check 798.143](https://docs.gitlab.com/user/application_security/dast/browser/checks/798.143/)

### Inferences
- The security gain comes from what the new model removes. Under the old model, a single shared secret, often pasted into Helm values, Terraform and wikis, let anyone create new runners, and those runners picked their own tags. Under the new model the server creates the runner first, the creator is recorded, server-side settings (tags, locked, protected) cannot be overridden by the registrant, and the token can be rotated or deleted per runner.
- The `system_id` scheme shows a subtlety: GitLab separates the logical runner (owned, configured and attributed) from the physical machines using its token. Sharing one token across machines brings back some shared-secret risk, and the rotation bug shows the extra work it causes.

### Gaps
- GitLab's architecture blueprint ("Next GitLab Runner Token Architecture", handbook.gitlab.com) would not render through my fetch tool, so I could not quote its security problem statement directly. GitLab's public docs I read do not spell out the threat model.
- I could not confirm the exact names or minimums of the expiry settings (`runner_token_expiration_interval`, `token_expires_at`).

## Buildkite, Jenkins inbound agents, Drone/Woodpecker

### Takeaway
Buildkite uses a three-tier chain: a cluster-scoped agent token (long-lived by default, optional expiry) is exchanged at registration for a per-connection session token, and each job gets a job token that dies with the job. Revocation can be "token only" or "token and all derived agent access". Jenkins gives each named agent a secret derived deterministically from its name. Woodpecker supports one shared system secret for all agents, or a per-agent token created in the UI, and it scopes agents to an org or user.

### Cited Findings
- Buildkite agent tokens belong to one cluster and "can't be shared between clusters or organizations". By default they grant all permissions and access to all queues. Scoped tokens can limit API actions and which queues the agent may register to. Unclustered tokens are deprecated: organizations created after 26 Feb 2024 cannot create unclustered agents. The token value is shown only once. — [Buildkite: Agent tokens](https://buildkite.com/docs/agent/v3/tokens)
- Buildkite expiry defaults to **Never**. The UI presets start at 24 hours. Through the API, `expires_at` must be at least 10 minutes in the future. "There is no maximum expiration duration for an agent token." Expiry cannot be changed later: revoke the token and create a new one. — [Buildkite: Agent tokens](https://buildkite.com/docs/agent/v3/tokens)
- Buildkite session tokens are issued at registration after the agent authenticates with its agent token. They "last for the lifetime of the agent connection" and are used to poll for, start and manage jobs. — [Buildkite: Agent tokens](https://buildkite.com/docs/agent/v3/tokens)
- Buildkite job tokens (`BUILDKITE_AGENT_ACCESS_TOKEN`) "expire when the job finishes". By default they are scoped to their own job, but they can also write metadata, annotations and artifacts on other jobs in the same cluster. Agents older than v3.39.0 exposed the session token to the job instead. For stack-managed ephemeral agents, Buildkite says to "use a short-lived job acquisition token as the registration credential" so the agent token stays out of job workloads. — [Buildkite: Agent tokens](https://buildkite.com/docs/agent/v3/tokens)
- Buildkite revocation has two modes. "Revoke token" stops new agents from starting, while connected agents keep running. "Revoke token and agent access" also rejects the derived session and job credentials, and Buildkite says to use it "when responding to a compromised token, rather than for routine rotation". Full revocation cannot be undone, and OIDC tokens already issued stay valid. Tokens can also be limited to CIDR ranges with `allowed_ip_addresses`. — [Buildkite: Agent tokens](https://buildkite.com/docs/agent/v3/tokens)
- Jenkins inbound agents (formerly "JNLP agents") run `java -jar agent.jar -url ... -secret ... -name ...`, and the secret can be read from a file with `@file`. The admin creates the node on the controller first, and the node page shows the command line. — [Jenkins: Managing nodes](https://www.jenkins.io/doc/book/managing/nodes/); [jenkinsci/remoting inbound-agent docs](https://github.com/jenkinsci/remoting/blob/master/docs/inbound-agent.md) (via search summary)
- Jenkins secret derivation: the secret is an HMAC of the agent name keyed by a per-controller secret, so the same name on the same controller always gives the same secret. JENKINS-70168 proposes a random secret per agent instead. A leaked secret therefore means you should not reuse that agent name on that controller. — [JENKINS-70168](https://issues.jenkins.io/browse/JENKINS-70168); [remoting docs](https://github.com/jenkinsci/remoting/blob/master/docs/inbound-agent.md) (via search summary)
- Jenkins incident: CVE-2020-2099 (Jenkins ≤2.213 / LTS ≤2.204.1) involved improper key reuse in Inbound TCP Agent Protocol/3 that "let attackers who knew agent names obtain connection secrets". — [OSV CVE-2020-2099](https://vulners.com/osv/OSV:CVE-2020-2099) (via search summary)
- Jenkins treats agents as untrusted: running builds on the built-in node "is discouraged for security", so set its executors to 0. "One executor per node is the safest configuration." — [Jenkins: Managing nodes](https://www.jenkins.io/doc/book/managing/nodes/)
- Woodpecker system token: the same `WOODPECKER_AGENT_SECRET` is set on the server and all agents. On first connect the server registers the agent and returns an ID, which the agent stores in `WOODPECKER_AGENT_CONFIG_FILE` (default `/etc/woodpecker/agent.conf`) and presents on later starts. — [Woodpecker: Agent configuration](https://woodpecker-ci.org/docs/administration/configuration/agent)
- Woodpecker agent token: "a token that is used by only one particular agent". An admin creates it under Settings → Agents → Add agent. Org agents and personal agents (created under Organization or User settings) "always get the org-id filter enforced", so they cannot take another org's workflows. Filters are stored on the server, and "An agent cannot see, change or drop them." — [Woodpecker: Agent configuration](https://woodpecker-ci.org/docs/administration/configuration/agent)
- Woodpecker gRPC defaults are notable: `WOODPECKER_GRPC_SECURE` defaults to `false` and `WOODPECKER_GRPC_SKIP_VERIFY` to `true`. — [Woodpecker: Agent configuration](https://woodpecker-ci.org/docs/administration/configuration/agent)

### Inferences
- Buildkite's chain (bootstrap token → session token → job token, each narrower and shorter-lived) is the most directly reusable design for a hub. A friend's machine would hold one bootstrap credential, the hub would hand it a session credential per connection, and each task would get a token that only lets it push to that task's branch and expires with the task.
- Woodpecker's personal and org agents are the closest existing model for "friends' machines". The agent belongs to a user, and server-side filters (not agent-claimed labels) decide which work it may take.
- Jenkins shows a risk in deterministic secrets: you cannot rotate a secret without renaming the agent.

### Gaps
- Drone CI: I did not fetch docs. My understanding is that Drone uses one shared `DRONE_RPC_SECRET` for all runners, with no per-runner credential, but this is not cited.
- Woodpecker revocation (deleting the agent in the UI) is not described on the page I fetched.

## Kubernetes bootstrap tokens / kubelet TLS bootstrapping, and SPIFFE/SPIRE attestation

### Takeaway
A Kubernetes node uses a short-lived bearer token (`[a-z0-9]{6}.[a-z0-9]{16}`, 24 h by default in kubeadm) only to submit a CSR. The long-lived credential is an X.509 client cert for `system:node:<name>`, issued after the CSR is approved and renewed automatically. SPIRE does the same with either a one-time join token or platform attestation (cloud instance identity, x509pop, k8s PSAT), then issues auto-rotating SVIDs, and attests workloads separately from nodes.

### Cited Findings
- Bootstrap token format: must match `[a-z0-9]{6}\.[a-z0-9]{16}`. The first part is a public Token ID, the second a Token Secret. It is sent as `Authorization: Bearer 07401b.f395accd246ae52d`. It authenticates as `system:bootstrap:<token id>` in group `system:bootstrappers`. — [K8s: Bootstrap tokens](https://kubernetes.io/docs/reference/access-authn-authz/bootstrap-tokens/)
- Storage: each token is a Secret of type `bootstrap.kubernetes.io/token` named `bootstrap-token-<id>` in `kube-system`, with optional fields `expiration` (RFC3339), `usage-bootstrap-authentication`, `usage-bootstrap-signing`, and `auth-extra-groups` (must start with `system:bootstrappers:`). "Expired tokens are rejected", and the `tokencleaner` controller deletes them. — [K8s: Bootstrap tokens](https://kubernetes.io/docs/reference/access-authn-authz/bootstrap-tokens/)
- Mutual trust before TLS: the token also signs the `cluster-info` ConfigMap in `kube-public` (JWS, HS256), so a joining node can check the API server before it trusts it. Warning: "it's discouraged to share the same token with many clients, since a compromised client can potentially man-in-the middle another client." — [K8s: Bootstrap tokens](https://kubernetes.io/docs/reference/access-authn-authz/bootstrap-tokens/)
- kubeadm: `kubeadm token create --ttl` defaults to `24h0m0s`, and `0` means never expire. "`kubeadm init` creates an initial token with a 24-hour TTL." Default usages are `signing,authentication`, and the default group is `system:bootstrappers:kubeadm:default-node-token`. — [kubeadm token](https://kubernetes.io/docs/reference/setup-tools/kubeadm/kubeadm-token/)
- TLS bootstrap flow: the kubelet finds no kubeconfig, uses `bootstrap-kubeconfig`, and creates a CSR with signer `kubernetes.io/kube-apiserver-client-kubelet`. Then "kube-controller-manager automatically approves the CSR" if configured, or "an outside process, possibly a person, approves the CSR". The kubelet "automatically requests renewal of the certificate when it is close to expiry". Tokens should be RBAC-limited "strictly to client requests related to certificate provisioning". — [K8s: Kubelet TLS bootstrapping](https://kubernetes.io/docs/reference/access-authn-authz/kubelet-tls-bootstrapping/)
- SPIRE join token: "a single-use token that is generated on the server and supplied to the agent when the agent is started", created with `spire-server token generate` or the CreateJoinToken RPC. You can bind a SPIFFE ID with `-spiffeID`. The agent's ID becomes `spiffe://<trust_domain>/spire/agent/join_token/<token>`. — [SPIRE: Configuring](https://spiffe.io/docs/latest/deploying/configuring/); [SPIRE join_token plugin](https://github.com/spiffe/spire/blob/main/doc/plugin_server_nodeattestor_jointoken.md)
- SPIRE node attestors besides join token: x509pop, sshpop (ID `spiffe://<td>/spire/agent/sshpop/<fingerprint>`), gcp_iit, aws_iid, azure_msi, and k8s PSAT. SAT attestation "is no longer supported as of SPIRE 1.12.0". After attestation, "the SVID will be rotated automatically as long as it maintains a connection to the Server." — [SPIRE: Configuring](https://spiffe.io/docs/latest/deploying/configuring/)
- SPIRE workload attestation is a separate step on the node. The unix attestor examines "the caller of the Unix domain socket" (uid/gid), and the k8s and docker attestors query the kubelet or Docker daemon. "Workload Attestation can involve multiple strategies for a single workload." — [SPIRE: Configuring](https://spiffe.io/docs/latest/deploying/configuring/)

### Inferences
- The Kubernetes pattern trades the bootstrap secret for a keypair the node generates itself: the private key never leaves the node, and the server signs a cert whose subject the server controls (`system:node:<name>`). CSR approval is a natural place for a human check ("approve this friend's machine"). Kubernetes leaves serving-cert approval manual by default for exactly this reason (see Gaps).
- SPIRE's two-level split (node identity, then workload identity on that node) maps onto a hub where one friend's machine runs several agent processes. The machine attests once, and each agent process gets its own narrower identity.
- Platform attestation (AWS IID and similar) needs no secret at all, but it requires a trusted platform. Friends' home machines have none, so join tokens or x509pop are the realistic options.

### Gaps
- The kubelet page fetch was truncated. I could not verify from source the defaults of `--cluster-signing-duration` (believed 8760h / 1 year), the ClusterRoleBinding names (`...:nodeclient`, `...:selfnodeclient`), or the claim that `--rotate-server-certificates` CSRs are not auto-approved.
- I did not find the default TTLs for SPIRE join tokens (the `-ttl` flag) or for agent/workload SVIDs in the pages I fetched.

## Tailscale device enrollment: auth keys, tags, device approval

### Takeaway
Tailscale auth keys come as one-off or reusable, with optional ephemeral, pre-approved and tagged flags, and expire after 1–90 days (90 by default). Identity is either a user (the device acts as that person) or a tag (a service-account identity whose owners are set in policy). Tagged devices have node-key expiry disabled by default. Revoking a key does not remove the devices it enrolled.

### Cited Findings
- One-off keys "can only be used to connect a device or server one time". Reusable keys can enroll many devices, with the warning "Be very careful with reusable keys!". Ephemeral devices are removed automatically after going offline, which suits containers and Lambda. Pre-approved keys skip device approval when it is enabled, which suits servers. Tags apply ACL identity at provisioning. — [Tailscale: Auth keys](https://tailscale.com/kb/1085/auth-keys)
- Expiry: 1–90 days, 90 by default. Devices enrolled by an expired key stay authorized until their node key expires. "By default, node keys automatically expire every 180 days." Key expiry is disabled by default for tagged devices. — [Tailscale: Auth keys](https://tailscale.com/kb/1085/auth-keys)
- Revocation: "Revoking a key does not deauthorize nodes using the key." You remove a device by deleting it from the Machines page. Admins can revoke only their own keys. — [Tailscale: Auth keys](https://tailscale.com/kb/1085/auth-keys)
- Attribution: a device enrolled with a user's untagged key takes on that user's identity, while a tagged key gives the tag's identity. — [Tailscale: Auth keys](https://tailscale.com/kb/1085/auth-keys)
- Tags "serve the same role as a user account, except they're intended for service-based devices". "Only designated tag owners can apply tags to devices", as set by `tagOwners` in the policy file. A device cannot hold both identities: "Applying a tag to a device previously authenticated with a user account removes the user account." — [Tailscale: Tags](https://tailscale.com/kb/1068/tags)
- Key format: the docs example uses `tskey-...` and notes keys are case-sensitive. The `tskey-auth-` prefix is not stated on the page. — [Tailscale: Auth keys](https://tailscale.com/kb/1085/auth-keys)

### Inferences
- The flags on a Tailscale key make the trade-offs explicit: reusable (less friction, larger blast radius), pre-approved (skips the human gate), and tagged (server-owned identity, no expiry). A hub could expose the same settings on its invite tokens.
- Tailscale's tag-or-user choice matters for attribution. If friends' worker machines enroll as user-owned, commits and actions trace to a person. If they enroll as tagged, they trace to a role, and the human link survives only in audit logs of who minted the key.

### Gaps
- I did not fetch Tailscale's device approval KB page. Its behavior here is known only through the auth-key "pre-approved" description.

## General lesson: shared long-lived bootstrap secret vs per-worker one-time token vs attestation

### Takeaway
The systems have converged on one pattern. The server creates the worker record first (owner, scope and labels set server-side). It hands over a short-lived or single-use bootstrap secret. The worker trades that for its own credential (ideally a keypair it generated, or a session token), and that credential rotates and can be revoked per worker. Shared reusable secrets survive only as deprecated or "be careful" options (GitLab registration tokens, Buildkite unclustered tokens, Woodpecker system token, Tailscale reusable keys).

### Cited Findings
- Shared, long-lived secret, now deprecated or discouraged: GitLab registration tokens are disabled by default from 17.0 and slated for removal ([GitLab issue #380872](https://gitlab.com/gitlab-org/gitlab/-/issues/380872)). Buildkite unclustered tokens are not available to new orgs ([Buildkite](https://buildkite.com/docs/agent/v3/tokens)). Tailscale warns about reusable keys ([Tailscale](https://tailscale.com/kb/1085/auth-keys)). Kubernetes discourages sharing one bootstrap token among many clients because of MITM risk ([K8s](https://kubernetes.io/docs/reference/access-authn-authz/bootstrap-tokens/)).
- Short-TTL but multi-use secrets still leak in practice through logs, env vars and CLI arguments, and they cannot always be revoked: GitHub registration tokens ([GHSA-c7m9-5vcx-35m6](https://github.com/philips-labs/terraform-aws-github-runner/security/advisories/GHSA-c7m9-5vcx-35m6)). An academic study found tokens exposed "through command-line arguments, environment variables, and improperly permissioned plaintext files" — [par.nsf.gov paper](https://par.nsf.gov/servlets/purl/10529055) (via search summary).
- Minting rights are the real perimeter: Synacktiv (leaked App key → registration token), CVE-2026-24059 (read-only scope could mint tokens) and Shai-Hulud (API-minted registration tokens) all attacked who can create a bootstrap token, not the token format itself — sources in the GitHub section above.
- Per-worker one-time options: GitHub JIT (one job), SPIRE join token (single use), Tailscale one-off key, kubeadm token (24 h) plus CSR. Attestation (SPIRE cloud attestors) removes the secret but needs a trusted platform — sources in the sections above.
- Splitting credentials by layer limits damage: Buildkite agent token → session token (one connection) → job token (one job) ([Buildkite](https://buildkite.com/docs/agent/v3/tokens)). Kubernetes bootstrap token → node client cert ([K8s](https://kubernetes.io/docs/reference/access-authn-authz/kubelet-tls-bootstrapping/)). SPIRE node SVID → workload SVID ([SPIRE](https://spiffe.io/docs/latest/deploying/configuring/)).

### Inferences
Trade-off table (my synthesis from the cited systems):

| Pattern | Examples | Friction | Main risk | Attribution |
|---|---|---|---|---|
| Shared long-lived secret | Woodpecker system token, Drone RPC secret (uncited), GitLab legacy reg token, Buildkite token with no expiry | Lowest: paste once | A leak lets anyone add workers indefinitely, workers choose their own labels, rotation breaks every worker | None or weak: you cannot tell whose machine it is |
| Short-TTL multi-use token | GitHub reg token (1 h), kubeadm token (24 h), Tailscale reusable key (≤90 d) | Low | Leak window = TTL, often not revocable early | Token minter is known; the individual worker is not |
| Per-worker pre-created record + single-use token | GitHub JIT, GitLab glrt- (one per runner), Woodpecker agent token, SPIRE join token, Tailscale one-off | Medium: one token per machine | Leak usable once, server-side scope limits damage | Strong: the record has an owner (creator) and scope |
| Self-generated key + approval (CSR) | Kubelet TLS bootstrap, SPIRE x509pop | Medium-high: needs an approval step | Approval fatigue or auto-approve misconfiguration | Strong; the key never leaves the worker |
| Platform attestation | SPIRE aws_iid/gcp_iit/azure_msi/k8s PSAT | Zero at runtime, high setup | Trust in the platform | Platform identity, not human |

For a small self-hosted hub where friends' machines run coding agents that push git commits, the cited systems suggest this design:
- The hub owner (or an invited friend) creates the worker record on the hub, with owner, allowed repos and branches, and labels set on the server. The hub then hands over a single-use, short-TTL invite token (GitHub JIT, GitLab glrt-, Tailscale one-off).
- The worker generates its own keypair or receives a per-worker session credential, which rotates (GitLab auto-rotation, K8s cert renewal).
- Per-task tokens are scoped to one branch or push and expire with the task (Buildkite job tokens).
- Revocation offers a "kill derived credentials too" mode (Buildkite), not just "stop new enrollments" (Tailscale's and Buildkite's default revoke leave existing workers running).
- Workers are attributed to the human who registered them (Woodpecker personal agents, Tailscale user-owned devices), not to an anonymous tag.

### Gaps
- None of the sources quantify how often leaked registration tokens were actually used in incidents, as opposed to leaked PATs or App keys used to mint new ones.
- No source covered how these systems tie commits to the worker (for example commit signing keys issued at enrollment). That needs separate research.
