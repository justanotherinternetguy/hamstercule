"""Standing worker nodes follow the hub's code: self-update on a clone several node processes share, the hub's code
offer and node records, the node client's drain and restart, prompt localization and stale-node gating."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from hamstercule import selfupdate  # noqa: E402
from test_team import sh  # noqa: E402


# ==== 1. selfupdate core ====


QUIET = (lambda *_: None)


def tmpdir(test) -> Path:
    d = Path(tempfile.mkdtemp())
    test.addCleanup(shutil.rmtree, d, True)
    return d


def hamstercule_project(d: Path):
    """A small project that is Hamstercule (hamstercule/hub.py and bin/ham), and `land(text)`, which commits a new
    hub.py onto it and ham/main and gives the commit."""
    proj = d / "proj"
    (proj / "hamstercule").mkdir(parents=True)
    (proj / "bin").mkdir()
    (proj / "bin" / "ham").write_text("#!/bin/sh\n")
    (proj / "hamstercule" / "__init__.py").write_text("")
    (proj / "hamstercule" / "cli.py").write_text("def main(argv=None):\n    raise SystemExit(0)\n")
    sh(proj, "init", "-q")

    def land(text):
        (proj / "hamstercule" / "hub.py").write_text(text)
        sh(proj, "add", "-A")
        sh(proj, "commit", "-qm", text)
        sh(proj, "branch", "-f", "ham/main")
        return sh(proj, "rev-parse", "HEAD")
    return proj, land


class SharedClone(unittest.TestCase):
    """Several node processes run from one code clone: they never move it under each other, a process that finds it
    moved already says so, and a rollback that did not happen is said rather than hidden."""

    def setUp(self):
        self.d = d = tmpdir(self)
        self.proj, self.land = hamstercule_project(d)
        self.c1 = self.land("X = 1\n")
        self.code = d / "code"
        sh(d, "clone", "-q", str(self.proj), str(self.code))

    def head(self):
        return sh(self.code, "rev-parse", "HEAD")

    def fetch(self):
        f = self.d / "hub.bundle"
        sh(self.proj, "bundle", "create", str(f), "HEAD")
        return f.read_bytes()

    def test_the_joined_project_clone_or_a_dirty_one_is_never_moved(self):
        c2 = self.land("X = 2\n")
        keep = selfupdate.Keep(self.d / "w", self.code, out=QUIET, proj=self.code)
        self.assertFalse(keep.wants(c2))
        self.assertIn("is the joined project clone itself", keep.report()["unmovable"])
        self.assertIn("is the joined project clone itself", keep.take(c2, self.fetch))
        self.assertEqual(self.head(), self.c1)

        keep = selfupdate.Keep(self.d / "w", self.code, out=QUIET)
        self.assertIsNone(keep.report()["unmovable"])
        self.assertTrue(keep.wants(c2))
        (self.code / "hamstercule" / "hub.py").write_text("X = 9\n")      # a tracked file, changed by hand
        self.assertIn("uncommitted changes", keep.report()["unmovable"])
        self.assertFalse(keep.wants(c2))

    @unittest.skipIf(selfupdate.fcntl is None, "no flock on this platform")
    def test_a_running_task_holds_off_the_exclusive_lock(self):
        active = selfupdate.Active(self.code)
        active.acquire()
        active.acquire()                                                 # idempotent
        self.assertIsNone(selfupdate.try_exclusive_active(self.code))
        active.release()
        active.release()
        fd = selfupdate.try_exclusive_active(self.code)
        self.assertIsNotNone(fd)
        self.assertIsNone(selfupdate.try_exclusive_active(self.code))    # held exclusively: nobody else gets it
        selfupdate.release_exclusive(fd)
        fd = selfupdate.try_exclusive_active(self.code)
        self.assertIsNotNone(fd)
        os.close(fd)
        with selfupdate.clone_lock(self.code):                           # not a git clone: nothing to lock
            pass
        self.assertIsNone(selfupdate.git_common(self.d))
        os.close(selfupdate.try_exclusive_active(self.d))

    def test_a_sibling_finds_the_clone_moved_and_a_rollback_it_cannot_make_is_said(self):
        c2 = self.land("X = 2\n")
        first = selfupdate.Keep(self.d / "w1", self.code, out=QUIET)
        second = selfupdate.Keep(self.d / "w2", self.code, out=QUIET)
        self.assertEqual((first.commit, second.commit), (self.c1, self.c1))
        self.assertTrue(first.wants(c2) and second.wants(c2))
        with patch.object(selfupdate, "exec_again", side_effect=SystemExit("exec")):
            with self.assertRaises(SystemExit):
                first.take(c2, self.fetch)
            self.assertEqual(self.head(), c2)
            m1 = selfupdate.read(first.path)
            self.assertEqual((m1["phase"], m1["from"], m1["to"], m1["moved_head"]), ("switching", self.c1, c2, True))
            with self.assertRaises(SystemExit):
                second.take(c2, self.fetch)                              # HEAD is at c2 already: nothing merged
        self.assertEqual(self.head(), c2)
        m2 = selfupdate.read(second.path)
        self.assertEqual((m2["phase"], m2["from"], m2["to"], m2["moved_head"]), ("switching", self.c1, c2, False))
        self.assertEqual(selfupdate.read(first.path), m1)

        # the second one's new code fails while starting: it did not move the clone, so it does not move it back
        with patch.object(selfupdate, "exec_again", side_effect=AssertionError("must not restart")):
            selfupdate.back(second.path, "boom", self.code, out=QUIET)
        self.assertEqual(self.head(), c2)
        failed = selfupdate.read(second.path)["failed"]
        self.assertTrue(failed["rollback_failed"])
        self.assertEqual(failed["commit"], c2)
        self.assertIn("boom (rollback failed:", failed["why"])

        # the first one's reset fails: said, not restarted, and shown although c2 is the commit it runs
        real = selfupdate.git_rc

        def no_reset(d, *args, **kw):
            return (1, "", "nope") if args[:1] == ("reset",) else real(d, *args, **kw)
        with patch.object(selfupdate, "git_rc", no_reset), \
                patch.object(selfupdate, "exec_again", side_effect=AssertionError("must not restart")):
            selfupdate.back(first.path, "boom", self.code, out=QUIET)
        self.assertEqual(self.head(), c2)
        again = selfupdate.Keep(self.d / "w1", self.code, out=QUIET)     # the process, still on c2
        self.assertEqual(again.commit, c2)
        shown = again.report()["failed"]
        self.assertEqual((shown["commit"], shown["rollback_failed"]), (c2, True))
        self.assertIn("nope", shown["why"])

        # a marker from before moved_head (the hub, an executor) still rolls back
        selfupdate.write(first.path, {"phase": "starting", "from": self.c1, "to": c2})
        with patch.object(selfupdate, "exec_again", side_effect=SystemExit("exec")):
            with self.assertRaises(SystemExit):
                selfupdate.back(first.path, "boom", self.code, out=QUIET)
        self.assertEqual(self.head(), self.c1)
        self.assertNotIn("rollback_failed", selfupdate.read(first.path)["failed"])

    def test_the_hub_bundle_is_a_file_and_a_failed_rollback_shows_on_its_status(self):
        hub = SimpleNamespace(root=self.proj, cfg=lambda k: True, ws=SimpleNamespace(
            p=lambda *a: self.d.joinpath("ws", *a), event=lambda *a, **kw: None))
        follow = selfupdate.Follow(hub, self.code, out=QUIET)
        self.assertEqual(follow.offer, self.c1)
        f = follow.bundle_path()
        self.assertTrue(f.is_file())
        self.assertEqual(follow.bundle(), f.read_bytes())
        self.assertEqual(follow.bundle_path(), f)

        selfupdate.write(follow.path, {"phase": "ok", "failed": {"commit": self.c1, "why": "x"}})
        self.assertIsNone(follow.status()["failed"])                     # the commit it runs: history
        selfupdate.write(follow.path, {"phase": "ok", "failed": {"commit": self.c1, "why": "x",
                                                                  "rollback_failed": True}})
        self.assertTrue(follow.status()["failed"]["rollback_failed"])


# (section end)


# ==== 2. hub: code offer and node records ====


class HubCodeOffer(unittest.TestCase):
    """The hub tells every member the commit it runs, serves it to any member, keeps what each node says it runs,
    and shows the nodes that run something else."""

    OFFER, OLD = "a" * 40, "b" * 40

    def setUp(self):
        import json
        from test_team import Team
        self.json = json
        self.t = Team(tmpdir(self), names=("alice", "bob"), rounds=1)
        self.addCleanup(self.t.close)
        self.bundle = tmpdir(self) / "code.bundle"
        self.bundle.write_bytes(b"bundle bytes \x00\x01")
        self.t.hub.follow = self.follow(self.OFFER)

    def follow(self, offer):
        return SimpleNamespace(offer=offer, bundle_path=lambda: self.bundle,
                               status=lambda: {"commit": offer, "dir": "/hub", "follows": bool(offer), "off": "",
                                               "ready": None, "failed": None})

    def call(self, path, who="alice", body=None):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.t.server.server_address[1], timeout=30)
        c.request("POST" if body is not None else "GET", path, body=None if body is None else self.json.dumps(body),
                  headers={"Authorization": f"Bearer {self.t.tokens[who]}"})
        r = c.getresponse()
        out = (r.status, r.read())
        c.close()
        return out

    def send(self, kind, body, who="alice"):
        status, data = self.call("/v1/envelope", who, {"proto": 2, "seq": 0, "type": kind, "body": body})
        self.assertEqual(status, 200)
        return self.json.loads(data)

    def member(self, name):
        return self.json.loads(self.call("/v1/status")[1])["members"][name]["code"]

    def stale_events(self, node):
        return [e for e in self.t.events("node_stale") if e.get("node") == node]

    def test_a_want_with_code_is_told_the_offer_and_the_hub_paths(self):
        from hamstercule import render
        reply = self.send("want", {"n": 1, "code": {"commit": self.OFFER, "failed": None, "unmovable": None},
                                   "draining": False})
        self.assertTrue(reply["ok"])
        self.assertEqual(reply["code"], {"commit": self.OFFER})
        self.assertEqual(reply["hub_paths"], {"root": str(self.t.ws.root), "ham": str(render.HAM)})
        code = self.member("alice")
        self.assertEqual((code["commit"], code["short"], code["stale"]), (self.OFFER, self.OFFER[:10], False))
        self.assertEqual(self.send("ping", {})["code"], {"commit": self.OFFER})
        self.assertEqual(self.stale_events("alice"), [])

    def test_a_legacy_want_is_accepted_and_the_member_shows_stale(self):
        reply = self.send("want", {"n": 1}, who="bob")
        self.assertTrue(reply["ok"])
        code = self.member("bob")
        self.assertTrue(code["stale"])
        self.assertEqual(code["stale_why"], "no code commit reported (pre-update node)")
        self.assertEqual(code["short"], None)
        self.assertEqual(len(self.stale_events("bob")), 1)
        page = self.call("/", who="bob")[1].decode()
        self.assertIn("bob (no code commit reported (pre-update node))", page)
        self.assertIn("unknown</span> <span class='pill p-warn'", page)
        self.assertFalse((self.t.ws.p("local", "node_code.json")).exists() and
                         "bob" in self.t.ws.read_json(self.t.ws.p("local", "node_code.json"), {}))

    def test_repeated_beats_log_one_node_stale_event(self):
        for _ in range(4):
            reply = self.send("beat", {"task": "none", "lease": "x", "code": {"commit": self.OLD}, "draining": True},
                              who="bob")
            self.assertEqual(reply["code"], {"commit": self.OFFER})
        got = self.stale_events("bob")
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["why"], f"running {self.OLD[:10]}, hub runs {self.OFFER[:10]}")
        code = self.member("bob")
        self.assertTrue(code["stale"] and code["draining"])
        self.assertEqual(len(self.stale_events("bob")), 1)          # the status page does not log it again

    def test_any_member_fetches_the_code_and_a_hub_without_an_offer_has_none(self):
        status, data = self.call("/v1/code", who="bob")
        self.assertEqual((status, data), (200, self.bundle.read_bytes()))
        tasks = self.json.loads(self.call("/v1/tasks?wait=0")[1])
        self.assertEqual(tasks["code"], {"commit": self.OFFER})
        self.t.hub.follow = self.follow(None)
        status, data = self.call("/v1/code")
        self.assertEqual((status, self.json.loads(data)), (404, {"error": "this hub gives no code"}))
        self.assertNotIn("code", self.json.loads(self.call("/v1/tasks?wait=0")[1]))
        self.assertNotIn("code", self.send("want", {"n": 1}))

    def test_records_go_to_local_and_beats_make_no_state_commit(self):
        from hamstercule.gitio import STATE
        self.t.hub.handle([], now=self.t.clock)
        before = sh(self.t.ws.root, "rev-parse", STATE)
        for _ in range(3):
            self.send("beat", {"task": "none", "lease": "x", "code": {"commit": self.OFFER}})
        self.assertEqual(sh(self.t.ws.root, "rev-parse", STATE), before)
        rec = self.t.ws.read_json(self.t.ws.p("local", "node_code.json"), {})["alice"]
        self.assertEqual((rec["commit"], rec["draining"], rec["unmovable"], rec["failed"]),
                         (self.OFFER, False, None, None))
        weird = {"commit": "not a sha", "unmovable": "x" * 900, "failed": {"commit": self.OLD, "why": "y" * 900}}
        self.assertEqual(self.t.hub.record_code("alice", weird, "yes")["unmovable"], "x" * 300)
        rec = self.t.ws.read_json(self.t.ws.p("local", "node_code.json"), {})["alice"]
        self.assertEqual((rec["commit"], rec["draining"], rec["failed"]["commit"], len(rec["failed"]["why"])),
                         (None, False, self.OLD, 600))


# (section end)


# ==== 3. node client: drain and self-update ====


# (section end)


# ==== 4. prompt localization ====


# (section end)


# ==== 5. stale-node gating ====


# (section end)


if __name__ == "__main__":
    unittest.main()
