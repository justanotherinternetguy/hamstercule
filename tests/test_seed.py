"""The task seed: files a task most likely needs, with defs and line numbers, and earlier tasks' notes on them."""
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from hamstercule import seed  # noqa: E402
from hamstercule.gitio import IDENT  # noqa: E402

A = '"""Alpha: reading the settings."""\n\n\ndef load_settings(path):\n    """Read the settings file."""\n' \
    '    return open(path).read()\n\n\nclass Store:\n    def keep(self, item):\n        return item\n'
B = '"""Bravo: the scheduler."""\nimport time\n\n\ndef frobnicate(jobs):\n    """Frobnicate the jobs quickly."""\n' \
    '    return sorted(jobs)\n\n\ndef frobnicate_all(queues):\n    return [frobnicate(q) for q in queues]\n'
C = '"""Charlie: parsing configuration."""\n\n\ndef parse_config(text):\n    return dict(line.split("=") ' \
    'for line in text.splitlines())\n'
README = "# Project\n\nIntro.\n\n## Config format\n\nKeys and values, one per line.\n"
BROKEN = "def oops(:\n    pass\n"
REPORT = "# T001\n\n## What changed\n\nRetries.\n\n## Worth knowing\n\n- The retry loop in c.py is capped at three " \
         "tries.\n- Second point.\n"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True,
                          env={**os.environ, **IDENT}).stdout.strip()


def commit(repo, msg, files):
    for name, body in files.items():
        (repo / name).write_text(body)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)
    return git(repo, "rev-parse", "HEAD")


class Seed(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        commit(self.repo, "start", {"a.py": A, "b.py": B, "c.py": C, "README.md": README, "broken.py": BROKEN})
        t1 = commit(self.repo, "T001: frobnicate faster with a retry loop",
                    {"c.py": C + "\n\ndef retry(fn):\n    return fn()\n"})
        t2 = commit(self.repo, "T002: document the settings format", {"README.md": README + "\nMore.\n"})
        self.head = git(self.repo, "rev-parse", "HEAD")
        self.board = self.root / "ws" / "board"
        (self.board / "T001").mkdir(parents=True)
        (self.board / "T001.json").write_text(json.dumps({"title": "frobnicate faster with a retry loop",
                                                          "body": "Jobs frobnicate slowly; retry them."}))
        (self.board / "T001" / "report.md").write_text(REPORT)
        (self.board / "T002.json").write_text(json.dumps({"title": "document the settings format", "body": ""}))
        self.st = {"items": {"T001": {"landed": t1, "done": 1}, "T002": {"landed": t2, "done": 2},
                             "T003": {"state": "open"}}}
        wsdir = self.root / "ws"
        self.ws = types.SimpleNamespace(root=self.repo, p=lambda *parts: wsdir.joinpath(*map(str, parts)),
                                        read_json=lambda p: json.loads(Path(p).read_text())
                                        if Path(p).exists() else None)

    def test_index_lines_and_broken_files(self):
        seed._TREES.clear()
        seed._BLOBS.clear()             # the same blobs may be memoized by another test: this one fills the cache
        files = seed.index(self.repo, self.head, cache=self.root / "cache")
        self.assertEqual({"a.py", "b.py", "c.py", "README.md", "broken.py"}, set(files))
        self.assertEqual(["<module>"], [s["q"] for s in files["broken.py"]])
        lines = B.splitlines()
        for s in files["b.py"]:
            if not s["q"].startswith("<"):
                self.assertTrue(lines[s["line"] - 1].startswith(f"def {s['q']}("), s)
        self.assertIn("Store.keep", [s["q"] for s in files["a.py"]])
        self.assertIn("Config format", [s["q"] for s in files["README.md"]])
        self.assertTrue(list((self.root / "cache").glob("*.json")))
        seed._TREES.clear()
        seed._BLOBS.clear()
        self.assertEqual(files, seed.index(self.repo, self.head, cache=self.root / "cache"))     # from the cache

    def test_choose_ranks_named_first_and_brings_history(self):
        git(self.repo, "update-ref", "refs/heads/ham/main", self.head)
        s = seed.choose(self.ws, self.st, "Make b.py frobnicate faster", "The jobs wait too long.", n_files=2)
        self.assertEqual(self.head, s["head"])
        self.assertEqual(["b.py", "c.py"], [f["path"] for f in s["files"]])
        self.assertEqual("named in the task", s["files"][0]["why"])
        self.assertEqual("changed by similar tasks", s["files"][1]["why"])
        self.assertEqual(["b.py"], s["named"])
        lines = B.splitlines()
        self.assertTrue(s["files"][0]["syms"])
        for q, line in s["files"][0]["syms"]:
            self.assertTrue(lines[line - 1].startswith(f"def {q}("))
        self.assertEqual("T001", s["notes"][0]["task"])
        self.assertIn("capped at three tries", s["notes"][0]["note"])
        out = seed.text(s)
        self.assertTrue(out.startswith("## Where to start\n\nChosen by word match over ham/main at " + self.head[:8]))
        self.assertIn("- `b.py` (named in the task): `frobnicate` :5", out)
        self.assertIn("Earlier tasks on these files:\n- T001 (frobnicate faster", out)
        self.assertLessEqual(len(out.encode()), 1500)
        small = seed.text(s, cap=300)
        self.assertLessEqual(len(small.encode()), 300)
        self.assertIn("`b.py`", small)
        self.assertNotIn("Earlier tasks", small)

    def test_nothing_to_give(self):
        self.assertEqual({}, seed.choose(self.ws, self.st, "b.py", "", n_files=0))
        self.assertEqual({}, seed.choose(self.ws, self.st, "b.py", ""))            # no ham/main
        self.assertEqual("", seed.text({}))
        self.assertEqual("", seed.text({"files": [], "head": "x"}))

    def test_replay(self):
        res = seed.replay(self.repo, self.board)
        self.assertEqual(["T001", "T002"], [r["id"] for r in res["tasks"]])
        self.assertEqual(["c.py"], res["tasks"][0]["gold"])
        self.assertEqual(2, res["n"])


if __name__ == "__main__":
    unittest.main()
