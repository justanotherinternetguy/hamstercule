## What changed

- `bin/ham` and `bin/ham-hook` never import Hamstercule from the working directory. They start Python with `-c` and runpy, and take the cwd entry off `sys.path`. The hub service runs with its working directory in `~/ham-hub/hamstercule`, and before this it imported that checkout instead of `~/hamstercule`. I did not set `PYTHONSAFEPATH` in the units: child processes inherit it, so it would also reach every check and agent the hub starts, and some of those need their own folder on the path.
- New `hamstercule/selfupdate.py` (its docstring describes the whole flow):
  - **Hub (`Follow`).** It is active only when ham/main contains `hamstercule/hub.py` and `bin/ham`, the hub's code clone is a separate clean git clone, and `[team] self_update` is true (the new default). Each time ham/main moves, the hub:
    1. fetches ham/main into its code clone;
    2. tries the new commit in a temporary copy (every module must import, and `ham --help` must work);
    3. waits until no check, merge or evaluation is running (it takes `hub.busy` and keeps it);
    4. stops serving, publishes, fast-forwards the clone and `exec`s its own command line again. The PID stays the same, and leases, the board and the compute queue are already on disk.
  - **Rollback.** A marker file (`local/selfupdate.json`) records the restart. If the new code raises before it has served one cycle, or the process dies first (systemd's `Restart=on-failure` starts it again and `boot()` finds the start unfinished), the clone is reset to the old commit and the old code runs again. The failed commit and the reason are kept and shown on the dashboard. The next commit that lands is tried as usual.
  - **Executors (`Keep`).** The hub's beat answer names the commit it runs. An executor on other code reports `draining`, and the placer gives it no new jobs. Once its last job has ended, it fetches that commit from the hub as a git bundle (new `POST /v1/compute/code`), tries it the same way, fast-forwards `/home/ham/hamstercule` and execs itself. It uses the same marker logic for rollback.
- Dashboard: a "Hub code" line shows the commit and directory the hub runs, whether it follows ham/main, and any commit it could not take with the reason. The compute table has a new "code" column for each executor.
- Wiring: `httpd.serve` (not used by `ham up`), `cli.py` (`hub serve` and `executor serve` call boot/crash/interrupt handling), `hub.on_compute`, `compute.place`/`beat`/`panel`, `executor.py`. The new setting is in `ws.DEFAULTS` and the config template. `deploy/README.md` has a new section, "The run that develops Hamstercule".

## How it was checked

Everything ran on the cluster (`ham compute run`, pve2-cpu). The scripts and results are in `files/`.
- `bin/ham --help` works from a folder that holds a broken `hamstercule/` package, and also with `PYTHONSAFEPATH=1` set.
- A new test, `tests/test_compute_cluster.py::SelfUpdate`, uses real git repos and stubs only `exec`. It covers:
  - a landed commit that does not import: not taken, the code clone does not move, and the failure is reported;
  - a good commit: taken and the clone moved;
  - a start that dies before serving: rolled back to the old commit, with the failure recorded;
  - a later commit that serves: it stays, and the old failure is cleared;
  - an executor clone: it fetches the hub's bundle and moves to that commit.
- On this change merged onto ham/main b1d05ca (T021 and T025 included), these suites pass: test_compute_cluster, test_fix_f, test_http, test_security and test_agents. I did not run the full suite.
- Not checked: a real `ham hub serve` exec-restart cycle, and a real executor restart on the guests.

## Worth knowing

- This has to be installed by hand once: pull `~/hamstercule` on the hub and restart `ham-hub@hamstercule`, then on each guest run `git -C /home/ham/hamstercule pull --ff-only` as `ham` and restart `ham-executor`. After that, landed work moves the hub and executors without anyone doing it.
- After that update, the `PYTHONSAFEPATH=1` line in `~/ham-hub/hamstercule.env` can be removed, and it should be: it is inherited by the checks the hub runs.
- A code clone with uncommitted changes to tracked files, or with commits that ham/main does not have, is never moved. The dashboard says so. If the executors' clones came from GitHub and have diverged from ham/main, they will show that reason.
