from unittest.mock import patch

from hamstercule import httpd


state = dict(name="Demo & run", status="off", round=1, phase="survey", calls=0,
             budget=dict(rounds=6, calls=150), note="", champion=None, baseline=None,
             ledger=0, members={}, code=dict(commit="1234567890abcdef", dir="/hub"),
             agents=[], feed=[], plan=dict(phase=""), cluster=[], board=[], tasks=[],
             directions=[], attempts=[], library=[])
with patch.object(httpd, "status_json", return_value=state):
    page = httpd.status_html(None)
    assert "<title>Demo &amp; run</title>" in page
    for text in ("<b>off</b>", "round 1 of 6", "phase survey", "0 of 150 agent calls",
                 "Champion:", "baseline", "Ledger:"):
        assert text not in page, text
    assert "Hub code:" in page and "1234567890" in page
    assert "<h2>Board</h2>" in page and "Agents now" in page
    state["note"] = "Keep <this> visible"
    assert "<p>Keep &lt;this&gt; visible</p>" in httpd.status_html(None)
    for status in ("running", "done"):
        state["status"] = status
        page = httpd.status_html(None)
        assert "<title>Demo &amp; run: round 1</title>" in page
        for text in (f"<b>{status}</b>", "round 1 of 6", "phase survey",
                     "0 of 150 agent calls", "Champion:", "Ledger:", "Hub code:"):
            assert text in page, text
print("PASS: inactive summary hidden; active/completed summaries, escaped notes, board and hub code preserved")
