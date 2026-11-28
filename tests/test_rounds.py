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


def run(ws, scenario=None, max_batches=200, until=None):
    """Drive the state machine with the scripted agent. Returns the final view."""
    for _ in range(max_batches):
        v = engine.step(ws)
        if v["done"] or (until and until(v)):
            return v
        for t in v["tasks"]:
            fake_agent.act(t["prompt_file"][:-3] + ".json", scenario)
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
        self.assertTrue(all(e["direction"] == "D1" for e in rec if e["round"] > 1))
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
        v = engine.step(ws, settle=False, now=100)
        self.assertEqual(len(v["tasks"]), 2)
        before = ws.state()
        v = engine.step(ws, settle=False, now=200)                 # nothing submitted: nothing re-issued
        self.assertEqual((v["tasks"], len(v["waiting"])), ([], 2))
        self.assertEqual(ws.state()["issued"], before["issued"])
        with ws.lock():
            st = ws.state()
            for tid in list(st["tasks"]):
                fake_agent.act(str(ws.p("prompts", f"{tid}.json")))
                st["tasks"][tid]["state"] = "submitted"
            ws.save_state(st)
        v = engine.step(ws, settle=False, now=300)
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

    def test_peek_changes_nothing(self):
        ws = make_repo(self.tmp.name)
        engine.step(ws)
        before = ws.p("state.json").read_text()
        v = engine.step(ws, peek=True)
        self.assertEqual(len(v["tasks"]), 2)
        self.assertEqual(before, ws.p("state.json").read_text())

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

    def test_worktree_isolation(self):
        root = Path(self.tmp.name)
        git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=root,
                                        check=True, capture_output=True)
        git("init", "-q")
        (root / "data").mkdir()
        (root / "data" / "big.bin").write_text("x")
        (root / ".gitignore").write_text("data/\n.hamstercule/wt/\n")
        ws = make_repo(root, rounds=2, isolation="worktree", link=["data"])
        git("add", "-A")
        git("commit", "-qm", "init")
        run(ws)
        s = engine.slots(ws, 1)[0]
        self.assertEqual(s["branch"], "ham/R001-P1")
        self.assertTrue((ws.root / s["work"] / "score.py").exists())
        self.assertTrue((ws.root / s["work"] / "data").is_symlink())
        self.assertIn("git worktree", ws.p("prompts", "R001.prove.P1.md").read_text())
        self.assertEqual(ws.state()["champion"]["branch"], "ham/R002-P1")

    def test_headless_driver(self):
        ws = make_repo(self.tmp.name, rounds=2)
        ws.cfg["drive"].update(claude=f"{sys.executable} {HERE / 'fake_agent.py'}", concurrency=3, args=[])
        v = drive.drive(ws, out=io.StringIO())
        self.assertEqual(v["status"], "done")
        self.assertAlmostEqual(ws.state()["champion"]["score"], -38 * 0.25 ** 2)
        self.assertTrue(ws.p("logs", "R001.prove.P1.1.json").exists())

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

    def test_the_result_the_report_presents_is_the_champion(self):
        ws = make_repo(self.tmp.name, rounds=1)
        v = run(ws, {"select": "R001/P2"})              # P1 and P2 score the same; the comparison prefers P2
        st = ws.state()
        self.assertEqual((v["status"], st["selected"]), ("done", "R001/P2"))
        self.assertEqual(st["champion"]["source"], "R001/P2")           # so P2 is what the run stands behind
        self.assertIn("selected for the report over R001/P1", st["champion"]["reason"])
        self.assertTrue(ws.abs(st["champion"]["stored"]).exists())
        self.assertEqual([f"R001/{e['slot']}" for e in ws.record() if e.get("champion")], ["R001/P2"])
        self.assertNotIn("selected_note", st)
        self.assertEqual([e["source"] for e in ws.read_jsonl(ws.p("events.jsonl")) if e["event"] == "champion"],
                         ["baseline", "R001/P1", "R001/P2"][1:])

    def test_a_champion_that_scores_better_stays_whatever_the_report_presents(self):
        ws = make_repo(self.tmp.name, rounds=1)
        run(ws, {"select": "R001/P2", "prover": {"R001.P1": "better"}})
        st = ws.state()
        self.assertEqual((st["selected"], st["champion"]["source"]), ("R001/P2", "R001/P1"))
        self.assertIn("(the champion is R001/P1, which scores better (", render.outcome(ws, st))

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
        self.assertEqual((home / ".claude.json").read_text(), '{"real": true}')    # and its config is a copy
        self.assertEqual(seen["args"][-3:], ["--x", "--permission-mode", "bypassPermissions"])   # the sandbox is the limit
        self.assertNotIn("acceptEdits", seen["args"])

    def test_cli(self):
        ws = make_repo(self.tmp.name)
        ham = [str(HERE.parent / "bin" / "ham"), "-C", str(ws.root)]
        sh = lambda *a: subprocess.run([*ham, *a], capture_output=True, text=True)
        self.assertIn("score -38.0", sh("score", "base.json").stdout)
        v = json.loads(sh("step", "--json").stdout)
        self.assertEqual([t["id"] for t in v["tasks"]], ["R001.survey.L001", "R001.survey.L002"])
        self.assertEqual(sh("check", "R001.survey.L001").returncode, 1)
        fake_agent.act(v["tasks"][0]["prompt_file"][:-3] + ".json")
        self.assertEqual(sh("check", "R001.survey.L001").stdout.strip(), "OK")
        self.assertIn("round 1 of 6", sh("status").stdout)
        self.assertEqual(sh("doctor").returncode, 0)
        # run from a subdirectory without -C: the workspace is found by walking up
        (ws.root / "sub").mkdir()
        p = subprocess.run([ham[0], "status"], cwd=ws.root / "sub", capture_output=True, text=True)
        self.assertIn("toy: running", p.stdout)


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
            for t in engine.tasks_for(ws, ws.state()):
                fake_agent.act(str(ws.p("prompts", f"{t.id}.json")))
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
