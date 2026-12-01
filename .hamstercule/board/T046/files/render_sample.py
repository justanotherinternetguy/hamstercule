"""Render the status page and the index page of a small test run to HTML files, to look at the new design.
Run from the repository root: python3 .hamstercule/board/T046/files/render_sample.py OUT_DIR"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.pop("HAM_ROOT", None)
sys.path[:0] = ["tests", "."]
from test_team import Team  # noqa: E402
from hamstercule import httpd, hubs  # noqa: E402

out = Path(sys.argv[1] if len(sys.argv) > 1 else "sample")
out.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
    t = Team(tmp, names=("alice", "bob"), rounds=1)
    try:
        t.nodes["bob"].share("idea", "warm start", summary="starting from the champion beats starting from zero")
        t.nodes["alice"].post("Make the dashboard easier to read", "cards, pills and tiles")
        t.nodes["alice"].post("Fix the flaky clock test", "it fails one run in ten")
        t.play()
        page = httpd.status_html(t.hub)
        (out / "status.html").write_text(page)
        print("status page:", len(page), "bytes")
    finally:
        t.close()
items = [{"name": "alpha", "url": "http://box/alpha", "status": "running", "members": 3, "open": 4, "working": 2,
          "done": 17, "loop": "R&D loop 1: tracks", "executors": 4, "upstream": "github.com/x/alpha"},
         {"name": "beta", "url": "", "status": "", "members": 1, "open": 0, "working": 0, "done": 2}]
(out / "index.html").write_text(hubs.index_html(items, "box.example.ts.net"))
print("index page written")
