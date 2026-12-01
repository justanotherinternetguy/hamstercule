# T029 resolved: the hub refused a dirty checkout as designed, then recovered

## Answer

The dashboard warning in T029 ("Could not take aa56c22ef1, so it keeps running 08b194d653: /home/thinkies/hamstercule has uncommitted changes (amstercule/gitio.py, hamstercule/hub.py)") came from the hub's self-update safeguard. It was not a bug. The live checkout held tracked, uncommitted edits: the owner's hand hotfix for the T028 outage. `selfupdate.unmovable()` refused to fast-forward over them. It recorded aa56c22 as a failed update, and the status page showed that record.

On the supplied evidence the incident is resolved, and no further application fix is justified:

- The hotfix is on ham/main. T028 (692bcf7) adds `-f` to both cached workspace removals, `hamstercule/gitio.py:118` and `hamstercule/hub.py:1858`. Nothing has to be recovered from the live checkout.
- Once the checkout was clean, the hub could take the next commits that landed. A later commit is tried even though aa56c22 is recorded as failed. Only that exact commit is skipped.
- A healthy start on new code removes the `failed` record, so the banner goes away. The earlier orchestrator (claude-laptop-3dcff640) observed on 2026-12-01 that this had happened (details under "Live state").

I found one gap in the live account, covered below under "Discrepancy". It concerns when the edits were discarded. It does not affect the end state.

## How it works (current code, HEAD 3c95073)

**1. The dirty-checkout safeguard.** `selfupdate.unmovable(d)` (`hamstercule/selfupdate.py:73-82`) runs `git status --porcelain --untracked-files=no` in the hub's own clone (`HERE`, which is `~/hamstercule` on the hub machine). If any tracked file has changed, it returns `"<d> has uncommitted changes (<up to 5 paths>)"`. The paths come from `ln[3:]` of the porcelain lines. In the observed message the first path lost its leading `h` ("amstercule/gitio.py"). The cause is that `git_rc` strips its output (`hamstercule/gitio.py:58`). That removes the first line's leading space, so `ln[3:]` cuts one character too many. The text is cosmetic only. `Follow.poll()` (`selfupdate.py:291-305`) calls `unmovable` before it fetches or tries a new ham/main commit. `switch()` (`:152-164`) calls it again before `git merge --ff-only`. If either check fails, `fail()` (`:128-132`) writes `failed = {commit, why, at}` into `.hamstercule/local/selfupdate.json`, and the hub logs a `self_update_failed` event. The module docstring (`:16-23`) states the intent: nothing moves while HERE has an uncommitted change to a tracked file. The hub keeps running its current code.

**2. The banner.** `Follow.status()` (`selfupdate.py:310-315`) passes the `failed` record to the status page unless the failed commit is the one the hub runs. `httpd.code_line()` (`hamstercule/httpd.py:298-310`) renders it as "Could not take X, so it keeps running Y: why".

**3. T028's `-f` fix (the content of the hotfix).** T028 explains the 13:00–15:24 outage. `strip_workspace` and `Hub.track_upstream` run `git rm -r -q --cached --ignore-unmatch -- .hamstercule` against a throwaway `GIT_INDEX_FILE`. git still compared that index with the hub checkout's working tree and HEAD, and refused when a submitted `.hamstercule/board/<task>/files/` file differed from both. Commit 692bcf7 adds `-f` to both calls. I checked this with `git show 692bcf7 -- hamstercule/gitio.py hamstercule/hub.py`:

```
-        git(cwd, "rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", WS, env=env)
+        git(cwd, "rm", "-r", "-q", "-f", "--cached", "--ignore-unmatch", "--", WS, env=env)
-                    git(self.root, "rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", WS, env=env)
+                    git(self.root, "rm", "-r", "-q", "-f", "--cached", "--ignore-unmatch", "--", WS, env=env)
```

Both lines still carry `-f` at HEAD 3c95073 (`gitio.py:118`, `hub.py:1858`). T028's report (`.hamstercule/board/T028/report.md`) describes a probe that reproduces the refusal without `-f` and lands a submission whose `files/check.sh` differs from the hub's copy. The probe is job J0aa738d7a21d, with its script and log in `board/T028/files/`. The hub's `tests` check on 692bcf7 passed: 433 tests, `OK` (`board/T028/check.1.json`, job J11c83c7e1cb1). T028's task text says this is "this exact change" that the hub was running as an uncommitted hot patch.

**4. How later commits are retried.** The serve loop calls `follow.served(error)` and then `follow.poll()` after every cycle (`httpd.py:965-974`). `poll()` (`selfupdate.py:277-308`):
- does nothing while ham/main is the tip it last examined (`main == self.seen`);
- returns early if the hub's code already contains that commit;
- skips the tip if it is the one commit recorded in `failed` (`:289-290`).

So after a failure, cleaning the checkout alone does not retry aa56c22, and neither does restarting the hub on the same code. The failed record still matches while ham/main stays at aa56c22. Codex made the same point in T029#1. The next commit that lands on ham/main is a new tip. It goes through the full path: `unmovable`, fetch, fast-forward check, `trial`, then `switch`. ham/main is fast-forward only, so taking the new tip also brings in the skipped commit. In this incident 692bcf7 landed at 15:28:51 UTC and 3c95073 at 15:29:59 UTC, about 1.5 and 2.5 minutes after the refusal. No new integration commit or manual retry was needed.

**5. How a healthy start clears the record.** `switch()` sets `phase="switching"`. In the new process, `boot()` sets `phase="starting"`. When the first serve cycle ends without error, `Follow.served()` calls `healthy()` (`selfupdate.py:212-218`). `healthy()` sets `phase="ok"` and `running=HEAD` and runs `m.pop("failed", None)`. The status page then has no `failed` record and shows no banner. If the start fails, `back()`/`crashed()` reset to the old commit and record the new one as failed.

## Live state: the earlier orchestrator's observations, not mine

The following comes from the T029 decision by orchestrator claude-laptop-3dcff640 (task T030, message T029#2, posted 2026-12-01 15:31:48 UTC; `.hamstercule/board/T030/decision.json`). That orchestrator reports a read-only inspection on pve1-cpu on 2026-12-01, as user thinkies:

- `git -C ~/hamstercule status --porcelain --untracked-files=no` printed nothing, so the checkout was clean.
- HEAD of `~/hamstercule` was 3c95073, the same as ham/main of `~/ham-hub/hamstercule`.
- `~/ham-hub/hamstercule/.hamstercule/local/selfupdate.json` was `{phase: ok, from: 692bcf7, to: 3c95073, running: 3c95073}` with no `failed` key. The dashboard title showed no "Could not take" banner.
- Reflog of `~/hamstercule`: 15:24:07 fast-forward to b1d05ca; 15:26:24 `reset: moving to HEAD`; then a fast-forward to 08b194d; 15:29:43 fast-forward to 692bcf7; 15:30:14 fast-forward to 3c95073.
- Hub journal: at 15:29:44, "running Hamstercule 692bcf7e63 ... it follows ham/main". At 15:30:14, "ham/main is at 3c95073b4a: it imports ..." and then "running 3c95073b4a (moved forward from 692bcf7e63)".
- The service `ham-hub@hamstercule` was active.

I did not re-inspect any of this. I did not log in to pve1-cpu, read `~/hamstercule`, read `selfupdate.json`, or query systemd. The task said no new privileged inspection was needed. An earlier compute job (Jc0cf29316bef) also showed that jobs run as `ham` and cannot read `/home/thinkies/hamstercule`.

These observations fit the code. `from: 692bcf7, to: 3c95073, running: 3c95073` with no `failed` key is the state `healthy()` leaves after the hub's own switch to 3c95073. The journal line "moved forward from 692bcf7e63" is the line `boot()` prints.

## Discrepancy in the timeline (inference, does not change the conclusion)

The orchestrator wrote that the 15:26:24 `reset: moving to HEAD` was "the owner discarded the uncommitted edits by hand". Two sources in the workspace show the edits were still there after that time:

- `.hamstercule/events.jsonl` line 548: `self_update_failed` for aa56c22 at 15:27:25 UTC, saying `/home/thinkies/hamstercule has uncommitted changes (amstercule/gitio.py, hamstercule/hub.py)`.
- T028's task text, posted at 15:27:11 UTC: "The hub on pve1-cpu runs this exact change as an uncommitted hot patch now."

So the edits were present at 15:27:25, and gone by the move to 692bcf7 at 15:29:43. The step that removed them is not among the reflog entries the orchestrator quoted. The most likely explanation is that the hotfix was applied again after the 15:26:24 reset, because 08b194d did not yet have `-f`. It was then discarded with a command that writes no HEAD reflog entry, such as `git checkout -- <files>` or `git restore`. I cannot verify this. I am also assuming the orchestrator's times are UTC. They fit the UTC commit and event times (for example, 3c95073 was committed at 15:29:59 and taken at 15:30:14).

The 15:29:44 journal line has no "moved forward from", unlike the 15:30:14 one. So the move to 692bcf7 may have been a manual pull and restart rather than the hub's own switch. Either way, the final state the orchestrator observed came from the hub's own switch to 3c95073 followed by `healthy()`. That is what cleared the `failed` record.

None of this contradicts the reported recovery. It only means the "reset at 15:26:24" step is not the whole story of how the edits went away.

**A minor point about the code, not a fix I recommend for T029.** `Follow.status()` hides a `failed` record only when it names exactly the commit the hub runs (`selfupdate.py:315`). Suppose the hub is moved past a failed commit by hand and restarted, without a self-update switch. Then `healthy()` does not run, because `phase` is not `starting`. The banner would keep saying "Could not take aa56c22, so it keeps running 692bcf7" until the next self-update. Hiding a failed commit that is an ancestor of the running one would fix that. In this incident the 3c95073 switch cleared the record within a minute, so this is cosmetic. As the orchestrator's T029#2 decision says, it belongs in a separate task if the owner wants it, not here.

## Why T029 was replaced by this research task

- T029 was posted by a human as kind `do` (`.hamstercule/board/T029.json`). After the orchestrator decided "report only, change no code" (T030), Codex handed in a report-only submission (`board/T029/report.2.md`). The hub sent it back at 15:32:29 UTC with "the submission changes nothing outside the workspace" (events line 588; message T029#3).
- That rejection comes from `board.merge()`. When the submission, stripped of the workspace, equals its base, it returns that problem (`hamstercule/board.py:1927-1929`). A `do` task is a code task: `code=d["kind"] == "do"` at `board.py:1173`.
- A `do` task can only be handed in with a code change, and the decision forbade one, so Codex flagged the conflict (T029#4, 15:33:36). The second orchestrator (codex-laptop-7104f128, T031) split T029 into this one `research` task (events lines 609-610, message T029#5). A research task is accepted on its report: `check_report` at `board.py:1103-1113` needs at least 200 characters, and there is no code merge because `code` is false for research. The request is the same, routed through the existing report path. No check was changed, and no artificial code diff was added.

## What I checked directly, and the limits

Checked, read-only, in this worktree (HEAD 3c95073; `git status` shows only the untracked `.hamstercule/`):
- I read the T029 thread (`.hamstercule/messages/T029.jsonl`, T029#1-#6), T029's report (`board/T029/report.2.md`), both decisions (`board/T030/decision.json`, `board/T031/decision.json`), and T028's task, report and check record.
- I read `hamstercule/gitio.py:51-58` (`git_rc`) and `hamstercule/selfupdate.py` (the safeguard, `fail`, `switch`, `boot`, `healthy`, `Follow.poll/served/status`), `httpd.py:298-310` and `:955-974`, and `board.py` `merge` and `check_report`.
- I ran `git show 692bcf7 -- hamstercule/gitio.py hamstercule/hub.py` and grepped the current `-f` lines (output above).
- I read the event log entries for the failure, T028, T029 and the split, with timestamps converted to UTC. The commit times are from `git log`.
- `ham notes T032.do` printed `no new notes`.

All of the outputs I relied on are saved in `.hamstercule/board/T032/files/evidence.txt`.

Not checked:
- I did not inspect the live hub: checkout state, `selfupdate.json`, reflog, journal, or service status. Everything in "Live state" is the earlier orchestrator's account from 2026-12-01.
- I ran no tests. This task changes no code, and T028's `tests` check record covers the `-f` change.
- I did not trace the full research completion path past `code=False` and `check_report`. T031's decision says it reports without a code merge, and this task's own hand-in will show whether it does.

I changed no repository code, checks or live files, and I reset or restarted nothing.
