"""One-off cluster reproduction for T028; all repositories are temporary."""
import os
from pathlib import Path
import sys
import tempfile

sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "tests")]
os.environ.pop("HAM_ROOT", None)
from hamstercule.gitio import IDENT, git, git_rc, strip_workspace
from hamstercule import board, hub
from test_board import board_project, BoardTeam, MUL

with tempfile.TemporaryDirectory() as tmp:
    ws, remote = board_project(Path(tmp))
    h = hub.init(ws.root, mirror="origin")
    base = git(ws.root, "rev-parse", board.MAIN)
    name = ".hamstercule/board/T028/files/check.sh"
    local = ws.root / name
    local.parent.mkdir(parents=True, exist_ok=True)
    local.write_text("submitted version\n")
    idx = Path(tmp) / "submission.index"
    env = {"GIT_INDEX_FILE": str(idx), **IDENT}
    git(ws.root, "read-tree", base, env=env)
    git(ws.root, "add", "-f", name, env=env)
    (ws.root / "new-code.txt").write_text("code to land\n")
    git(ws.root, "add", "new-code.txt", env=env)
    sub = git(ws.root, "commit-tree", git(ws.root, "write-tree", env=env), "-p", base, "-m", "submission", env=IDENT)
    local.write_text("hub working version\n")
    normal_index = (ws.root / ".git/index").read_bytes()
    rc, _, err = git_rc(ws.root, "rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", ".hamstercule", env=env)
    assert rc and "staged content different" in err, (rc, err)
    cleaned = strip_workspace(ws.root, sub, base, "cleaned", Path(tmp) / "strip.index")
    assert not git(ws.root, "ls-tree", "--name-only", cleaned, ".hamstercule")
    assert git(ws.root, "show", f"{cleaned}:new-code.txt") == "code to land"
    assert local.read_text() == "hub working version\n"
    assert (ws.root / ".git/index").read_bytes() == normal_index
    print("PASS: old removal fails; strip_workspace succeeds without touching working file or normal index", flush=True)
    git(ws.root, "push", "-q", str(remote), f"{sub}:refs/heads/main")
    h.track_upstream(now=1000)
    landed = git(ws.root, "rev-parse", board.MAIN)
    assert landed != base
    assert not git(ws.root, "ls-tree", "--name-only", landed, ".hamstercule")
    assert git(ws.root, "show", f"{landed}:new-code.txt") == "code to land"
    assert local.read_text() == "hub working version\n"
    assert (ws.root / ".git/index").read_bytes() == normal_index
    print("PASS: track_upstream lands differing workspace tree and preserves hub checkout", flush=True)

with tempfile.TemporaryDirectory() as tmp:
    t = BoardTeam(tmp)
    try:
        task = t.post("add mul", body="Add mul(a, b) to calc.py.", check="tests")
        path = f".hamstercule/board/{task}/files/check.sh"
        local = t.ws.root / path
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_text("hub working version\n")
        st = t.go({"worker": {task: {"append": {"calc.py": MUL, path: "submitted version\n"}}}})
        assert st["items"][task]["state"] == "completed", st["items"][task]
        assert "def mul" in t.main()
        assert not git(t.ws.root, "ls-tree", "--name-only", board.MAIN, ".hamstercule")
        print("PASS: board submission with differing files/check.sh completes and code lands", flush=True)
    finally:
        t.close()
