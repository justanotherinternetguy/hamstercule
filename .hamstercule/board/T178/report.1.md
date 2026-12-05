# T178: hubs of other runs follow the shared Hamstercule clone

## What changed

Every `ham hub serve` that imports from HERE now checks HERE on each clock tick. This includes hubs whose project is not Hamstercule. Before this change, only a hub whose run develops Hamstercule did this. `ham hub index` checks HERE too. When another process has moved HERE forward from the commit the hub imported, and that process started there well, the hub execs its own command line onto the new commit. The hub does this at the same safe moment `Follow` uses: it holds `hub.busy`, has stopped serving, has published, and holds the workspace lock. "Started there well" means the clone's shared record (`ham-selfupdate-commits.json`) says `ok`.

- `hamstercule/selfupdate.py`
  - `moved_by_sibling(d, commit, marker)`: gives the commit HERE has when all of these are true:
    - it differs from the commit this process runs;
    - its shared state is `ok` (a commit still `trying` is waited for; a `failed` one is left);
    - this process's marker has not recorded it as failed;
    - it follows the running commit (a move by hand, backward or sideways, is left alone and logged once).

    It runs two git commands and reads two small files per tick, and moves nothing.
  - `Follow.poll()` = `landed()` (the old ham/main logic, unchanged) or `sibling()`. `Follow.move(new)` calls `switch` for a landed commit and `join_or_stay` for a sibling move. `self_update = false`, and a hub that runs from its own run's clone, still turn this off. `Follow.status()["ready"]` also shows a sibling commit. The status page says "its clone was moved to X, and it restarts onto that once no check is running".
  - **A failed start goes back to the old code, and HERE does not move.** The hub's `join` stores a `copy` folder (`<ws>/local/code`) in its marker. If the new process fails before its first full cycle (`served(error)`, or `boot` finds the start unfinished, or `crashed`), `back()` does three things:
    - it records the failure in the hub's own marker;
    - it does not reset HERE, and it does not mark the commit `failed` in the clone's shared record (the mover runs it well; the failure may be specific to this run);
    - it calls `run_copy`. This runs `git archive` on the old commit into `<ws>/local/code/<sha12>/` and execs the same command line with that folder first on PYTHONPATH and `HAM_SELFUPDATE_COPY=<clone>\n<commit>`.

    In that process, `HERE` is still the clone and `running()` gives the old commit. So it keeps following HERE: it skips the commit that failed here and joins the next commit that reaches `ok`. `exec_again` then removes the copy from PYTHONPATH. The environment variable is popped at import, so the checks and agents the hub starts do not inherit it. Markers without `copy` (nodes, executors, the Hamstercule hub's own `switch`) behave as before.
  - `join_or_stay`: if `join` cannot run because HERE moved again between the tick and the exec (perhaps to a commit still `trying`), the hub runs its old commit from the copy. It does not exec onto whatever HERE has now.
  - `Follow.commit` and `status()` use `running()` (the copy's commit when the process runs from a copy).
- `hamstercule/httpd.py` `serve()`: the restart tail calls `follow.move()` and logs which kind of restart it is.
- `hamstercule/hubs.py` `serve_index()` and the `hub index` branch of `hamstercule/cli.py`: the index runs `boot` at start and marks itself healthy after it has served for 1 s. Every 30 s it calls `moved_by_sibling`. When HERE has moved, it shuts its server down and calls `join_or_stay`. Its marker and copies are in `<hub root>/.ham-index/` (`runs()` only reads `*/.hamstercule/team.json`). On an exception it calls `crashed`.
- `tests/test_node_update.py`: two new tests (see below).

## How it was checked

RESULTS

## Worth knowing

- **One manual restart is still needed.** A hub running older code (swc-next's, the index) has none of this. Restart each of them once after this lands; after that they follow HERE by themselves.
- **When B moves.** B moves only after the process that moved HERE (the Hamstercule hub A, or a node) has served a full cycle on the new commit and marked it `ok`. That is K095's health gate. With `poll_seconds = 30`, B restarts within about one tick after A's first good cycle. A tick in which a check holds `hub.busy` delays it to a later tick.
- **`ham up` does not follow.** `ham up` (a hub that runs agents in the same process, `local=True`) still never replaces itself, as before. Its agents would be killed by an exec.
- **What a copy process leaks to its children.** It runs with the copy folder first on PYTHONPATH, and the programs it starts inherit that. `bin/ham` puts its own clone first, so `ham` commands still run HERE. Only a Python program of B's project that imports `hamstercule` would see the copy.
- **The T466 cost is not fully covered.** The old compute record of swc-next T466 has no `started` field. This change does not touch that: it only makes sure T177's `expire()` is the code that runs.
