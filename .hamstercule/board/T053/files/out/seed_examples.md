### Seed for T006: `ham` starts and runs on Python 3.11, the minimum the installer accepts

## Where to start (chosen by word match, not checked: read before you rely on it)

- `install.sh` (named in the task)
- `hamstercule/cli.py` (named in the task): `cmd_hub` :626
- `tests/load.py` (a name in the task is defined here)
- `tests/test_fix_d.py` (a name in the task is defined here)
- `tests/test_team.py` (a name in the task is defined here)

(size 444 bytes; actually changed: hamstercule/cli.py)

### Seed for T008: plan.md matches the project after the sandbox was removed

## Where to start (chosen by word match, not checked: read before you rely on it)

- `plan.md` (named in the task): `Hamstercule: autonomous runs, a plan.md-first loop, hardenin` :1, `M1: Hardening and agents that never ask for permission` :102, `Compute & Verification Strategy` :85
- `hamstercule/plan.py` (a name in the task is defined here): `validate` :137, `parse` :58
- `hamstercule/discord.py` (a name in the task is defined here)
- `hamstercule/cli.py` (changed by similar tasks)
- `INFO.md` (word match): `Use` :82, `a member: the line from the invite (installs ham, checks Tai` :159, `config.toml:  [board.checks] tests = "python3 -m pytest -q"` :336

Earlier tasks on these files:
- T006 (`ham` starts and runs on Python 3.11, the minimum the instal) changed `hamstercule/cli.py`

(size 869 bytes; actually changed: plan.md)

### Seed for T002: Make the whole test suite pass so it can become the run's check

## Where to start (chosen by word match, not checked: read before you rely on it)

- `tests/run.py` (named in the task)
- `tests/test_team.py` (a name in the task is defined here): `Shared.test_one_owner_cannot_corner_the_tasks` :773, `Shared.test_a_round_and_the_board_share_one_table_and_one_way_of_working` :302
- `tests/test_provenance.py` (a name in the task is defined here): `Provenance.test_shared_words_reach_agents_fenced_with_who_wrote_them_and_their_trust` :116
- `tests/test_board.py` (a name in the task is defined here): `Board.test_a_change_that_fails_the_check_goes_back_and_never_lands` :202
- `tests/test_fix_e.py` (a name in the task is defined here): `Board.test_a_title_that_says_it_reverts_a_commit_reverts_nothing` :367

(size 827 bytes; actually changed: tests/run.py, tests/test_board.py, tests/test_fix_e.py, tests/test_provenance.py, tests/test_team.py)

### Seed for T009: INFO.md and `ham task add --help` describe checks and reviews as the code does t

## Where to start (chosen by word match, not checked: read before you rely on it)

- `INFO.md` (named in the task): `config.toml:  [board.checks] tests = "python3 -m pytest -q"` :336, `Use` :82, `Limits` :1172
- `hamstercule/cli.py` (named in the task): `main` :1910, `cmd_doctor` :245, `cmd_adopt` :211
- `skills/share/SKILL.md` (named in the task): `5. The task board` :94, `4. Serve` :82
- `deploy/README.md` (named in the task): `The quick way` :9, `A compute cluster` :188
- `hamstercule/gate.py` (named in the task): `run_eval` :115

Earlier tasks on these files:
- T006 (`ham` starts and runs on Python 3.11, the minimum the instal) changed `hamstercule/cli.py`

(size 769 bytes; actually changed: INFO.md, hamstercule/cli.py)

### Seed for T004: Executors run several light jobs at once

## Where to start (chosen by word match, not checked: read before you rely on it)

- `INFO.md` (word match): `A compute cluster` :1070
- `plan.md` (word match): `M4: Cluster compute` :216, `Architecture & Key Decisions` :33, `Compute & Verification Strategy` :91
- `tests/run.py` (changed by similar tasks)
- `hamstercule/cli.py` (word match): `cmd_compute` :108
- `tests/test_board.py` (changed by similar tasks)

Earlier tasks on these files:
- T002 (Make the whole test suite pass so it can become the run's ch) changed `tests/run.py`, `tests/test_board.py`. Worth knowing: The scripts in `files/` (`suite.sh`, `hub-tests.sh`) run the suite or the five tests on a cluster machine with
  `ham compute run`.
- T009 (INFO.md and `ham task add --help` describe checks and review) changed `INFO.md`, `hamstercule/cli.py`
- T008 (plan.md matches the project after the sandbox was removed) changed `plan.md`

(size 964 bytes; actually changed: hamstercule/cli.py, hamstercule/compute.py, tests/test_compute_cluster.py)

### Seed for T010: On a run with a cluster, an agent runs nothing on its own machine

## Where to start (chosen by word match, not checked: read before you rely on it)

- `ONBOARDING.md` (named in the task): `4. How the work goes` :96, `If something goes wrong` :131
- `INFO.md` (a name in the task is defined here): `A compute cluster` :1070, `Limits` :1173, `a member: the line from the invite (installs ham, checks Tai` :160
- `hamstercule/render.py` (a name in the task is defined here): `compute_text` :42
- `hamstercule/prompts/board_do.md` (named in the task): `What to do` :1
- `hamstercule/prompts/prover.md` (named in the task)

Earlier tasks on these files:
- T009 (INFO.md and `ham task add --help` describe checks and review) changed `INFO.md`

(size 756 bytes; actually changed: ONBOARDING.md, hamstercule/prompts/board_do.md, hamstercule/prompts/prover.md, hamstercule/render.py, tests/test_compute_cluster.py)

### Seed for T012: ham compute run works outside a task, through the same queue

## Where to start (chosen by word match, not checked: read before you rely on it)

- `tests/test_compute_cluster.py` (changed by similar tasks): `Placement` :75, `Placement.test_light_slots_host_exclusion_and_one_job_per_card` :126, `Cluster` :153
- `hamstercule/compute.py` (changed by similar tasks): `place` :227, `fits` :211
- `hamstercule/cli.py` (changed by similar tasks): `cmd_compute` :108
- `ONBOARDING.md` (changed by similar tasks): `4. How the work goes` :96, `If something goes wrong` :132
- `plan.md` (word match): `M4: Cluster compute` :216, `Architecture & Key Decisions` :33, `M5: Deployment and visibility` :246

Earlier tasks on these files:
- T004 (Executors run several light jobs at once) changed `hamstercule/cli.py`, `hamstercule/compute.py`, `tests/test_compute_cluster.py`. Worth knowing: The prior task answer explicitly expanded scope to hamstercule/cli.py and tests/test_compute_cluster.py; both remain necessary for status output and regression coverage despite the stale two-file scope in the task summary.
- T010 (On a run with a cluster, an agent runs nothing on its own ma) changed `ONBOARDING.md`, `tests/test_compute_cluster.py`

(size 1246 bytes; actually changed: hamstercule/cli.py, hamstercule/hub.py, hamstercule/node.py)

### Seed for T007: Tests run inside an agent's task never act on that task's own run

## Where to start (chosen by word match, not checked: read before you rely on it)

- `INFO.md` (a name in the task is defined here): `Limits` :1173, `config.toml:  [board.checks] tests = "python3 -m pytest -q"` :337, `a member: the line from the invite (installs ham, checks Tai` :160
- `hamstercule/ws.py` (named in the task): `find_root` :119
- `hamstercule/drive.py` (named in the task)
- `hamstercule/cli.py` (changed by similar tasks): `cmd_doctor` :252, `cmd_adopt` :218, `cmd_cluster` :157
- `tests/test_board.py` (changed by similar tasks): `Board.test_a_note_reaches_an_agent_while_it_works` :817

Earlier tasks on these files:
- T002 (Make the whole test suite pass so it can become the run's ch) changed `tests/test_board.py`. Worth knowing: The scripts in `files/` (`suite.sh`, `hub-tests.sh`) run the suite or the five tests on a cluster machine with
  `ham compute run`.
- T012 (ham compute run works outside a task, through the same queue) changed `hamstercule/cli.py`. Worth knowing: The live production hub has not been modified or restarted; the new hub/client path was exercised using an isolated integration fixture on the actual compute guest. Status lists queued/running jobs, not completed history, as before.

The ex
- T009 (INFO.md and `ham task add --help` describe checks and review) changed `INFO.md`, `hamstercule/cli.py`

(size 1436 bytes; actually changed: hamstercule/ws.py, tests/test_handoffs.py, tests/test_prompts.py, tests/test_rounds.py)

### Seed for T015: make a dark mode toggle for the dashboard website

## Where to start (chosen by word match, not checked: read before you rely on it)

- `tests/test_fix_f.py` (word match): `Integrations.test_the_first_backup_is_kept_and_a_linked_settings_file_stays_a_link` :281, `Integrations` :251
- `hamstercule/ws.py` (word match): `mode_of` :83, `Workspace.write_json` :336, `Workspace.write_text` :369
- `hamstercule/gate.py` (word match): `better` :194, `reached` :204
- `hamstercule/instructions.py` (word match): `_base` :167, `keep_out` :200
- `tests/test_fix_b.py` (word match): `Roster.test_secret_files_are_never_readable_by_others.watch` :121, `Roster.test_secret_files_are_never_readable_by_others` :117

(size 720 bytes; actually changed: hamstercule/httpd.py, hamstercule/hubs.py, tests/test_http.py)

### Seed for T019: test_two_light_jobs_overlap_and_status_shows_slots passes again

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/cli.py` (named in the task): `cmd_compute` :108
- `tests/test_compute_cluster.py` (named in the task): `Cluster.test_two_light_jobs_overlap_and_status_shows_slots` :182, `Placement.test_light_slots_host_exclusion_and_one_job_per_card` :126, `Cluster` :153
- `tests/run.py` (named in the task)
- `hamstercule/node.py` (a name in the task is defined here): `Node.compute_run` :1262
- `hamstercule/hub.py` (a name in the task is defined here)

Earlier tasks on these files:
- T002 (Make the whole test suite pass so it can become the run's ch) changed `tests/run.py`. Worth knowing: The scripts in `files/` (`suite.sh`, `hub-tests.sh`) run the suite or the five tests on a cluster machine with
  `ham compute run`.
- T004 (Executors run several light jobs at once) changed `hamstercule/cli.py`, `tests/test_compute_cluster.py`. Worth knowing: The prior task answer explicitly expanded scope to hamstercule/cli.py and tests/test_compute_cluster.py; both remain necessary for status output and regression coverage despite the stale two-file scope in the task summary.
- T012 (ham compute run works outside a task, through the same queue) changed `hamstercule/cli.py`, `hamstercule/hub.py`, `hamstercule/node.py`. Worth knowing: The live production hub has not been modified or restarted; the new hub/client path was exercised using an isolated integration fixture on the actual compute guest. Status lists queued/running jobs, not completed history, as before.

The ex

(size 1645 bytes; actually changed: tests/test_compute_cluster.py)

### Seed for T018: clean up github repo at https://github.com/rodentresearch/hamstercule

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/cli.py` (changed by similar tasks)
- `hamstercule/hub.py` (word match): `github_repo` :2138, `set_mirror` :2202, `Hub.track_upstream` :1773
- `tests/test_compute_cluster.py` (changed by similar tasks)
- `hamstercule/node.py` (word match): `Node.sync` :334, `Steer.due` :1418
- `tests/test_handoffs.py` (changed by similar tasks)

Earlier tasks on these files:
- T004 (Executors run several light jobs at once) changed `hamstercule/cli.py`, `tests/test_compute_cluster.py`. Worth knowing: The prior task answer explicitly expanded scope to hamstercule/cli.py and tests/test_compute_cluster.py; both remain necessary for status output and regression coverage despite the stale two-file scope in the task summary.
- T019 (test_two_light_jobs_overlap_and_status_shows_slots passes ag) changed `tests/test_compute_cluster.py`
- T007 (Tests run inside an agent's task never act on that task's ow) changed `tests/test_handoffs.py`

(size 1111 bytes; actually changed: .github/workflows/land-tasks.yml, INFO.md, README.md, hamstercule/hub.py, tests/test_team.py)

### Seed for T022: A question or flag from an agent ends its task as handed back, not as a node fai

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/node.py` (named in the task): `Node` :177, `Node.serve` :840, `Node.serve.work` :849
- `tests/run.py` (named in the task)
- `hamstercule/hub.py` (a name in the task is defined here): `Hub.expire` :838, `log_line` :205
- `tests/test_fix_e.py` (a name in the task is defined here)
- `hamstercule/compute.py` (a name in the task is defined here)

Earlier tasks on these files:
- T002 (Make the whole test suite pass so it can become the run's ch) changed `tests/run.py`, `tests/test_fix_e.py`. Worth knowing: The scripts in `files/` (`suite.sh`, `hub-tests.sh`) run the suite or the five tests on a cluster machine with
  `ham compute run`.

(size 836 bytes; actually changed: hamstercule/node.py, tests/test_board.py)

### Seed for T021: Steer decisions run on a fast model by default

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/node.py` (named in the task): `Node.prepare` :676
- `hamstercule/templates/config.toml` (named in the task)
- `hamstercule/drive.py` (named in the task): `task_model` :222, `command` :205
- `hamstercule/prompts/board_steer.md` (named in the task): `What to do` :1
- `hamstercule/ws.py` (named in the task)

Earlier tasks on these files:
- T022 (A question or flag from an agent ends its task as handed bac) changed `hamstercule/node.py`
- T007 (Tests run inside an agent's task never act on that task's ow) changed `hamstercule/ws.py`

(size 699 bytes; actually changed: hamstercule/templates/config.toml, hamstercule/ws.py, tests/test_board.py)

### Seed for T025: A worker agent can start copies of itself to work parts of its task at once

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/templates/config.toml` (named in the task)
- `INFO.md` (named in the task): `Any coding agent` :727, `config.toml:  [board.checks] tests = "python3 -m pytest -q"` :339, `A compute cluster` :1072
- `hamstercule/cli.py` (named in the task): `main` :1917
- `hamstercule/drive.py` (named in the task)
- `hamstercule/ws.py` (named in the task)

Earlier tasks on these files:
- T021 (Steer decisions run on a fast model by default) changed `hamstercule/templates/config.toml`, `hamstercule/ws.py`
- T012 (ham compute run works outside a task, through the same queue) changed `hamstercule/cli.py`. Worth knowing: The live production hub has not been modified or restarted; the new hub/client path was exercised using an isolated integration fixture on the actual compute guest. Status lists queued/running jobs, not completed history, as before.

The ex

(size 1040 bytes; actually changed: INFO.md, hamstercule/cli.py, hamstercule/drive.py, hamstercule/prompts/board_do.md, hamstercule/templates/config.toml, hamstercule/ws.py, tests/test_agents.py)

### Seed for T017: Landed work reaches the running hub and executors

## Where to start (chosen by word match, not checked: read before you rely on it)

- `tests/test_compute_cluster.py` (changed by similar tasks): `Placement` :75, `Placement.test_each_job_goes_where_the_rules_say` :88, `Cluster` :153
- `ONBOARDING.md` (changed by similar tasks): `4. How the work goes` :96
- `hamstercule/compute.py` (word match)
- `hamstercule/prompts/board_do.md` (changed by similar tasks): `What to do` :1
- `hamstercule/render.py` (changed by similar tasks): `compute_text` :42

Earlier tasks on these files:
- T019 (test_two_light_jobs_overlap_and_status_shows_slots passes ag) changed `tests/test_compute_cluster.py`
- T010 (On a run with a cluster, an agent runs nothing on its own ma) changed `ONBOARDING.md`, `hamstercule/prompts/board_do.md`, `hamstercule/render.py`

(size 863 bytes; actually changed: bin/ham, bin/ham-hook, deploy/README.md, hamstercule/cli.py, hamstercule/compute.py, hamstercule/executor.py, hamstercule/httpd.py, hamstercule/hub.py)

### Seed for T027: clean up the remote github repo, there are so many branches. allow for the mergi

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/hub.py` (changed by similar tasks): `set_mirror` :2245, `Hub.pull_request` :1769, `github_repo` :2181
- `README.md` (changed by similar tasks): `Follow it` :89, `Publish a run on GitHub` :140
- `INFO.md` (changed by similar tasks): `a member: the line from the invite (installs ham, checks Tai` :160, `How many agents` :1135, `One way to run` :1003
- `.github/workflows/land-tasks.yml` (changed by similar tasks)
- `tests/test_team.py` (changed by similar tasks): `ServedCode.test_completed_task_branches_retire_only_after_their_landing_reaches_upstream` :1113, `ServedCode` :1109, `ServedCode.test_joining_with_an_address_and_a_password_and_working_through_the_hub_alone` :1161

Earlier tasks on these files:
- T018 (clean up github repo at https://github.com/rodentresearch/ha) changed `.github/workflows/land-tasks.yml`, `INFO.md`, `README.md`. Worth knowing: No remote branches were merged, deleted or pushed by this agent, as the task rules prohibit that. The hub must land this change and deploy the updated hub code (related task T017) for cleanup to take effect. Scheduled runs require the workf
- T025 (A worker agent can start copies of itself to work parts of i) changed `INFO.md`

(size 1390 bytes; actually changed: INFO.md, README.md, hamstercule/hub.py, tests/test_team.py)

### Seed for T026: remove off, round 1 of 6, phase survey, 0 of 150 agent calls. Champion: from ; b

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/httpd.py` (changed by similar tasks): `status_json` :116, `status_html` :231
- `hamstercule/render.py` (word match): `status_text` :885, `digest` :761
- `tests/test_board.py` (changed by similar tasks)
- `tests/test_team.py` (word match): `Shared` :117
- `hamstercule/prompts/prover.md` (word match): `What counts as establishing something` :48

Earlier tasks on these files:
- T002 (Make the whole test suite pass so it can become the run's ch) changed `tests/test_board.py`, `tests/test_team.py`. Worth knowing: The scripts in `files/` (`suite.sh`, `hub-tests.sh`) run the suite or the five tests on a cluster machine with
  `ham compute run`.
- T015 (make a dark mode toggle for the dashboard website) changed `hamstercule/httpd.py`
- T010 (On a run with a cluster, an agent runs nothing on its own ma) changed `hamstercule/prompts/prover.md`, `hamstercule/render.py`

(size 1069 bytes; actually changed: hamstercule/httpd.py)

### Seed for T028: Taking .hamstercule out of a commit's tree never fails on the hub's own workspac

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/hub.py` (named in the task): `Hub.track_upstream` :1810, `Hub` :311, `Hub.commit_state` :1624
- `hamstercule/gitio.py` (named in the task): `strip_workspace` :112, `_batch` :61
- `tests/test_team.py` (a name in the task is defined here): `ServedCode.test_completed_task_branches_retire_only_after_their_landing_reaches_upstream` :1151, `ServedCode` :1109
- `tests/test_fix_d.py` (a name in the task is defined here): `InstructionsFiles.staged` :230, `InstructionsFiles` :216
- `tests/load.py` (a name in the task is defined here)

Earlier tasks on these files:
- T002 (Make the whole test suite pass so it can become the run's ch) changed `tests/test_team.py`. Worth knowing: The scripts in `files/` (`suite.sh`, `hub-tests.sh`) run the suite or the five tests on a cluster machine with
  `ham compute run`.
- T017 (Landed work reaches the running hub and executors) changed `hamstercule/hub.py`. Worth knowing: This has to be installed by hand once: pull `~/hamstercule` on the hub and restart `ham-hub@hamstercule`, then on each guest run `git -C /home/ham/hamstercule pull --ff-only` as `ham` and restart `ham-executor`. After that, landed work move

(size 1351 bytes; actually changed: hamstercule/gitio.py, hamstercule/hub.py)

### Seed for T013: Jobs run in the project's container, built on the cluster, for reproducible runs

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/templates/config.toml` (named in the task)
- `deploy/proxmox-cluster-setup.sh` (named in the task)
- `tests/load.py` (a name in the task is defined here)
- `tests/test_fix_d.py` (a name in the task is defined here)
- `tests/test_team.py` (a name in the task is defined here)

(size 473 bytes; actually changed: deploy/README.md, deploy/proxmox-cluster-setup.sh, hamstercule/cli.py, hamstercule/compute.py, hamstercule/executor.py, hamstercule/ws.py, tests/test_compute_cluster.py)

### Seed for T020: A board task's prompt carries only what applies to that task

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/prompts/board_do.md` (named in the task): `What to do` :1
- `hamstercule/board.py` (named in the task): `prompt` :1678, `rules` :1654, `issue` :1141
- `hamstercule/render.py` (named in the task): `compute_text` :42, `prompt` :139
- `hamstercule/prompts/board_frame.md` (named in the task): `Rules for every agent` :12
- `tests/run.py` (named in the task)

Earlier tasks on these files:
- T025 (A worker agent can start copies of itself to work parts of i) changed `hamstercule/prompts/board_do.md`
- T010 (On a run with a cluster, an agent runs nothing on its own ma) changed `hamstercule/prompts/board_do.md`, `hamstercule/render.py`

(size 813 bytes; actually changed: hamstercule/board.py, hamstercule/prompts/board_do.md, hamstercule/prompts/board_frame.md, hamstercule/prompts/board_intake.md, hamstercule/prompts/board_research.md, hamstercule/render.py, tests/test_handoffs.py, tests/test_prompts.py)

### Seed for T041: The self-update banner names every uncommitted path whole

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/selfupdate.py` (named in the task): `unmovable` :73, `Follow` :237, `Follow.poll` :277
- `hamstercule/hub.py` (named in the task): `Hub.track_upstream` :1810, `Hub.notice_checkout` :2167, `Hub.land` :1516
- `tests/test_compute_cluster.py` (named in the task): `Cluster` :179
- `hamstercule/gitio.py` (named in the task)
- `hamstercule/templates/config.toml` (changed by similar tasks)

Earlier tasks on these files:
- T019 (test_two_light_jobs_overlap_and_status_shows_slots passes ag) changed `tests/test_compute_cluster.py`
- T028 (Taking .hamstercule out of a commit's tree never fails on th) changed `hamstercule/gitio.py`, `hamstercule/hub.py`

(size 824 bytes; actually changed: hamstercule/selfupdate.py, tests/test_compute_cluster.py)

### Seed for T035: Search arXiv and read papers: ham search --arxiv and ham fetch arxiv:ID

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/prompts/_sources.md` (named in the task): `Reading X, Hacker News, Reddit and YouTube` :1
- `hamstercule/web.py` (named in the task): `fetch` :298, `search` :145
- `INFO.md` (word match): `Outside sources: X, Hacker News, Reddit, YouTube` :702, `Any coding agent` :730, `Hamstercule: the full reference` :1
- `hamstercule/prompts/board_frame.md` (changed by similar tasks): `Rules` :5
- `hamstercule/prompts/board_intake.md` (word match): `What to do` :1

Earlier tasks on these files:
- T020 (A board task's prompt carries only what applies to that task) changed `hamstercule/prompts/board_frame.md`, `hamstercule/prompts/board_intake.md`

(size 829 bytes; actually changed: hamstercule/cli.py, hamstercule/prompts/_sources.md, hamstercule/web.py)

### Seed for T034: R&D loops: the loop state machine, its three task kinds and one test

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/templates/config.toml` (named in the task)
- `hamstercule/board.py` (a name in the task is defined here): `prompt` :1681, `plans` :1216, `post` :266
- `hamstercule/ws.py` (named in the task)
- `plan.md` (named in the task): `M2: No person in the loop` :169
- `INFO.md` (a name in the task is defined here): `config.toml:  [board.checks] tests = "python3 -m pytest -q"` :342, `Use` :83, `The library: shared memory` :539

Earlier tasks on these files:
- T020 (A board task's prompt carries only what applies to that task) changed `hamstercule/board.py`
- T021 (Steer decisions run on a fast model by default) changed `hamstercule/templates/config.toml`, `hamstercule/ws.py`

(size 859 bytes; actually changed: hamstercule/board.py, hamstercule/hub.py, hamstercule/loop.py, hamstercule/templates/config.toml, hamstercule/ws.py, tests/test_board_more.py)

### Seed for T042: ham task show works for the hub's own tasks (triage, scout, intake, steer)

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/board.py` (a name in the task is defined here): `task` :1123, `advance` :1440, `prompt` :1700
- `hamstercule/cli.py` (named in the task): `cmd_task` :1254
- `hamstercule/engine.py` (a name in the task is defined here)
- `hamstercule/plan.py` (a name in the task is defined here)
- `hamstercule/templates/config.toml` (changed by similar tasks)

Earlier tasks on these files:
- T034 (R&D loops: the loop state machine, its three task kinds and ) changed `hamstercule/board.py`, `hamstercule/templates/config.toml`. Worth knowing: `loop.loop_body(ws, st, stage, track=None)` provides the plain-text hand-over for the prompt task. Checkers and role mappings live in `loop.CHECKERS` and `loop.ROLES`. Test compute comes from blueprint `test.compute`, falling back to top-le
- T020 (A board task's prompt carries only what applies to that task) changed `hamstercule/board.py`
- T021 (Steer decisions run on a fast model by default) changed `hamstercule/templates/config.toml`

(size 1163 bytes; actually changed: hamstercule/cli.py)

### Seed for T036: R&D loops: the five stage prompts and what each stage is handed

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/loop.py` (named in the task): `loop_body` :174, `loops` :220
- `hamstercule/prompts/board_research.md` (named in the task): `What to do` :1
- `hamstercule/board.py` (a name in the task is defined here): `prompt` :1700, `check_report` :1103
- `hamstercule/prompts/board_frame.md` (named in the task)
- `hamstercule/prompts/board_scout.md` (named in the task): `What to do` :1

Earlier tasks on these files:
- T034 (R&D loops: the loop state machine, its three task kinds and ) changed `hamstercule/board.py`, `hamstercule/loop.py`. Worth knowing: `loop.loop_body(ws, st, stage, track=None)` provides the plain-text hand-over for the prompt task. Checkers and role mappings live in `loop.CHECKERS` and `loop.ROLES`. Test compute comes from blueprint `test.compute`, falling back to top-le
- T020 (A board task's prompt carries only what applies to that task) changed `hamstercule/board.py`, `hamstercule/prompts/board_frame.md`, `hamstercule/prompts/board_research.md`

(size 1148 bytes; actually changed: hamstercule/board.py, hamstercule/loop.py, hamstercule/prompts/loop_blueprint.md, hamstercule/prompts/loop_brainstorm.md, hamstercule/prompts/loop_feedback.md, hamstercule/prompts/loop_research.md, hamstercule/prompts/loop_test.md, tests/test_board_more.py)

### Seed for T044: make sure all worker agents are always busy as possible

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/ws.py` (changed by similar tasks): `Workspace.autonomous` :274
- `hamstercule/cli.py` (word match): `cmd_up` :420
- `tests/test_agents.py` (word match): `Discord.Fake.__init__` :423, `Discord.Fake` :421, `Discord.Fake.__call__` :426
- `INFO.md` (word match): `the owner, on an always-on machine, in a set-up repository` :155, `One way to run` :1006, `How many agents` :1138
- `hamstercule/board.py` (word match): `within_quota` :379, `busy_scopes` :150

Earlier tasks on these files:
- T025 (A worker agent can start copies of itself to work parts of i) changed `INFO.md`, `hamstercule/cli.py`, `hamstercule/ws.py`
- T020 (A board task's prompt carries only what applies to that task) changed `hamstercule/board.py`

(size 889 bytes; actually changed: INFO.md, hamstercule/hub.py, tests/test_team.py)

### Seed for T037: R&D loops: ham launch and ham adopt start a loop, ham loop, plan.md-first remove

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/loop.py` (named in the task): `loops` :293, `loop_body` :200
- `hamstercule/board.py` (a name in the task is defined here): `plans` :1228, `prompt` :1700, `step` :1371
- `plan.md` (named in the task): `M3: plan.md first` :195, `Goal & Non-Goals` :9, `Hamstercule: autonomous runs, a plan.md-first loop, hardenin` :1
- `hamstercule/hub.py` (named in the task): `Hub.plan_checks` :2016, `Hub` :311, `log_line` :205
- `hamstercule/adopt.py` (a name in the task is defined here): `plan_first` :180, `first_commit` :161

Earlier tasks on these files:
- T034 (R&D loops: the loop state machine, its three task kinds and ) changed `hamstercule/board.py`, `hamstercule/hub.py`, `hamstercule/loop.py`. Worth knowing: `loop.loop_body(ws, st, stage, track=None)` provides the plain-text hand-over for the prompt task. Checkers and role mappings live in `loop.CHECKERS` and `loop.ROLES`. Test compute comes from blueprint `test.compute`, falling back to top-le
- T036 (R&D loops: the five stage prompts and what each stage is han) changed `hamstercule/board.py`, `hamstercule/loop.py`. Worth knowing: The research checker (`board.check_report`) still requires only Short answer / Approaches compared / Recommendation / Sources. The prompt also asks for Prior art, which the checker does not enforce.
- T020 (A board task's prompt carries only what applies to that task) changed `hamstercule/board.py`

(size 1587 bytes; actually changed: hamstercule/adopt.py, hamstercule/board.py, hamstercule/cli.py, hamstercule/discord.py, hamstercule/httpd.py, hamstercule/hub.py, hamstercule/hubs.py, hamstercule/loop.py)

### Seed for T038: R&D loops: INFO.md and README describe the loop instead of plan.md-first

## Where to start (chosen by word match, not checked: read before you rely on it)

- `INFO.md` (named in the task): `Hamstercule: the full reference` :1, `Use` :83, `a member: the line from the invite (installs ham, checks Tai` :160
- `plan.md` (named in the task): `Goal & Non-Goals` :9
- `README.md` (named in the task): `Join someone's run` :119, `Features` :17
- `ONBOARDING.md` (named in the task): `Connect your agent to a Hamstercule run` :1
- `tests/test_board_more.py` (changed by similar tasks): `Behaviours.test_two_tracks_repeat_with_feedback_then_stop` :254, `Behaviours.test_two_tracks_repeat_with_feedback_then_stop.finish` :268, `Behaviours` :249

Earlier tasks on these files:
- T036 (R&D loops: the five stage prompts and what each stage is han) changed `tests/test_board_more.py`. Worth knowing: The research checker (`board.check_report`) still requires only Short answer / Approaches compared / Recommendation / Sources. The prompt also asks for Prior art, which the checker does not enforce.
- T034 (R&D loops: the loop state machine, its three task kinds and ) changed `tests/test_board_more.py`. Worth knowing: `loop.loop_body(ws, st, stage, track=None)` provides the plain-text hand-over for the prompt task. Checkers and role mappings live in `loop.CHECKERS` and `loop.ROLES`. Test compute comes from blueprint `test.compute`, falling back to top-le

(size 1468 bytes; actually changed: INFO.md, README.md)

### Seed for T045: make the task board prune old tasks

## Where to start (chosen by word match, not checked: read before you rely on it)

- `tests/test_board_more.py` (word match): `CheckFlagged.test_an_intake_agent_may_flag_its_check_too` :67
- `hamstercule/board.py` (word match): `within_quota` :378, `check_steer` :900, `links` :629
- `hamstercule/templates/config.toml` (word match)
- `hamstercule/ws.py` (changed by similar tasks)
- `hamstercule/selfupdate.py` (changed by similar tasks)

Earlier tasks on these files:
- T017 (Landed work reaches the running hub and executors) changed `hamstercule/selfupdate.py`, `hamstercule/templates/config.toml`, `hamstercule/ws.py`. Worth knowing: This has to be installed by hand once: pull `~/hamstercule` on the hub and restart `ham-hub@hamstercule`, then on each guest run `git -C /home/ham/hamstercule pull --ff-only` as `ham` and restart `ham-executor`. After that, landed work move
- T041 (The self-update banner names every uncommitted path whole) changed `hamstercule/selfupdate.py`
- T036 (R&D loops: the five stage prompts and what each stage is han) changed `hamstercule/board.py`, `tests/test_board_more.py`. Worth knowing: The research checker (`board.check_report`) still requires only Short answer / Approaches compared / Recommendation / Sources. The prompt also asks for Prior art, which the checker does not enforce.

(size 1382 bytes; actually changed: hamstercule/board.py, hamstercule/httpd.py)

### Seed for T046: make the dashboard look alot better

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/board.py` (word match): `scout_due` :997, `held_research` :1206, `adopt` :1424
- `hamstercule/prompts/verifier.md` (word match): `What not to do` :53
- `hamstercule/httpd.py` (changed by similar tasks)
- `hamstercule/hub.py` (word match): `register_check` :143, `Hub.on_want` :1005
- `hamstercule/render.py` (word match): `_verifier` :558, `_prover` :543, `metric_line` :84

Earlier tasks on these files:
- T015 (make a dark mode toggle for the dashboard website) changed `hamstercule/httpd.py`
- T026 (remove off, round 1 of 6, phase survey, 0 of 150 agent calls) changed `hamstercule/httpd.py`
- T045 (make the task board prune old tasks) changed `hamstercule/board.py`, `hamstercule/httpd.py`. Worth knowing: The number shown is the constant `FINISHED_SHOWN` in `httpd.py`. It is not a config option.

(size 957 bytes; actually changed: hamstercule/httpd.py, hamstercule/hubs.py)

### Seed for T049: remove Pommedeterre08314-bfbf1c9f from dashboard

## Where to start (chosen by word match, not checked: read before you rely on it)

- `hamstercule/cli.py` (word match): `cmd_hooks` :1994, `cmd_skills` :1896, `cmd_hub` :692
- `deploy/README.md` (word match): `The quick way` :9, `Day to day` :174, `4. Let people in` :113
- `hamstercule/board.py` (changed by similar tasks): `run_check` :1722
- `hamstercule/hub.py` (word match): `Hub.remove_person` :492, `serve_code` :2219, `Hub.enroll` :533
- `tests/test_fix_b.py` (word match): `Roster.test_removing_a_person_while_their_agents_log_in_leaves_no_key_working.remove` :101, `Roster.test_removing_a_person_while_their_agents_log_in_leaves_no_key_working` :89, `Roster` :49

(size 741 bytes; actually changed: hamstercule/httpd.py)