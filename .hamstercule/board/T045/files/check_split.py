"""Run from the worktree root: the live board's rows, split the way the status page now shows them."""
import sys
sys.path.insert(0, ".")
from hamstercule import board, httpd
from hamstercule.ws import Workspace
ws = Workspace(sys.argv[1] if len(sys.argv) > 1 else ".")
items = board.rows(ws, board.load(ws))
shown, older = httpd.board_split(items)
print(f"board rows: {len(items)}; shown in full: {len(shown)}; folded away: {len(older)}")
print("shown:", " ".join(f"{r['id']}:{r['state']}" for r in shown))
print("folded (newest first):", " ".join(f"{r['id']}:{r['state']}" for r in older))

# the page itself, with everything but the board left empty
import re
s = {"name": "snap", "status": "off", "round": 0, "budget": {}, "calls": 0, "champion": None, "baseline": None,
     "note": "", "code": {}, "agents": [], "feed": [], "plan": {"phase": None}, "cluster": [], "board": items,
     "tasks": [], "members": {}, "directions": [], "attempts": [], "library": []}
httpd.status_json = lambda hub: s
page = httpd.status_html(None)
board_part = page[page.index("<h2>Board</h2>"):page.index("<h2>Round tasks")]
print("rows in the open table:", board_part.split("<details>")[0].count("<tr>") - 1)
print("summary:", re.search(r"<summary[^>]*>(.*?)</summary>", board_part).group(1))
print("rows folded:", board_part.split("<details>")[1].count("<tr>") - 1)
