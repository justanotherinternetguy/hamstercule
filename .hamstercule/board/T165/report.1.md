# T165: a code move no longer idles a node's free slots behind one long task

## What changed

The drain now has a time limit. After `Node.HANDOFF_AFTER` seconds (600 s), a `ham agent` that still has tasks running and a free slot starts its own command again in a new process on the new code. That process takes the free slots. The old process takes no new task, keeps only its running tasks, hands them in, and then ends. Before, the pool waited for `pool.room() == pool.slots`, for as long as the longest task ran.

- `hamstercule/node.py`
  - New `Handoff` class. When a process hands over, it writes a record in `<node>/.ham-node/host/handoff/<pid>.json` (agents cannot write in host/). The record holds the process's running tasks by project, and the pid and start time of the process it started.
    - Every process counts the tasks in the records of other live processes as used slots (`Pool.elsewhere`, used by `room` and `reserve`).
    - It leaves those tasks alone (`Pool.theirs`): it does not prepare, run, beat, unlink or drop them.
    - The record is written before the new process starts, and the old process takes nothing new after that. The record only gets smaller, so the processes together never run more than `--parallel` tasks.
  - `Pool` has new fields: `held`, `drain_since`, `handoff`, `successor` and `handed`.
  - `Node.drain`: after the time limit, it calls `move(..., handoff=True)`. This happens only when tasks run here, a slot is free, and a successor can be started. When the pool has handed over, drain only updates the record. `serve` ends a node's loop once its own tasks are done.
  - `Node.move(handoff=True)` uses the same two paths as today's restart:
    - **Clone already at the commit and `ok` (the pve1 journal case):** `selfupdate.join`, without the exclusive lock.
    - **Clone behind the hub's offer:** release this process's `Active`, take the exclusive lock, then fetch, try and merge with `Keep.take`.

    Both paths start the new process (`Node.hand_off`) in place of `exec_again`. After the handoff, the old process no longer holds the clone's active lock, so its long task does not block the next code move either. If no exclusive lock is free (a sibling process has a task running), it takes `Active` again and keeps draining as before.
  - `serve`: the new process asks with `n = own + theirs + free slots` and `skip = busy | theirs`. Beats skip what another process runs. A process that handed over beats only its own tasks.
  - `ask` does not unlink a skipped task that another process runs.
  - `code_report` of a process that handed over gives the new commit. This stops the old process's beats from showing the node as stale to the hub.
- `hamstercule/selfupdate.py`
  - `spawn(env)`: `argv()` in a new process. It writes to the same stdout, so its lines go to the same journal.
  - `subreaper()`: Linux `PR_SET_CHILD_SUBREAPER`.
  - `switch`, `join` and `Keep.take` take an optional `restart` callable in place of `exec_again`. If the new process cannot be started, `switch` rolls back the move it made (as after a failed start), and `join` restores the marker.
- `hamstercule/cli.py` (`cmd_agent`, `_agent_nodes`, `_serve_nodes`)
  - `ham agent` sets up `pool.handoff` and `pool.successor`, and clears records of dead processes at a fresh start.
  - A process that handed over never touches the self-update marker again (`interrupted` and `crashed` are skipped). The marker belongs to the new process.
  - At its end, the process calls `Handoff.finish`:
    - **Later processes** just exit. The process they started is passed to the first one, which is the subreaper.
    - **The first process** (the systemd service's main pid) waits until the chain of later processes has ended, then exits with the last one's exit code. If it is stopped (SIGTERM or Ctrl-C), it sends SIGTERM to them and waits up to 60 s.

    This keeps the service's main pid alive, so systemd never sees the service end while new work runs. Each process that hands over exits once its own tasks end, so the processes do not build up over many code moves.
- `tests/test_node_update.py` has two new tests:
  - `test_a_long_task_does_not_idle_the_free_slots_new_code_takes_them_in_a_process_of_its_own` is the test the task asked for.
    - Setup: 3 slots, T001 runs until the new process has done 4 tasks, and the hub offers c2.
    - The test checks that the new process starts within the time limit (0.5 s in the test, plus up to 5 s margin), and that the old process asked once and took nothing new.
    - The new process's first ask is `n=3`, `skip={T001}`, and it runs T002 to T005 on c2.
    - T001 is handed in by the old process, on c1. At most 3 agents run at once (the maximum reached is exactly 3), and `exec_again` is never called.
    - The new process's first cycle marks c2 `ok`.
  - `test_the_first_process_that_handed_over_waits_for_the_last_and_ends_with_its_code` checks `Handoff.finish` with a real child process (exit code 3). It also checks that a later process exits at once when the first one is a live subreaper.

## How it was checked

Not run. Every `ham compute run` was refused by the hub before upload: `"justanotherinternetguy@github's attachments would take more than team.blob_quota_mb (500 MB) on the hub"`. I tried three times. The fallback `pve-run` points to `~/NewGit/proxmox_mgmt/scripts/pve-run`, which is not visible from this sandbox. Under the run's rules nothing runs on this laptop, so not even pyflakes was run.

What I did instead: I read the diff by hand against the code paths it touches (`serve`, `drain`, `move`, `ask`, `beat`, `Keep.take`, `switch`, `join`, `boot`, `healthy`, `cmd_agent`, `_serve_nodes`). I also traced the new test pass by pass: the order of beat, drain and ask, when `Keep.commit` is read, and the reserve/room numbers on each pass. The hub's `tests` check will be the first real run of this change. I posted the quota problem as a milestone on the task.

## Worth knowing

- **Not done in this change:** handing over a task across an `exec` (the task's second option). A Claude agent's stdin is a pipe that closes on exec, and the copy socket and the stuck, limit and login handling in `drive.run_task` live in the watching thread. Running a new process beside the old one avoids all of that.
- **Siblings on the same clone are still not covered.** If the clone is behind and another `ham agent` on the same clone (another service) has a task running, the exclusive lock cannot be taken, so the node drains as before. The journal case was the other path: the clone was already moved and `ok`.
- **Parent and successor are the same node to the hub.** Both use the same node.json, state.json and token. `renew()` may run in both. It writes node.json under the node lock, and the other process reloads it on its next `edit()`.
- **Without a subreaper:** if the subreaper cannot be set (not Linux), each process that handed over waits for the process it started, one link per code move.
