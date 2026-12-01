# T046: make the dashboard look a lot better

## What changed

The dashboard is the hub's status page (`status_html` in `hamstercule/httpd.py`). I also restyled the multi-run index page (`index_html` in `hamstercule/hubs.py`) and the 401 sign-in page, because all three use the same `THEME_CSS`. The page shows the same data as before, laid out to be easier to read.

**Shared look (`THEME_CSS`, all three pages)**
- New light and dark palettes. The page background is light grey (dark in dark mode) and sections sit on white cards (dark cards in dark mode) with a border, rounded corners and a soft shadow. The light/dark toggle and the CSP-hashed theme script are unchanged.
- Body type is a system font stack at 14px/1.5. The page is up to 1240px wide and has a viewport meta tag for phones.
- Tables: small uppercase muted headers, row hover, no border under the last row, right-aligned tabular numbers (`.num`), and a horizontal scroll wrapper so wide tables do not break the layout.
- State pills (`.pill`, `.p-ok/.p-warn/.p-bad/.p-info/.p-mute`), number tiles (`.stats`/`.stat`), status dots (`.dot`) and a warning banner (`.banner`). Their colours come from `color-mix` on the existing `--busy/--idle/--bad/--link` variables.

**Status page (`status_html`)**
- Header: the run name, then smaller lines for the hub code, the champion's source (when rounds are on), the R&D loop line, and "Updated HH:MM:SS; the page refreshes every 10 seconds".
- The run's note (halt reason, push or mirror error) appears as a yellow banner instead of a plain paragraph.
- Tiles at the top: agents working (busy/total), open tasks, in progress, need input (yellow when above 0), done, and failed (shown only when above 0). When rounds are on, it adds round/budget with the phase, agent calls/budget, champion score, baseline and ledger entries. These replace the two summary sentences.
- A row of jump links to every section on the page.
- Each section is a card with a count badge beside its title. The `<h2>` text is unchanged, so `<h2>Members</h2>` and `<h2>Board</h2>` still match the tests.
- Agent cards: busy agents come first. Each card has a green (working) or yellow (idle) left edge, a `working`/`idle` pill, the task id in monospace with the role and try number, the task title in bold, the lease and heartbeat line, the note as a callout, and tool calls in a monospace box. Times read "5 min ago", "3 h ago" and "2 d ago" instead of always counting minutes.
- "What happened" sits in a scroll box (max 30em) with monospace times.
- Board: the state is a coloured pill (completed green, failed red, leased/checking blue, input-required/rework/waiting/deferred yellow, canceled faded). Flags appear as a muted line under the title, replacing the separate "notes" column. "held by" and "done by" are now one "agent" column, with a green dot while an agent holds the task. The folded "N older finished tasks" list is kept.
- Compute cluster: online/offline as a pill, plus an "x of y online" count. Members: an online dot (seen within 10 min), "last seen" in words, and qualified shown as yes/no. Library: the trust tier as a pill, with the title in bold over a summary cut to three lines.
- "Round tasks in this phase", "Recent attempts" and "Directions" no longer show as empty tables when rounds are off. They appear when rounds are on (with "None yet." when empty) or when they have rows. Members, Board and Library always appear, with an empty-state line when empty.
- Small fix: with no git clone, the hub-code line showed "not a git " because the fallback text was cut to 10 characters along with the commit. It now reads "not a git clone".

**Index page:** the runs table sits in a card, the status is a pill, and "in progress" and "done" are coloured. **401 page:** the message sits in a narrow card.

Nothing else changed. `status_json`, the HTTP API, the CSP header and the theme script are all unchanged, and the tests still pass with one `<script>` whose hash matches the CSP.

## How it was checked

All runs went through `ham compute run` on pve2-cpu:

- `python3 tests/run.py -j 16`: **436 tests, OK** (exit 0) on the final code (job J67e3279fc56e). This includes the dashboard tests: `test_http` (theme toggle and CSP script hash on both pages), `test_team` (`<h2>Members</h2>`, `<h2>Board</h2>`, member names, "accepted"), `test_compute_cluster` ("Compute cluster", "RTX 3080") and `test_fix_a` / `test_agents` (index page escaping and text). Log: `files/tests.log`.
- `files/render_sample.py` builds a two-member test run with the `Team` helper from `tests/test_team.py`: it shares one library entry, posts two board tasks, plays one round, and writes the status page and an index page with two sample runs. The output is in `files/sample-status.html` and `files/sample-index.html`. I read the markup: tiles, jump links, section cards, pills, agent cards and the "not a git clone" fix all render as intended.
- I did **not** see the page in a browser. The cluster has no chromium, firefox, wkhtmltoimage or playwright (probe job J200c3397a99a), and installing one would be setup nobody asked for. Open `files/sample-status.html` in a browser to see it. It loads nothing from outside the file.

## Worth knowing

- The pills and the banner need `color-mix()` (Chrome 111+, Firefox 113+, Safari 16.2+). On older browsers they lose only their tinted background and keep their text colour.
- With a 10-second meta refresh, an opened "older finished tasks" fold still closes on each reload. That was already the case before this change.
