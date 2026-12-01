"""What a node measures of its agent's runs: kept by the hub from heartbeats, reported by `ham metrics`."""
import json
import math
import os
import subprocess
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

    def run_(self, n, task, arms=None, v=2, fe=60000, el=100000, read=7, land=True, calls=None, difficulty=None, **kw):
        tid = f"{task}.do"
        if difficulty is not None:
            self.ws.write_json(self.ws.p("board", f"{task}.json"),
                               {"id": task, "kind": "do", "title": task, "difficulty": difficulty})
        if calls is not None:
            kw["calls"] = calls
        ev = [{"event": "task_open", "task": tid, **({"arms": arms} if arms is not None else {})},
              {"event": "leased", "task": tid, "node": "n1"}]
        ev.append({"event": "agent_measure", "task": tid, "node": "n1",
                   **M(run=f"{n:012x}", v=v, seq=1, ended=True, first_edit_ms=fe, elapsed_ms=el,
                       before_edit={"calls": 9, "read": read, "search": 1, "run": 0}, **kw)})
        if land is not None:
            ev.append({"event": "submitted", "task": tid, "node": "n1"})
            if land != "pending":
                ev.append({"event": "task_completed" if land else "task_sent_back", "task": task,
                           "why": ["the check x"]})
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
        self.assertFalse(a["ab"]["claude"]["v1"]["prereg"])
        self.assertTrue(a["ab"]["claude"]["v2"]["prereg"])
        self.assertIn("claude v1 (not pre-registered) A/B cells (first settled attempts):", out)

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
        # An arms-less task_open still resets arms to unknown, unlike an arms-less leased.
        reset_ev = ([{"event": "task_open", "task": "T105.do", "arms": {"seed": True, "map": True}}]
                    + self.run_(5, "T105"))
        self.assertEqual(metrics.agents(self.ws, reset_ev)["runs"][0]["arms"],
                         {"seed": "unknown", "map": "unknown"})

    def test_exclusions_attempts_and_units(self):
        on = {"seed": True, "map": True}
        ev = (self.run_(1, "T101", arms=on, calls=0, difficulty="easy")                # never started
              + self.run_(2, "T102", arms=on, land=False, difficulty="medium")         # attempt 1, sent back (kept)
              + self.run_(3, "T102", arms=on, land=True)                               # attempt 2 after sent_back
              + self.run_(4, "T103", arms=on, land=None, difficulty="hard")            # not handed in
              + [{"event": "lease_expired", "task": "T103.do", "node": "n1"}]          # lease expired before reissue
              + self.run_(5, "T103", arms=on, land=True)                               # reissued attempt 1 (kept)
              + self.run_(6, "T104", arms=on, land="pending")                          # pending, unlabelled
              + self.run_(7, "T105", land=True)                                        # arms unknown
              + self.run_(8, "T92", arms=on, land=True)                                # kept, sorts before T102 by int
              + self.run_(9, "T92", arms=on, land=True))                               # duplicate settled attempt 1
        a = metrics.agents(self.ws, ev)
        by_run = {r["run"]: r for r in a["runs"]}
        self.assertFalse(by_run["000000000001"]["started"])
        self.assertEqual((by_run["000000000001"]["item"], by_run["000000000001"]["difficulty"]), ("T101", "easy"))
        self.assertEqual((by_run["000000000002"]["attempt"], by_run["000000000003"]["attempt"]), (1, 2))
        self.assertEqual((by_run["000000000004"]["attempt"], by_run["000000000005"]["attempt"]), (1, 1))
        self.assertEqual(by_run["000000000006"]["difficulty"], "unlabelled")
        b = a["ab"]["claude"]["v2"]
        self.assertEqual(b["units"], ["T92", "T102", "T103"])
        self.assertEqual(b["excluded"], {"never started": 1, "arms unknown": 1, "attempt > 1": 1,
                                         "not handed in": 1, "pending": 1, "duplicate": 1})
        kept_no_arms, excl_no_arms = metrics.units(a["runs"], "claude", 2, need_arms=False)
        self.assertEqual([r["item"] for r in kept_no_arms], ["T92", "T102", "T103", "T105"])
        self.assertEqual(excl_no_arms["arms unknown"], 0)
        out = "\n".join(metrics.agent_lines(a))
        self.assertIn("    excluded: never started 1, arms unknown 1, attempt > 1 1, not handed in 1, pending 1, "
                      "duplicate 1", out)

    def test_effect_stratified_exact_dropped_and_sampled(self):
        # 3 strata x 6 units (3 on, 3 off): 20^3 = 8000 <= 20000 exact relabellings, known x0.5 shift.
        y, on, strata = [], [], []
        for s, base in (("easy", 10.0), ("medium", 11.0), ("hard", 12.0)):
            for j, off_v in enumerate((base - 0.1, base, base + 0.1)):
                y.extend([off_v + math.log(0.5), off_v])
                on.extend([True, False])
                strata.extend([s, s])
        res = metrics.effect(y, on, strata)
        self.assertTrue(res["exact"])
        self.assertEqual((res["relabellings"], res["n_on"], res["n_off"], res["dropped"]), (8000, 9, 9, []))
        self.assertEqual(res["ratio"], 0.5)
        self.assertIsNotNone(res["ci"])
        self.assertTrue(res["ci"][0] <= 0.5 <= res["ci"][1] < 1.0)
        self.assertLess(res["p"], 0.05)
        # Adding a one-sided stratum drops it without changing n_on, n_off, ratio or p.
        res2 = metrics.effect(y + [15.0, 16.0], on + [True, True], strata + ["unlabelled", "unlabelled"])
        self.assertEqual(res2["dropped"], ["unlabelled"])
        self.assertEqual((res2["n_on"], res2["n_off"], res2["ratio"], res2["p"]), (9, 9, res["ratio"], res["p"]))
        # 30 units in 3 strata of 10 (5 on, 5 off each): comb(10,5)^3 > 20000 -> sampled path, reproducible.
        sy, son, ss = [], [], []
        for s, base in (("easy", 10.0), ("medium", 11.0), ("hard", 12.0)):
            for j in range(5):
                sy.extend([base + 0.05 * j + math.log(0.5), base + 0.05 * j])
                son.extend([True, False])
                ss.extend([s, s])
        samp1 = metrics.effect(sy, son, ss)
        samp2 = metrics.effect(sy, son, ss)
        self.assertFalse(samp1["exact"])
        self.assertEqual(samp1["relabellings"], metrics.SAMPLE_DRAWS + 1)
        self.assertEqual(samp1, samp2)
        self.assertEqual(samp1["ratio"], 0.5)
        # value() works on both live runs and replay baseline rows, returning None for missing values.
        row = replayed(1, calls=40, fe=None, read=6)
        self.assertIsNone(metrics.value(row, "first_edit_ms"))
        self.assertAlmostEqual(metrics.value(row, "elapsed_ms"), math.log(200000))
        self.assertAlmostEqual(metrics.value(row, "calls"), math.log1p(40))
        self.assertAlmostEqual(metrics.value(row, "before_read"), math.log1p(6))
        self.assertAlmostEqual(metrics.value(row, "before_search"), math.log1p(1))

    def test_prereg_digest_is_pinned(self):
        # PREREG_DIGEST pins PREREG so any edit during the A/B window fails the suite;
        # it may change only by a deliberate re-registration before the window.
        self.assertEqual(metrics.PREREG_DIGEST, "fa555fc75447")
        self.assertIsInstance(metrics.prereg_commit(), str)
        self.assertTrue(len(metrics.prereg_commit()) > 0)

    def test_agents_json_is_deterministic_across_hash_seeds(self):
        ev = []
        diffs = ("easy", "medium", "hard")
        n = 0
        for i in range(6):
            for seed in (True, False):
                n += 1
                ev += self.run_(n, f"T{n:03d}", arms={"seed": seed, "map": i % 2 == 0},
                                fe=(30000 if seed else 60000) + 1000 * i, land=i != 0,
                                difficulty=diffs[i % 3])
        ev += self.run_(99, "T099", arms={"seed": True, "map": True}, calls=0, difficulty="easy")
        j1 = json.dumps(metrics.agents(self.ws, ev), sort_keys=True)
        j2 = json.dumps(metrics.agents(self.ws, ev), sort_keys=True)
        self.assertEqual(j1, j2)
        self.ws.p("events.jsonl").write_text("".join(json.dumps({"t": 1, **x}) + "\n" for x in ev))
        code = (f"import json, sys; sys.path.insert(0, {str(HERE.parent)!r}); "
                f"from hamstercule import metrics; from hamstercule.ws import Workspace; "
                f"ws = Workspace({str(self.ws.root)!r}); "
                f"ev = [e for e in ws.read_jsonl(ws.p('events.jsonl')) if isinstance(e, dict) and 'event' in e]; "
                f"sys.stdout.write(json.dumps(metrics.agents(ws, ev), sort_keys=True))")
        outs = [subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                               env={**os.environ, "PYTHONHASHSEED": s}).stdout for s in ("1", "2")]
        self.assertEqual(outs[0], outs[1])
        self.assertEqual(outs[0], j1)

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
            for m_name in metrics.METRICS:
                self.assertEqual(b["effects"][f][m_name]["why"], "n too small")
                self.assertEqual((b["effects"][f][m_name]["n_on"], b["effects"][f][m_name]["n_off"]), (4, 4))
        self.assertIn("n too small", "\n".join(metrics.agent_lines(small)))
        big = metrics.agents(self.ws, ev_for(5))
        e = big["ab"]["claude"]["v2"]["effects"]["seed"]["first_edit_ms"]
        self.assertEqual((e["n_on"], e["n_off"]), (5, 5))
        self.assertTrue(0.45 < e["ratio"] < 0.55)
        self.assertTrue(e["exact"])
        self.assertEqual(e["relabellings"], 252)
        self.assertEqual(e["p"], round(2 / 252, 4))
        self.assertTrue(0 < e["p"] < 0.05)
        self.assertEqual(big["ab"]["claude"]["v2"]["effects"]["seed"]["elapsed_ms"]["ratio"], 1.0)
        self.assertEqual(big["ab"]["claude"]["v2"]["cells"]["seed_on/map_on"]["sent_back"], 1)
        pooled = big["ab_pooled"]["v2"]
        self.assertEqual(pooled["label"], "exploratory")
        p = pooled["effects"]["seed"]["first_edit_ms"]["p"]
        self.assertTrue(0 < p < 0.05)
        self.assertEqual(metrics.agents(self.ws, ev_for(5))["ab_pooled"]["v2"]["effects"]["seed"]["first_edit_ms"]["p"], p)
        self.ws.p("events.jsonl").write_text("".join(json.dumps({"t": 1, **x}) + "\n" for x in ev_for(5)))
        m = metrics.compute(self.ws)
        out = metrics.text(m)
        self.assertIn(f"A/B pre-registered: PREREG {metrics.PREREG_DIGEST}", out)
        self.assertIn("claude v2 A/B cells (first settled attempts): seed_on/map_on 3, seed_on/map_off 2", out)
        self.assertIn("    excluded: never started 0, arms unknown 0, attempt > 1 0, not handed in 0, pending 0, "
                      "duplicate 0", out)
        self.assertIn("    seed first_edit_ms: ratio ", out)
        self.assertIn("(model-based: the arms follow task-number bits)", out)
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
