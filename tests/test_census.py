"""The pre-edit read census: units per shell segment, target classes, the first edit against stream.replay."""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from hamstercule import census, stream  # noqa: E402

EDIT = "python3 - <<'EOF'\nopen('hamstercule/a.py', 'w').write('x = 1\\n')\nEOF"


def write_log(path, root, calls):
    """A Claude stream-json log: the init event, then each (name, input) call and its successful result."""
    lines = [{"type": "system", "subtype": "init", "cwd": str(root), "session_id": "s"}]
    for i, (name, args) in enumerate(calls):
        tid = f"toolu_{i}"
        lines.append({"type": "assistant", "parent_tool_use_id": None,
                      "message": {"content": [{"type": "tool_use", "id": tid, "name": name, "input": args}]}})
        lines.append({"type": "user", "parent_tool_use_id": None,
                      "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": "ok"}]}})
    Path(path).write_text("".join(json.dumps(e) + "\n" for e in lines))
    return path


class Census(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_bash_segments_by_class(self):
        cmd = (f'cd {self.root}; sed -n 1,40p tests/test_x.py; grep -n "def f" -A5 hamstercule/a.py; '
               f'ham notes T1.do; git log -3')
        us = census.units("Bash", {"command": cmd}, self.root)
        self.assertEqual([u.kind for u in us], ["read", "search", "ham", "git"])
        self.assertEqual([list(census.targets(u)) for u in us], [["tests"], ["module"], ["ham"], ["git"]])
        self.assertEqual((us[0].lo, us[0].hi), (1, 40))
        self.assertEqual(us[1].detail, "grep|def f")
        us = census.units("Bash", {"command": "H=/x/bin/ham; $H recall seeds"}, self.root)
        self.assertEqual([(u.kind, u.detail) for u in us], [("ham", "ham recall")])

    def test_heredoc_edit_is_first_and_agrees_with_replay(self):
        log = write_log(Path(self.root) / "T7.do.1.json", self.root, [
            ("Read", {"file_path": f"{self.root}/hamstercule/a.py"}), ("Bash", {"command": "cat tests/test_a.py"}),
            ("Bash", {"command": EDIT}), ("Read", {"file_path": f"{self.root}/hamstercule/a.py"})])
        root, calls, first = census.pre_edit(log)
        self.assertEqual((root, len(calls), first), (self.root, 4, 2))
        buf = io.StringIO()
        stream.replay("claude", [str(log)], out=buf, root=root)
        self.assertEqual(json.loads(buf.getvalue())["before_edit"]["calls"], first)
        r = census.row("T7", log)
        self.assertEqual((r["pre_calls"], r["first_edit_tool"], r["first_edit_paths"]), (2, "Bash", ["hamstercule/a.py"]))

    def test_outside_read_and_board_write(self):
        self.assertEqual(census.target(census.units("Read", {"file_path": "/etc/hosts"}, self.root)[0].paths[0]),
                         "outside")
        self.assertEqual(census.target("deploy/README.md"), "docs")
        log = write_log(Path(self.root) / "T8.do.1.json", self.root, [
            ("Write", {"file_path": f"{self.root}/.hamstercule/board/T8/notes.md", "content": "x"}),
            ("Write", {"file_path": f"{self.root}/hamstercule/b.py", "content": "x"})])
        self.assertEqual(census.pre_edit(log)[2], 1)

    def test_a_call_is_answered_only_whole(self):
        log = write_log(Path(self.root) / "T9.do.1.json", self.root, [
            ("Bash", {"command": "sed -n 1,40p tests/test_x.py; grep -n 'def f' hamstercule/a.py"}),
            ("Bash", {"command": "git log -3 && ham notes T9.do"}), ("Bash", {"command": EDIT})])
        a = census.summary([census.row("T9", log)])["answered"]
        self.assertEqual((a["units"], a["of_units"], a["calls_wholly"], a["of_calls"]), (3, 4, 1, 2))

    def test_cli_is_repeatable_and_fails_on_disagreement(self):
        logs = [str(write_log(Path(self.root) / f"T{n}.do.1.json", self.root, [
            ("Bash", {"command": "ls; head -n 30 tests/test_a.py; rg -n 'class ' hamstercule"}),
            ("Bash", {"command": EDIT})])) for n in (11, 12)]
        run = lambda: subprocess.run([sys.executable, "-m", "hamstercule.census", *logs], cwd=HERE.parent,
                                     capture_output=True, check=True).stdout
        first = run()
        self.assertEqual(first, run())
        lines = first.decode().strip().split("\n")
        self.assertEqual(len(lines), 3)
        self.assertEqual(json.loads(lines[-1])["replay_agreement"], {"same": 2, "n": 2, "differ": []})

        def wrong(program, logs, out, root):
            print(json.dumps({"before_edit": {"calls": 0, "read": 0, "search": 0, "run": 0}}), file=out)
        buf = io.StringIO()
        with mock.patch.object(stream, "replay", wrong), mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(census.main(logs, out=buf), 1)
        self.assertIn("T11.do.1.json", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
