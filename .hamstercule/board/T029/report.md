## What changed

Report only, following the orchestrator's answer on T029. No application code or live files changed. The safeguard behaved as designed: it refused to overwrite tracked edits in the running hub checkout.

The orchestrator reported read-only verification on pve1-cpu on 2026-12-01: the checkout was clean, HEAD and ham/main both pointed to 3c95073, and ham-hub@hamstercule was active. selfupdate.json had phase=ok, from=692bcf7, to=3c95073, running=3c95073, and no failed key. The failed-update banner had cleared.

The owner's temporary edits addressed the T028 outage. T028 (692bcf7) preserved that fix by adding -f to both workspace-removal git commands. After the owner cleared the local edits, subsequent integration commits were taken automatically; no retry change to selfupdate.py was needed.

## How it was checked

Read the task's orchestrator answer; live recovery facts above are attributed to that inspection, not independently rechecked in this turn. Ran `git show 692bcf7 -- hamstercule/gitio.py hamstercule/hub.py`: it printed the addition of -f to both git rm calls, confirming the fix is in repository history. `ham notes T029.do` printed `no new notes`.

No application tests were run because this handoff changes only this report. Ran `ham check T029.do`; it printed `OK`.
