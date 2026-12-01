## What changed

Extended the existing GitHub mirror cleanup: completed answer tasks retire immediately, since their accepted results live on ham/state. Failed-attempt ham/try branches retire alongside completed task branches. Code tasks still require their recorded landing to reach upstream. Local submissions and retry refs remain available; open, unknown, unlanded code tasks and rounds remain public.

The existing main fast-forward workflow is retained. Updated README and INFO and added one regression test in tests/test_team.py. No live remote was changed: publication and deployment belong to the hub. The running hub must load this change before the new cleanup takes effect.

## How it was checked

Ran through ham compute run (job J6e67b9deac4f): `env -u HAM_ROOT python3 tests/run.py -j 2 test_team.ServedCode.test_completed_answers_and_landed_retries_retire_but_keep_local_evidence test_team.ServedCode.test_completed_task_branches_retire_only_after_their_landing_reaches_upstream`. Output: two tests, OK, exit 0. The tests use temporary bare Git repositories, exercise mirror publication and deletion, preserve local refs, protect unfinished tasks, and run the existing fast-forward workflow including divergence refusal.

An initial run passed the existing test but failed the new fixture because its upstream had not advanced; corrected the fixture to explicitly accept the landed commit, then reran both successfully. `git diff --check` also passed. Test output is in files/verification.txt.
