"""What a node measures of its agent's runs: kept by the hub from heartbeats, reported by `ham metrics`."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("HAM_NO_ASK", "1")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from hamstercule import metrics  # noqa: E402
from hamstercule.hub import ABOUT_A_TASK, activity, measure  # noqa: E402
from test_board import BoardTeam, board_project  # noqa: E402

KINDS = {"read": 10, "search": 5, "edit": 6, "run": 4, "other": 3, "unknown": 2, "mixed": 10}


def M(**kw):
    """A measure as stream.Activity.take() sends it, with what a test changes."""
    m = {"v": 1, "run": "3f9c0a1b2c4d", "seq": 7, "program": "claude", "elapsed_ms": 123456, "ended": False,
         "status": "", "calls": 40, "child": 3, "failed": 2, "kinds": dict(KINDS),
         "contains": {"read": 18, "search": 9, "edit": 8, "run": 7},
         "first_edit_attempt_ms": 61000, "first_edit_ms": 64000,
         "before_edit": {"calls": 12, "read": 7, "search": 4, "run": 1}}
    m.update(kw)
    return m


class Hub(unittest.TestCase):
    def test_a_measure_keeps_only_known_fields_of_known_types(self):
        self.assertEqual(measure(M()), M())             # the shape a node sends goes through as it is
        got = measure(M(program="gemini", calls=True, child=-4, failed=10 ** 12, ended=1, status="x" * 50, seq="7",
                        kinds={"read": 3, "write": 9, "edit": False}, contains={"run": 2, "mixed": 5},
                        first_edit_ms=None, first_edit_attempt_ms="soon", before_edit={"calls": 2, "evil": 1},
                        evil="y"))
        self.assertEqual(got, {**M(), "program": "other", "calls": 0, "child": 0, "failed": 10 ** 9, "ended": False,
                               "status": "x" * 20, "seq": 0,
                               "kinds": {"read": 3, "search": 0, "edit": 0, "run": 0, "other": 0, "unknown": 0,
                                         "mixed": 0},
                               "contains": {"read": 0, "search": 0, "edit": 0, "run": 2},
                               "first_edit_ms": None, "first_edit_attempt_ms": None,
                               "before_edit": {"calls": 2, "read": 0, "search": 0, "run": 0}})
        for bad in ("nope", M(run=None), M(run="XYZ"), M(run="abc"), M(run="a" * 33), M(program=None), M(program="")):
            self.assertIsNone(measure(bad))
        no_program = M()
        del no_program["program"]
        self.assertIsNone(measure(no_program))
        # a bad measure is dropped and the rest kept; a good one alone is still something to say
        self.assertEqual(activity({"calls": 3, "measure": M(run="BAD")}), {"calls": 3})
        self.assertEqual(activity({"measure": M()}), {"measure": M()})
        self.assertIsNone(activity({"calls": True, "measure": "x"}))


class Beats(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.t = BoardTeam(self.tmp.name)
        self.addCleanup(self.t.close)
        self.t.post("add mul", check="tests")
        self.t.hub.cycle(now=self.t.clock)
        self.alice = self.t.nodes["alice"]
        self.tid = self.alice.next(1)["tasks"][0]["id"]

    def test_an_ended_run_is_logged_once_past_the_activity_cap(self):
        t, alice, tid = self.t, self.alice, self.tid
        t.hub.ws.cfg["drive"]["activity_events"] = 1
        lease = alice.cfg["leases"][tid]["lease"]
        beat = lambda act: self.assertTrue(alice.send("beat", {"task": tid, "lease": lease, "activity": act})["ok"])
        beat({"calls": 2, "measure": M(seq=1, calls=2)})
        beat({"calls": 3, "measure": M(seq=2)})             # past the cap: not logged
        (said,) = t.events("agent_activity")
        self.assertEqual((said["calls"], said["measure"]["seq"], said["measure"]["run"]), (2, 1, "3f9c0a1b2c4d"))
        self.assertEqual(t.events("agent_measure"), [])     # not ended yet
        beat({"measure": M(seq=3, ended=True, status="success")})
        beat({"measure": M(seq=3, ended=True, status="success")})   # the final beat again
        (m,) = t.events("agent_measure")
        self.assertEqual({k: m[k] for k in ("task", "node", "run", "seq", "ended", "status", "calls")},
                         {"task": tid, "node": "alice", "run": "3f9c0a1b2c4d", "seq": 3, "ended": True,
                          "status": "success", "calls": 40})
        self.assertEqual(len(t.events("agent_activity")), 1)
        beat({"measure": M(run="0123456789ab", seq=1, ended=True)})    # another run of the same lease
        self.assertEqual([e["run"] for e in t.events("agent_measure")], ["3f9c0a1b2c4d", "0123456789ab"])
        self.assertNotIn("agent_measure", ABOUT_A_TASK)      # agents are not told of it


class Compute(unittest.TestCase):
    def test_runs_are_reported_with_what_became_of_their_work(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ws, _ = board_project(Path(tmp.name), board={"triage": False})
        A, B, C, D = "aaaaaaaa0001", "bbbbbbbb0002", "cccccccc0003", "dddddddd0004"
        ev = [
            {"event": "leased", "task": "T001.do", "node": "n1"},
            {"event": "agent_activity", "task": "T001.do", "node": "n1", "calls": 4,
             "measure": M(run=A, seq=2, calls=4, elapsed_ms=5000)},
            {"event": "agent_activity", "task": "T001.do", "node": "n1", "calls": 9,
             "measure": M(run=A, seq=5, calls=9, elapsed_ms=9000)},
            {"event": "agent_activity", "task": "T001.do", "node": "n1", "calls": 1,
             "measure": M(run=A, seq=3, calls=1)},                  # late and out of order: lower seq loses
            {"event": "agent_measure", "task": "T001.do", "node": "n1",
             **M(run=A, seq=6, ended=True, calls=10, elapsed_ms=100000, first_edit_ms=20000)},
            {"event": "agent_activity", "task": "T001.do", "node": "n1", "measure": M(run=A, seq=6, calls=999)},
            {"event": "submitted", "task": "T001.do", "node": "n1"},
            {"event": "task_completed", "task": "T001"},            # landed
            {"event": "agent_measure", "task": "T002.do", "node": "n2",
             **M(run=B, seq=4, ended=True, calls=30, elapsed_ms=300000, first_edit_ms=None, before_edit=None)},
            {"event": "submitted", "task": "T002.do", "node": "n2"},
            {"event": "task_sent_back", "task": "T002", "why": ["the check `tests` failed (exit 1)"]},
            {"event": "agent_measure", "task": "T003.do", "node": "n1",
             **M(run=C, seq=1, ended=True, calls=20, elapsed_ms=200000, first_edit_ms=60000)},
            {"event": "lease_released", "task": "T003.do", "node": "n1"},
            {"event": "submitted", "task": "T003.do", "node": "n1"},     # after the release: another hand-in
            {"event": "agent_measure", "task": "T004.review", "node": "n3",
             **M(run=D, program="codex", ended=True, first_edit_ms=None)},
            {"event": "agent_activity", "task": "T005.do", "node": "old", "calls": 7},
            {"event": "agent_activity", "task": "T005.do", "node": "old", "calls": 2},
        ]
        ws.p("events.jsonl").write_text("".join(json.dumps({"t": 100, **e}) + "\n" for e in ev))
        m = metrics.compute(ws)
        self.assertIn("board", m)                           # the rest is as it was
        runs = {r["run"]: r for r in m["agents"]["runs"]}
        self.assertEqual({k: (r["outcome"], r.get("reason")) for k, r in runs.items()},
                         {A: ("landed", None), B: ("sent_back", "check"), C: ("not_handed_in", None),
                          D: ("not_handed_in", None)})
        self.assertEqual((runs[A]["seq"], runs[A]["calls"], runs[A]["ended"]), (6, 10, True))   # measure wins the tie
        self.assertEqual((runs[A]["kind"], runs[D]["kind"]), ("do", "review"))
        c = m["agents"]["by_program"]["claude"]
        self.assertEqual({k: c[k] for k in ("runs", "ended", "with_edit", "no_edit", "landed", "sent_back", "settled",
                                            "rework_rate")},
                         {"runs": 3, "ended": 3, "with_edit": 2, "no_edit": 1, "landed": 1, "sent_back": 1,
                          "settled": 2, "rework_rate": 0.5})
        self.assertEqual(c["first_edit_ms"], {"median": 40000, "p90": 60000, "n": 2})    # B's null is skipped
        self.assertEqual(c["elapsed_ms"], {"median": 200000, "p90": 300000, "n": 3})
        self.assertEqual(c["before_edit"], {"calls": 12, "read": 7, "search": 4, "n": 2})
        self.assertEqual((c["kinds"]["unknown"], c["unknown_share"]), (6, 0.1))
        self.assertEqual(list(m["agents"]["by_program_other_kinds"]), ["codex"])
        self.assertEqual(m["agents"]["legacy"], {"tasks": 1, "calls": 9})
        out = metrics.text(m)
        self.assertIn("Agents (per run, measured on the node):", out)
        self.assertIn("  claude: 3 runs (3 ended), first edit median 40s p90 60s (n=2), elapsed median 200s", out)
        self.assertIn("before first edit median 7 reads, 4 searches (n=2); unknown 10%; sent back 1 of 2 settled (50%)",
                      out)
        self.assertIn("T002.do | claude | n/a | 300 | 30 | 10/5/6/4/3/2/10 | sent_back (check)", out)
        json.dumps(m)                                       # `ham metrics --json` can print it


if __name__ == "__main__":
    unittest.main()
