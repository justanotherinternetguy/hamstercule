# Delegated human identity for a small self-hosted hub (Tailscale, GitHub, OIDC device flow)

Context for the report writer: the hub today (hamstercule/hub.py, hamstercule/httpd.py) issues each member its own random bearer token at invite time (`secrets.token_urlsafe(24)`). It stores only the SHA-256 of the token, along with the member name, the owner and an expiry (`token_days`). A browser page is opened once with `?token=` and then keeps the token in an HttpOnly cookie. So "per-person invites" already exists. The question is whether delegating to Tailscale or GitHub would remove token handling, or tie actions to a human more reliably than it does now.

## Tailscale identity: Serve headers, WhoIs, sharing, tagged nodes, tsidp, app capabilities, spoofing

### Takeaway
On a tailnet, the hub can learn the calling human with no passwords or tokens. Either it sits behind `tailscale serve`, which injects `Tailscale-User-Login`, `Tailscale-User-Name` and `Tailscale-User-Profile-Pic` and strips spoofed copies, or it calls the LocalAPI WhoIs on the peer IP:port, which returns the node, the user profile and a capability map. This works for friends who accept a node share. It gives no user for tagged devices, whose identity is their tags. tsidp (Tailscale as an OIDC provider) is still marked experimental.

### Cited Findings
**Serve identity headers**
- Serve adds three headers to proxied requests: `Tailscale-User-Login` (the login name, e.g. `alice@example.com`), `Tailscale-User-Name` (the display name) and `Tailscale-User-Profile-Pic` (a picture URL, if the identity provider supplies one). Non-ASCII values may use RFC 2047 "Q" encoding, e.g. `=?utf-8?q?Ferris_B=C3=BCller?=`. — [Tailscale Serve docs](https://tailscale.com/kb/1312/serve)
- "These identity headers are not populated for traffic originating from tagged devices." — [Tailscale Serve docs](https://tailscale.com/kb/1312/serve)
- The headers are populated for external users who accept a share of the device. — [Tailscale Serve docs](https://tailscale.com/kb/1312/serve)
- "Funnel traffic, which is publicly available, does not include identity headers." — [Tailscale Serve docs](https://tailscale.com/kb/1312/serve)
- Serve removes incoming copies of these headers "for security reasons, to avoid header spoofing". The docs recommend that the backend listen only on localhost, so other LAN or tailnet machines can't reach it directly with forged headers. — [Tailscale Serve docs](https://tailscale.com/kb/1312/serve)
- `Tailscale-App-Capabilities` header: requires Tailscale v1.92 or later and is enabled with `tailscale serve --accept-app-caps <caps>`. If the connecting user *or tagged device* has been granted any of the listed capabilities, Serve forwards them as serialized JSON. Serve strips client-supplied copies. Not available over Funnel. — [Tailscale Serve docs](https://tailscale.com/kb/1312/serve)
- "Identity headers are populated only for users, not tagged devices", while app capability headers apply to both users and tagged devices. — [Tailscale identity concepts](https://tailscale.com/docs/concepts/tailscale-identity)

**WhoIs (CLI and LocalAPI)**
- `tailscale whois [--json] [--proto=tcp|udp] ip[:port]` gets "the machine and user associated with a Tailscale IP". The output has `Machine` (Name, ID = node id, Addresses, AllowedIPs, plus `Tags` for tagged devices), `User` (Name = "email address for the owner of the device", ID = "unique ID of the user") and `Capabilities` ("the grants for the device"). Tagged devices show no `User` block. `--json` must come before the address. — [Tailscale CLI reference](https://tailscale.com/kb/1080/cli)
- Go LocalAPI client: `func (lc *Client) WhoIs(ctx context.Context, remoteAddr string) (*apitype.WhoIsResponse, error)`, plus `WhoIsNodeKey`, `WhoIsProto`, `WhoIsForIP` and `WhoIsForService`. `ErrPeerNotFound` is returned when the peer is unknown. — [pkg.go.dev tailscale.com/client/local](https://pkg.go.dev/tailscale.com/client/local)
- `apitype.WhoIsResponse` has the fields `Node *tailcfg.Node`, `UserProfile *tailcfg.UserProfile` and `CapMap tailcfg.PeerCapMap`. It is "the JSON type returned by tailscaled debug server's /whois?ip=$IP handler". — [pkg.go.dev apitype](https://pkg.go.dev/tailscale.com/client/tailscale/apitype)
- Raw HTTP form: the Go and Rust clients send `GET /localapi/v0/whois?addr=<ip:port>` over the tailscaled Unix socket with the fixed Host `local-tailscaled.sock`. Some older docs show `?ip=`. The socket path varies by distro (e.g. `/var/run/tailscale/tailscaled.sock`). — [tailscale-localapi Rust crate source](https://docs.rs/crate/tailscale-localapi/0.5.0/source/src/lib.rs); [forum: Using localapi](https://forum.tailscale.com/t/using-localapi/736); one gist reports that a hand-written raw whois request failed without saying why — [gist](https://gist.github.com/wlach/e2352ae652dea067349627ed671e0d71)
- `UserProfile` contains `LoginName`, `DisplayName`, `ProfilePicURL` and `Roles`. Tailscale's own Grafana example treats it as "the most important part of this output". — [Tailscale blog: Grafana auth](https://tailscale.com/blog/grafana-auth)
- Why the source IP can be trusted: "A node's private key never leaves its device". WireGuard "uses the node keys to cryptographically authenticate the nodes", and tailscaled identifies a source by looking up its IP in the netmap from the control plane. — [Tailscale identity concepts](https://tailscale.com/docs/concepts/tailscale-identity)

**Tagged devices**
- "Tagging a device results in the user previously associated with the device no longer owning the device." "The identity used for any Tailscale connection by a tagged device is the set of tags assigned to the device." — [Tailscale identity concepts](https://tailscale.com/docs/concepts/tailscale-identity)
- Library code that reads `tailscale whois --json` treats a missing `UserProfile` or `LoginName` as "no human owner" for tagged nodes. Headscale ≥0.28 groups tagged nodes under a special `tagged-devices` user, but that label is Headscale-specific. — [geiserx_ts_runtime source](https://docs.rs/crate/geiserx_ts_runtime/0.19.0/source/src/status.rs); [Headscale registration docs (fork)](https://nblock.github.io/headscale/development/ref/registration)

**Node sharing (friends outside your tailnet)**
- "Sharing gives the recipient access to only the shared machine in your tailnet, and nothing else." Recipients "can log in and accept the share from any Tailscale account". The email does not need to match the invite. Accepting exposes the recipient's email and avatar. — [Tailscale sharing docs](https://tailscale.com/kb/1084/sharing)
- A shared machine is quarantined: it "can receive incoming connections … but cannot start connections". Two-way access requires a share in both directions. — [Tailscale sharing docs](https://tailscale.com/kb/1084/sharing)
- ACLs of the owning tailnet apply. Rules can name the recipient's email or use `autogroup:shared`. Tags, groups and subnets are stripped. "Tagged machines cannot be shared or accessed across tailnets." Shared machines are reachable only by fully qualified name (MagicDNS FQDN). — [Tailscale sharing docs](https://tailscale.com/kb/1084/sharing)
- Invite links can be single-use or reusable (up to 1,000 uses), and unused links expire after 30 days. Accepting requires the recipient to be an Owner, Admin or IT admin of their own tailnet. — [Tailscale sharing docs](https://tailscale.com/kb/1084/sharing)

**App capabilities via grants**
- Capabilities live in a grant's `app` map, keyed `domain.com/cap/feature`. Each value is an array of JSON objects, and `tailscale.com` and `tailscale.io` names are reserved. Example: `{"src":["group:engineering"],"dst":["tag:server"],"app":{"example.com/cap/foo":[{"level":"admin"}]}}`. Apps read them through `tailscale whois`, LocalAPI, the Serve capabilities header or tsnet. LocalAPI is recommended for code. — [Tailscale grants: app capabilities](https://tailscale.com/kb/1537/grants-app-capabilities)

**tsidp (Tailscale as an OIDC identity provider)**
- "`tsidp` is an experimental project. It is under active development and might experience breaking changes." It "uses the LocalAPI `whois` functionality to determine the caller's identity" (via tsnet) and exposes standard OIDC endpoints. Clients are created in its admin UI or through dynamic client registration (DCR, also used for MCP authorization). Token exchange is enabled with `TSIDP_ENABLE_STS=1`. Access is governed by the app capability `tailscale.com/cap/tsidp` with fields `allow_admin_ui`, `users`, `resources`, `extraClaims` and `includeInUserInfo`. Admin UI and DCR are denied by default. While below version 1.0, it requires `TAILSCALE_USE_WIP_CODE=1`. The capability schema "is in development and might change at any time." — [Tailscale docs: tsidp](https://tailscale.com/docs/features/tsidp)
- Without a persistent state dir, tsidp re-registers with Tailscale on every restart, loses dynamically registered clients and invalidates sessions. A `tailscale/tsidp:unstable` image exists. — [tailscale/tsidp GitHub](https://github.com/tailscale/tsidp); [Docker Hub](https://hub.docker.com/r/tailscale/tsidp)

**Existing example: Grafana**
- `tailscale.com/cmd/proxy-to-grafana` is a tsnet proxy that WhoIs-looks-up the caller and feeds Grafana's auth proxy (`header_name = X-WebAuth-User`, `header_property = username`, `headers = Name:X-WebAuth-Name`, `whitelist = 127.0.0.1`). It runs with `TS_AUTHKEY`, `TS_HOSTNAME` and `GRAFANA_ADDR`. Admin roles are assigned manually in Grafana. — [Tailscale blog: Grafana auth](https://tailscale.com/blog/grafana-auth)

### Inferences
- For hamstercule, the cheapest no-token path is to bind the hub to 127.0.0.1 and front it with `tailscale serve`, then read `Tailscale-User-Login` as the human owner. A CLI agent on a friend's laptop already has the friend's tailnet identity, so it needs no credential at all: a plain HTTPS request to the hub's MagicDNS name carries it. That fits "headless agents get credentials tied to the human" exactly.
- Doing WhoIs directly (Python calling `/localapi/v0/whois?addr=` on the Unix socket, or `tailscale whois --json`) avoids Serve and also gives the node ID. The node ID is useful when one owner runs several agent machines, matching the hub's existing "two nodes of one owner" notion.
- Tagged nodes are the main hole. If a friend tags their agent box (e.g. `tag:agent`), it has no human owner. The hub must then either reject untagged-identity requests or map tags to owners through an app capability grant, e.g. `hamstercule.example/cap/owner: [{"owner":"alice@github"}]`. A capability grant is written by the tailnet admin, so a guest cannot assert it.
- For friends who are not in the host's tailnet, node sharing works and gives their own login. But the quarantine means the hub cannot open connections back to their machines, which is fine for a pull-based lease model. Friends need to be admins of their own tailnet to accept, which is trivially true for personal tailnets.
- Login strings vary by identity provider (`alice@github`, `alice@gmail.com`, etc.). The stable key is `UserProfile.ID` from WhoIs, which Serve headers do not include.
- Spoofing: the headers are only trustworthy if nothing other than Serve can reach the backend port. A hub listening on 0.0.0.0 or on the tailnet IP directly would let any peer forge `Tailscale-User-Login`. WhoIs on the socket peer address avoids that class of bug.

### Gaps
- No official Tailscale doc states the exact JSON shape of `UserProfile` for a tagged node (absent, or a placeholder). Verify by running `tailscale whois --json` against a tagged node.
- The official KB page for the raw LocalAPI HTTP path (`/localapi/v0/whois`) was not found. LocalAPI is described as an internal, unversioned interface, though this was not confirmed in a fetched doc.
- The tsidp docs page does not say whether device authorization flow (RFC 8628) is supported, or whether PKCE is supported. Not confirmed.
- Whether proxy-to-grafana rejects tagged callers was not stated on the fetched page.

## GitHub as identity: device flow, GitHub App user tokens, verifying a token's user, fine-grained PATs

### Takeaway
GitHub's device flow gives a CLI a user token with only a `client_id` and no secret. The user types an 8-character code at `https://github.com/login/device`. The hub then learns the human by calling `GET https://api.github.com/user` with that token. GitHub App user tokens (`ghu_`) expire after 8 hours with 6-month refresh tokens (`ghr_`). Fine-grained PATs avoid any app registration, but they take more manual steps per person and always include read access to all public repos.

### Cited Findings
- The device flow must be enabled in the app's settings, or the error is `device_flow_disabled`. Step 1: `POST https://github.com/login/device/code` with `client_id` (and optional `scope`). It returns `device_code` (40 characters), `user_code` (8 characters with a hyphen), `verification_uri` (`https://github.com/login/device`), `expires_in` (default 900 s) and `interval` (e.g. 5). — [GitHub Docs: Authorizing OAuth apps](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps)
- Step 3: poll `POST https://github.com/login/oauth/access_token` with `client_id`, `device_code` and `grant_type=urn:ietf:params:oauth:grant-type:device_code`. The device flow does not use `client_secret`. Errors: `authorization_pending`, `slow_down` (+5 s to the interval), `expired_token`, `access_denied`, `unsupported_grant_type`, `incorrect_client_credentials`, `incorrect_device_code`, `device_flow_disabled`. Rate limit: 50 code submissions per hour per application. — [GitHub Docs: Authorizing OAuth apps](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps)
- Refresh: `grant_type=refresh_token` needs only `client_id` for device-flow tokens. Using a refresh token invalidates both it and the old access token. `bad_refresh_token` means the device flow must be restarted. — [GitHub Docs: Authorizing OAuth apps](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps)
- To identify the user, call `GET https://api.github.com/user` with `Authorization: Bearer <token>`. "Every time you receive an access token, you should use the token to revalidate the user's identity." — [GitHub Docs: Authorizing OAuth apps](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps)
- GitHub App user access tokens: headless apps "should use the device flow". The token "expires after 8 hours" (`expires_in` 28800). The refresh token "expires after 6 months" (`refresh_token_expires_in` 15897600). Prefixes are `ghu_` for access tokens and `ghr_` for refresh tokens. Expiration can be opted out of. The token "only has permissions that both the user and the app have". No client secret is needed for the device flow, though the web flow needs one. Apps should honor the `github_app_authorization` webhook when a user revokes access. — [GitHub Docs: user access token for a GitHub App](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-user-access-token-for-a-github-app)
- Fine-grained PATs: the default expiry is 30 days, and the allowed range is 1–366 days or `none` (organizations can cap it). Repository selection is per token, with read/write/admin permissions. "Tokens always include read-only access to all public repositories on GitHub." They don't support every classic-PAT feature (outside-collaborator repos, multiple orgs, Packages, Checks API, user Projects). Tokens are "tied to the user who generated them". — [GitHub Docs: Managing personal access tokens](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)

### Inferences
- Minimal GitHub setup for hamstercule: register one GitHub App (or OAuth App) with device flow enabled and no permissions beyond reading the user's identity. Embed the public `client_id` in the CLI. `ham join` runs the device flow on the friend's machine and sends the GitHub token (or just proof of it) to the hub. The hub calls `GET /user` once and records the numeric `id` and `login` as the owner. After that, the hub can issue its own session token tied to that GitHub id. The hub then never stores GitHub tokens, only the GitHub user id.
- The hub's owner allowlist becomes a list of GitHub logins or ids, like JupyterHub's `allowed_users`. That removes the need to send invite tokens through a side channel, at the cost of one app registration by the host.
- If agents push to GitHub anyway, reusing the person's existing `gh` CLI token (calling `GET /user` with it) is close to zero setup. The hub would be receiving a powerful credential, though, so it should verify and discard it rather than store it.
- A GitHub identity is independent of the tailnet, so it also works if the hub is ever reached without Tailscale. It requires internet access to api.github.com at join time.

### Gaps
- I did not fetch GitHub docs confirming that `GET /user` works with a fine-grained PAT that has no extra permissions. It is commonly true, but unverified here.
- Gitea and Forgejo OAuth2 provider support for the device authorization grant was not checked.

## Generic OIDC / device flow (RFC 8628) for CLIs, short-lived tokens plus refresh

### Takeaway
RFC 8628 is the standard pattern for a headless process to obtain a user-bound token: show a short code, the user approves in any browser, the client polls. Its security section warns about brute-forcing user codes and about remote phishing. Remote phishing means an attacker starts a flow and asks a victim to "enter this code". A small hub that implements its own device flow must rate-limit code attempts and show which device is asking.

### Cited Findings
- RFC 8628 (August 2019, Proposed Standard) adds a device authorization endpoint (advertised as `device_authorization_endpoint`). The request takes `client_id` (required for public clients) and `scope`. The response returns `device_code`, `user_code`, `verification_uri`, optional `verification_uri_complete` (for QR codes), `expires_in` and optional `interval` (default 5). The grant type is `urn:ietf:params:oauth:grant-type:device_code`, and the errors are `authorization_pending`, `slow_down` (+5 s), `access_denied` and `expired_token`. — [RFC 8628](https://www.rfc-editor.org/rfc/rfc8628)
- Security: user codes have low entropy, so servers must rate-limit them. Device codes need very high entropy. In remote phishing, an attacker lures a victim into entering the attacker's code, so the server should show device details and ask the user to confirm the device is theirs. The risk is higher with `verification_uri_complete`. Other risks: "session spying", and device clients are public clients that can be impersonated. — [RFC 8628](https://www.rfc-editor.org/rfc/rfc8628)
- Recommended user-code alphabet: base-20 `BCDFGHJKLMNPQRSTVWXZ`. An 8-character example, `WDJB-MJHT`, has 20^8 possible values. — [RFC 8628](https://www.rfc-editor.org/rfc/rfc8628)
- GitHub implements this exactly, with 8-hour access tokens and 6-month refresh tokens, and rotates both on refresh. — [GitHub Docs](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps)

### Inferences
- A hub can run a device flow of its own with no external provider. `ham join` asks for a code, prints it, and the host approves it in the status page they are already logged into, or the joining friend approves it while logged in through Tailscale. This keeps the "nothing to paste" experience and still ends with a per-person token on the agent machine. Rate limiting and showing the requesting hostname and IP on the approval screen cover the RFC's main risks.
- Short-lived access tokens plus refresh suit long-running agents. Revoking a member then means refusing the next refresh instead of waiting out a long token lifetime. The current `token_days` design is a single long-lived token.

### Gaps
- I did not research production OIDC providers' device-flow behaviour (Keycloak, Authentik, Dex, Pocket ID) or token lifetimes. Whether tsidp supports the device grant is unknown (see above).

## How existing self-hosted multi-user tools do it

### Takeaway
Mature self-hosted tools share one design: a pluggable login (OAuth/OIDC/proxy header) decides *who* the human is and an allowlist decides *whether* they get in. Headless processes then get the tool's *own* scoped tokens tied to that user: JupyterHub API tokens, Coder session and API tokens, Forgejo runner UUID+token. Single-user tools (code-server) just use a password and point teams elsewhere.

### Cited Findings
**JupyterHub**
- GitHubOAuthenticator: `allowed_users`, `admin_users`, `allowed_organizations` (`org-a` or `org-b:team-1`, and `read:org` is needed for private membership), `allowed_scopes`, `allow_all`, `allow_existing_users` and `blocked_users`. If no allow option is set, nobody gets in. It requires `client_id`, `client_secret` and `oauth_callback_url` (`https://[domain]/hub/oauth_callback`). `populate_teams_in_auth_state` stores teams. — [OAuthenticator GitHub reference](https://oauthenticator.readthedocs.io/en/latest/reference/api/gen/oauthenticator.github.html)
- Per-user API tokens come from the `/hub/token` page or `POST /hub/api/users/{username}/tokens` (body: `expires_in`, `scopes`). Since 2.0, scopes can be set per user, per service and per token. Requests use `Authorization: token <token>`. Services are registered in `c.JupyterHub.services` with `name` and `api_token`, and permissions come from `c.JupyterHub.load_roles`. A service token has no user account. `api_tokens` is deprecated. — [JupyterHub REST API docs](https://jupyterhub.readthedocs.io/en/stable/howto/rest.html)

**Coder**
- The CLI gets a short-lived session token by visiting `/cli-auth` on the deployment (`coder login`). Sessions last 24 hours by default and refresh automatically (`CODER_SESSION_DURATION`). Long-lived API tokens come from `coder tokens create --name=my-token --lifetime=720h`, capped by `CODER_MAX_TOKEN_LIFETIME`. Owners can create tokens for others (`--user`, v2.17+). Deleting a user revokes all their tokens. — [Coder docs: sessions and tokens](https://coder.com/docs/admin/users/sessions-tokens)

**Forgejo runners (the closest analogue to "agent machines registering with a hub")**
- "Forgejo Runner requires a uuid and token to connect to Forgejo." Runners are created in the UI at instance (`/admin/actions/runners`), org, user (`/user/settings/actions/runners`) or repository scope. The UI shows a UUID and a confidential token, which go into the runner config under `server.connections` (`url`, `uuid`, `token`). Offline registration: `forgejo forgejo-cli actions register --name … --scope … --secret <40-hex>`, where the first 16 characters are the identifier and the rest is the secret. It requires sysadmin access. `--ephemeral` runners run at most one job. `forgejo-runner register` is deprecated. — [Forgejo runner registration](https://forgejo.org/docs/latest/admin/actions/registration/)

**Headscale (self-hosted Tailscale control server)**
- OIDC config: `issuer`, `client_id`, `client_secret`, `pkce.enabled`, and the filters `allowed_domains`, `allowed_users` (emails) and `allowed_groups`. When several filters are set, a user must pass all of them. Users are identified by `iss`+`sub` (e.g. `https://id.example.com/12340987`). The docs warn that usernames and emails can change and recommend the stable provider identifier. `use_expiry_from_token` ties node expiry to the token. — [Headscale OIDC docs](https://headscale.net/stable/ref/oidc/)

**code-server**
- Auth is `password`, `hashed-password` or `none`, and there is no built-in multi-user support. For multiple users it recommends "one VM per user". For teams it says "you should reach for" Coder. — [code-server FAQ](https://github.com/coder/code-server/blob/main/docs/FAQ.md)

**Grafana via Tailscale**
- Grafana's auth proxy mode trusts `X-WebAuth-User` only from `127.0.0.1`. Tailscale's `proxy-to-grafana` fills it in from WhoIs. — [Tailscale blog: Grafana auth](https://tailscale.com/blog/grafana-auth)

### Inferences
- The common pattern maps directly onto hamstercule: (1) a human identity source, either Tailscale WhoIs or a GitHub device-flow login, (2) an allowlist of humans held by the host, (3) hub-issued per-node tokens bound to a human owner. Agents keep only (3). Forgejo's per-scope UUID+token and JupyterHub's per-user, scoped API tokens are both versions of (3). Hamstercule's current invite token is already (3). What it lacks is (1): the owner name is whatever the host typed at invite time.
- Headscale's advice to key on `iss`+`sub` rather than email or username matches the earlier advice to key Tailscale identities on `UserProfile.ID` and GitHub identities on the numeric user `id`. Logins can be renamed.
- Ephemeral Forgejo runners (one job, then deleted) are a precedent for very short-lived agent credentials.

### Gaps
- Gitea's runner registration-token semantics (one-time or reusable) and its OAuth2 provider device-flow support were not researched.
- Gitpod/Ona and GitHub Codespaces workspace identity (how a workspace's token is tied to its owner) were not researched in this pass.
- Discord and Matrix bot ownership models (an application owner or team in Discord, a bot user created by a human in Matrix) were not fetched. No sourced claims.

## Tradeoffs for 3–10 trusted friends: shared secret vs. delegated identity vs. per-person invites

### Takeaway
A shared secret cannot attribute actions to people, so it can't enforce "an owner's agents never review that owner's own work". Per-person invite tokens (the current design) attribute correctly but rely on the host typing the right owner and sending tokens privately. Tailscale identity, when everyone is already on or shared into the tailnet, removes the token and makes the owner something the network proves rather than the host's typing. GitHub device flow is the fallback when people are not on a tailnet.

### Cited Findings
- Tailscale identity is cryptographic per node and carries the user's own login for shared-in friends. Tagged nodes carry only tags. — [Tailscale identity concepts](https://tailscale.com/docs/concepts/tailscale-identity); [Tailscale sharing docs](https://tailscale.com/kb/1084/sharing)
- The Serve headers are trustworthy only if the backend is reachable solely through Serve (bind to localhost). — [Tailscale Serve docs](https://tailscale.com/kb/1312/serve)
- The GitHub device flow needs no client secret on the CLI, but the host must register an app once and enable device flow. Tokens can expire after 8 hours with 6-month refresh tokens. — [GitHub Docs: GitHub App user tokens](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-user-access-token-for-a-github-app)
- JupyterHub's default when no allow option is set is that nobody is allowed, so an allowlist is explicit. — [OAuthenticator GitHub reference](https://oauthenticator.readthedocs.io/en/latest/reference/api/gen/oauthenticator.github.html)

### Inferences
Comparison (the writer may turn this into a table):
- **Shared secret** (one hub password). Friction: lowest. Attribution: none. Any holder can claim to be anyone, so "no self-review" is unenforceable. Revocation means rotating the secret for everyone. Not suitable for this rule.
- **Per-person invite tokens** (current). Friction: the host runs invite and sends each token privately, and the friend pastes it once. Attribution: as good as the host's typing, and anyone holding the token is that person. Revocation: per person. Storage: token hashes only (already done). Weak points: tokens in chat logs, long lifetimes, and an owner name that nothing verifies.
- **Tailscale WhoIs / Serve headers**. Friction: near zero if the friend is in the tailnet or accepts a node share, with nothing to paste and nothing stored on the agent. Attribution: proved by the network, `UserProfile.ID` + login, plus node ID per machine. Revocation: remove the share or user in the Tailscale admin, or drop them from the hub allowlist. Weak points: tagged agent boxes have no human, unless mapped by an app capability grant. It depends on Tailscale (or Headscale) and works only on the tailnet, not over Funnel. A hub that binds beyond localhost while trusting headers is spoofable.
- **GitHub device flow**. Friction: the host registers an app once. Each friend runs `ham join`, opens github.com/login/device and types an 8-character code. Attribution: GitHub numeric id. The hub stores only the id and its own session token. Weak points: needs internet and a GitHub account, an extra moving part, and a powerful credential passes through the CLI.
- **Hub-run device flow** (RFC 8628 without an external provider). Friction: similar to GitHub's, with approval by the host or by an already-identified browser session. Attribution: whatever identifies the approver. Combined with Tailscale identity on the approval page, this gives tagged or headless boxes a token tied to a human.
- Likely best fit for "a handful of friends on a tailnet": trust WhoIs on every request to identify the human owner, with the node ID naming the agent machine. Keep the hub's allowlist keyed on Tailscale user ID or login. Keep per-node hub tokens only as a fallback for tagged nodes or for setups without Tailscale, and issue those tokens through a device-style approval rather than pasted invites.

### Gaps
- No published comparison or survey of auth choices for 3–10-person self-hosted tools was found. The comparison above is the researcher's synthesis from the primary docs.
- I found no measured onboarding times or friction for any of these flows.
