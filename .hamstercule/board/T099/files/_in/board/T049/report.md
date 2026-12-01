## What changed

Updated `hamstercule/httpd.py` so dashboard members, agent cards, and counts include only agents with an unexpired key. This matches the existing hub index behavior and removes already-revoked agents such as Pommedeterre08314-bfbf1c9f when the hub runs the change. The roster and historical events are preserved; replacement agents remain visible. No live run data was edited.

## How it was checked

Ran a Python smoke check and the existing `test_http.BadInput` suite through `ham compute run --timeout 180 -- env -u HAM_ROOT python3 -c ...`, job J56805f0c03e3 on pve2-cpu. Exit 0: the smoke check passed and all five HTTP tests passed. The smoke check created the named old and replacement agents in a temporary hub, revoked the old key, and verified dashboard JSON/HTML omit the old agent, retain active agents, and preserve its roster entry. Output summary: [files/check.log](files/check.log).

The first smoke attempt (Jf029775d6e60) passed the JSON assertions but failed because the check passed a dict to `status_html`, which requires a hub; corrected the check and reran. `git diff --check` passed. `ham notes T049.do` reported no new notes.

## Worth knowing

The live dashboard was not accessed or deployed. Removal takes effect when the hub runs this code, provided the old key is revoked (the related task records that revocation). Agents with expired keys are also omitted, consistent with the hub index. Historical activity can still mention an old agent.
