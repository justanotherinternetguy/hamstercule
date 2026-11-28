"""End-to-end tests of the harness state machine, with scripted agents in place of LLMs."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import fake_agent  # noqa: E402
from hamstercule import drive, engine, gate, render  # noqa: E402
from hamstercule.ws import HamError, Workspace  # noqa: E402

SCORE_PY = """import json, sys
x = json.load(open(sys.argv[1]))["x"]
t = json.load(open("target.json"))
assert len(x) == len(t)
print("score", -sum((a - b) ** 2 for a, b in zip(x, t)))
"""


def make_repo(tmp, mode="max", **round_cfg):
    root = Path(tmp)
    (root / "score.py").write_text(SCORE_PY)
    (root / "target.json").write_text("[3.0, -2.0, 5.0]")
    (root / "base.json").write_text(json.dumps({"x": [0.0, 0.0, 0.0]}))
    ws = engine.init(root, "toy", mode, "python3 score.py {artifact}")
    cfg = ws.p("config.toml").read_text().replace("protected = []", 'protected = ["score.py", "target.json"]')
    for k, v in round_cfg.items():
        old = next(ln for ln in cfg.splitlines() if ln.startswith(f"{k} ="))
        cfg = cfg.replace(old, f"{k} = {json.dumps(v)}")
    ws.p("config.toml").write_text(cfg)
    ws.p("problem.md").write_text("# toy\n\nMaximise the score of x.\n")
    ws = Workspace(root)
    ws.freeze()
    if mode != "satisfy":
        engine.set_baseline(ws, "base.json")
    return ws


def work(ws, scenario=None) -> list:
    """Do every open task with the scripted agent and hand it in, as nodes and a hub would between them."""
    with ws.lock():
        st = ws.state()
        todo = [tid for tid, rec in st["tasks"].items() if rec["state"] == "open"]
        for tid in todo:
            fake_agent.act(str(ws.p("prompts", f"{tid}.json")), scenario)
            st["tasks"][tid]["state"] = "submitted"
        ws.save_state(st)
    return todo


def run(ws, scenario=None, max_batches=200, until=None):
    """Drive the round engine with the scripted agent, with no hub: whatever is open is done and handed in at
    once. Returns the final view."""
    for _ in range(max_batches):
        v = engine.step(ws)
        if v["done"] or (until and until(v)):
            return v
        work(ws, scenario)
    raise AssertionError("run did not finish")


class Flow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_no_placeholder_is_left_in_any_prompt(self):
        ws = make_repo(self.tmp.name, rounds=2)
        run(ws, {"malformed_once": ["R001.prove.P1"]})          # one retry, so the retry section is rendered too
        prompts = sorted(ws.p("prompts").glob("*.md"))
        roles = {json.loads(p.with_suffix(".json").read_text())["role"] for p in prompts}
        self.assertEqual(roles, set(render.EXTRA))              # every role's template was exercised
        for p in prompts:
            text = p.read_text()
            self.assertNotIn("{{", text, p.name)
            self.assertNotIn("\x00", text, p.name)
            self.assertIn(f"check {p.stem}", text, p.name)       # the closing instruction names the real command

    def test_full_run(self):
        ws = make_repo(self.tmp.name, rounds=3)
        v = run(ws, {"prover": {"R001.P3": "negative", "R002.P2": "in_progress"}})
        st = ws.state()
        self.assertEqual(v["status"], "done")
        self.assertEqual(st["stop_reason"], "round budget (3) used")
        # the champion improved every round from the baseline of -38 and was never replaced by a worse one
        self.assertEqual(st["baseline"], -38.0)
        self.assertAlmostEqual(st["champion"]["score"], -38 * 0.25 ** 3)
        self.assertTrue((ws.root / st["champion"]["stored"]).exists())
        self.assertFalse(Path(st["champion"]["stored"]).is_absolute())
        rec = ws.record()
        self.assertEqual(len(rec), 3 + 2 + 2)
        self.assertEqual({e["status"] for e in rec}, {"accepted", "in_progress"})
        self.assertEqual(sum(e["champion"] for e in rec), 3)
        # the verified dead end excluded D2, and later plans could not assign it
        dirs = ws.directions()
        self.assertEqual(dirs["D2"]["status"], "excluded")
        self.assertTrue(all(e["direction"] != "D2" for e in rec if e["round"] > 1))
        led = ws.ledger()
        self.assertTrue(any(e["kind"] == "dead_end" and e["excludes"] == ["D2"] for e in led))
        self.assertTrue(all(e["verified_by"].startswith("R00") for e in led))
        # the advisor's standing instructions reach the next round's prompts
        self.assertIn("Quote the output of ham score", ws.standing("prover"))
        self.assertIn("Quote the output of ham score", ws.p("prompts", "R002.prove.P1.md").read_text())
        self.assertIn("Collect unfinished work", ws.p("rounds", "R002", "digest.md").read_text())
        self.assertIn("job 42 running", ws.p("rounds", "R003", "digest.md").read_text())
        # final stage
        self.assertTrue(ws.p("final", "report.md").exists())
        self.assertTrue(st["report_audited"])
        self.assertEqual(st["selected"], "R003/P1")
        self.assertEqual(st["calls"], sum(st["issued"].values()))
        for f in ("record.md", "ledger.md"):
            self.assertGreater(len(ws.p(f).read_text()), 200)

    def test_liar_invalid_and_regression_never_become_champion(self):
        ws = make_repo(self.tmp.name, rounds=1)
        run(ws, {"prover": {"R001.P1": "liar", "R001.P2": "invalid", "R001.P3": "regress"},
                 "verifier": {"R001.P2": "sloppy", "R001.P3": "sloppy"}})
        st = ws.state()
        self.assertEqual(st["champion"]["source"], "baseline")
        by = {e["slot"]: e for e in ws.record()}
        self.assertEqual(by["P1"]["status"], "rejected")          # honest verifier caught the false score
        self.assertEqual(by["P2"]["status"], "rejected")          # verifiers waved it through; the gate did not
        self.assertEqual(by["P2"]["objections"][0]["by"], "gate")
        self.assertEqual(by["P3"]["status"], "accepted")          # valid and verified, but worse than the champion
        self.assertFalse(by["P3"]["champion"])
        self.assertEqual(st["stall"], 1)
        self.assertIsNone(st["selected"])                         # nothing verified beat the baseline

    def test_panel_rejection_blocks_acceptance(self):
        ws = make_repo(self.tmp.name, rounds=1)
        run(ws, {"panel": {"R001.P1": "reject", "R001.P2": "reject"}, "prover": {"R001.P3": "negative"}})
        by = {e["slot"]: e for e in ws.record()}
        self.assertEqual(by["P1"]["status"], "rejected")
        self.assertEqual(ws.state()["champion"]["source"], "baseline")
        # fragments the solo verifier confirmed inside the rejected drafts still reached the ledger
        self.assertTrue(any(e["origin"] == "R001/A1" for e in ws.ledger()))
        self.assertIn("Verifier disagreement", ws.p("rounds", "R001", "verification_log.md").read_text())

    def test_retry_then_fail_closed(self):
        ws = make_repo(self.tmp.name, rounds=1)
        sc = {"malformed_once": ["R001.prove.P1"], "skip": ["R001.prove.P2", "R001.verify.P3", "R001.brief.P1"]}
        seen = []
        v = run(ws, sc, until=lambda v: seen.append(v) or False)
        retry = ws.p("prompts", "R001.prove.P1.md").read_text()
        self.assertIn("This is a retry", retry)
        self.assertIn("not valid JSON", retry)
        st = ws.state()
        self.assertEqual(st["issued"]["R001.prove.P1"], 2)
        self.assertIn("R001.prove.P2", st["failed"])
        by = {e["slot"]: e for e in ws.record()}
        self.assertEqual(by["P1"]["status"], "accepted")
        self.assertEqual(by["P2"]["status"], "no_draft")
        self.assertEqual(by["P3"]["status"], "rejected")          # no verdict means unverified, not accepted
        self.assertIn("no valid verdict", by["P3"]["objections"][0]["text"])
        self.assertIn("fallback", ws.p("rounds", "R001", "P1", "briefing.md").read_text())
        self.assertEqual(v["status"], "done")

    def test_prompts_and_state_are_portable(self):
        ws = make_repo(self.tmp.name, rounds=1)
        run(ws)
        root = str(ws.root)
        text = ws.p("prompts", "R001.verify.P1.md").read_text()
        self.assertIn("score -9.5", text.replace("score: -9.5", "score -9.5"))   # the gate result reached the verifier
        self.assertIn(".hamstercule/rounds/R001/P1/verify.R001.verify.P1/", text)
        # the absolute root appears only where it must: the cd line and the ham command
        self.assertEqual(text.count(root), text.count(f"`{root}`") + text.count(f"cd {root}") + text.count(f"-C {root}"))
        for f in ("record.jsonl", "state.json", "rounds/R001/slots.json", "prompts/R001.prove.P1.json",
                  "rounds/R001/digest.md", "record.md", "rounds/R001/P1/gate.json"):
            self.assertNotIn(root, ws.p(f).read_text(), f)

    def test_step_is_safe_while_tasks_are_leased(self):
        ws = make_repo(self.tmp.name)
        v = engine.step(ws, now=100)
        self.assertEqual(len(v["tasks"]), 2)
        before = ws.state()
        v = engine.step(ws, now=200)                               # nothing handed in: nothing re-issued
        self.assertEqual((v["tasks"], len(v["waiting"])), ([], 2))
        self.assertEqual(ws.state()["issued"], before["issued"])
        self.assertEqual(len(work(ws)), 2)
        v = engine.step(ws, now=300)
        self.assertEqual((v["phase"], [t["id"] for t in v["tasks"]]), ("plan", ["R001.plan"]))

    def test_ids_come_from_files_not_counters(self):
        ws = make_repo(self.tmp.name, rounds=1)
        a = engine.ledger_add(ws, "fact", "The evaluator is a negative squared distance to a fixed target.", "", ["score.py"])
        b = engine.ledger_add(ws, "fact", "The target has three coordinates, all of them finite numbers.", "", ["target.json"])
        self.assertEqual((a, b), ("E001", "E002"))
        st = ws.state()
        st.pop("seq", None)                                        # a crash that lost counters cannot reuse an id
        ws.save_state(st)
        run(ws)
        ids = [e["id"] for e in ws.ledger()]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids[:3], ["E001", "E002", "E003"])

    def test_tampering_halts_until_refrozen(self):
        ws = make_repo(self.tmp.name)
        run(ws, until=lambda v: v["phase"] == "prove")
        (ws.root / "score.py").write_text(SCORE_PY + "\nprint('score', 0)\n")
        v = engine.step(ws)
        self.assertEqual(v["status"], "halted")
        self.assertIn("score.py (changed)", v["note"])
        self.assertTrue(engine.step(ws)["done"])
        with self.assertRaises(HamError):
            engine.set_baseline(ws, "nope.json")
        (ws.root / "score.py").write_text(SCORE_PY)
        engine.resume(ws)
        self.assertEqual(engine.step(ws)["status"], "running")

    def test_plan_rules(self):
        ws = make_repo(self.tmp.name, rounds=4)
        run(ws, {"prover": {"R001.P3": "negative"}}, until=lambda v: v["round"] == 2 and v["phase"] == "plan")
        st = ws.state()
        t = engine.tasks_for(ws, st)[0]
        plan = {"rationale": "r", "slots": [{"direction": "D2"}]}
        t.outputs["plan"].write_text(json.dumps(plan))
        self.assertTrue(any("excluded by ledger entry" in e for e in t.check(ws, st, t)))
        plan = {"rationale": "r", "slots": [{"direction": "D1"}] * 4}
        t.outputs["plan"].write_text(json.dumps(plan))
        self.assertTrue(any("at most 3 provers" in e for e in t.check(ws, st, t)))
        plan = {"rationale": "r", "slots": [{"direction": "D9"}],
                "directions": [{"id": "D9", "title": "t", "claim": "c"}]}
        t.outputs["plan"].write_text(json.dumps(plan))
        self.assertTrue(any("source" in e for e in t.check(ws, st, t)))
        st["lit_due"], st["stall"] = True, 2
        plan = {"rationale": "r", "slots": [{"direction": "D1"}]}
        t.outputs["plan"].write_text(json.dumps(plan))
        self.assertTrue(any("stalled" in e for e in t.check(ws, st, t)))

    def test_stall_forces_literature_and_halts_without_a_plan(self):
        ws = make_repo(self.tmp.name, rounds=4)
        sc = {"prover": {f"R00{r}.P{p}": "regress" for r in range(1, 5) for p in range(1, 4)}}
        run(ws, sc, until=lambda v: v["round"] == 3 and v["phase"] == "literature")
        self.assertEqual([e["kind"] for e in ws.literature()], ["internal", "external", "targeted"])
        self.assertFalse(ws.state()["lit_due"])
        # a planner that keeps ignoring the stall cannot proceed: the harness halts for a human
        ws2 = make_repo(self.tmp.name + "/b", rounds=4) if os.makedirs(self.tmp.name + "/b") is None else None
        v = run(ws2, {**sc, "ignore_stall": True})
        self.assertEqual(v["status"], "halted")
        self.assertIn("no valid plan for round 3", v["note"])
        plan = json.loads(ws2.p("rounds", "R003", "plan.json").read_text())
        plan["literature"] = [{"question": "what blocks progress?"}]
        ws2.p("rounds", "R003", "plan.json").write_text(json.dumps(plan))
        engine.resume(ws2)
        self.assertEqual(engine.step(ws2)["phase"], "literature")

    def test_verdict_consistency_is_enforced(self):
        ws = make_repo(self.tmp.name)
        run(ws, until=lambda v: v["phase"] == "verify")
        st = ws.state()
        t = next(t for t in engine.tasks_for(ws, st) if t.role == "verifier")
        base = {"summary": "s", "checks": [{"what": "w", "result": "pass"}], "confirmed": [], "refuted": []}
        t.outputs["verdict"].write_text(json.dumps({**base, "verdict": "accept",
                                                    "objections": [{"severity": "fatal", "text": "wrong"}]}))
        self.assertTrue(any("contradicts" in e for e in t.check(ws, st, t)))
        t.outputs["verdict"].write_text(json.dumps({**base, "verdict": "reject", "objections": []}))
        self.assertTrue(any("needs at least one" in e for e in t.check(ws, st, t)))
        t.outputs["verdict"].write_text(json.dumps({**base, "verdict": "accept", "objections": [],
                                                    "checks": [{"what": "w", "result": "not_checked"}]}))
        self.assertTrue(any("actually ran" in e for e in t.check(ws, st, t)))

    def test_partial_draft_cannot_carry_a_candidate(self):
        ws = make_repo(self.tmp.name)
        run(ws, until=lambda v: v["phase"] == "verify")
        st = ws.state()
        st["phase"] = "prove"
        t = engine.tasks_for(ws, st)[0]
        claim = json.loads(t.outputs["claim"].read_text())
        self.assertEqual(t.check(ws, st, t), [])
        t.outputs["claim"].write_text(json.dumps({**claim, "status": "partial"}))
        self.assertTrue(any("candidate would be lost" in e for e in t.check(ws, st, t)))
        t.outputs["claim"].write_text(json.dumps({**claim, "status": "partial", "candidate": None}))
        self.assertEqual(t.check(ws, st, t), [])

    def test_ledger_rejection_and_human_entries(self):
        ws = make_repo(self.tmp.name, rounds=1)
        eid = engine.ledger_add(ws, "fact", "The evaluator is a negative squared distance to a fixed target.", "", ["score.py"])
        run(ws, {"lverify": {"R001.A1": "reject"}, "prover": {"R001.P3": "negative"}})
        led = ws.ledger()
        self.assertEqual(led[0]["id"], eid)
        self.assertEqual(led[0]["verified_by"], "human")
        self.assertFalse(any(e["origin"] == "R001/A1" for e in led))
        self.assertTrue(any(e["origin"] == "R001/A2" for e in led))
        self.assertIn("R001/A1 REJECTED", engine.render.verification_log(ws, ws.state()))
        self.assertIn("[excluded]", ws.p("record.md").read_text())

    def test_final_audit_rejection_triggers_one_rewrite(self):
        ws = make_repo(self.tmp.name, rounds=1)
        run(ws, {"final_audit": ["reject", "accept"]})
        st = ws.state()
        self.assertTrue(st["report_audited"])
        self.assertTrue(ws.p("final", "report.v2.md").exists())
        self.assertIn("rewrite 2", ws.p("prompts", "F.write.2.md").read_text())
        ws = make_repo(self.tmp.name + "/c", rounds=1) if os.makedirs(self.tmp.name + "/c") is None else None
        run(ws, {"final_audit": ["reject", "reject"]})
        self.assertFalse(ws.state()["report_audited"])

    def test_extend_reopens_a_finished_run(self):
        ws = make_repo(self.tmp.name, rounds=1)
        run(ws)
        self.assertEqual(ws.state()["status"], "done")
        engine.extend(ws, rounds=1)
        v = run(ws)
        st = ws.state()
        self.assertEqual((v["status"], st["round"]), ("done", 2))
        self.assertTrue(ws.p("final", "upto-R001", "report.md").exists())
        self.assertAlmostEqual(st["champion"]["score"], -38 * 0.25 ** 2)

    def test_target_and_stop(self):
        ws = make_repo(self.tmp.name, rounds=9)
        ws.cfg["eval"]["target"] = -1.0
        run(ws)
        self.assertIn("target", ws.state()["stop_reason"])
        self.assertEqual(ws.state()["round"], 3)

    def test_satisfy_mode_stops_when_solved(self):
        ws = make_repo(self.tmp.name, mode="satisfy", rounds=5)
        # (the scripted honest verifier compares claimed and gate scores, which satisfy mode does not have)
        v = run(ws, {"prover": {"R001.P1": "invalid", "R001.P2": "invalid", "R001.P3": "negative",
                                "R002.P1": "invalid"}, "verifier": {"R002.P2": "sloppy"}})
        st = ws.state()
        self.assertEqual((v["status"], st["round"]), ("done", 2))
        self.assertTrue(st["solved"])
        self.assertEqual(st["champion"]["source"], "R002/P2")

    def test_an_agents_log_is_kept_where_it_is_told_and_its_summary_says_what_it_used(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as logs:
            ws = make_repo(tmp, rounds=1)
            ws.cfg["drive"].update(claude=f"{sys.executable} {HERE / 'fake_agent.py'}", args=[])
            task = engine.step(ws)["tasks"][0]
            line = drive.run_task(ws, task, logs=logs)
            self.assertTrue(line.startswith(f"{task['id']} ok ("))
            self.assertTrue((Path(logs) / f"{task['id']}.1.json").exists())     # not in the worktree, which goes
            self.assertFalse(ws.p("logs", f"{task['id']}.1.json").exists())
        self.assertFalse(drive.can_run_commands(["--permission-mode", "acceptEdits"]))      # the shipped default
        self.assertTrue(drive.can_run_commands(["--permission-mode", "acceptEdits", "--allowedTools", "Bash(ls:*)"]))
        self.assertTrue(drive.can_run_commands(["--permission-mode", "bypassPermissions"]))
        report = json.dumps({"num_turns": 7, "total_cost_usd": 0.412, "permission_denials": [{}, {}]})
        self.assertEqual(drive.usage(report), ", 7 turns, $0.41, 2 call(s) refused for lack of permission")
        self.assertEqual(drive.usage("not json"), "")
        self.assertEqual(drive.usage(json.dumps({"result": "ok"})), "")

    def test_an_agent_nobody_waits_for_any_more_is_ended_and_its_place_freed(self):
        import threading
        import time
        from hamstercule import node as nodemod
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as logs:
            ws = make_repo(tmp, rounds=1)
            slow = Path(tmp) / "slow.py"            # an agent stuck on a request that never returns
            slow.write_text("import subprocess, sys, time\nsubprocess.Popen(['sleep', '300'])\ntime.sleep(300)\n")
            ws.cfg["drive"].update(claude=f"{sys.executable} {slow}", args=[])
            task, stop, t0 = engine.step(ws)["tasks"][0], threading.Event(), time.time()
            threading.Timer(1.0, stop.set).start()
            line = drive.run_task(ws, task, logs=logs, stop=stop)
            self.assertIn("stopped: its task is no longer this node's", line)
            self.assertLess(time.time() - t0, 10)
            n = nodemod.Node.__new__(nodemod.Node)      # the node sets that event when the lease is gone
            n.proj, n.dir, n.var = Path(tmp), Path(tmp) / ".ham-node", Path(tmp) / ".ham-node" / "var"
            n.var.mkdir(parents=True)
            n.stops = {"R001.prove.P1": threading.Event()}
            ev = n.stops["R001.prove.P1"]
            n.unlink("R001.prove.P1")
            self.assertTrue(ev.is_set())

    def test_the_result_the_report_presents_is_the_champion(self):
        ws = make_repo(self.tmp.name, rounds=1)
        v = run(ws, {"select": "R001/P2"})              # P1 and P2 score the same; the comparison prefers P2
        st = ws.state()
        self.assertEqual((v["status"], st["selected"]), ("done", "R001/P2"))
        self.assertEqual(st["champion"]["source"], "R001/P2")           # so P2 is what the run stands behind
        self.assertIn("selected for the report over R001/P1", st["champion"]["reason"])
        self.assertTrue(ws.abs(st["champion"]["stored"]).exists())
        self.assertEqual([f"R001/{e['slot']}" for e in ws.record() if e.get("champion")], ["R001/P1", "R001/P2"])
        self.assertEqual([e["source"] for e in ws.read_jsonl(ws.p("events.jsonl")) if e["event"] == "champion"],
                         ["baseline", "R001/P1", "R001/P2"][1:])

    def test_the_gate_chooses_the_result_and_the_comparator_only_between_equals(self):
        ws = make_repo(self.tmp.name, rounds=1)
        run(ws, {"select": "R001/P2", "prover": {"R001.P1": "better"}})     # the comparator prefers the lower score
        st = ws.state()
        self.assertEqual((st["selected"], st["champion"]["source"]), ("R001/P1", "R001/P1"))
        self.assertIn("F.compare", st["failed"])                # its choice was not one it had
        prompt = ws.p("prompts", "F.compare.md").read_text()
        self.assertRegex(prompt, r"- R001/P1: -0\.3\d+ in the run's last evaluation")
        self.assertIn('`selected` must be one of: ["R001/P1"]', prompt)
        # every finalist was evaluated once more at the end, and that is on the event log
        final = [e["source"] for e in ws.read_jsonl(ws.p("events.jsonl")) if e["event"] == "scored" and e.get("final")]
        self.assertEqual(sorted(final), ["R001/P1", "R001/P2", "R001/P3"])

    @unittest.skipUnless(shutil.which("bwrap") and subprocess.run(
        ["bwrap", "--ro-bind", "/", "/", "true"], capture_output=True).returncode == 0, "needs a working bubblewrap")
    def test_a_sandboxed_agent_can_write_to_its_worktree_and_nowhere_that_matters(self):
        ws = make_repo(self.tmp.name, rounds=1)
        task = engine.step(ws)["tasks"][0]
        home = Path(tempfile.mkdtemp())                 # a home directory of the test's own
        self.addCleanup(shutil.rmtree, home, True)
        (home / ".claude").mkdir()
        (home / ".claude" / "settings.json").write_text("{}")
        (home / ".claude.json").write_text('{"real": true}')
        (home / "secret").write_text("x")
        var = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, var, True)
        probe = ("import json, os, sys\n"
                 "def can(path):\n"
                 "    try:\n"
                 "        open(os.path.expanduser(path), 'w').write('y'); return True\n"
                 "    except OSError:\n"
                 "        return False\n"
                 "print(json.dumps({'args': sys.argv[1:], 'home': sorted(os.listdir(os.path.expanduser('~'))),\n"
                 "  'inside': can('made.txt'), 'git': can('.git/hooks/pre-push'),\n"
                 f"  'elsewhere': can({str(HERE / 'zz_probe')!r}), 'var': can({str(var / 'state.json')!r}),\n"
                 "  'settings': can('~/.claude/settings.json'), 'transcript': can('~/.claude/session.jsonl'),\n"
                 "  'top': can('~/.claude.json'), 'result': 'ok'}))\n")
        ws.cfg["drive"].update(claude=[sys.executable, "-c", probe], args=["--permission-mode", "acceptEdits", "--x"])
        with unittest.mock.patch.dict(os.environ, {"HOME": str(home)}):
            self.assertIn(" ok (", drive.run_task(ws, task, box={"read": [HERE], "write": [var]}))
        seen = json.loads(ws.p("logs", f"{task['id']}.1.json").read_text())
        self.assertTrue(seen["inside"] and (ws.root / "made.txt").exists())     # its worktree is writable,
        self.assertTrue(seen["var"])                                    # and the node's working state;
        self.assertFalse(seen["git"])                                   # the repository git runs hooks from is not,
        self.assertFalse(seen["elsewhere"] or (HERE / "zz_probe").exists())     # nor is anything else it can see,
        self.assertEqual(seen["home"], [".claude", ".claude.json"])     # and it sees nothing else of the home directory
        self.assertTrue(seen["transcript"])                             # the agent program keeps its own records,
        self.assertFalse(seen["settings"])                              # but not the settings a later session runs,
        self.assertTrue(seen["top"])
        self.assertEqual((home / ".claude.json").read_text(), '{"real": true}')    # and its config is a copy,
        self.assertEqual(list(var.glob("claude*")), [])                 # which does not outlive the agent
        self.assertEqual(seen["args"][-3:], ["--x", "--permission-mode", "bypassPermissions"])   # the sandbox is the limit
        self.assertNotIn("acceptEdits", seen["args"])

    def test_cli(self):
        ws = make_repo(self.tmp.name)
        ham = [str(HERE.parent / "bin" / "ham"), "-C", str(ws.root)]
        sh = lambda *a: subprocess.run([*ham, *a], capture_output=True, text=True)
        self.assertIn("score -38.0", sh("score", "base.json").stdout)
        v = engine.step(ws)
        self.assertEqual([t["id"] for t in v["tasks"]], ["R001.survey.L001", "R001.survey.L002"])
        self.assertEqual(sh("check", "R001.survey.L001").returncode, 1)
        fake_agent.act(v["tasks"][0]["prompt_file"][:-3] + ".json")
        self.assertEqual(sh("check", "R001.survey.L001").stdout.strip(), "OK")
        self.assertIn("round 1 of 6", sh("status").stdout)
        self.assertIn("not a git repository", sh("doctor").stdout)      # work travels as commits
        subprocess.run(["git", "init", "-q"], cwd=ws.root, check=True)
        self.assertEqual(sh("doctor").returncode, 0)
        # run from a subdirectory without -C: the workspace is found by walking up
        (ws.root / "sub").mkdir()
        p = subprocess.run([ham[0], "status"], cwd=ws.root / "sub", capture_output=True, text=True)
        self.assertIn("toy: running", p.stdout)


class Divergence(unittest.TestCase):
    """What keeps a run from narrowing onto its first good idea: where slots start, what they are shown, what a
    stall changes, and who chooses the result."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def slots(self, ws, r):
        return ws.read_json(ws.p("rounds", f"R00{r}", "slots.json"))

    def test_a_first_round_spreads_over_directions(self):
        ws = make_repo(self.tmp.name)
        run(ws, until=lambda v: v["phase"] == "plan")
        st = ws.state()
        t = engine.tasks_for(ws, st)[0]
        dirs = [{"id": d, "title": d, "claim": "c", "source": "L001"} for d in ("D1", "D2")]
        t.outputs["plan"].write_text(json.dumps({"rationale": "r", "directions": dirs,
                                                 "slots": [{"direction": "D1"}, {"direction": "D1"}]}))
        self.assertTrue(any("every slot of this round takes a different direction" in e for e in t.problems(ws, st)))
        t.outputs["plan"].write_text(json.dumps({"rationale": "r", "directions": dirs,
                                                 "slots": [{"direction": "D1"}, {"direction": "D2"}]}))
        self.assertEqual(t.problems(ws, st), [])

    def test_slots_start_in_different_places_and_an_explorer_is_kept_away_from_the_champion(self):
        ws = make_repo(self.tmp.name)                       # six rounds: the first two are not the last third
        sc = {"prover": {"R001.P1": "better"}, "slots": 3}
        run(ws, sc, until=lambda v: v["round"] == 2 and v["phase"] == "prove")
        ham = lambda *a: subprocess.run([str(HERE.parent / "bin" / "ham"), "-C", str(ws.root), "approach", *a],
                                        capture_output=True, text=True).stdout
        mine = "familyR001P1: variantR001P1"                # to build on one's own starting point is not to repeat it
        self.assertIn("No earlier attempt is close", ham("R002.prove.P1", mine))
        self.assertIn("R001/P1 already tried nearly this", ham("R002.prove.P3", mine))
        run(ws, sc, until=lambda v: v["round"] == 2 and v["phase"] == "verify")
        first, second = self.slots(ws, 1), self.slots(ws, 2)
        # round 1: nothing to start from but the baseline, and the last slot starts from nothing at all
        self.assertEqual([(s["mode"], s["base"]) for s in first], [("refine", "baseline"), ("refine", "baseline"), ("explore", None)])
        p = lambda tid: ws.p("prompts", f"{tid}.md").read_text()
        self.assertIn("Nothing has been tried in this run yet.", p("R001.prove.P1"))
        self.assertIn("- baseline (the champion): gate score -38.0", p("R001.prove.P1"))
        self.assertIn("The evaluator's output on baseline, exactly as the harness captured it:\n\n```\nscore -38.0", p("R001.prove.P1"))
        self.assertIn("It starts from the problem statement and from no earlier result.", p("R001.prove.P3"))
        # round 2: the champion is R001/P1; two slots refine it, one of them shown the other lines; the third
        # starts from a result that was not the best
        self.assertEqual([s["mode"] for s in second], ["refine", "refine", "explore"])
        self.assertEqual([second[0]["base"], second[1]["base"]], ["R001/P1", "R001/P1"])
        self.assertEqual((second[0]["also"], second[1]["also"]), ([], ["R001/P2", "R001/P3"]))
        self.assertIn(second[2]["base"], ("R001/P2", "R001/P3"))
        refine, explore, base = p("R002.prove.P1"), p("R002.prove.P3"), second[2]["base"]
        self.assertIn("This slot **refines**", refine)
        self.assertIn("- R001/P1 (the champion): gate score", refine)
        self.assertIn("The evaluator's output on R001/P1, exactly as the harness captured it:\n\n```\nscore", refine)
        self.assertIn("- R001/P2 [familyR001P2: variantR001P2] accepted, gate -9.5", refine)   # what was tried, to differ from
        self.assertIn("not as examples to copy", p("R002.prove.P2"))
        self.assertIn("This slot **explores**", explore)
        self.assertIn(f"The evaluator's output on {base}", explore)
        self.assertIn("The score to beat is the champion's", explore)
        for text in (explore, p("R002.brief.P3")):          # nothing leads an explorer to the champion's work
            self.assertNotIn("champion/R001-P1", text)
            self.assertNotIn("rounds/R001/P1/", text)
        self.assertIn("Leave the champion out", p("R002.brief.P3"))
        self.assertIn("The starting point named above", p("R002.brief.P1"))
        self.assertIn("With 3 slots, the last one explores: it starts", p("R002.plan"))
        # what an attempt started from and what it tried go on the record
        run(ws, sc, until=lambda v: v["round"] == 3)
        by = {engine.key(e): e for e in ws.record()}
        self.assertEqual((by["R002/P3"]["mode"], by["R002/P3"]["parent"]), ("explore", base))
        self.assertEqual(by["R002/P3"]["approach"], "familyR002P3: variantR002P3")
        self.assertAlmostEqual(by["R002/P3"]["gate_score"], -9.5 * 0.25)        # it did build on that result
        self.assertIn("Approach: familyR002P3: variantR002P3; explore from " + base, ws.p("record.md").read_text())
        self.assertIn("Method families tried so far: 6", ws.p("rounds", "R003", "digest.md").read_text())

    def test_a_stall_adds_an_explorer_then_a_combination_and_the_end_of_the_budget_exploits(self):
        ws = make_repo(self.tmp.name, rounds=9)
        sc = {"prover": {f"R00{r}.P{p}": "regress" for r in range(1, 9) for p in range(1, 4)}, "slots": 3}
        sc["prover"]["R003.P4"] = "better"
        run(ws, sc, until=lambda v: v["round"] == 4)
        self.assertEqual([s["mode"] for s in self.slots(ws, 1)], ["refine", "refine", "explore"])
        self.assertEqual([s["mode"] for s in self.slots(ws, 2)], ["refine", "explore", "explore"])     # stalled once
        self.assertIn("With 3 slots, the last 2 explore: each starts", ws.p("prompts", "R002.plan.md").read_text())
        third = self.slots(ws, 3)                               # stalled twice: the harness adds a slot of its own
        self.assertEqual([s["mode"] for s in third], ["refine", "explore", "explore", "combine"])
        self.assertIn("The harness adds one slot of its own this round", ws.p("prompts", "R003.plan.md").read_text())
        combo = third[3]
        d = ws.directions()[combo["direction"]]
        self.assertEqual((d["kind"], d["source"]), ("combine", "stall"))
        self.assertEqual(len({combo["base"], *combo["also"]}), 2)
        self.assertIn("This slot **combines** two results", ws.p("prompts", "R003.prove.P4.md").read_text())
        by = {engine.key(e): e for e in ws.record()}
        self.assertEqual((by["R003/P4"]["status"], by["R003/P4"]["champion"]), ("accepted", True))
        self.assertEqual(ws.state()["stall"], 0)
        # a combination that does not beat both of its parents is not kept
        ws2 = make_repo(self.tmp.name + "/b", rounds=9) if os.makedirs(self.tmp.name + "/b") is None else None
        sc["prover"]["R003.P4"] = "regress"
        run(ws2, sc, until=lambda v: v["round"] == 4)
        e = next(e for e in ws2.record() if engine.key(e) == "R003/P4")
        self.assertEqual(e["status"], "rejected")
        self.assertIn("a combination is kept only if it scores better than both", e["objections"][0]["text"])
        # the last third of the budget: nothing explores, and the slots start from the best verified results
        run(ws, sc, until=lambda v: v["round"] == 7 and v["phase"] == "brief")
        late = self.slots(ws, 7)
        self.assertEqual({s["mode"] for s in late}, {"refine"})
        self.assertEqual(late[0]["base"], ws.state()["champion"]["source"])
        self.assertEqual(len({s["base"] for s in late}), 3)
        self.assertIn("No slot explores this round", ws.p("prompts", "R007.plan.md").read_text())

    def test_an_entry_nobody_improved_on_three_times_is_no_longer_drawn(self):
        ws = make_repo(self.tmp.name)
        run(ws, {"prover": {"R001.P1": "better"}}, until=lambda v: v["round"] == 2 and v["phase"] == "plan")
        import random
        st = ws.state()
        draws = {engine.pick_start(ws, st, random.Random(i), set()) for i in range(40)}
        self.assertEqual(draws, {"R001/P2", "R001/P3"})         # never the champion
        for n in range(3):                                      # three attempts built on P2, none better
            ws.append_jsonl(ws.p("record.jsonl"), {**ws.record()[1], "round": 2, "slot": f"P{n + 1}", "parent": "R001/P2",
                                                   "gate_score": -20.0, "objections": [{"severity": "fatal", "text": "x"}]})
        self.assertEqual({engine.pick_start(ws, st, random.Random(i), set()) for i in range(40)}, {"R001/P3"})
        self.assertIsNone(engine.pick_start(ws, st, random.Random(0), {"R001/P3"}))

    def test_an_approach_someone_already_took_has_to_say_how_it_differs(self):
        ws = make_repo(self.tmp.name)
        same = {"approach": {"R002.P1": "familyR001P2: variantR001P2"}}
        run(ws, same, until=lambda v: v["round"] == 2 and v["phase"] == "verify")
        self.assertIn("R002.prove.P1", ws.state()["failed"])    # it repeated R001/P2 and never said why
        again = ws.p("prompts", "R002.prove.P1.md").read_text()
        self.assertIn("approach: R001/P2 already tried nearly this ('familyR001P2: variantR001P2'; it ended accepted)", again)
        ham = lambda *a: subprocess.run([str(HERE.parent / "bin" / "ham"), "-C", str(ws.root), "approach", *a],
                                        capture_output=True, text=True).stdout
        self.assertIn("R001/P2 already tried nearly this", ham("R002.prove.P1", "familyR001P2: variantR001P2 again"))
        self.assertIn("is new to the run", ham("R002.prove.P1", "simulated annealing: swap two coordinates"))
        self.assertIn("Write the label as", ham("R002.prove.P1", "annealing"))
        ws2 = make_repo(self.tmp.name + "/b") if os.makedirs(self.tmp.name + "/b") is None else None
        run(ws2, {**same, "differs": {"R002.P1": "a different step length, so the plateau P2 hit does not apply"}},
            until=lambda v: v["round"] == 3)
        e = next(e for e in ws2.record() if engine.key(e) == "R002/P1")
        self.assertEqual((e["status"], e["near"]), ("accepted", "R001/P2"))
        from hamstercule import metrics
        m = metrics.compute(ws2)["rounds"]
        self.assertEqual((m["attempts_repeating_an_earlier_approach"], m["method_families_per_round"]), (1, {1: 3, 2: 2}))
        self.assertEqual(m["started_away_from_the_champion"], 2)        # R001/P3 and R002/P2 explored
        self.assertIn("**Repeated work**: its approach says nearly the same as that of R001/P2",
                      render.verification_log(ws2, ws2.state()))
        # a claim without a label is not accepted
        run(ws2, until=lambda v: v["phase"] == "prove")
        st = ws2.state()
        t = engine.task(ws2, st, "R003.prove.P1")
        fake_agent.act(str(ws2.p("prompts", "R003.prove.P1.json")))
        claim = json.loads(t.outputs["claim"].read_text())
        t.outputs["claim"].write_text(json.dumps({**claim, "approach": "just trying things"}))
        self.assertTrue(any("<method family>: <what this attempt changes>" in e for e in t.problems(ws2, st)))
        t.outputs["claim"].write_text(json.dumps({**claim, "considered": [claim["approach"]]}))     # nor one that
        self.assertTrue(any("considered: list the approaches you weighed" in e for e in t.problems(ws2, st)))   # weighed nothing else

    def test_a_champion_that_came_through_the_archive_is_counted(self):
        ws = make_repo(self.tmp.name)
        run(ws, {"prover": {"R002.P2": "better"}}, until=lambda v: v["round"] == 3)     # R002/P2 explores, and wins
        e = next(e for e in ws.record() if engine.key(e) == "R002/P2")
        self.assertEqual((e["mode"], e["champion"]), ("explore", True))
        from hamstercule import metrics
        m = metrics.compute(ws)
        self.assertEqual((m["rounds"]["champions"], m["rounds"]["champions_through_the_archive"]), (2, 1))
        self.assertIn("1 of 2 champions came that way (50%)", metrics.text(m))

    def test_a_noisy_score_is_confirmed_before_it_promotes_and_the_last_evaluation_chooses(self):
        ws = make_repo(self.tmp.name, rounds=1, confirm=3)
        # an evaluator whose score moves from run to run, and a second one that only the end of the run uses
        (ws.root / "score.py").write_text(SCORE_PY.replace(
            'print("score",', 'import os\nn = len(os.listdir("runs"))\nopen(f"runs/{n}", "w").close()\nprint("score", (n % 3 - 1) * 0.3 +'))
        (ws.root / "runs").mkdir()
        (ws.root / "final.py").write_text(SCORE_PY.replace('print("score", -sum', 'print("score", sum'))    # prefers far from the target
        cfg = ws.p("config.toml").read_text().replace('final_cmd = ""', 'final_cmd = "python3 final.py {artifact}"')
        ws.p("config.toml").write_text(cfg)
        ws = Workspace(ws.root)
        ws.freeze()
        run(ws, {"prover": {"R001.P1": "better", "R001.P2": "regress"},         # verifiers who do not mind the noise
                 "verifier": {f"R001.P{n}": "sloppy" for n in (1, 2, 3)}})
        g = ws.read_json(ws.p("rounds", "R001", "P1", "gate.json"))
        self.assertEqual(len(g["runs"]), 3)                     # it would have replaced the champion: scored three times
        self.assertAlmostEqual(g["score"], sum(g["runs"]) / 3)
        self.assertNotIn("runs", ws.read_json(ws.p("rounds", "R001", "P2", "gate.json")))      # no threat to the champion
        st = ws.state()
        # the run's last evaluation used the second evaluator, and its ranking decided what the report presents
        self.assertIn("final.py", ws.read_json(ws.p("final", "rescore.R001-P1.json"))["cmd"])
        self.assertEqual(st["selected"], "R001/P3")
        self.assertEqual(st["champion"]["source"], "R001/P3")
        self.assertIn("which the run's last evaluation put behind it", st["champion"]["reason"])

    def test_a_verifier_says_first_whether_the_draft_answers_the_claim_it_was_given(self):
        ws = make_repo(self.tmp.name, rounds=1)
        run(ws, {"prover": {"R001.P1": "better"}}, until=lambda v: v["phase"] == "verify")
        st = ws.state()
        t = engine.task(ws, st, "R001.verify.P1")
        self.assertIn("### First: is this the claim that was asked for?", ws.p("prompts", "R001.verify.P1.md").read_text())
        self.assertIn("That would be the best score of the run", ws.p("prompts", "R001.verify.P1.md").read_text())
        fake_agent.act(str(ws.p("prompts", "R001.verify.P1.json")))
        v = json.loads(t.outputs["verdict"].read_text())
        self.assertEqual(t.problems(ws, st), [])
        t.outputs["verdict"].write_text(json.dumps({k: x for k, x in v.items() if k != "reading"}))
        self.assertTrue(any("reading: expected str" in e for e in t.problems(ws, st)))
        t.outputs["verdict"].write_text(json.dumps({**v, "reading": "no: it bounds an easier problem"}))
        self.assertTrue(any("verdict accept contradicts reading no" in e for e in t.problems(ws, st)))
        t.outputs["verdict"].write_text(json.dumps({**v, "reading": "it looks fine"}))
        self.assertTrue(any("start with yes, partly or no" in e for e in t.problems(ws, st)))

    def test_standing_instructions_are_added_and_retired_and_never_reworded(self):
        ws = make_repo(self.tmp.name, rounds=3)
        sc = {"standing": {"R002": {"retire": [{"id": "S001", "why": "no draft has drifted since"}],
                                    "add": [{"role": "prover", "text": "Say how many seeds you ran.", "evidence": ["R002/P1"]}]},
                           "R003": {"add": []}}}
        run(ws, sc, until=lambda v: v["round"] == 2)
        self.assertEqual(ws.standing("prover"), "- [S001] Quote the output of ham score verbatim (since R001).")
        verifier = ws.standing("verifier")
        run(ws, sc)
        self.assertEqual(ws.standing("prover"), "- [S003] Say how many seeds you ran.")
        self.assertEqual(ws.standing("verifier"), verifier)                 # untouched: the same words, two rounds on
        log = {x["id"]: x for x in engine.standing_items(ws)}
        self.assertEqual(log["S001"]["retired"], {"round": 2, "why": "no draft has drifted since"})
        self.assertEqual((log["S003"]["round"], log["S003"]["evidence"]), (2, ["R002/P1"]))
        self.assertIn("- [S003] Say how many seeds you ran.", ws.p("prompts", "R003.prove.P1.md").read_text())
        self.assertIn("- [S002] Re-run the evaluator", ws.p("rounds", "R003", "verification_log.md").read_text())
        # what the advisor may not do
        st = ws.state()
        st.update(status="running", phase="advise")
        t = engine.tasks_for(ws, st)[0]
        bad = lambda standing: (t.outputs["advice"].write_text(json.dumps(
            {"patterns": [], "allocation": "", "standing": standing})), t.problems(ws, st))[1]
        self.assertTrue(any("complete new list per role is not accepted" in e for e in bad({"prover": ["Rewritten."]})))
        self.assertTrue(any("not an instruction in force" in e for e in bad({"retire": [{"id": "S001", "why": "again"}]})))
        self.assertTrue(any("evidence: name the attempts" in e for e in bad({"add": [{"role": "prover", "text": "x"}]})))
        many = [{"role": "verifier", "text": f"rule {i}", "evidence": ["R001"]} for i in range(25)]
        self.assertTrue(any("verifier would have 26 instructions" in e for e in bad({"add": many})))
        self.assertEqual(bad({"add": many, "retire": [{"id": "S002", "why": "covered by the new ones"}]}), [])

    def test_a_control_run_gives_every_prover_the_same_bare_start(self):
        ws = make_repo(self.tmp.name, rounds=2, control="independent")
        run(ws)
        issued = ws.state()["issued"]
        self.assertFalse([t for t in issued if ".brief." in t])            # nobody summarises a history for them
        self.assertEqual({s["mode"] for r in (1, 2) for s in self.slots(ws, r)}, {"control"})
        prompt = ws.p("prompts", "R002.prove.P1.md").read_text()
        self.assertIn("This round is a control", prompt)
        self.assertIn("the list of approaches already tried is withheld", prompt)
        self.assertIn("The score to beat is the champion's", prompt)
        self.assertNotIn("briefing", prompt)
        self.assertNotIn("R001/P", prompt)
        self.assertEqual(ws.state()["status"], "done")
        ws2 = make_repo(self.tmp.name + "/b", rounds=2, control="random") if os.makedirs(self.tmp.name + "/b") is None else None
        run(ws2)
        self.assertEqual([len(s["also"]) for s in self.slots(ws2, 2)], [3, 3])
        self.assertIn("except these earlier accepted results, drawn at random", ws2.p("prompts", "R002.prove.P1.md").read_text())
        with self.assertRaises(HamError):
            make_repo(self.tmp.name + "/c", control="debate") if os.makedirs(self.tmp.name + "/c") is None else None


class Gate(unittest.TestCase):
    def test_parse_score(self):
        plain = {"score_json": "", "score_regex": ""}
        self.assertEqual(gate.parse_score("loading\ntotal 4242 of 1000\n", plain), 1000.0)
        self.assertEqual(gate.parse_score("BA 0.7241 time 3.2\nfinal: 0.7241\n", plain), 0.7241)
        self.assertEqual(gate.parse_score("x\ntotal 4242, lower bound 9\n", {**plain, "score_regex": r"total (\d+)"}), 4242.0)
        self.assertEqual(gate.parse_score('log\n{"ba": 0.5, "n": 3}\n', {**plain, "score_json": "ba"}), 0.5)
        self.assertIsNone(gate.parse_score("no numbers here\n", plain))
        self.assertEqual(gate.parse_score("score -1.5e-3\n", plain), -0.0015)

    def test_better(self):
        self.assertTrue(gate.better(2, 1, "max"))
        self.assertFalse(gate.better(1.0005, 1, "max", 0.001))
        self.assertTrue(gate.better(1, 2, "min"))
        self.assertFalse(gate.better(2, 2, "min"))
        self.assertTrue(gate.better(5, None, "min"))
        self.assertFalse(gate.better(None, 1, "max"))


class SharedMaterial(unittest.TestCase):
    def test_what_members_shared_reaches_the_planner_and_can_become_a_direction(self):
        from hamstercule import library
        with tempfile.TemporaryDirectory() as tmp:
            ws = make_repo(tmp, rounds=1)
            k = library.share(ws, "problem", "is the optimum unique?", summary="Two x could score the same.",
                              by="sam", now=5)["id"]
            library.share(ws, "note", "lunch", summary="Not research.", by="sam", now=6)
            run(ws, {"plan": {"R001": {"directions": [
                {"id": "D1", "title": "descend", "claim": "moving x toward the target raises the score", "source": f"library:{k}"},
                {"id": "D3", "title": "descend faster", "claim": "a longer step raises the score more", "source": "L001"},
                {"id": "D2", "title": "random", "claim": "random x beats the champion", "source": "L002"}]}}},
                until=lambda v: v["phase"] == "brief")
            digest = ws.p("rounds", "R001", "digest.md").read_text()
            self.assertIn(f"- {k} from sam [problem]: is the optimum unique?", digest)
            self.assertNotIn("lunch", digest)                   # a note is not research material
            self.assertEqual(ws.directions()["D1"]["source"], f"library:{k}")
            entry = library.get(ws, k)
            self.assertEqual((entry["status"], entry["direction"]), ("adopted", "D1"))
            self.assertEqual(run(ws)["status"], "done")


class Scoring(unittest.TestCase):
    def test_a_hub_never_runs_the_evaluator_while_advancing(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = make_repo(tmp, rounds=1)
            run(ws, until=lambda v: v["phase"] == "prove" and v["tasks"])
            work(ws)
            gates = lambda: sorted(ws.p("rounds", "R001").glob("P*/gate.json"))
            v = engine.step(ws, gates=False)                    # what a hub does inside a request
            self.assertEqual((v["phase"], gates()), ("prove", []))
            self.assertTrue(ws.state()["gates_due"])
            self.assertIn("scored", v["note"])
            v = engine.step(ws)                                 # what its worker does
            self.assertEqual(len(gates()), 3)
            self.assertEqual(v["phase"], "verify")
            self.assertFalse(ws.state()["gates_due"])


class Knowledge(unittest.TestCase):
    """What the ledger records about each entry: how it is known, by whom, and what it replaced."""
    NEG = {"prover": {"R001.P3": "negative"}}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_how_an_entry_is_known_is_recorded_and_never_overstated(self):
        ws = make_repo(self.tmp.name, rounds=1)
        run(ws, self.NEG)
        led = ws.ledger()
        kinds = {e["kind"]: e for e in led}
        self.assertEqual(kinds["result"]["claim_type"], "checked")          # the harness's own gate scored it
        self.assertEqual(kinds["dead_end"]["claim_type"], "interpretive")   # nobody said it was re-run
        self.assertTrue(all(len(e["wording"]) == 16 for e in led))
        text = ws.p("ledger.md").read_text()
        self.assertIn("## Index", text)
        self.assertIn(f"- {kinds['result']['id']} [result, checked]", text)
        self.assertIn("How it is known: interpretive", text)

    def test_reproduced_needs_both_the_auditor_and_a_verifier_who_reran_it(self):
        for basis, want in (("reran", "reproduced"), ("read", "interpretive"), (None, "interpretive")):
            with tempfile.TemporaryDirectory() as tmp:
                ws = make_repo(tmp, rounds=1)
                run(ws, {**self.NEG, "audit_extra": {"claim_type": "reproduced"}, "lverify_basis": basis})
                dead = next(e for e in ws.ledger() if e["kind"] == "dead_end")
                self.assertEqual(dead["claim_type"], want, basis)
                gated = next(e for e in ws.ledger() if e["kind"] == "result")
                self.assertEqual(gated["claim_type"], "checked")            # a label cannot outrank the gate

    def test_a_verdict_is_void_if_the_wording_changes_after_it(self):
        ws = make_repo(self.tmp.name, rounds=1)
        v = run(ws, until=lambda v: v["phase"] == "ledger_verify" and v["tasks"])
        for t in v["tasks"]:
            fake_agent.act(t["prompt_file"][:-3] + ".json")                 # every entry is confirmed as shown
        audit = ws.p("rounds", "R001", "audit.json")
        a = json.loads(audit.read_text())
        told = a["entries"][0]["statement"]
        a["entries"][0]["statement"] = told + " It also holds for every other objective."
        audit.write_text(json.dumps(a))
        run(ws)
        statements = [e["statement"] for e in ws.ledger()]
        self.assertFalse(any("every other objective" in x for x in statements))
        self.assertEqual(len(statements), len(a["entries"]) - 1)            # the untouched entries went in
        outcome = json.loads(ws.p("rounds", "R001", "ledger_outcome.json").read_text())
        self.assertIn("wording changed", outcome[0]["reason"])

    def test_an_entry_is_superseded_not_deleted_and_an_overturned_dead_end_reopens_its_direction(self):
        ws = make_repo(self.tmp.name, rounds=1)
        run(ws, self.NEG)
        dead = next(e for e in ws.ledger() if e["kind"] == "dead_end")
        self.assertEqual(ws.directions()["D2"]["excluded_by"], dead["id"])
        with self.assertRaises(HamError):
            engine.ledger_add(ws, "fact", "x" * 50, "", [], supersedes=["E999"])
        new = engine.ledger_add(ws, "fact", "Random x does beat the champion once the draw count passes ten thousand.",
                                "toy quadratic", ["notes/rerun.log"], supersedes=[dead["id"]])
        led = ws.ledger()
        self.assertEqual(len(led), len([e for e in led]))                   # nothing was removed
        self.assertIn(dead["id"], [e["id"] for e in led])
        self.assertEqual(engine.superseded(led), {dead["id"]: new})
        d2 = ws.directions()["D2"]
        self.assertEqual((d2["status"], d2["reopened_by"]), ("open", new))
        self.assertNotIn("excluded_by", d2)
        text = ws.p("ledger.md").read_text()
        self.assertIn(f"### {dead['id']} (superseded by {new})", text)
        self.assertNotIn(f"- {dead['id']} [", text)                         # gone from the index agents load
        self.assertIn(f"- {new} [fact, vouched]", text)
        self.assertEqual(engine.near("random x does beat the champion once the draw count passes ten thousand", led), [new])

    def test_an_audit_cannot_invent_a_claim_type_or_supersede_a_missing_entry(self):
        for extra, needle in (({"claim_type": "proven"}, "claim_type"), ({"supersedes": ["E777"]}, "no ledger entry")):
            with tempfile.TemporaryDirectory() as tmp:
                ws = make_repo(tmp, rounds=1)
                run(ws, {"audit_extra": extra})
                self.assertIn("R001.audit", ws.state()["failed"])
                self.assertEqual(ws.ledger(), [])                           # fail closed: nothing entered
                problems = [p for e in ws.read_jsonl(ws.p("events.jsonl")) if e["event"] == "task_failed"
                            for p in e["problems"]]
                self.assertTrue(any(needle in p for p in problems), problems)


if __name__ == "__main__":
    unittest.main()
