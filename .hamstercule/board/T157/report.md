# T157: nodes of other runs move onto newly landed Hamstercule code

## What changed

`hamstercule/node.py`:

- New method `Node.clone_moved()`. It returns the commit that the node's code clone (`keep.d`, which is HERE in `ham agent`) has moved to under this process, but only when all of these are true: HEAD differs from the commit the process started on (`keep.commit`), the clone's shared commit record (`ham-selfupdate-commits.json`) marks the new HEAD `ok`, and the new HEAD follows the old commit (a forward move only, so a rollback is never followed). It checks at most once every `CLONE_EVERY` (10) seconds and caches the result between checks.
- `Node.drain()` now uses that commit when the hub gives nothing to move to. That covers a hub with no code offer (any run that is not the Hamstercule run) and an offer this process does not take. It sets `pool.want_code` to the moved commit, and from there the existing path runs: the node takes no new task, every node in the process drains together, and once no task runs, `move()` sees HEAD == want with state `ok` and calls `selfupdate.join`. Join writes the marker (`switching`, `to` = the new commit, `moved_head` false) and execs. No bundle is fetched and the clone is not touched.
- The log line says which source triggered the drain: `<clone> moved to <sha>, which a sibling process runs: taking no new task, and restarting onto it once the tasks at work end`. A hub offer still logs `the hub runs <sha>: …`.
- While the node drains toward the clone's commit, a ping reply that names a commit this process does not take no longer replaces that target. In all other cases the ping keeps its old behavior.

The cached HEAD check runs again on every pass, before `drain` decides anything. So a hub reply that names the node's current commit cannot switch the drain back off.

A hub offer still comes first. The moved clone is used only when that offer is absent or not wanted. A process with self-update off (`--no-self-update`, `HAM_SELF_UPDATE=0`, so `keep` is None) is unchanged. The same goes for a dirty clone, because `Keep.wants` refuses it.

In the pve1 case: when the hamstercule hub (`Follow`) moves `~/hamstercule` and its first cycle goes well, `healthy` records the commit `ok`. Within about 10 s, `xmas-agents@claude` stops taking tasks, and it restarts onto the commit once its 12 agents finish. It no longer needs a unit restart that cuts their work off.

I did not do the optional part (hubs on the same machine also offering the commit): the node-side check already covers every hub a node serves.

`tests/test_node_update.py` (in `NodeFollowsTheHub`), two tests:

- `test_with_no_hub_offer_a_clone_moved_to_an_ok_commit_drains_the_node_then_restarts_it`: the hub's replies name no commit. While the node's one task runs, a sibling `Keep` moves the clone c1→c2 and starts it well (`boot` then `healthy`, so c2 is `ok`). The test asserts that the node asks for no task once it drains, that it logs the drain line naming c2, and that after the task ends it execs once. The marker must read `switching`, from c1, to c2, `moved_head` false. The test also asserts no `/v1/code` fetch and HEAD at c2.
- `test_with_no_hub_offer_a_node_whose_clone_did_not_move_keeps_working`: same hub, clone not moved. The node keeps asking for work (3 asks), never drains, never execs and writes no marker.

## How it was checked

**Nothing was run: neither the new tests nor the `tests` check.** `ham compute run -- python3 -m unittest tests.test_node_update -v` was refused by the hub: `justanotherinternetguy@github's attachments would take more than team.blob_quota_mb (500 MB) on the hub`. This is the same block T156 reported. `ham compute status` shows the machines are online, so only the upload is blocked. This laptop runs nothing, so the hub's own `tests` check is the first run this change gets.

Without a run, I checked by reading the code:
- The drain path: `drain` → `move`, where HEAD == want and state `ok`, so `selfupdate.join` → `exec_again`. While a task runs, `pool.room() != pool.slots`, so the node waits and asks for nothing.
- Existing tests in `test_node_update.py`: each one where the clone moves under a node either has the hub offer that same commit (the hub-offer path is unchanged) or leaves the commit in state `trying`, which `clone_moved` ignores.
- Where `ok` gets recorded: `Follow.served` → `healthy` on the hub, and `reached()` → `healthy` on nodes.

## Worth knowing

- The node does not react to every HEAD move. A HEAD moved by hand, or by a process whose start has not yet reached `ok`, is left alone until some process on that clone records it `ok`. This matches the task's "marks `ok`" condition and avoids running a commit that may still roll back.
- The hub's code gate (`code_gate`) is not touched. A hub of another run has no offer, so it never tells a node to update first.
