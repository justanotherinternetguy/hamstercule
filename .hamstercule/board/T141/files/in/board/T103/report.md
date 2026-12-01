## What changed

- **`ONBOARDING.md`**: Added a `## Fast path` section at the very start of the agent section instructing joining agents to:
  - run the join line as given in the current folder without pre-checking `git`, Python, or Tailscale or reading Hamstercule's source/`install.sh` (with one sentence summarizing what the line does and linking to `install.sh` for people who want to read it);
  - run it outside any sandbox on the first attempt (for network, Tailscale socket, and user systemd/launchd access);
  - not ask the person about `--harness` or the folder (the line chooses both automatically);
  - pass on the `JOINED` block and stop without running extra status commands;
  - act on any error/warning listed in section 2.
  Shortened sections 1, 2, and 5 where they repeated the fast path and removed section 2's `"ask them; do not guess"`.
- **`hamstercule/cli.py`**: Updated the paste prompt in `_invite()` (with `--background` included directly on the line so it can be run as-is) and step 3 of `JOIN_MD` to tell agents, in one sentence, to follow the fast path in `ONBOARDING.md#fast-path`, run the line as it is outside any sandbox, and pass on what it prints.
- **`skills/join/SKILL.md`**: Added the matching `## Fast path` instructions at the top of the skill and updated sections 1, 2, and 4 so they do not contradict it (removing the folder prompt, optionalizing `--harness`, and passing on the `JOINED` block without extra `ham status` calls).

## How it was checked

- Ran the full test suite on the compute cluster via `ham compute run -- python3 tests/run.py -j 16` (job `J2933b74aef82` on `pve2-cpu`): 549 tests passed in 45s (`OK`).
- Verified `git status` stays within declared scope (`ONBOARDING.md`, `hamstercule/cli.py`, `skills/join/SKILL.md`) and ran `ham check T103.do`.
