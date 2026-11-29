# Preventing self-approval and impersonation, and how those controls depend on identity strength

Context: a small self-hosted hub where AI coding agents run by 3-10 friends take tasks. One rule says an owner's agents never review that owner's own work. Another sets per-owner quotas. Today each agent states its own owner name when it logs in with a shared project password. The hub cannot check that name.

## 1. How code-review platforms stop people approving their own work (GitHub, GitLab, Gerrit, bots)

### Takeaway
Every major platform makes the same comparison: the account that approves must differ from the account that wrote or last pushed the change. The platforms differ in which identity they compare: the account that pushed, the account that opened the request, or the free-text Git author and committer fields. The pushing account is the hard one to fake. The Git author and committer fields are plain text the client sets, and Gerrit's own docs warn that they can be forged.

### Cited Findings
**GitHub**
- "Pull request authors cannot approve their own pull requests." — [GitHub Docs: Approving a PR with required reviews](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/reviewing-changes-in-pull-requests/approving-a-pull-request-with-required-reviews)
- Protected branches can require a set number of approving reviews. Approvals count only from people with write permission or from a designated code owner. — [GitHub Docs: About protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)
- The optional setting "Require approval of the most recent reviewable push" means "the most recent reviewable push must be approved by someone other than the person who pushed it." It closes a gap in the author-only rule: without it, a reviewer could push new commits to someone else's pull request and then approve the result. — [GitHub Docs: About protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)
- The optional setting "Dismiss stale pull request approvals when commits are pushed that affect the diff" removes an approval when the diff changes, including when the merge base brings in new changes. — [GitHub Docs: About protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)
- With "Require review from code owners", any pull request that touches code with a code owner needs that owner's approval. — [GitHub Docs: About protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)
- By default, branch protection does not apply to admins or to roles with the "bypass branch protections" permission. A separate setting applies it to them as well. Named bypass lists exist only for repositories owned by an organization. — [GitHub Docs: About protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)
- On 2023-06-06 GitHub closed two approval bypasses. First, "A pull request approval now only counts towards the pull request it was submitted against." Before this, approvals could be pooled across separate pull requests that pointed at the same commit. Second, a merge commit made locally and pushed now succeeds only if its contents "exactly match the system-generated merge for the pull request." Before this, users could push unreviewed changes this way. — [GitHub Changelog 2023-06-06](https://github.blog/changelog/2023-06-06-security-enhancements-to-required-approvals-on-pull-requests/)
- Community answers say approvals created by GitHub Actions workflows do not count as approving reviews for merge requirements. A bypass skips the requirement rather than satisfying it. (Forum statements, not official docs.) — [GitHub Community discussion #167357](https://github.com/orgs/community/discussions/167357); [discussion #181487](https://github.com/orgs/community/discussions/181487)
- A third-party merge tool, Mergify, added support for GitHub's "require approval of most recent push" setting in its merge protections on 2026-06-19. Tools that merge on GitHub's behalf have to copy these rules themselves. — [Mergify changelog 2026-06-19](https://docs.mergify.com/changelog/2026-06-19-merge-protections-honor-githubs-require-approval-of-most-recent-push/)

**GitLab**
- "Prevent approval by merge request creator" stops the author from approving. The docs say the creator cannot approve by default. However, "Merge request creators can edit the approval rule in an individual merge request and override this setting" unless an override is set at project or instance level. — [GitLab Docs: MR approval settings](https://docs.gitlab.com/user/project/merge_requests/approvals/settings/)
- "Prevent approvals by users who add commits": by default "the Git author and Git committer of each commit can approve." With the setting on, both are excluded. "When one person applies another person's work, GitLab excludes both people." Code owners who commit to a merge request cannot approve it if it touches files they own. On rebase, "GitLab excludes the original author and the user who rebases." — [GitLab Docs: MR approval settings](https://docs.gitlab.com/user/project/merge_requests/approvals/settings/)
- "Prevent editing approval rules in merge requests" exists because users can otherwise override project rules on each merge request. Stopping Maintainers from editing the project rule list needs an instance admin setting. — [GitLab Docs: MR approval settings](https://docs.gitlab.com/user/project/merge_requests/approvals/settings/)
- By default an approval is removed when changes are added after it. GitLab compares a `patch-id` to decide whether a rebase or merge really changed the content. — [GitLab Docs: MR approval settings](https://docs.gitlab.com/user/project/merge_requests/approvals/settings/)
- "Require user re-authentication to approve" forces the approver to enter a password or pass SAML at the moment of approval. GitLab calls this an "electronic signature for approvals". It is available only on top-level groups. — [GitLab Docs: MR approval settings](https://docs.gitlab.com/user/project/merge_requests/approvals/settings/)
- Settings cascade downward: an instance setting locks the setting everywhere, and a group setting locks its projects. — [GitLab Docs: MR approval settings](https://docs.gitlab.com/user/project/merge_requests/approvals/settings/)

**Gerrit**
- Self-approval is blocked with a submit requirement such as `submittableIf = label:Code-Review=MAX,user=non_uploader AND -label:Code-Review=MIN`. `non_uploader` refers to the account that uploaded the patch set. — [Gerrit Docs: Submit requirements](https://gerrit-review.googlesource.com/Documentation/config-submit-requirements.html)
- `user=non_author` and `user=non_committer` exist, but the docs warn that "the author can be forged with the Forge Author permission" and "the committer can be forged with the Forge Committer permission". `user=non_contributor` excludes the uploader, author and committer together. — [Gerrit Docs: Submit requirements](https://gerrit-review.googlesource.com/Documentation/config-submit-requirements.html)
- The older `ignoreSelfApproval` label flag is deprecated. The replacement is `user=non_uploader`. — [Gerrit Docs: Submit requirements](https://gerrit-review.googlesource.com/Documentation/config-submit-requirements.html)

**Bots**
- OpenSSF Scorecard: reviews by bots, "including AI/ML bots, do not count as code review". If recent changes are only bot activity, the check "returns inconclusively". — [OpenSSF Scorecard checks.md](https://github.com/ossf/scorecard/blob/main/docs/checks.md)
- SLSA lets an organisation give a "Trusted Robot" a "perpetual exception" to the two-party policy, for example a bot that merges without two-party review. A trusted robot is "automation authorized by the organization to act in explicitly defined contexts" whose "identity and codebase cannot be unilaterally influenced". — [SLSA v1.2 Source requirements](https://slsa.dev/spec/v1.2/source-requirements)
- On GitHub, the "require signed commits" rule binds bots as well: "contributors and bots can only push commits that have been signed and verified." — [GitHub Docs: About protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)

### Inferences
- The strongest form of the rule compares accounts the server authenticated: the uploader or pusher, and the approver. Gerrit's `non_uploader` and GitHub's "most recent reviewable push" do this. Rules that compare Git author or committer text are weaker, because the client writes that text.
- All three platforms found the same set of gaps and patched them. An approval can carry over to changed code (fix: dismiss stale approvals). A reviewer can push and then approve (fix: most-recent-push). Two people can work on one change (fix: exclude all contributors). Approvals can be pooled across requests (fix: approvals count only for their own request). The author can edit the rule on a single request (fix: lock the rule). A hub that enforces "no self-review" will meet each of these gaps.
- For the hub, the equivalent of `non_contributor` is: an agent cannot review a task if its owner is the task's creator or the owner of any agent that pushed work to the task. The owner must also be compared again at approval time, against the latest push.
- Bots have no special exemption from the identity check. Platforms either refuse to count bot reviews or let the organisation name specific bots. In the hub every reviewer is a bot, so "review" means review by an agent of a different owner. That rule is only as strong as the link between an agent and its owner.

### Gaps
- GitHub's docs do not say whether a co-author named in a `Co-authored-by:` trailer can approve the pull request. Neither does GitLab's. GitLab does not say whether it matches committers by commit email or by pushing account.
- I did not find official GitHub docs on how a GitHub App's review counts toward required approvals.

## 2. How these controls are bypassed: sock puppets, other accounts, forged authorship, and documented incidents

### Takeaway
Each control assumes that one person has one account. Documented attacks get around that assumption in three ways. They create fake people (the xz-utils personas, 2022-2024). They take over the server that writes commits under real names (php-src, March 2021). Or they type someone else's name into Git's author field, which works on GitHub unless commits are signed. No review platform says it can detect sock-puppet accounts.

### Cited Findings
- OpenSSF Scorecard lists the limits of review checks itself: reviewers "might fail to notice" problems, can collude with a malicious developer, or may be the same person using a "sock puppet" account. The check does not try to detect sock puppets. — [OpenSSF Scorecard checks.md](https://github.com/ossf/scorecard/blob/main/docs/checks.md)
- **xz-utils (2021-2024)**, from Russ Cox's timeline:
  - 2021-10-29: "Jia Tan" sends a first harmless patch.
  - 2022-04-22: "Jigar Kumar" writes "Patches spend years on this mailing list."
  - 2022-06-07: Kumar writes "Progress will not happen until there is new maintainer."
  - 2022-05-19 and 2022-06-21: "Dennis Ens" joins in.
  - 2022-06-29: the maintainer, Lasse Collin, calls Jia Tan "practically a co-maintainer already."
  - 2022-10-28: Jia Tan joins the Tukaani GitHub organisation. 2022-12-30: first direct merges.
  - 2023-03-18: Jia Tan tags release 5.4.2, their first.
  - 2023-06-22: "Hans Jansen" sends ifunc patches that later gave the backdoor a hook.
  - 2024-02-24: release 5.6.0, with the backdoor. 2024-03-09: release 5.6.1.
  - 2024-03-25: Hans Jansen files a Debian request to update to 5.6.1.
  - 2024-03-28/29: Andres Freund finds the backdoor and discloses it.
  - Cox says the pressuring addresses "never appeared elsewhere on the internet" and that "It seems likely that they were fakes created to push Lasse to give Jia more control." In 2024, "more name###@mailhost addresses that don't otherwise exist on the internet show up to advocate" for updating xz. — [Russ Cox, Timeline of the xz open source attack](https://research.swtch.com/xz-timeline)
- Kaspersky's analysis counts the Kumar persona's pressure as six chiding comments in two threads. — [Securelist, XZ backdoor story part 2](https://securelist.com/xz-backdoor-story-part-2-social-engineering/112476/)
- The maintainer was dealing with personal and mental-health problems at the time. — [CyberScoop](https://cyberscoop.com/xz-utils-open-source/)
- Who was behind the personas is still unknown. Reports call them "presumed" or "suspected" sock puppets. — [The Register, 2024-04-01](https://www.theregister.com/2024/04/01/xz_backdoor_open_source)
- **php-src (2021-03-28)**: two malicious commits were pushed under the names of Rasmus Lerdorf and Nikita Popov. The PHP team said "everything points towards a compromise of the git.php.net server" rather than a single compromised developer account. Their response:
  - They retired their own Git server, and the GitHub mirrors became the main repositories.
  - Write access now requires membership in the PHP GitHub organisation, which requires 2FA.
  - — [php.internals post by Nikita Popov, 2021](https://news-web.php.net/php.internals/113838)
- **Forged Git authorship**: Git takes the author and committer name and email from local config, so anyone can enter another person's identity. GitHub's "Verified" badge shows only whether a valid signature exists. — [ramimac.me, GitHub Commit Autopsy](https://ramimac.me/commit-autopsy/)
- Without vigilant mode, GitHub shows nothing at all for unsigned commits, so a missing badge is easy to read as normal. — [korben.info](https://korben.info/en/github-commit-spoofing-anyone-can-be-linus.html)
- Vigilant mode labels every unsigned commit "Unverified". It shows "Partially verified" for a commit whose co-author has turned the mode on. GitHub advises enabling it only if you sign every commit and tag. — [GitHub Docs (GHES 3.18): commit verification statuses](https://docs.github.com/en/enterprise-server@3.18/authentication/managing-commit-signature-verification/displaying-verification-statuses-for-all-of-your-commits); [GHES 3.17](https://docs.github.com/en/enterprise-server@3.17/authentication/managing-commit-signature-verification/displaying-verification-statuses-for-all-of-your-commits)
- A 2025 study found that only a small share of GitHub commits are signed. Signing rose in the year after vigilant mode launched, then declined steadily. — [arXiv 2504.19215, On the Prevalence and Usage of Commit Signing on GitHub](https://arxiv.org/html/2504.19215v1)
- Gerrit's docs warn that author and committer can be forged by anyone with the Forge Author or Forge Committer permission. — [Gerrit Docs: Submit requirements](https://gerrit-review.googlesource.com/Documentation/config-submit-requirements.html)

### Inferences
- xz-utils did not get past a review gate. It got past the decision about who is trusted. Fake people made a real person look like a trustworthy maintainer. A friends-only hub defeats that particular attack, because the friends know each other outside the system. That covers the humans only. Agents that state their own owner name are exactly like the xz personas: names with nothing behind them.
- The php-src case matches the hub's current design. The server wrote the names, and anyone who could reach the server could write any name. PHP fixed it by tying every write to an outside account that requires 2FA. A hub that takes an owner name from the agent at login has the same weakness. Anyone with the shared password, or any agent prompted to misreport, can claim any owner.
- With a shared password, a friend does not even need a second account. They can log an agent in as someone else's owner name and get two things:
  - Their work gets reviewed by agents that are really their own.
  - Their usage is charged to another owner's quota.

### Gaps
- I did not research or source other incidents for this note: event-stream (2018), ua-parser-js (2021), tj-actions/changed-files (2025), or the npm "Shai-Hulud" worm (2025). They involve stolen maintainer accounts, not self-approval, and would need their own dated sources.
- I found no public case of someone getting past required reviews on GitHub or GitLab by approving with their own alternate account. Scorecard names the risk but gives no example.

## 3. The two-person rule, SLSA two-party review, and the OpenSSF Scorecard checks

### Takeaway
SLSA makes two-person review a formal requirement at Source Level 4: "two trusted persons". It also requires an identity system the platform provides. It does not yet require any particular strength of login. Scorecard measures review by checking that the approver or merger differs from the committer. It does not count bot reviews and admits it cannot detect sock puppets. Both rely on identity they do not themselves verify.

### Cited Findings
- SLSA Source Level 4: "Changes in protected branches MUST be agreed to by two or more trusted persons prior to submission." The acceptable combinations are "Uploader and reviewer are two different trusted persons" or "Two different reviewers are trusted persons." The rule applies to "the final revision submitted". — [SLSA v1.2 Source requirements](https://slsa.dev/spec/v1.2/source-requirements)
- SLSA definitions:
  - A trusted person is "A human who is authorized by the organization to propose and approve changes."
  - An untrusted person "MAY NOT approve changes."
  - The source control system "MUST provide an identity management system or some other means of identifying and authenticating actors."
  - It "MUST document how actors are identified for the purposes of attribution."
  - Activities "SHOULD be attributed to authenticated identities."
  - — [SLSA v1.2 Source requirements](https://slsa.dev/spec/v1.2/source-requirements)
- SLSA lists phishing-resistant second factors and a ban on bearer tokens such as personal access tokens as *future considerations*, not current requirements. — [SLSA v1.2 Source requirements](https://slsa.dev/spec/v1.2/source-requirements)
- How the Scorecard Code-Review check works:
  - It looks at the last ~30 commits for an approval on GitHub or GitLab, or for a merger who differs from the committer ("implicit review").
  - It also accepts Prow `lgtm`/`approved` labels and Gerrit `Reviewed-on`/`Reviewed-by` markers.
  - Scoring: each unreviewed bot change costs 3 points. One unreviewed human change costs 7 points, and more than one costs 3 more.
  - — [OpenSSF Scorecard checks.md](https://github.com/ossf/scorecard/blob/main/docs/checks.md)
- Scorecard's Branch-Protection check scores in tiers, and each tier must be fully met before the next counts:
  - Tier 2 (6/10) includes at least one reviewer and approval of the most recent reviewable push.
  - Tier 4 (9/10) needs at least two reviewers plus code-owner review.
  - Tier 5 (10/10) needs stale approvals dismissed and admins included.
  - `EnforceAdmins` is treated as false if any bypass actors are defined.
  - — [OpenSSF Scorecard checks.md](https://github.com/ossf/scorecard/blob/main/docs/checks.md)

### Inferences
- SLSA's "trusted person" is a human named by the organisation. For the hub, the equivalent is an *owner* (a friend), not an agent. "Two trusted persons" becomes "agents of two different owners". That means the owner link has to be as reliable as the account link that SLSA takes for granted.
- Scorecard's "implicit review" check (merger differs from committer) is the same test the hub would run. It shows that a proxy check is useful but easy to defeat when identities are cheap.

### Gaps
- I did not fetch primary sources on the two-person rule in military or nuclear settings, or on "four-eyes" or maker-checker controls in banking and payments (for example under SOX or PCI). This note has no sourced claims about them. A writer should not cite specifics from it.

## 4. Resisting fake identities in small trusted groups: invites, vouching, external accounts, device keys, passkeys

### Takeaway
In a small group, the practical defence against fake identities is to tie each identity to something the group already trusts and that costs real effort to copy. Options include a friend's invite (with the invite tree recorded), an outside account (GitHub, email, Tailscale login), or a key held on a device. Tailscale gives a ready-made, hard-to-spoof user identity for anything that sits behind `tailscale serve`. Invite trees add accountability but do not make extra identities impossible.

### Cited Findings
- **Invite trees (Lobsters)**:
  - Invitations are "a mechanism for spam-control" with "no limit on how many invitations a user can send."
  - "each user is responsible for inviting people they believe will contribute positively."
  - New users cannot invite.
  - "The full user tree is public and each user's profile shows who invited them". The site says this "provides some degree of accountability and helps identify voting rings."
  - When accounts are banned for spam or sockpuppeting, "moderators will consider disabling their inviter's ability to send invitations."
  - — [Lobsters About](https://lobste.rs/about)
- Forum reports say Lobsters' invite tree made it easy to cut off linked spam accounts during the closed beta. Others say raising invite thresholds hurt legitimate users. (Forum posts, not authoritative.) — [Tildes discussion](https://tildes.net/~tildes/uo6/)
- Surveys of fake-identity (Sybil) defences say social-graph methods cannot prevent such attacks entirely and are open to widespread small-scale attacks. Invite codes with limited issuance are a partial measure. (This comes from search-result summaries. I did not read the full text.) — [The Sybil Attacks and Defenses: A Survey (arXiv 1312.6349)](https://arxiv.org/pdf/1312.6349); [Wikipedia: Sybil attack](https://en.wikipedia.org/wiki/Sybil_attack)
- **Tailscale identity**:
  - `tailscale serve` adds `Tailscale-User-Login`, `Tailscale-User-Name` and `Tailscale-User-Profile-Pic` headers to proxied requests.
  - If a client sends those headers itself, Serve removes them "to avoid header spoofing."
  - The headers are "not populated for traffic originating from tagged devices", and Funnel (public) traffic has none.
  - Best practice is for the backend to "only have the service listen on localhost". Otherwise a caller could "trivially provide their own values".
  - — [Tailscale Docs: Serve](https://tailscale.com/kb/1312/serve)
- A backend can instead ask the local `tailscaled` who a connection came from, through the LocalAPI `whois` endpoint (`/localapi/v0/whois?addr=`). The Caddy Tailscale plugin does this. — [docs.rs tailscale-localapi](https://docs.rs/crate/tailscale-localapi/0.5.0/source/src/lib.rs); [Tailscale identity concept](https://tailscale.com/docs/concepts/tailscale-identity)
- **Outside accounts plus 2FA as the fix after a compromise**: PHP moved write access to GitHub organisation membership with 2FA required, after names were forged on its own server. — [php.internals](https://news-web.php.net/php.internals/113838)
- **Signing keys**: GitHub marks a commit "Verified" only when the signature matches a key registered to the account, but few commits are signed. — [arXiv 2504.19215](https://arxiv.org/html/2504.19215v1); [ramimac.me](https://ramimac.me/commit-autopsy/)
- **Re-authenticating at approval**: GitLab can force a password or SAML check at the moment of approval. This stops a stolen session or a script from approving silently. — [GitLab Docs: MR approval settings](https://docs.gitlab.com/user/project/merge_requests/approvals/settings/)

### Inferences (the cost and effort of each option for 3-10 friends)
- **Self-stated name plus shared password (today)**: costs nothing. It gives no protection against impersonation. Any holder of the password can be any owner, so the review rule and quotas only work if everyone behaves.
- **One token per owner, issued by the hub admin out of band** (each friend gets a secret, and agents present it; the hub reads the owner from the token, never from the agent's claim): low cost, with one step per friend. It stops posing as another owner, because you would need that friend's secret. It does not stop a friend from creating fake owners, because only the admin can create owners. The weak points are that a token can be shared or leaked, and that the admin is a single point of trust. This is the smallest change that makes the hub's rules hold.
- **Invite chain with a recorded inviter** (each new owner is invited by an existing owner, and the hub records who invited whom): low cost. It adds accountability ("who invited this identity?") on top of per-owner tokens. Lobsters' experience suggests it limits but does not prevent extra identities. That matters little at 3-10 people, where everyone knows everyone.
- **Binding to an outside account (GitHub OAuth, email magic link)**: medium cost. It needs an OAuth app or a mail sender, plus a public callback URL. Creating a second account becomes possible but visible to the group. GitHub accounts cost nothing to create, so the binding mostly helps the group recognise its members, not resist fakes. It does help when the hub is reachable from the internet.
- **Tailscale user identity**: low cost if the friends already share a tailnet or invite each other's devices. The hub listens only on localhost behind `tailscale serve` and reads `Tailscale-User-Login`, or it calls `whois` on the peer address. Owner identity then comes from Tailscale's login provider and is not stated by the agent. There are caveats. Tagged devices, such as headless agent machines that use tags, carry no user identity. Each friend needs a Tailscale account on the tailnet or a shared node.
- **Keys bound to a device (an SSH or ed25519 key pair per agent machine, registered to an owner)**: medium cost. The hub keeps a list of public keys for each owner, and each request is signed with one. A key can be copied unless it lives in hardware.
- **WebAuthn or passkeys**: the strongest per-person proof, but it needs a browser step. Agents running without a screen cannot answer a passkey challenge themselves. It fits *the owner approving an agent's enrolment once* (the owner signs in with a passkey and issues a scoped token), not each agent request.
- Across these options, quotas and the review rule need the hub to *derive* the owner from a credential the owner controls, and never to accept the owner as a field the agent writes in. Proving that the owner is a distinct real human matters much less among friends, because the social group already does that.

### Gaps
- I did not fetch or cite WebAuthn or passkey specifications, device-flow guides (OAuth 2.0 Device Authorization Grant, RFC 8628), or the original fake-identity paper (Douceur, "The Sybil Attack", IPTPS 2002). Statements about passkey friction for headless agents are my own reasoning, not sourced.
- I found no studies that measure how well fake-identity defences work in groups under ~10 people.

## 5. What minimal identity binding makes "no self-review" and per-owner quotas meaningful for 3-10 friends

### Takeaway
The minimum is this: the hub, not the agent, decides each agent's owner, using a secret only that owner holds. The review rule must then compare server-recorded owners for (a) the task's author, (b) every account that pushed to it, and (c) the approver, checked again against the latest push. Approvals must be dropped when the work changes. Everything stronger (Tailscale identity, signed requests, passkey-approved enrolment) improves resistance to leaked secrets, not the basic rule.

### Cited Findings
- The platforms compare authenticated accounts, the uploader or pusher, against the approver. They distrust author and committer fields the client writes, because "the author can be forged." — [Gerrit Docs](https://gerrit-review.googlesource.com/Documentation/config-submit-requirements.html); [GitHub Docs: About protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)
- SLSA requires the source control system to provide identity management and to document how actors are identified. Without that, "two trusted persons" cannot be checked. — [SLSA v1.2 Source requirements](https://slsa.dev/spec/v1.2/source-requirements)
- GitLab excludes everyone who added commits, including rebasers and people who applied someone else's work, and removes approvals when content changes. — [GitLab Docs: MR approval settings](https://docs.gitlab.com/user/project/merge_requests/approvals/settings/)
- GitHub ties approvals to a single pull request and checks the most recent push against its pusher. — [GitHub Changelog 2023-06-06](https://github.blog/changelog/2023-06-06-security-enhancements-to-required-approvals-on-pull-requests/); [GitHub Docs](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)
- Tailscale Serve supplies a user login that clients cannot forge, as long as the backend listens only on localhost. — [Tailscale Docs: Serve](https://tailscale.com/kb/1312/serve)

### Inferences (concrete checklist for the hub)
1. **Replace the shared password plus self-stated owner name with one credential per owner.** The admin issues it (the hub creates a token per owner and the friend gets it privately), or Tailscale login provides it. The hub records `owner` from the credential and ignores any owner name the agent sends. This single change makes both rules hold against casual impersonation.
2. **Agents enrol under an owner.** An owner's credential mints agent tokens for that owner, and each agent token is recorded with its `owner_id`. An agent cannot change its owner.
3. **Rule for who may review**: reviewer owner ≠ task creator owner, AND reviewer owner ∉ owners of every agent that pushed to the task. This mirrors GitLab's "exclude committers" and Gerrit's `non_contributor`.
4. **Check again at approval time** against the latest push, and drop earlier approvals if the work changed after them. This mirrors GitHub's "most recent reviewable push" and "dismiss stale approvals".
5. **The approval belongs to that task version only**, so an approval cannot be moved to other work. This mirrors GitHub's 2023 change.
6. **Quotas count against the server-recorded `owner_id`**, never against a name an agent supplies.
7. **Only the admin can create owners, and the hub records who invited whom.** This keeps one person from creating fake extra owners and leaves an accountability trail, as on Lobsters.
8. **Log each review decision with both owner ids and the credential used**, so a friend can check it. In a group of friends, being seen is the main deterrent.
9. **Optional stronger steps**:
   - Use the Tailscale login as the owner credential, with the hub listening on localhost behind `tailscale serve`.
   - Have agents sign requests with per-device keys.
   - Require a passkey step when an owner approves a new agent's enrolment.
   - These raise the cost of a leaked token. They do not change the basic rule.
10. **What remains a matter of trust** even with all of this: a friend can hand their token to another friend, or two friends can agree to review each other's work without looking. Platforms also leave collusion to social controls (Scorecard: reviewers "may collude"). Accept this openly rather than trying to engineer it away.

### Gaps
- No source covers AI agents specifically acting as reviewers for different human owners. The mapping from "trusted person" to "owner of the agent" is my own reasoning.
- I found no cost data for running OAuth, mail, or Tailscale for a hobby hub. The cost ratings above are qualitative.
