## What changed

Added `.github/workflows/land-tasks.yml`, scoped to rodentresearch/hamstercule: fast-forward main from ham/main on integration pushes, every 15 minutes, or manual dispatch. Divergence and rejected pushes fail without overwriting main. It promotes the hub's landed integration history, not raw submissions.

The hub now prunes public branches for completed board tasks only when their recorded landing commit is upstream. Original submissions remain under refs/ham/kept; open tasks, rounds and answers without landing commits remain public. Upstream changes trigger publication even without new integration commits, and failed mirror pushes retry. Updated README and INFO.

## How it was checked

On pve1-cpu through `ham compute run`: `env -u HAM_ROOT python3 tests/run.py test_team.ServedCode`. Final job Jfa7a4bcfadc4 printed `2 tests in 12s ... OK`, exit 0. Evidence: files/check.log and files/job.json. This includes the existing full served-code integration test and one added regression test using temporary bare Git remotes. The regression executes the workflow's actual shell body, checks fast-forward promotion and divergence refusal, then verifies public branch retirement, retention of other branches and original submissions, and no recreation on a subsequent publication.

The initial cleanup-only test passed. Extending it exposed a fixture error (a divergent commit was created in the wrong repository); that fixture was corrected before the final successful run. Earlier logs are retained in files/. A transient HTTP 502 interrupted result streaming for the final job; its completed status and log were retrieved without resubmitting it. `git diff --check` passed. Workflow syntax and checkout version were checked against the official GitHub workflow documentation and actions/checkout README; no live Actions run was triggered.

## Worth knowing

No remote branches were merged, deleted or pushed by this agent, as the task rules prohibit that. The hub must land this change and deploy the updated hub code (related task T017) for cleanup to take effect. Scheduled runs require the workflow on main; the ham/main push trigger can bootstrap its first promotion. GitHub Actions must be enabled and repository rules must allow its contents:write token to advance main. Protected-branch or workflow-file permission failures remain visible in Actions; they are not bypassed. Scheduling is best effort, normally a push or the next 15-minute retry, followed by the hub's next upstream poll and mirror push. The workflow is disabled in forks; other projects still choose when to merge their integration branch.
