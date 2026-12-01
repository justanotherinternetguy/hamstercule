## What changed

- Updated `status_html()` in `hamstercule/httpd.py` so that when rounds are off (`s["status"] == "off"`), the dashboard omits the round/phase/agent-calls paragraph, the champion/baseline/ledger paragraph, and `: round N` from `<title>`.
- If `s["note"]` is non-empty while rounds are off (for example, push or GitHub mirror errors), it is still rendered as `<p>...</p>`. Runs with rounds enabled (`status != "off"`) keep the full summary unchanged.

## How it was checked

Ran a compute job on `pve2-cpu` (`ham compute run -- bash -c ...`, job `Jbdcfd8677f89`) that:

1. Rendered `httpd.status_html()` for `status="off"` (plain and with a hub `note`) and `status="running"`:
   - `[off_plain] title='hamstercule' summary=''`
   - `[off_with_note] title='hamstercule' summary='<p>The hub cannot push to the shared remote: boom</p>'`
   - `[running] title='hamstercule: round 1' summary='<p><b>running</b>, round 1 of 6, phase survey, 0 of 150 agent calls. </p><p>Champion: <b>1.5</b> from R001/P1 by alice; baseline 1.0. Ledger: 2 verified entries.</p>'`
   - `ALL CHECKS PASSED`
2. Ran `env -u HAM_ROOT python3 tests/run.py test_http test_team.Shared.test_the_http_api_and_the_status_page`:
   - `7 tests in 3s on 8 workers ... OK`
