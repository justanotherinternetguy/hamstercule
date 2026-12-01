"""What a node measures of its agent's runs: kept by the hub from heartbeats, reported by `ham metrics`."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock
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
        self.assertEqual(m["agents"]["by_program"]["claude"]["versions"], {"v1": 3})
        c = m["agents"]["by_program"]["claude"]["v1"]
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
        self.assertIn("  claude v1: 3 runs (3 ended), first edit median 40s p90 60s (n=2), elapsed median 200s", out)
        self.assertIn("before first edit median 7 reads, 4 searches (n=2); unknown 10%; sent back 1 of 2 settled (50%)",
                      out)
        self.assertIn("T002.do | claude | n/a | 300 | 30 | 10/5/6/4/3/2/10 | sent_back (check)", out)
        json.dumps(m)                                       # `ham metrics --json` can print it


class Arms(unittest.TestCase):
    """Classifier versions never pooled, and the seed x code-map A/B arms read from events, never from parity."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws, _ = board_project(Path(tmp.name), board={"triage": False})

    def run_(self, n, task, arms=None, v=2, fe=60000, el=100000, read=7, land=True, **kw):
        tid = f"{task}.do"
        ev = [{"event": "task_open", "task": tid, **({"arms": arms} if arms is not None else {})}]
        ev.append({"event": "agent_measure", "task": tid, "node": "n1",
                   **M(run=f"{n:012x}", v=v, seq=1, ended=True, first_edit_ms=fe, elapsed_ms=el,
                       before_edit={"calls": 9, "read": read, "search": 1, "run": 0}, **kw)})
        ev += [{"event": "submitted", "task": tid, "node": "n1"},
               {"event": "task_completed" if land else "task_sent_back", "task": task, "why": ["the check x"]}]
        return ev

    def test_versions_are_kept_apart(self):
        ev = self.run_(1, "T101", v=1) + self.run_(2, "T102", v=2) + self.run_(3, "T103", v=2)
        a = metrics.agents(self.ws, ev)
        c = a["by_program"]["claude"]
        self.assertEqual(c["versions"], {"v1": 1, "v2": 2})
        self.assertEqual((c["v1"]["runs"], c["v2"]["runs"]), (1, 2))
        self.assertEqual(c["v1"]["runs"] + c["v2"]["runs"], len(a["runs"]))
        self.assertEqual(sorted(r["v"] for r in a["runs"]), [1, 2, 2])
        out = "\n".join(metrics.agent_lines(a))
        self.assertIn("  claude v1: 1 runs", out)
        self.assertIn("  claude v2: 2 runs", out)
        self.assertNotIn("  claude: ", out)

    def test_arms_from_task_open_then_seed_scored_else_unknown(self):
        ev = (self.run_(1, "T101", arms={"seed": True, "map": False})
              + self.run_(2, "T102", arms={"seed": "yes", "map": 1})                # not bools: not taken
              + [{"event": "seed_scored", "task": "T102", "off": True},
                 {"event": "seed_scored", "task": "T103", "off": False},
                 {"event": "task_open", "task": "T101.do", "arms": {"seed": False, "map": True}}]  # after the run
              + self.run_(3, "T103") + self.run_(4, "T104"))
        runs = {r["task"]: r["arms"] for r in metrics.agents(self.ws, ev)["runs"]}
        self.assertEqual(runs, {"T101.do": {"seed": "on", "map": "off"}, "T102.do": {"seed": "off", "map": "unknown"},
                                "T103.do": {"seed": "on", "map": "unknown"},
                                "T104.do": {"seed": "unknown", "map": "unknown"}})

    def test_effects_need_five_a_side_and_the_p_value_is_fixed(self):
        def ev_for(per_side):
            ev, n = [], 0
            for i in range(per_side):
                for seed in (True, False):
                    n += 1
                    ev += self.run_(n, f"T{n:03d}", arms={"seed": seed, "map": i % 2 == 0},
                                    fe=(30000 if seed else 60000) + 1000 * i, land=i != 0)
            return ev
        small = metrics.agents(self.ws, ev_for(4))
        b = small["ab"]["claude"]["v2"]
        self.assertEqual({k: c["n"] for k, c in b["cells"].items()},
                         {"seed_on/map_on": 2, "seed_on/map_off": 2, "seed_off/map_on": 2, "seed_off/map_off": 2,
                          "unknown": 0})
        for f in ("seed", "map"):
            self.assertIsNone(b["effects"][f]["delta"])
            self.assertEqual(b["effects"][f]["why"], "n too small")
        self.assertIn("n too small", "\n".join(metrics.agent_lines(small)))
        big = metrics.agents(self.ws, ev_for(5))
        e = big["ab"]["claude"]["v2"]["effects"]["seed"]
        self.assertEqual((e["on"]["n"], e["off"]["n"]), (5, 5))
        self.assertEqual(e["delta"]["first_edit_ms"], -30000)
        self.assertEqual(e["delta"]["elapsed_ms"], 0)
        self.assertEqual(big["ab"]["claude"]["v2"]["cells"]["seed_on/map_on"]["sent_back"], 1)
        pooled = big["ab_pooled"]["v2"]
        self.assertEqual(pooled["label"], "exploratory")
        p = pooled["effects"]["seed"]["p_first_edit"]
        self.assertTrue(0 < p < 0.05)
        self.assertEqual(metrics.agents(self.ws, ev_for(5))["ab_pooled"]["v2"]["effects"]["seed"]["p_first_edit"], p)
        self.ws.p("events.jsonl").write_text("".join(json.dumps({"t": 1, **x}) + "\n" for x in ev_for(5)))
        m = metrics.compute(self.ws)
        out = metrics.text(m)
        self.assertIn("claude v2 A/B cells (ended do runs): seed_on/map_on 3, seed_on/map_off 2", out)
        self.assertIn("delta -30s, exploratory p=", out)
        json.dumps(m)


def replayed(n, classifier=2, calls=40, unknown=4, fe=50000, read=6, digest="d1g3st", root_source="init"):
    """A line of `python3 -m hamstercule.stream replay` output."""
    return {"log": f"T{n:03d}.log", "program": "claude", "classifier": classifier, "rules_digest": digest,
            "root": "/wt/x", "root_source": root_source, "calls": calls, "child": 0,
            "kinds": {**{k: 0 for k in KINDS}, "read": calls - unknown, "unknown": unknown},
            "first_edit_ms": fe, "elapsed_ms": 200000,
            "before_edit": None if read is None else {"calls": read + 2, "read": read, "search": 1, "run": 1}}


class Baseline(unittest.TestCase):
    """Live runs against a frozen replay baseline in .hamstercule/measure/baseline.jsonl, and drift lines."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws, _ = board_project(Path(tmp.name), board={"triage": False})
        # two v2 claude runs: first edit 60 s, 7 reads before it, 40 calls, unknown 2 of 40 (5%)
        ev = Arms.run_(self, 1, "T101") + Arms.run_(self, 2, "T102", land=False)
        self.ws.p("events.jsonl").write_text("".join(json.dumps({"t": 1, **x}) + "\n" for x in ev))
        for k, v in (("CLASSIFIER", 2), ("RULES_DIGEST", "d1g3st")):
            patch = mock.patch.object(metrics.stream, k, v)
            patch.start()
            self.addCleanup(patch.stop)

    def base(self, *rows, bad=()):
        self.ws.p("measure").mkdir(exist_ok=True)
        self.ws.p("measure", "baseline.jsonl").write_text("".join(list(bad) + [json.dumps(r) + "\n" for r in rows]))
        m = metrics.compute(self.ws)
        json.dumps(m)
        return m, metrics.text(m)

    def test_same_classifier_gives_after_minus_before(self):
        m, out = self.base(replayed(1, calls=30, unknown=3, fe=40000, read=5),
                           replayed(2, calls=40, unknown=4, fe=50000, read=6, root_source="path"),
                           replayed(3, calls=50, unknown=6, fe=None, read=7))
        b = m["agents"]["baseline"]["programs"]["claude"]
        self.assertEqual({k: b[k] for k in ("classifier", "rules_digest", "logs", "first_edit_ms", "before_edit_read",
                                            "calls", "unknown_share", "no_first_edit", "root_sources")},
                         {"classifier": 2, "rules_digest": "d1g3st", "logs": 3, "first_edit_ms": 45000,
                          "before_edit_read": 6, "calls": 40, "unknown_share": 0.1, "no_first_edit": 1,
                          "root_sources": {"init": 2, "path": 1}})
        c = m["agents"]["baseline"]["before_after"]["claude"]["v2"]
        self.assertTrue(c["compared"])
        self.assertEqual(c["delta"], {"first_edit_ms": 15000, "before_edit_read": 1, "calls": 0,
                                      "unknown_share": -0.05})
        self.assertEqual((c["rework_rate"], c["baseline_rework"]), (0.5, metrics.BASELINE_REWORK))
        self.assertIn("claude v2 (3 logs before, 2 ended runs after): first edit median +15s (60s vs 45s), reads "
                      "before edit +1 (7 vs 6), calls 0 (40 vs 40), unknown share -5 points (5% vs 10%); sent back "
                      "50% (loop 1 board 14% to 16%)", out)
        self.assertIn("claude runs by version: v2 2", out)
        self.assertIn("claude v2 unknown share 5% vs baseline v2 10%: gap -5 points\n", out)   # 5 is not past 5
        self.assertIn("claude rules digest: baseline d1g3st, running d1g3st (same)", out)
        self.assertIn("claude roots guessed from paths or none: 1 of 3 baseline logs (path 1)", out)
        self.assertNotIn("DRIFT", out)
        self.assertNotIn("MISMATCH", out)

    def test_another_classifier_is_not_compared(self):
        m, out = self.base(*(replayed(i, classifier=1) for i in range(3)))
        self.assertEqual(m["agents"]["baseline"]["before_after"]["claude"]["v2"],
                         {"compared": False, "why": "baseline is v1, runs are v2"})
        self.assertIn("claude v2: not compared (baseline is v1, runs are v2)", out)
        self.assertIn("claude rules digest: not compared (baseline v1, running v2)", out)

    def test_an_unknown_share_gap_of_ten_points_is_drift(self):
        _, out = self.base(*(replayed(i, unknown=6) for i in range(3)))
        self.assertIn("claude v2 unknown share 5% vs baseline v2 15%: gap -10 points DRIFT", out)

    def test_a_different_rules_digest_is_flagged(self):
        _, out = self.base(*(replayed(i, digest="0ld") for i in range(3)))
        self.assertIn("claude rules digest: baseline 0ld, running d1g3st MISMATCH", out)

    def test_a_malformed_line_is_skipped(self):
        m, out = self.base(*(replayed(i) for i in range(3)),
                           bad=["not json\n", json.dumps({"log": "x.log", "error": "gone"}) + "\n",
                                json.dumps({**replayed(9), "calls": "many"}) + "\n"])
        self.assertEqual((m["agents"]["baseline"]["lines"], m["agents"]["baseline"]["skipped"]), (3, 3))
        self.assertEqual(m["agents"]["baseline"]["programs"]["claude"]["logs"], 3)
        self.assertIn("3 log(s), 3 bad line(s) skipped", out)

    def test_no_baseline_changes_nothing_but_one_line(self):
        m = metrics.compute(self.ws)
        self.assertIsNone(m["agents"]["baseline"])
        out = metrics.text(m).splitlines()
        said = [x for x in out if "no baseline" in x]
        self.assertEqual(len(said), 1)
        with mock.patch.object(metrics, "baseline_lines", lambda a: []):
            self.assertEqual([x for x in out if x not in said], metrics.text(m).splitlines())
        self.assertNotIn("Drift", "\n".join(out))


if __name__ == "__main__":
    unittest.main()
