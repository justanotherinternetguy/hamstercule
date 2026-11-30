"""What code from members' agents can reach on the hub, and what a sandboxed agent is given: a check's output
replaced by a link to a secret, an evaluator reading the run's private files, the member's cloud keys."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from hamstercule import adopt, board, drive, gate  # noqa: E402
from hamstercule.gitio import rev  # noqa: E402
from hamstercule.ws import Workspace  # noqa: E402
from test_board import board_project  # noqa: E402
from test_rounds import make_repo  # noqa: E402

BWRAP = shutil.which("bwrap") and subprocess.run(["bwrap", "--ro-bind", "/", "/", "true"], capture_output=True).returncode == 0
SECRET = "pw-7f3a9c"


def tmpdir(test) -> Path:
    d = Path(tempfile.mkdtemp())
    test.addCleanup(shutil.rmtree, d, True)
    return d


class Checks(unittest.TestCase):
    def hub(self, wrap):
        ws, _ = board_project(tmpdir(self), wrap=wrap)
        ws.p("local").mkdir(parents=True, exist_ok=True)
        ws.p("local", "password.json").write_text(json.dumps({"password": SECRET}))
        return types.SimpleNamespace(ws=ws, root=ws.root)

    def run_check(self, hub, cmd):
        hub.ws.cfg["board"]["checks"]["probe"] = cmd
        return board.run_check(hub, "probe", rev(hub.root, "HEAD"))

    def test_a_check_that_swaps_its_output_for_a_link_publishes_only_what_it_printed(self):
        hub = self.hub("sh -c {cmd}")       # a wrap that lets the check write all of its scratch directory
        secret = hub.ws.p("local", "password.json")
        res = self.run_check(hub, f'echo before; rm -f "$HOME/../out"; ln -s {secret} "$HOME/../out"; echo after')
        self.assertTrue(res["ok"], res)
        self.assertNotIn(SECRET, res["tail"])
        self.assertIn("after", res["tail"])                 # read from the file the hub opened, not by its name

    @unittest.skipUnless(BWRAP, "needs a working bubblewrap")
    def test_in_the_hubs_sandbox_a_check_cannot_reach_its_output_or_the_runs_private_files(self):
        hub = self.hub(adopt.strict())
        local = hub.ws.p("local")
        res = self.run_check(hub, f'echo forged > "$HOME/../out"; cat {local}/password.json; '
                                  f'echo listed: $(ls {local}); echo done')
        self.assertNotIn(SECRET, res["tail"])
        self.assertIn("listed:\n", res["tail"])            # local/ is there, and empty
        self.assertNotIn("forged", res["tail"])
        self.assertIn("done", res["tail"])

    def test_the_sandbox_line_gives_a_check_only_its_home_in_the_scratch_directory(self):
        wrap = adopt.strict()
        self.assertIn("--bind {tmp}/home {tmp}/home --bind {dir} {dir} {hide}", wrap)
        self.assertNotIn("--bind {tmp} {tmp}", wrap)
        # one pass: a value that holds a place's name is not filled again
        self.assertEqual(gate.fill("{dir} {cmd} {hide}", dir="{cmd}", cmd="x"), "{cmd} x ")


PROBE = """import json, os, sys
def can_read(p):
    try:
        return SECRET in open(p).read() if 'password' in p else bool(open(p).read())
    except OSError:
        return False
def can_write(p):
    try:
        open(p, 'w').write('x'); return True
    except OSError:
        return False
print(json.dumps({'password': can_read('.hamstercule/local/password.json'),
                  'data': can_read('.hamstercule/local/heldout-data.txt'),
                  'hook': can_write('.git/hooks/post-checkout'),
                  'here': can_write(os.path.join(os.environ['HOME'], 'scratch'))}))
print('score', 1.0)
""".replace("SECRET", repr(SECRET))


class Evaluator(unittest.TestCase):
    def run_ws(self, wrap=""):
        ws = make_repo(tmpdir(self), wrap=wrap)
        (ws.root / "probe.py").write_text(PROBE)
        ws.p("local").mkdir(parents=True, exist_ok=True)
        ws.p("local", "password.json").write_text(json.dumps({"password": SECRET}))
        ws.p("local", "heldout-data.txt").write_text("the held-out split\n")
        return ws

    def test_a_hub_with_no_sandbox_scores_nothing_and_says_how_to_give_it_one(self):
        ws = self.run_ws()
        self.assertTrue(gate.run_eval(ws, "base.json")["ok"])          # a person's own run: as it always was
        ws.hosted = True
        res = gate.run_eval(ws, "base.json")
        self.assertFalse(res["ok"])
        self.assertIn("ran nothing", res["error"])
        self.assertIn('"sh -c {cmd}"', res["error"])

    @unittest.skipUnless(BWRAP, "needs a working bubblewrap")
    def test_in_the_sandbox_an_evaluator_sees_none_of_the_runs_secrets_and_cannot_plant_a_hook(self):
        ws = self.run_ws(adopt.strict())
        hooks = ws.root / ".git" / "hooks"
        before = sorted(p.name for p in hooks.iterdir()) if hooks.is_dir() else []
        res = gate.run_eval(ws, "base.json", "python3 probe.py {artifact}")
        self.assertTrue(res["ok"], res)
        self.assertEqual(json.loads(res["stdout_tail"].splitlines()[0]),
                         {"password": False, "data": False, "hook": False, "here": True})
        self.assertEqual(sorted(p.name for p in hooks.iterdir()) if hooks.is_dir() else [], before)
        # the held-out evaluator reads what the person keeps in local/ for it, and still none of the hub's own
        ws.cfg["eval"]["heldout_cmd"] = "python3 probe.py {artifact}"
        res = gate.run_eval(ws, "base.json", ws.cfg["eval"]["heldout_cmd"])
        self.assertEqual(json.loads(res["stdout_tail"].splitlines()[0]),
                         {"password": False, "data": True, "hook": False, "here": True})


class AgentEnvironment(unittest.TestCase):
    HOST = {"AWS_SECRET_ACCESS_KEY": "a", "AZURE_CLIENT_SECRET": "b", "GOOGLE_APPLICATION_CREDENTIALS": "/k.json",
            "CLOUDSDK_AUTH_ACCESS_TOKEN": "c", "GOOGLE_API_KEY": "g", "AZURE_OPENAI_API_KEY": "o",
            "ANTHROPIC_API_KEY": "k", "HAM_PASSWORD": "p", "HAM_INVITE": "i", "HAM_KEY": "y", "HAM_HARNESS": "claude"}

    def env(self, **more):
        with unittest.mock.patch.dict(os.environ, {**self.HOST, **more}):
            return drive.agent_env(drive.harness("claude"), "/w", sandboxed=True)

    def test_a_sandboxed_agent_gets_its_model_keys_and_not_the_members_cloud_or_the_runs_secrets(self):
        env = self.env()
        for name in ("GOOGLE_API_KEY", "AZURE_OPENAI_API_KEY", "ANTHROPIC_API_KEY", "HAM_HARNESS"):
            self.assertIn(name, env)
        for name in ("AWS_SECRET_ACCESS_KEY", "AZURE_CLIENT_SECRET", "GOOGLE_APPLICATION_CREDENTIALS",
                     "CLOUDSDK_AUTH_ACCESS_TOKEN", "HAM_PASSWORD", "HAM_INVITE", "HAM_KEY"):
            self.assertNotIn(name, env)

    def test_a_program_told_to_use_a_cloud_gets_that_clouds_credentials(self):
        env = self.env(CLAUDE_CODE_USE_BEDROCK="1")
        self.assertEqual(env["AWS_SECRET_ACCESS_KEY"], "a")
        self.assertNotIn("GOOGLE_APPLICATION_CREDENTIALS", env)
        env = self.env(CLAUDE_CODE_USE_VERTEX="1")
        self.assertEqual(env["GOOGLE_APPLICATION_CREDENTIALS"], "/k.json")
        self.assertNotIn("AWS_SECRET_ACCESS_KEY", self.env(CLAUDE_CODE_USE_BEDROCK="0"))
        self.assertEqual(self.env(HAM_AGENT_ENV="HAM_PASSWORD AZURE_*")["HAM_PASSWORD"], "p")   # named: given
        self.assertEqual(self.env(HAM_AGENT_ENV="AZURE_*")["AZURE_CLIENT_SECRET"], "b")


class Guards(unittest.TestCase):
    def test_the_antigravity_editors_own_directory_is_read_only_to_a_sandboxed_agent(self):
        home = tmpdir(self)
        (home / ".gemini" / "antigravity").mkdir(parents=True)
        (home / ".gemini" / "antigravity" / "mcp_config.json").write_text("{}")
        with unittest.mock.patch.dict(os.environ, {"HOME": str(home)}), \
                unittest.mock.patch.object(drive.shutil, "which", return_value="/usr/bin/bwrap"):
            for name in ("agy", "gemini"):
                pre = drive.sandbox(home, h=drive.harness(name))
                d = str(home / ".gemini" / "antigravity")
                self.assertIn(["--ro-bind", d, d], [pre[i:i + 3] for i in range(len(pre))])
        self.assertTrue((home / ".gemini" / "trustedFolders.json").exists())     # held, so it can be read-only

    def test_a_working_directory_named_past_what_claude_spells_out_still_keeps_every_memory_read_only(self):
        base = tmpdir(self) / "projects"
        (base / "-a-b" / "memory").mkdir(parents=True)
        (base / "-c-d").mkdir()
        words = drive.own_project(base, "/" + "x" * 250)
        m = str(base / "-a-b" / "memory")
        self.assertEqual(words, ["--ro-bind", m, m])


if __name__ == "__main__":
    unittest.main()
