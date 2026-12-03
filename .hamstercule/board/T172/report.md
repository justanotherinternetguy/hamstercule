## What changed

Rebuilt the requested implementation in hub.py, node.py and board.py. The supplied worktree had no prior T164/T172 source changes or report to resume. Its base b65573bf already contains landed T163, T165 and T166; their changes are preserved.

The hub remembers quick bare releases across distinct tasks in the node roster. Five tasks returned in under ten seconds trigger a node-wide back-off of 60 seconds, increasing to a maximum of 1800 seconds on recurrence. An event and notes to the owner and maintainers explain the pause. Quick releases do not spend task expiry/failure budgets; healthy nodes remain eligible immediately. Repeated quick returns of the same task also delay that node on that task. An accepted submission clears the streak and escalation.

The node pauses for 60 seconds after three consecutive ended agent runs under ten seconds with zero calls, logs the last output (bounded to 2000 bytes), and avoids another immediate retry. Failed steering tasks prevent another Decide task for their target.

Added the five-task rotation regression: the bad node releases each after three seconds, no expiry counters increase, the healthy node takes and completes each, and the bad node is refused at the fifth release. The existing slow give-back failure regression retains every assertion, with explicit 30-second runs to distinguish it from the new quick-release behavior.

## How it was checked

`git diff --check` passed. `ham notes T172.do` reported no new notes; `ham check T172.do` printed `OK`. Source inspection confirmed the base includes all three overlapping landed changes. No classifier or check configuration was changed; the required full `tests` integration check remains in place.

Retried `/home/thinkies/NewGit/hamstercule/bin/ham compute run -- python3 tests/run.py test_progress` before and after implementation. Both attempts exited 2 before execution:

```
ham: the hub did not take the upload: {"error": "justanotherinternetguy@github's attachments would take more than team.blob_quota_mb (500 MB) on the hub; attachments no entry uses are removed after a day"}
```

Exact command and rejection are in files/compute.txt. No runtime tests passed or ran; the hub's unchanged integration check must validate this change. No tests or scripts were run locally.
