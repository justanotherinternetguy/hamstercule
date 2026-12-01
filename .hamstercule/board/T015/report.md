## What changed

- `hamstercule/httpd.py`: Added a light/dark CSS custom-property theme (`THEME_CSS`) covering page backgrounds, text, muted labels, agent cards, borders, links, notes, code blocks, and status colors (`busy`, `idle`, `bad`), defaulting to `prefers-color-scheme: dark` when no explicit choice is saved. Added a header bar with a `#theme-toggle` button (`THEME_TOGGLE`) and a small inline script (`THEME_JS`) that applies the saved `localStorage["ham_theme"]` preference before first paint (avoiding flash across the 10-second `meta refresh`), toggles and persists the theme, and syncs across open tabs. Updated `SECURITY_HEADERS`'s `Content-Security-Policy` to allow only that script's exact SHA-256 hash (`script-src 'sha256-...'`, keeping `'unsafe-inline'` disallowed for scripts). Wired the theme and toggle into `status_html` and the 401 notice page.
- `hamstercule/hubs.py`: Reused `THEME_CSS`, `THEME_SCRIPT`, and `THEME_TOGGLE` in `index_html` so the multi-run index page shares the same dark theme, toggle, and persisted preference as each run's dashboard.
- `tests/test_http.py`: Added `test_the_status_and_index_pages_ship_a_dark_theme_toggle_allowed_by_csp` verifying the dark theme CSS, toggle button, and matching CSP `script-src` SHA-256 hash on both the status page and the index page.

## How it was checked

Ran the relevant HTTP, security, status-page, cluster, and multi-run index tests on the compute cluster (`pve1-cpu`) via `ham compute run`:

```sh
env -u HAM_ROOT python3 tests/run.py test_http test_fix_a test_team.Shared.test_the_http_api_and_the_status_page test_compute_cluster test_agents.SeveralRuns
```

Result: `38 tests in 7s on 8 workers` — `OK`. Also verified in Python on the cluster that `index_html` renders `id=theme-toggle` and `:root[data-theme=dark]` and printed the computed CSP header (`script-src 'sha256-BuVMct3Mds61Vi9GWHn+M3dkyfHXJON+FSJJv6sCypY='`).
