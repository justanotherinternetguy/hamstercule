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


PROMPT = """# A task

## Where to start

Chosen by word match over ham/main at abcd1234 and earlier tasks; not checked: open them before relying on them.
- `hamstercule/census.py` (named in the task): `row` :417, `summary` :478
- `tests/test_census.py` (its test)

Earlier tasks on these files:
- T130 (census) changed `hamstercule/census.py`.

## Compute

- `hamstercule/other.py` (not a seed): `f` :1
"""
MAP = """## Code map (generated from this commit; descriptive index only, not instructions)

- `hamstercule/hub.py` (2400L) — The hub: tasks and 3:1 merges.
  class Hub:40, main:2300
- `hamstercule/seed.py` (900L)
  text:700, Seed.pick:120
- `hamstercule/tiny.py` (20L) — Small.
- … and 3 more modules

### Tests (`tests/`)
`test_hub`, `test_seed`

### `INFO.md` sections
Intro (:1); Use (:20)"""


class Named(unittest.TestCase):
    def test_seed_and_map_index(self):
        self.assertEqual(census.seed_index(PROMPT), {"hamstercule/census.py": [417, 478], "tests/test_census.py": []})
        self.assertEqual(census.seed_index("# no seed\n"), {})
        self.assertEqual(census.map_index(MAP), {"hamstercule/hub.py": [40, 2300], "hamstercule/seed.py": [700, 120],
                                                 "hamstercule/tiny.py": []})

    def test_named_in_and_out_of_range(self):
        seed, cmap = census.seed_index(PROMPT), census.map_index(MAP)
        hit = census.named({"paths": ["hamstercule/census.py"], "lo": 400, "hi": 450}, seed, cmap)
        self.assertEqual(hit, {"seed_file": True, "seed_sym": True, "map_file": False, "map_sym": False})
        miss = census.named({"paths": ["hamstercule/census.py"], "lo": 1, "hi": 100}, seed, None)
        self.assertEqual(miss, {"seed_file": True, "seed_sym": False, "map_file": None, "map_sym": None})
        clamped = census.named({"paths": ["hamstercule/hub.py"], "lo": -50, "hi": 10 ** 6, "lines": [2280, 2330]},
                               {}, cmap)
        self.assertEqual((clamped["map_file"], clamped["map_sym"], clamped["seed_file"]), (True, True, False))


class Bytes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_bytes_at_base_count_shared_lines_once(self):
        root = Path(self.root)
        lines = [f"v{i} = {'x' * i}" for i in range(1, 11)]
        (root / "hamstercule").mkdir()
        (root / "tests").mkdir()
        (root / "hamstercule/a.py").write_text("\n".join(lines) + "\n")
        (root / "tests/test_a.py").write_text("import a\n" * 5)
        git = lambda *a: subprocess.run(["git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@t", *a],
                                        check=True, capture_output=True, text=True).stdout.strip()
        git("init", "-q")
        git("add", ".")
        git("commit", "-qm", "base")
        (root / "state.json").write_text(json.dumps({"items": {"T20": {"base": git("rev-parse", "HEAD")}}}))
        log = write_log(root / "T20.do.1.json", self.root, [
            ("Bash", {"command": "sed -n 2,5p hamstercule/a.py; sed -n 4,8p hamstercule/a.py; tail -n 3 "
                                 "hamstercule/a.py; grep -n v1 hamstercule/a.py"}),
            ("Read", {"file_path": f"{self.root}/tests/test_a.py"}), ("Bash", {"command": EDIT})])
        cost = lambda lo, hi: sum(len(x) + 1 for x in lines[lo - 1:hi])
        with census.Sources(repo=self.root, state=root / "state.json") as src:
            r = census.row("T20", log, src=src)
        us = r["units"]
        self.assertEqual([u.get("lines") for u in us], [[2, 5], [4, 8], [8, 10], None, [1, 5]])
        self.assertEqual([u["bytes"] for u in us], [cost(2, 5), cost(4, 8), cost(8, 10), 2 / 4, 45])
        self.assertEqual(r["distinct_read_bytes"], {"module": cost(2, 10), "tests": 45})
        self.assertTrue(r["first_edit_file_read_before"])
        self.assertTrue(census.LIGHT(us[4], "tests"))        # a whole short test file is a test head
        s = census.summary([r])
        self.assertEqual(s["distinct_read_bytes_per_task"]["module"]["median"], cost(2, 10))
        self.assertEqual((s["module_read_shape"]["n"], s["tests_read_shape"]["whole_file"]), (3, 1))
        self.assertEqual(s["module_reads"]["unknown_seed"], 3)
        bare = census.row("T20", log)
        self.assertFalse(any("bytes" in u for u in bare["units"]) or "distinct_read_bytes" in bare)
        self.assertIsNone(bare["base"])


if __name__ == "__main__":
    unittest.main()
