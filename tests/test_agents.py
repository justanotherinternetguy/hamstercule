"""Agent programs other than Claude Code, reading posts through rsrc, and what MCP agents hear between calls."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import urllib.error
from http.server import ThreadingHTTPServer
from pathlib import Path

os.environ.setdefault("HAM_NO_ASK", "1")     # nothing here waits for an answer at a terminal

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from hamstercule import drive, library, mcp, sources  # noqa: E402
from hamstercule.ws import HamError  # noqa: E402

PROMPT = "Read /w/.hamstercule/prompts/R001.prove.P1.md and follow it exactly."
BWRAP = shutil.which("bwrap") and subprocess.run(["bwrap", "--ro-bind", "/", "/", "true"], capture_output=True).returncode == 0


class Programs(unittest.TestCase):
    def test_each_program_is_asked_in_its_own_terms(self):
        h = drive.harness
        self.assertEqual(drive.command(h("claude"), ["claude"], ["--x"], PROMPT, "opus", "high"),
                         ["claude", "-p", PROMPT, "--output-format", "json", "--x", "--model", "opus", "--effort", "high"])
        self.assertEqual(drive.command(h("codex"), ["codex"], ["-c", "a=1"], PROMPT, "gpt-5.5", "max", ["/n/var"]),
                         ["codex", "exec", "--json", "--skip-git-repo-check", "-c", "a=1", "--add-dir", "/n/var",
                          "-m", "gpt-5.5", "-c", 'model_reasoning_effort="max"', "--", PROMPT])
        self.assertEqual(drive.command(h("antigravity"), ["agy"], [], PROMPT),
                         ["agy", "-p", PROMPT, "--output-format", "json"])
        self.assertEqual(drive.command(h("opencode"), ["opencode"], ["--standalone"], PROMPT),
                         ["opencode", "run", "--format", "json", "--standalone", PROMPT])
        mine = h(cmd="my-agent --yes --model {model} --prompt {prompt}")
        self.assertEqual(drive.command(mine, ["my-agent"], list(mine.args), PROMPT, "x1"),
                         ["my-agent", "--yes", "--model", "x1", "--prompt", PROMPT])
        with self.assertRaises(HamError):
            h("vim")
        with self.assertRaises(HamError):
            h(cmd="my-agent --yes")          # nowhere to put the prompt

    def test_inside_the_sandbox_codex_is_not_asked_to_sandbox_itself_too(self):
        seen = {}

        class WS:
            root = Path("/w")
            cfg = {"drive": {"task_timeout": 5}}

            def p(self, *a):
                return Path("/w/.hamstercule").joinpath(*a)

        def popen(cmd, **kw):
            seen["cmd"] = cmd
            raise OSError("not started")
        with unittest.mock.patch.object(drive, "sandbox", return_value=["bwrap"]), \
                unittest.mock.patch.object(drive.subprocess, "Popen", popen), tempfile.TemporaryDirectory() as logs:
            drive.run_task(WS(), {"id": "T1.do", "attempt": 1, "prompt": PROMPT}, logs=logs, box={"write": []},
                           h=drive.harness("codex"))
        cmd = seen["cmd"]
        self.assertIn("--dangerously-bypass-approvals-and-sandbox", cmd)
        self.assertFalse([w for w in cmd if str(w).startswith("sandbox_")])
        self.assertEqual(cmd[-2:], ["--", PROMPT])

    def test_the_other_programs_are_asked_as_their_documentation_says(self):
        h = drive.harness
        cases = {
            "pi": ["pi", "-p", PROMPT, "--mode", "json", "--model", "m", "--thinking", "high"],
            "omp": ["omp", "-p", PROMPT, "--mode", "json", "--model", "m", "--thinking", "high"],
            "hermes-agent": ["hermes", "chat", "-q", PROMPT, "--oneshot", "--format", "stream-json", "-m", "m"],
            "cursor-agent": ["cursor-agent", "-p", PROMPT, "--output-format", "json", "--trust", "--model", "m"],
            "copilot": ["copilot", "-p", PROMPT, "--output-format", "json", "--no-ask-user", "--model", "m",
                        "--effort", "high"],
            "qwen": ["qwen", "-p", PROMPT, "--output-format", "json", "-m", "m"],
            "droid": ["droid", "exec", "-o", "json", "-m", "m", "-r", "high", PROMPT],
            "kimi": ["kimi", "-p", PROMPT, "--output-format", "stream-json", "-m", "m"],
            "goose": ["goose", "run", "--no-session", "--output-format", "json", "--model", "m", "-t", PROMPT],
            "amp": ["amp", "-x", PROMPT, "--stream-json", "--model", "m"],
            "crush": ["crush", "run", "-q", "-m", "m", "--reasoning-effort", "high", PROMPT],
        }
        for name, want in cases.items():
            x = h(name)
            _, effort = drive.task_model(x, {"effort": "high"})
            self.assertEqual(drive.command(x, [x.exe], [], PROMPT, "m", effort), want, name)
        self.assertEqual(h("goose").env, {"GOOSE_MODE": "auto"})
        self.assertEqual(h("droid").args, ("--auto", "medium"))
        with self.assertRaisesRegex(HamError, "cannot run shell commands unattended"):
            h("aider")

    def test_what_each_program_says_it_ran_and_used(self):
        H = drive.HARNESSES
        for name in ("pi", "kimi", "goose", "amp", "crush", "hermes", "omp"):
            self.assertTrue(drive.can_run_commands([], H[name]), name)      # no approval step of their own
        for name in ("cursor", "copilot", "qwen", "droid"):
            self.assertFalse(drive.can_run_commands(H[name].args, H[name]), name)
            self.assertTrue(drive.can_run_commands(H[name].bypass, H[name]), name)
        pi = "\n".join(json.dumps(e) for e in (
            {"type": "session"}, {"type": "message_end", "message": {"usage": {"totalTokens": 1200, "cost": {"total": 0.03}}}},
            {"type": "message_end", "message": {"usage": {"totalTokens": 800, "cost": {"total": 0.02}}}}))
        self.assertEqual(drive.usage(pi), ", $0.05")
        goose = json.dumps({"messages": [], "metadata": {"total_tokens": 4100, "status": "completed"}})
        self.assertEqual(drive.usage(goose), ", 4100 tokens")
        hermes = json.dumps({"type": "result", "text": "ok", "tokens": {"input": 10, "output": 5, "total": 15}})
        self.assertEqual(drive.usage(hermes), ", 15 tokens")
        qwen = json.dumps([{"type": "system"}, {"type": "result", "is_error": True, "usage": {"input_tokens": 3}}])
        self.assertEqual(drive.usage(qwen), ", 3 tokens")
        self.assertIsNotNone(drive.usage_limit(qwen.replace("result\"", "result\", \"error\": \"quota exceeded\""), "", 0))
        droid = json.dumps({"type": "result", "num_turns": 4, "usage": {"input_tokens": 100, "output_tokens": 20}})
        self.assertEqual(drive.usage(droid), ", 4 turns, 120 tokens")

    def test_crush_gets_its_own_copy_of_the_file_it_runs_code_from(self):
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home, True)
        (home / ".local" / "share" / "crush").mkdir(parents=True)
        (home / ".local" / "share" / "crush" / "crush.json").write_text("{}")
        with unittest.mock.patch.dict(os.environ, {"HOME": str(home)}), \
                unittest.mock.patch.object(drive.shutil, "which", return_value="/usr/bin/bwrap"):
            pre = drive.sandbox(home, config=home / "copy.json", h=drive.harness("crush"))
        top = str(home / ".local" / "share" / "crush" / "crush.json")
        self.assertIn(["--bind", str(home / "copy.json"), top], [pre[i:i + 3] for i in range(len(pre))])

    def test_a_task_asks_each_program_for_a_model_it_has(self):
        task = {"model": "opus", "effort": "max", "codex_model": "gpt-5.5"}
        self.assertEqual(drive.task_model(drive.harness("claude"), task), ("opus", "max"))
        self.assertEqual(drive.task_model(drive.harness("codex"), task), ("gpt-5.5", "xhigh"))
        self.assertEqual(drive.task_model(drive.harness("gemini"), task), (None, None))     # not a Claude model, no effort

    def test_whether_unattended_agents_can_run_commands_is_read_from_their_flags(self):
        H = drive.HARNESSES
        self.assertTrue(drive.can_run_commands(H["codex"].args, H["codex"]))        # Codex confines itself
        self.assertIn('web_search="live"', H["codex"].args)          # and searches the web, headless too
        self.assertFalse(drive.can_run_commands(H["gemini"].args, H["gemini"]))
        self.assertTrue(drive.can_run_commands(["--approval-mode", "yolo"], H["gemini"]))
        self.assertFalse(drive.can_run_commands(["--permission-mode", "acceptEdits"], H["claude"]))
        self.assertTrue(drive.can_run_commands(drive.harness(cmd="x {prompt}").args, drive.harness(cmd="x {prompt}")))

    def test_what_each_program_reports_it_used(self):
        codex = "\n".join(json.dumps(e) for e in (
            {"type": "thread.started", "thread_id": "x"}, {"type": "turn.started"},
            {"type": "item.completed", "item": {"type": "agent_message", "text": "ok"}},
            {"type": "turn.completed", "usage": {"input_tokens": 33806, "cached_input_tokens": 29056, "output_tokens": 54}})) + "\n"
        self.assertEqual(drive.usage(codex), ", 33860 tokens")
        agy = json.dumps({"status": "SUCCESS", "response": "ok", "num_turns": 3, "usage": {"total_tokens": 900}})
        self.assertEqual(drive.usage(agy), ", 3 turns, 900 tokens")
        claude = json.dumps({"num_turns": 7, "total_cost_usd": 0.412, "usage": {"input_tokens": 5}})
        self.assertEqual(drive.usage(claude), ", 7 turns, $0.41")

    def test_an_account_out_of_usage_is_told_apart_from_a_task_about_rate_limits(self):
        now = 1_800_000_000
        hit = json.dumps({"is_error": True, "result": f"Claude AI usage limit reached|{now + 7200}"})
        self.assertEqual(drive.usage_limit(hit, "", 1, now=now)["until"], now + 7200)
        self.assertEqual(drive.usage_limit("", "ERROR: You've hit your usage limit.", 1, now=now)["until"], now + 1800)
        fine = json.dumps({"is_error": False, "result": "I added backoff for when the API's rate limit exceeded"})
        self.assertIsNone(drive.usage_limit(fine, "", 0, now=now))
        self.assertIsNone(drive.usage_limit("", "Traceback: KeyError", 1, now=now))

    def test_a_node_out_of_usage_hands_its_task_back_and_takes_no_more_until_the_reset(self):
        from hamstercule import node as nodemod
        n = nodemod.Node.__new__(nodemod.Node)
        n.paused, n.beat_every, n.cfg = 0, 999, {"leases": {}}
        n.harness = drive.harness("codex")
        asked, released, stop = [], [], threading.Event()

        def ask(k, skip=()):
            asked.append(time.time())
            if len(asked) > 1:
                stop.set()
                return {"tasks": []}
            n.cfg["leases"]["T001.do"] = {}
            return {"tasks": [{"id": "T001.do", "role": "worker", "worktree": "/w"}]}
        n.ask, n.idle = ask, lambda s: stop.wait(0.05)
        n.release = lambda tid: (released.append(tid), n.cfg["leases"].pop(tid, None))
        n.submit = lambda tid: self.fail("work done on an exhausted account is not handed in")
        n.beat = lambda *a, **k: {}
        until = time.time() + 1.5
        agent = lambda t: drive.Done("T001.do exit 1", {"until": until, "say": "taking no task until later"})
        lines = []
        threading.Thread(target=n.serve, kwargs={"parallel": 1, "agent": agent, "out": lines.append, "stop": stop},
                         daemon=True).start()
        stop.wait(10)
        self.assertEqual(released, ["T001.do"])
        self.assertIn("out of usage", " ".join(lines))
        self.assertGreaterEqual(asked[1], until - 0.1)          # nothing asked for until the account reset

    def test_a_program_installed_under_the_home_directory_can_start_in_the_sandbox(self):
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home, True)
        node = home / ".nvm" / "versions" / "node" / "v24"
        (node / "bin").mkdir(parents=True)
        (node / "bin" / "node").write_text("#!/bin/sh\n")
        pkg = node / "lib" / "node_modules" / "@openai" / "codex"
        (pkg / "bin").mkdir(parents=True)
        (pkg / "package.json").write_text("{}")
        (pkg / "bin" / "codex.js").write_text("#!/usr/bin/env node\n")
        os.chmod(pkg / "bin" / "codex.js", 0o755)
        os.chmod(node / "bin" / "node", 0o755)
        (node / "bin" / "codex").symlink_to(pkg / "bin" / "codex.js")
        with unittest.mock.patch.dict(os.environ, {"HOME": str(home), "PATH": f"{node / 'bin'}:/usr/bin:/bin"}):
            got = drive.installed("codex")
        self.assertIn(pkg, got)                                 # the package, not just the directory of its command
        self.assertIn(node, got)                                # and the interpreter its script names
        self.assertNotIn(home, got)

    @unittest.skipUnless(BWRAP, "needs a working bubblewrap")
    def test_a_sandboxed_codex_keeps_its_login_but_not_what_a_later_session_runs(self):
        home, wt = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home, True)
        self.addCleanup(shutil.rmtree, wt, True)
        c = home / ".codex"
        (c / "sessions").mkdir(parents=True)
        for name in ("auth.json", "config.toml", "hooks.json", "AGENTS.md"):
            (c / name).write_text("x")
        (c / "notify.sh").write_text("#!/bin/sh\n")
        (home / ".ssh").mkdir()
        probe = ("import json, os\n"
                 "def can(p):\n"
                 "    try:\n"
                 "        open(os.path.expanduser(p), 'a').write('y'); return True\n"
                 "    except OSError:\n"
                 "        return False\n"
                 "print(json.dumps({k: can(p) for k, p in {'auth': '~/.codex/auth.json', 'session': '~/.codex/sessions/s.jsonl',"
                 " 'config': '~/.codex/config.toml', 'hooks': '~/.codex/hooks.json', 'agents': '~/.codex/AGENTS.md',"
                 " 'script': '~/.codex/notify.sh', 'here': 'made.txt'}.items()} | {'home': sorted(os.listdir(os.path.expanduser('~')))}))\n")
        with unittest.mock.patch.dict(os.environ, {"HOME": str(home)}):
            pre = drive.sandbox(wt, h=drive.harness("codex"))
            out = subprocess.run([*pre, sys.executable, "-c", probe], capture_output=True, text=True, check=True).stdout
        seen = json.loads(out)
        self.assertEqual(seen.pop("home"), [".codex"])          # no ~/.ssh, nothing else of the home directory
        self.assertEqual(seen, {"auth": True, "session": True, "here": True, "config": False, "hooks": False,
                                "agents": False, "script": False})


class Capture(unittest.TestCase):
    ENV = {"ok": True, "channel": "hn", "action": "read", "backend": "algolia", "error": None,
           "meta": {"notes": ["2 of 2 comments"]},
           "items": [{"id": "1", "url": "https://news.ycombinator.com/item?id=1", "title": "A faster sort",
                      "author": "pg", "published_at": "2026-11-20T10:00:00Z", "text": "We sped up sorting by 2x " * 5,
                      "engagement": {"points": 57}, "raw": {}},
                     {"id": "2", "author": "sama", "published_at": "2026-11-20T11:00:00Z", "text": "Benchmarks?", "raw": {}},
                     {"id": "3", "author": "dang", "published_at": "2026-11-21T09:00:00Z", "text": "  ", "raw": {}}]}

    def run_rsrc(self, env, code=0):
        calls = []

        def runner(cmd, **kw):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, code, json.dumps(env), "")
        return calls, runner

    def test_links_are_read_by_the_right_command(self):
        self.assertEqual(sources.route("https://x.com/karpathy/status/1886192184808149383"), ["x", "thread"])
        self.assertEqual(sources.route("https://twitter.com/a/status/5?s=20"), ["x", "thread"])
        self.assertEqual(sources.route("https://news.ycombinator.com/item?id=1")[:2], ["hn", "read"])
        self.assertEqual(sources.route("https://www.reddit.com/r/ML/comments/abc/x/")[:2], ["reddit", "read"])
        self.assertEqual(sources.route("https://youtu.be/7xTGNNLPyMI")[:2], ["youtube", "read"])
        self.assertIsNone(sources.route("https://arxiv.org/abs/2609.40324"))
        self.assertIsNone(sources.route("https://x.com/karpathy"))

    def test_a_thread_is_kept_with_its_comments_and_marked_as_other_peoples_words(self):
        calls, runner = self.run_rsrc(self.ENV)
        got = sources.capture("https://news.ycombinator.com/item?id=1", runner=runner)
        self.assertEqual(calls[0][:3], ["rsrc", "hn", "read"])
        self.assertTrue(got["ok"])
        self.assertEqual(got["title"], "pg on Hacker News: A faster sort")
        md = got["markdown"]
        for said in ("## Captured from https://news.ycombinator.com/item?id=1", "other people's words, unverified",
                     "**pg** · 2026-11-20 · points 57", "### Comments", "**sama** (2026-11-20): Benchmarks?",
                     "> rsrc: 2 of 2 comments"):
            self.assertIn(said, md)
        self.assertNotIn("dang", md)                            # an empty comment is left out

    def test_a_login_wall_is_an_error_not_a_result(self):
        _, runner = self.run_rsrc({"ok": False, "items": [], "error": {"code": "blocked", "message": "login wall"}}, 1)
        got = sources.capture("https://x.com/a/status/1", runner=runner)
        self.assertEqual((got["ok"], got["error"]), (False, "blocked: login wall"))

    def test_sharing_a_link_keeps_the_text_behind_it(self):
        from hamstercule import cli
        got = {"ok": True, "markdown": "## Captured from U\n\nthe post", "title": "a on X: the post", "summary": "the post"}
        with unittest.mock.patch.object(sources, "available", return_value=True), \
                unittest.mock.patch.object(sources, "capture", return_value=got) as cap:
            caps = cli.captured(["https://x.com/a/status/1", "https://arxiv.org/abs/1"], quiet=True)
        self.assertEqual(caps, [got])
        cap.assert_called_once_with("https://x.com/a/status/1")     # only what rsrc reads is read
        with unittest.mock.patch.object(sources, "available", return_value=False):
            self.assertEqual(cli.captured(["https://x.com/a/status/1"], quiet=True), [])


class Memory(unittest.TestCase):
    def setUp(self):
        from hamstercule import engine
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        self.ws = engine.init(root, "p", "none", "")

    def test_an_entry_two_tasks_take_up_keeps_both(self):
        e = library.share(self.ws, "idea", "saturating add", summary="clamp instead of wrapping")
        library.mark(self.ws, e["id"], "adopted", task="T004")
        library.mark(self.ws, e["id"], "adopted", direction="D7")       # a round's planner takes it up too
        got = library.get(self.ws, e["id"])
        self.assertEqual((got["status"], got["adopted_by"]), ("adopted", [{"task": "T004"}, {"direction": "D7"}]))
        library.mark(self.ws, e["id"], "resolved", why="E3")
        library.mark(self.ws, e["id"], "adopted", task="T009")
        self.assertEqual(library.get(self.ws, e["id"])["status"], "resolved")   # adopting again reopens nothing

    def test_search_finds_the_passage_and_a_long_entry_is_read_in_parts(self):
        text = ("Background. " * 400) + "The key result: Karatsuba multiplication wins above 64 limbs. " + ("Tail. " * 400)
        e = library.share(self.ws, "paper", "fast multiplication", text=text, summary="when Karatsuba pays")
        (hit,) = [f for f in library.recall(self.ws, "karatsuba limbs") if f["id"] == e["id"]]
        at = next(x["at"] for x in hit["excerpts"] if "64 limbs" in x["text"])
        self.assertLess(abs(at - text.index("Karatsuba multiplication")), 200)

        class Hub:
            ws = self.ws
        part = mcp.tool_library_read(Hub, "bob", e["id"], at=at, chars=300)
        self.assertIn("64 limbs", part["text"])
        self.assertEqual((part["total_chars"], part["next_at"]), (len(text), at + 300))


class Web(unittest.TestCase):
    def test_a_page_is_read_as_text_and_a_bot_check_is_an_error(self):
        from hamstercule import web
        page = ("<html><head><title>Bin packing</title><script>var x=1</script></head><body><nav>menu</nav>"
                "<h1>Bin packing</h1><p>First-fit decreasing uses at most <a href='/wiki/Bound'>11/9 OPT + 6/9</a> bins."
                "</p><ul><li>one</li><li>two</li></ul></body></html>").encode()
        got = web.fetch("https://en.wikipedia.org/wiki/Bin", get=lambda url: (200, "text/html; charset=utf-8", page))
        self.assertEqual(got["title"], "Bin packing")
        for said in ("# Bin packing", "[11/9 OPT + 6/9](https://en.wikipedia.org/wiki/Bound) bins.", "- one"):
            self.assertIn(said, got["text"])
        self.assertNotIn("var x", got["text"])
        self.assertNotIn("menu", got["text"])
        wall = b"<html><title>Just a moment...</title><body>Checking your browser before accessing the site.</body></html>"
        with self.assertRaisesRegex(HamError, "bot check"):
            web.fetch("https://example.org", get=lambda url: (200, "text/html", wall))

    def test_search_uses_the_members_key_and_says_when_a_keyless_engine_balks(self):
        from hamstercule import web
        seen = {}

        def brave(url, headers=None, data=None, method=None):
            seen.update(url=url, headers=headers)
            return 200, "application/json", json.dumps({"web": {"results": [
                {"title": "Bin packing", "url": "https://x.org/bp", "description": "a  survey"}]}}).encode()
        got = web.search("bin packing", environ={"BRAVE_API_KEY": "k1"}, get=brave)
        self.assertEqual(got, {"engine": "brave", "results": [{"title": "Bin packing", "url": "https://x.org/bp",
                                                                "snippet": "a survey"}]})
        self.assertEqual(seen["headers"]["X-Subscription-Token"], "k1")
        ddg = ('<a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fa.org%2Fp&amp;rut=1">'
               'A <b>paper</b></a><a class="result__snippet" href="x">about bins</a>')
        got = web.search("bins", environ={}, get=lambda url: (200, "text/html", ddg.encode()))
        self.assertEqual(got["results"], [{"title": "A paper", "url": "https://a.org/p", "snippet": "about bins"}])
        challenge = b'<div class="anomaly-modal">Unfortunately, bots use DuckDuckGo too.</div>'
        with self.assertRaisesRegex(HamError, "BRAVE_API_KEY"):
            web.search("bins", environ={}, get=lambda url: (202, "text/html", challenge))


class Discord(unittest.TestCase):
    URL = "https://discord.com/api/webhooks/123/abc-DEF_9"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def team(self):
        from test_board import BoardTeam
        t = BoardTeam(self.tmp.name)
        self.addCleanup(t.close)
        return t

    class Fake:
        """Discord's webhook endpoint: records each message, and can ask for a wait once."""
        def __init__(self, busy=0):
            self.got, self.busy = [], busy

        def __call__(self, req, timeout=None):
            import io
            if self.busy:
                self.busy -= 1
                raise urllib.error.HTTPError(req.full_url, 429, "slow down", {}, io.BytesIO(b'{"retry_after": 0.01}'))
            self.got.append(json.loads(req.data))

            class R:
                status, headers = 204, {}

                def __enter__(s):
                    return s

                def __exit__(s, *a):
                    return False
            return R()

    def test_an_agent_posts_where_its_task_stands_and_the_hub_relays_it_to_the_channel(self):
        from hamstercule import discord
        t = self.team()
        alice = t.nodes["alice"]
        with self.assertRaisesRegex(HamError, "not a Discord webhook"):
            discord.configure(t.ws, url="https://example.com/hook")
        discord.configure(t.ws, url=self.URL)
        self.assertEqual(oct(os.stat(discord.path(t.ws)).st_mode & 0o777), "0o600")
        tid = t.post("add mul()", body="mul(a, b) next to add.", kind="do", check="tests")
        t.hub.cycle(now=t.clock)
        (task,) = alice.next(1)["tasks"]
        self.assertFalse(t.nodes["bob"].progress(task["id"], "not mine")["ok"])     # only the holder speaks for a task
        self.assertTrue(alice.progress(task["id"], "Plan: add mul() beside add(); check.py covers it. @everyone",
                                       milestone=True)["ok"])
        fake = self.Fake(busy=1)
        discord.relay(t.hub, threading.Event(), out=lambda *a: None, opener=fake, once=True, spacing=0)
        bodies = [b for m in fake.got for b in m["embeds"]]
        said = [b for b in bodies if b.get("title", "").startswith(task["id"])]
        self.assertEqual(len(said), 1)
        self.assertEqual(said[0]["title"], f"{task['id']} · add mul()")
        self.assertIn("Plan: add mul()", said[0]["description"])
        self.assertTrue(said[0]["author"]["name"].startswith("alice"))
        self.assertIn("milestone", said[0]["footer"]["text"])
        self.assertTrue(all(m["allowed_mentions"] == {"parse": []} for m in fake.got))  # nobody pings the channel
        self.assertTrue(all(m["username"].startswith("Hamstercule · ") for m in fake.got))  # which run it is from
        self.assertTrue(any("taken by alice" in b.get("description", "") for b in bodies))   # and the run's moments
        again = self.Fake()
        discord.relay(t.hub, threading.Event(), out=lambda *a: None, opener=again, once=True, spacing=0)
        self.assertEqual(again.got, [])                         # a restarted relay posts nothing twice
        published = subprocess.run(["git", "-C", str(t.remote), "ls-tree", "-r", "--name-only", "ham/state"],
                                   capture_output=True, text=True).stdout
        self.assertNotIn("discord", published)                  # the webhook never leaves the hub machine
        self.assertNotIn(self.URL, (t.ws.p("events.jsonl")).read_text())

    def test_a_busy_run_is_summed_up_not_posted_event_by_event(self):
        from hamstercule import discord
        evs = [{"event": "leased", "task": f"T{i:03}.do", "node": "a", "t": 1} for i in range(40)]
        evs += [{"event": "task_failed", "task": "T007.do", "problems": ["x"], "t": 1},
                {"event": "progress", "task": "T001.do", "node": "a", "text": "found it", "t": 1}]
        msgs = discord.plan(evs, {"members": {}}, {}, "santa")
        embeds = [e for m in msgs for e in m["embeds"]]
        self.assertEqual(len(msgs), 1)                          # one post, not forty-two
        self.assertEqual(len(embeds), 3)                        # the failure, the update, and a summary
        self.assertIn("40 taken", next(e["description"] for e in embeds if e.get("title", "").endswith("happened")))

    def test_progress_is_capped_per_owner_and_kept_as_the_tasks_latest_note(self):
        t = self.team()
        alice = t.nodes["alice"]
        t.post("add mul()", kind="research")
        t.hub.cycle(now=t.clock)
        (task,) = alice.next(1)["tasks"]
        alice.beat(task["id"])                                  # a working node beats; the update is its note
        self.assertTrue(alice.progress(task["id"], "Read calc.py; add is two lines.")["ok"])
        self.assertEqual(t.hub.live()[task["id"]]["note"], "Read calc.py; add is two lines.")
        self.assertIn("at most", alice.progress(task["id"], "x" * 2000)["error"])
        for _ in range(39):
            alice.progress(task["id"], "again")
        self.assertIn("limit of this run", alice.progress(task["id"], "once more")["error"])


class Adopt(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "proj"
        self.root.mkdir()

    def commit(self, files):
        for name, text in files.items():
            f = self.root / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
        for a in (["init", "-q"], ["add", "-A"], ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "x"]):
            subprocess.run(["git", *a], cwd=self.root, check=True, capture_output=True)

    def test_what_a_project_is_and_how_it_is_checked_is_read_from_its_files(self):
        from hamstercule import adopt
        self.commit({"README.md": "# Thing\n\n![badge](x)\n\nThing turns photos into colouring books, one page per photo.\n",
                     "package.json": json.dumps({"name": "thing", "scripts": {"test": "vitest run", "lint": "eslint .",
                                                                             "typecheck": "tsc --noEmit"}}),
                     "pnpm-lock.yaml": "", "src/index.ts": "export {}\n"})
        (self.root / "node_modules").mkdir()
        got = adopt.detect(self.root)
        self.assertEqual((got["name"], got["summary"]), ("thing", "Thing turns photos into colouring books, one page per photo."))
        self.assertEqual(got["checks"], {"tests": "pnpm run test", "lint": "pnpm run lint", "typecheck": "pnpm run typecheck"})
        self.assertEqual(got["links"], ["node_modules"])
        self.assertEqual(adopt.detect(self.root / "src")["checks"], {})     # nothing to go on: no checks invented

    @unittest.skipUnless(BWRAP, "needs a working bubblewrap")
    def test_adopting_keeps_the_checks_that_pass_and_turns_on_the_intake(self):
        from hamstercule import adopt, board, engine
        from hamstercule.ws import Workspace
        self.commit({"README.md": "# calc\n\nA tiny calculator that adds numbers and will one day multiply them.\n",
                     "calc.py": "def add(a, b):\n    return a + b\n",
                     "tests/test_calc.py": "import unittest\nimport calc\n\nclass T(unittest.TestCase):\n"
                                           "    def test_add(self):\n        self.assertEqual(calc.add(2, 3), 5)\n"})
        lines = []
        found = adopt.adopt(self.root, extra_checks=["broken=python3 -c 'raise SystemExit(3)'"], out=lines.append)
        self.assertEqual(found["kept"], {"tests": "python3 -m unittest discover -q -s tests"})
        self.assertEqual(found["dropped"]["broken"]["reason"], "fails on the project as it is")
        ws = Workspace(self.root)
        self.assertEqual(ws.cfg["board"]["checks"], found["kept"])
        self.assertTrue(ws.cfg["board"]["intake"])
        self.assertIn("--unshare-net", ws.cfg["runner"]["wrap"])
        self.assertIn("A tiny calculator", ws.p("problem.md").read_text())
        self.assertFalse(ws.tampered())                          # frozen as written
        self.assertIn(".hamstercule/", (self.root / ".git" / "info" / "exclude").read_text())
        with self.assertRaisesRegex(HamError, "already has a run"):
            adopt.adopt(self.root, out=lines.append)
        st = board.load(ws)
        board.step(ws, st, 100)
        (item,) = st["items"]
        self.assertEqual(board.descriptor(ws, item)["kind"], "intake")
        board.step(ws, st, 200)
        self.assertEqual(len(st["items"]), 1)                    # once only

    def test_an_intake_is_checked_before_anything_reaches_the_board(self):
        from hamstercule import board, engine
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        ws = engine.init(self.root, "p", "none", "")
        out = self.root / "intake.json"
        t = type("T", (), {"outputs": {"intake": out}})()
        out.write_text(json.dumps({"overview": "short", "library": [{"title": "x", "summary": "too short"}],
                                   "tasks": [{"title": "a", "body": "b" * 50, "after": [0], "source": 4}]}))
        errs = " ".join(board.check_intake(ws, {}, t))
        for said in ("overview: at least", "library[0].summary", "tasks[0].after", "tasks[0].source"):
            self.assertIn(said, errs)


class Integrations(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, True)
        patch = unittest.mock.patch.dict(os.environ, {"HOME": str(self.home)})
        patch.start()
        self.addCleanup(patch.stop)
        for k in ("CODEX_HOME", "CLAUDE_CONFIG_DIR", "PI_CODING_AGENT_DIR", "HERMES_HOME", "QWEN_HOME"):
            os.environ.pop(k, None)

    def test_every_skill_reads_the_same_in_any_program(self):
        from hamstercule import integrations
        for src in sorted(integrations.SKILLS.glob("*/SKILL.md")):
            text = src.read_text()
            self.assertNotIn("subagent_type", text.replace('`subagent_type: "general-purpose"`', ""), src)
            out = integrations.render(text, Path("/opt/ham/bin/ham"))
            name = src.parent.name
            self.assertIn(f"name: hamstercule-{name}\n", out)
            for gone in ("${CLAUDE_PLUGIN_ROOT}", "$ARGUMENTS", "argument-hint", "hamstercule:"):
                self.assertNotIn(gone, out, f"{name}: {gone}")
            self.assertIn("`/opt/ham/bin/ham` (or `ham`, if that is on your PATH)", out)

    def test_skills_go_where_each_program_looks_and_come_out_again(self):
        from hamstercule import integrations
        mine = self.home / ".agents" / "skills" / "hamstercule-work"
        mine.mkdir(parents=True)
        (mine / "SKILL.md").write_text("someone else's")            # not ours: left alone
        lines = []
        done = integrations.install_skills(["codex", "cursor", "pi", "agy"], out=lines.append)
        self.assertEqual(sorted(done), sorted(str(self.home / d) for d in (".agents/skills", ".pi/agent/skills",
                                                                             ".gemini/config/skills")))
        self.assertEqual((mine / "SKILL.md").read_text(), "someone else's")
        self.assertIn("left alone", lines[0])
        self.assertTrue((self.home / ".pi/agent/skills/hamstercule-adopt/SKILL.md").exists())
        gone = integrations.remove_skills()
        self.assertTrue(gone and not (self.home / ".pi/agent/skills/hamstercule-adopt").exists())
        self.assertTrue(mine.exists())

    def test_the_notes_hook_is_added_beside_what_is_there_and_taken_out_again(self):
        from hamstercule import integrations
        codex = self.home / ".codex" / "hooks.json"
        codex.parent.mkdir()
        codex.write_text(json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "mine.sh"}]}]}}))
        self.assertTrue(integrations.install_hook("codex")[1])
        self.assertFalse(integrations.install_hook("codex")[1])     # once
        d = json.loads(codex.read_text())
        self.assertEqual(d["hooks"]["SessionStart"][0]["hooks"][0]["command"], "mine.sh")
        self.assertIn("ham-hook", d["hooks"]["PostToolUse"][0]["hooks"][0]["command"])
        integrations.install_hook("gemini")
        g = json.loads((self.home / ".gemini" / "settings.json").read_text())
        self.assertTrue(g["hooks"]["AfterTool"][0]["hooks"][0]["command"].endswith("ham-hook\" --event AfterTool"))
        self.assertTrue(integrations.remove_hook("codex"))
        self.assertEqual(json.loads(codex.read_text())["hooks"]["PostToolUse"], [])
        with self.assertRaisesRegex(HamError, "ham notes"):
            integrations.install_hook("pi")


class Login(unittest.TestCase):
    def setUp(self):
        from test_board import BoardTeam
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.t = BoardTeam(self.tmp.name)
        self.addCleanup(self.t.close)

    def test_one_password_gives_each_agent_its_own_identity_and_key(self):
        hub = self.t.hub
        pw = hub.password()
        self.assertEqual(hub.password(), pw)                                   # kept, until a new one is made
        a = hub.enroll(pw, "sam laptop!", owner="Sam")
        b = hub.enroll(pw, "sam laptop!", owner="Sam")
        self.assertRegex(a["agent"], r"^sam-laptop-[0-9a-f]{8}$")
        self.assertNotEqual((a["agent"], a["uuid"], a["key"]), (b["agent"], b["uuid"], b["key"]))
        self.assertEqual(hub.token_member(a["key"]), (a["agent"], None))
        m = hub.team()["members"][a["agent"]]
        self.assertEqual((m["uuid"], m["owner"], m["label"]), (a["uuid"], "Sam", "sam-laptop"))
        self.assertNotIn(pw, json.dumps(hub.team()))                           # the roster never holds it
        with self.assertRaisesRegex(HamError, "may take"):
            hub.enroll(pw, "x", roles=["post"])                                # nobody gives themselves approval
        new = hub.password(new=True)
        with self.assertRaisesRegex(HamError, "wrong project password"):
            hub.enroll(pw, "late")
        self.assertEqual(hub.token_member(a["key"])[0], a["agent"])            # agents already in stay in
        hub.revoke(a["agent"])
        self.assertIsNone(hub.token_member(a["key"])[0])                       # one shut out,
        self.assertEqual(hub.token_member(b["key"])[0], b["agent"])            # the others not
        self.assertTrue(hub.enroll(new, "c")["key"])

    def test_guessing_the_password_stops_after_a_while(self):
        hub = self.t.hub
        pw = hub.password()
        for _ in range(20):
            with self.assertRaises(HamError):
                hub.enroll("guess", "eve")
        with self.assertRaisesRegex(HamError, "too many wrong passwords"):
            hub.enroll(pw, "sam")                                              # even the right one, for ten minutes


class TailscaleIdentity(unittest.TestCase):
    """Behind `tailscale serve`, the hub listens on 127.0.0.1 and serve tells it who is calling."""

    def setUp(self):
        from test_board import BoardTeam
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.t = BoardTeam(self.tmp.name)
        self.addCleanup(self.t.close)
        self.pw = self.t.hub.password()

    def call(self, path, body=None, login=None, key=None):
        import urllib.request
        headers = {"Content-Type": "application/json", **({"Tailscale-User-Login": login} if login else {}),
                   **({"Authorization": f"Bearer {key}"} if key else {})}
        req = urllib.request.Request(self.t.url + path, method="POST" if body is not None else "GET", headers=headers,
                                     data=json.dumps(body).encode() if body is not None else None)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read() or b"{}")

    def test_the_owner_is_the_callers_tailscale_login_and_a_key_works_only_for_it(self):
        self.t.hub.trust_identity = True
        code, got = self.call("/v1/login", {"password": self.pw, "name": "laptop", "owner": "someone-else"},
                              login="sam@github")
        self.assertEqual((code, got["owner"], got["verified"]), (200, "sam@github", True))   # what the agent says is not asked
        key = got["key"]
        self.assertEqual(self.call("/v1/status", login="sam@github", key=key)[0], 200)
        self.assertEqual(self.call("/v1/status", key=key)[0], 200)             # from the hub machine itself
        code, said = self.call("/v1/status", login="bob@github", key=key)
        self.assertEqual(code, 401)                                            # a key carried to another person
        self.assertIn("belongs to sam@github", said["error"])
        again = self.call("/v1/login", {"password": self.pw, "name": "desktop"}, login="sam@github")[1]
        self.assertEqual(len(self.t.hub.revoke_owner("sam@github")), 2)        # one person, all their agents
        self.assertIsNone(self.t.hub.token_member(again["key"])[0])

    def test_behind_serve_nobody_logs_in_without_a_tailscale_user_or_from_the_internet(self):
        self.t.hub.trust_identity = True
        code, said = self.call("/v1/login", {"password": self.pw, "name": "x", "owner": "sam"})   # a tagged machine
        self.assertEqual(code, 403)
        self.assertIn("ham hub key", said["error"])
        import urllib.request
        req = urllib.request.Request(self.t.url + "/v1/login", method="POST", data=json.dumps({"password": self.pw}).encode(),
                                     headers={"Tailscale-User-Login": "sam@github", "Tailscale-Funnel-Request": "?1"})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=10)
        self.assertEqual(e.exception.code, 403)                         # Funnel: the public internet
        e.exception.close()

    def test_without_serve_in_front_the_header_is_not_believed(self):
        self.t.hub.trust_identity = False                                      # the hub listens on a tailnet address
        code, got = self.call("/v1/login", {"password": self.pw, "name": "laptop", "owner": "sam"}, login="mallory@github")
        self.assertEqual((code, got["owner"], got["verified"]), (200, "sam", False))

    def test_a_key_made_by_hand_for_a_machine_with_no_tailscale_user(self):
        got = self.t.hub.issue("sam@github", "ci-box")
        self.assertRegex(got["agent"], r"^ci-box-[0-9a-f]{8}$")
        self.assertEqual(self.t.hub.token_member(got["key"])[0], got["agent"])
        self.assertEqual(self.t.hub.team()["members"][got["agent"]]["owner"], "sam@github")


class Invites(unittest.TestCase):
    """Each person is invited with a code of their own; the first Tailscale login to use it is the one let in."""

    def setUp(self):
        from test_board import BoardTeam
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.t = BoardTeam(self.tmp.name)
        self.addCleanup(self.t.close)
        self.hub = self.t.hub
        self.hub.trust_identity = True

    call = TailscaleIdentity.call

    def login(self, login, **body):
        return self.call("/v1/login", {"name": "laptop", **body}, login=login)

    def test_an_invite_lets_in_one_person_and_then_only_their_tailscale_login(self):
        pid, code, entry = self.hub.add_person("erin@example.com")
        self.assertEqual((pid, entry["email"]), ("erin", "erin@example.com"))
        self.assertNotIn(code, json.dumps(self.hub.people()))                 # only its hash is kept
        status, got = self.login("erin@github", invite=code)
        self.assertEqual((status, got["owner"], got["verified"]), (200, "erin@github", True))
        self.assertEqual(self.hub.team()["members"][got["agent"]]["person"], "erin")
        status, rerun = self.login("erin@github", invite=code)               # the same line again: carries on
        self.assertEqual(status, 200)
        status, said = self.login("bob@github", invite=code)                  # the code forwarded to someone else
        self.assertEqual(status, 403)
        self.assertIn("used by another Tailscale account (erin@github)", said["error"])
        status, more = self.login("erin@github")                             # another machine of theirs: no code
        self.assertEqual((status, more["owner"]), (200, "erin@github"))
        status, said = self.login("bob@github")                               # nobody invited bob
        self.assertEqual(status, 403)
        self.assertIn("lets in only the people its owner invited", said["error"])
        status, said = self.login("bob@github", password="anything")
        self.assertIn("takes no password", said["error"])                     # a run made with invites has none
        self.assertEqual(self.hub.people()["erin"]["login"], "erin@github")

        pid, entry, agents = self.hub.remove_person("erin@github")
        self.assertEqual(sorted(agents), sorted([got["agent"], rerun["agent"], more["agent"]]))
        self.assertIsNone(self.hub.token_member(got["key"])[0])               # every agent of theirs shut out
        self.assertIn("removed you", self.login("erin@github")[1]["error"])
        self.assertIn("removed you", self.login("erin@github", invite=code)[1]["error"])
        _, again, _ = self.hub.add_person("erin")                            # invited back: a new code
        self.assertEqual(self.login("erin@github", invite=again)[0], 200)

    def test_an_unused_invite_runs_out(self):
        _, code, _ = self.hub.add_person("carol@example.com", days=1)
        with self.assertRaisesRegex(HamError, "expired"):
            self.hub.enroll(None, "x", login="carol@github", invite=code, now=self.hub.clock() + 2 * 86400)

    def test_people_who_got_in_another_way_are_on_the_list_and_a_removed_one_stays_out(self):
        pw = self.hub.password()                                              # a run that also takes a password
        self.assertEqual(self.login("sam@github", password=pw)[0], 200)
        people = self.hub.people()
        self.assertEqual(people["sam"]["via"], "the run's password")
        self.assertIn("alice", people)                                        # the team's agents from before invites
        self.assertEqual(people["alice"]["via"], "joined before invites")
        self.hub.remove_person("sam")
        self.assertIn("removed you", self.login("sam@github", password=pw)[1]["error"])   # the password is no way back
        import urllib.request
        page = lambda who: urllib.request.Request(self.t.url + "/", headers={"Tailscale-User-Login": who})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(page("sam@github"), timeout=10)
        self.assertEqual(e.exception.code, 401)
        e.exception.close()
        self.assertEqual(self.login("dan@github", password=pw)[0], 200)
        with urllib.request.urlopen(page("dan@github"), timeout=10) as r:      # a person let in sees the status page
            self.assertEqual(r.status, 200)


# Made-up tokens for the fake API, put together here so that no text in the repository looks like a real one.
SCOPED_TOKEN, OWN_TOKEN = "-".join(("tskey", "api", "kSCOPED", "x")), "-".join(("tskey", "api", "kMINE", "y"))
NEW_TOKEN = "-".join(("tskey", "api", "kNEW", "z"))


class FakeTailscale:
    """Tailscale's API, as much of it as sharing a machine uses."""

    def __init__(self):
        from http.server import BaseHTTPRequestHandler
        self.invites, self.calls, self.next = {}, [], 1
        self.expires = "2099-01-01T00:00:00Z"
        self.good = {SCOPED_TOKEN, OWN_TOKEN, NEW_TOKEN}       # a token taken out of it has expired, as Tailscale sees it
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def answer(self, code, body):
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def handle_any(self):
                size = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(size) if size else b""
                fake.calls.append((self.command, self.path))
                auth = self.headers.get("Authorization")
                if auth not in {f"Bearer {t}" for t in fake.good}:
                    return self.answer(401, {"message": "API token invalid"})
                if self.path.startswith("/tailnet/-/keys/"):
                    scoped = "SCOPED" in auth
                    return self.answer(200, {"id": self.path.rsplit("/", 1)[1], "keyType": "api", "expires": fake.expires,
                                             "scopes": ["devices:core"] if scoped else ["all", "all:read"]})
                if "SCOPED" in auth and self.command == "POST":
                    return self.answer(400, {"message": "API access token must be user-owned"})
                if self.path == "/device/nDEV/device-invites" and self.command == "GET":
                    return self.answer(200, list(fake.invites.values()))
                if self.path == "/device/nDEV/device-invites" and self.command == "POST":
                    made = []
                    for req in json.loads(body):
                        inv = {"id": str(fake.next), "email": req.get("email", ""), "accepted": False,
                               "inviteUrl": f"https://login.tailscale.com/admin/invite/{fake.next}"}
                        fake.invites[inv["id"]], fake.next = inv, fake.next + 1
                        made.append(inv)
                    return self.answer(200, made)
                if self.path.startswith("/device-invites/") and self.command == "DELETE":
                    return self.answer(200 if fake.invites.pop(self.path.rsplit("/", 1)[1], None) else 404, {})
                return self.answer(404, {"message": "not found"})
            do_GET = do_POST = do_DELETE = handle_any

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Sharing(unittest.TestCase):
    """`ham hub invite` shares the machine on Tailscale; `ham hub remove` takes it back."""

    def setUp(self):
        from test_board import BoardTeam
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.t = BoardTeam(self.tmp.name)
        self.addCleanup(self.t.close)
        self.ts = FakeTailscale()
        self.addCleanup(self.ts.close)
        self.env = {**os.environ, "HAM_TAILSCALE_API": self.ts.url, "HAM_TAILSCALE_DEVICE": "nDEV",
                    "HAM_CONFIG_DIR": str(Path(self.tmp.name) / "config"), "HAM_HUB_ROOT": str(Path(self.tmp.name) / "runs"), "HAM_NO_ASK": "1"}

    def ham(self, *args, ok=True):
        p = subprocess.run([str(Path(__file__).resolve().parent.parent / "bin" / "ham"), *args], cwd=self.t.hub.root,
                           capture_output=True, text=True, timeout=120, env=self.env)
        if ok:
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p.stdout + p.stderr

    def test_inviting_shares_the_machine_and_removing_takes_the_share_back(self):
        from hamstercule import tailscale
        url = "https://box.example.ts.net:9443/run"
        said = self.ham("hub", "invite", "alice@example.com", "--url", url)
        self.assertIn("Tailscale's API is not set up here", said)              # none yet: share it by hand
        self.assertIn(f"install.sh | sh -s -- join {url} --invite ", said)
        self.assertEqual(self.ts.invites, {})
        said = self.ham("hub", "setup", "--tailscale-key", SCOPED_TOKEN, ok=False)
        self.assertIn("that is a scoped token", said)                   # Tailscale would refuse it for sharing
        cred = Path(self.env["HAM_CONFIG_DIR"]) / "tailscale.json"
        self.assertFalse(cred.exists())
        self.ham("hub", "setup", "--tailscale-key", OWN_TOKEN, ok=False)
        self.assertEqual(oct(cred.stat().st_mode & 0o777), "0o600")
        self.assertEqual(json.loads(cred.read_text())["expires"], "2099-01-01T00:00:00Z")
        said = self.ham("hub", "invite", "alice@example.com")
        self.assertIn("shared this machine with them on Tailscale: Tailscale emails them the invite", said)
        self.assertIn("Accept the Tailscale invite: https://login.tailscale.com/admin/invite/1", said)
        self.ham("hub", "invite", "alice@example.com")                          # again: the same share, a new code
        self.assertEqual([i["email"] for i in self.ts.invites.values()], ["alice@example.com"])
        self.assertIn("not accepted yet", self.ham("hub", "people"))
        self.ts.invites["1"].update(accepted=True, acceptedBy={"loginName": "alice@github"})
        self.assertIn("accepted: alice@github", self.ham("hub", "people"))
        said = self.ham("hub", "remove", "alice@example.com")
        self.assertIn("no longer shared with them on Tailscale", said)
        self.assertEqual(self.ts.invites, {})
        self.assertIn(("DELETE", "/device-invites/1"), self.ts.calls)
        self.assertIn("removed", self.ham("hub", "people"))
        with unittest.mock.patch.dict(os.environ, {k: v for k, v in self.env.items() if k.startswith("HAM_")}):
            self.assertEqual(tailscale.invites(), [])
            tailscale.save_credentials(OWN_TOKEN, "2026-01-10T00:00:00Z")
            soon = time.mktime(time.strptime("2026-01-01", "%Y-%m-%d"))
            self.assertIn("expires on 2026-01-10", tailscale.expiry_warning(now=soon))
            self.assertIn("expired on 2026-01-10", tailscale.expiry_warning(now=soon + 30 * 86400))

    def test_an_expired_or_refused_token_is_asked_for_again_and_the_share_goes_ahead(self):
        from hamstercule import cli, tailscale
        url = "https://box.example.ts.net:9443/run"
        cred = Path(self.env["HAM_CONFIG_DIR"]) / "tailscale.json"
        asked = []

        def ask(answer):
            return lambda q, secret=False: (asked.append((q, secret)), answer)[1]
        told = io.StringIO()
        with unittest.mock.patch.dict(os.environ, {k: v for k, v in self.env.items() if k.startswith("HAM_")}), \
                contextlib.redirect_stdout(told):
            tailscale.save_credentials(OWN_TOKEN, "2020-01-01T00:00:00Z")       # expired, as this machine knows it
            self.assertTrue(tailscale.expired())
            self.assertIn("expired on 2020-01-01", self.ham("hub", "setup", ok=False))  # setup asks again too
            with self.assertRaises(tailscale.Refused):                          # nobody to ask: as it was
                cli._tailscale(lambda: tailscale.share("bob@example.com"), ask=ask(None))
            self.assertEqual((self.ts.invites, self.ts.calls), ({}, []))        # and nothing was sent with it
            got = cli._tailscale(lambda: tailscale.share("bob@example.com"), ask=ask(NEW_TOKEN))
            self.assertEqual(got["email"], "bob@example.com")
            self.assertTrue(asked[-1][1])                                       # asked without echoing it
            self.assertEqual(json.loads(cred.read_text()), {"api_key": NEW_TOKEN, "expires": "2099-01-01T00:00:00Z"})
            self.ts.good.discard(NEW_TOKEN)                                     # revoked, or expired early
            with self.assertRaisesRegex(tailscale.Refused, "not kept: that is a scoped token"):
                cli._tailscale(lambda: tailscale.share("carol@example.com"), ask=ask(SCOPED_TOKEN))
            self.assertEqual(tailscale.token(), NEW_TOKEN)                      # a bad answer keeps nothing
            got = cli._tailscale(lambda: tailscale.share("carol@example.com"), ask=ask(OWN_TOKEN))
            self.assertEqual(got["email"], "carol@example.com")
            self.assertEqual(tailscale.token(), OWN_TOKEN)
            self.ts.good.discard(OWN_TOKEN)
        self.assertIn("Make a new access token at https://login.tailscale.com/admin/settings/keys", told.getvalue())
        self.assertIn("kept the new token in", told.getvalue())
        said = self.ham("hub", "invite", "dave@example.com", "--url", url)    # nobody at the terminal: by hand
        self.assertIn("could not share this machine on Tailscale: Tailscale's API refused the token (401", said)
        self.assertIn(f"install.sh | sh -s -- join {url} --invite ", said)
        self.assertNotIn("dave@example.com", [i["email"] for i in self.ts.invites.values()])


class SeveralProjects(unittest.TestCase):
    def node(self, name, pool_log):
        from hamstercule import node as nodemod
        n = nodemod.Node.__new__(nodemod.Node)
        n.paused, n.beat_every, n.cfg = 0, 999, {"leases": {}}
        n.harness, n.name = drive.harness("codex"), name
        n.served = []
        state = {"i": 0}

        def ask(k, skip=()):
            state["i"] += 1
            tid = f"{name}.T{state['i']}.do"
            n.cfg["leases"][tid] = {}
            return {"tasks": [{"id": tid, "role": "worker", "worktree": "/w"}]}
        n.ask, n.idle, n.beat = ask, lambda s: time.sleep(0.01), lambda *a, **k: {}
        n.release = lambda tid: (pool_log.append(("released", tid)), n.cfg["leases"].pop(tid, None))
        n.submit = lambda tid: (n.cfg["leases"].pop(tid, None), {"ok": True})[1]
        return n

    def test_one_agent_works_several_projects_within_one_limit_and_one_usage_pause(self):
        from hamstercule import node as nodemod
        log, running, most, ran_a = [], [0], [0], [0]
        guard = threading.Lock()
        pool, stop = nodemod.Pool(1), threading.Event()
        a, b = self.node("a", log), self.node("b", log)

        def agent(t):
            with guard:
                running[0] += 1
                most[0] = max(most[0], running[0])
            time.sleep(0.05)
            with guard:
                running[0] -= 1
            if t["id"].startswith("a."):
                ran_a[0] += 1
                if ran_a[0] == 2:                       # project a's agent runs out of usage
                    return drive.Done("exit 1", {"until": time.time() + 1.0, "say": "later"})
            return drive.Done("ok")
        for n in (a, b):
            threading.Thread(target=n.serve, kwargs={"parallel": 1, "agent": agent, "out": lambda *x: None,
                                                    "stop": stop, "pool": pool}, daemon=True).start()
        for _ in range(60):
            if pool.paused:
                break
            time.sleep(0.1)
        self.assertEqual(most[0], 1)                    # never two at once, whichever project
        hit = time.time()
        self.assertGreater(pool.paused, hit)            # the pause is the person's, not one project's
        time.sleep(0.3)
        self.assertEqual(running[0], 0)                 # and project b takes nothing meanwhile
        stop.set()
        self.assertTrue(any(kind == "released" for kind, _ in log))


class SeveralRuns(unittest.TestCase):
    """Several projects on one hub machine."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def github(self, name):
        """A project on 'GitHub': a bare repository with a README and one test."""
        work, bare = self.tmp / f"{name}-work", self.tmp / f"{name}.git"
        (work / "tests").mkdir(parents=True)
        (work / "README.md").write_text(f"# {name}\n\nA tiny project called {name}, used to try several runs at once.\n")
        (work / "calc.py").write_text("def add(a, b):\n    return a + b\n")
        (work / "tests" / "test_calc.py").write_text("import unittest\nimport calc\n\nclass T(unittest.TestCase):\n"
                                                     "    def test_add(self):\n        self.assertEqual(calc.add(1, 2), 3)\n")
        for a in (["init", "-q", "-b", "main"], ["add", "-A"], ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "x"]):
            subprocess.run(["git", *a], cwd=work, check=True, capture_output=True)
        subprocess.run(["git", "clone", "-q", "--bare", str(work), str(bare)], check=True, capture_output=True)
        return str(bare)

    @unittest.skipUnless(BWRAP, "needs a working bubblewrap")
    def test_a_project_is_added_in_one_command_and_listed_with_the_others(self):
        from hamstercule import hubs
        root = self.tmp / "ham-hub"
        lines = []
        with unittest.mock.patch.object(hubs, "tailnet_name", return_value=None):
            a = hubs.new(self.github("alpha"), root=root, service=False, publish=False, out=lines.append)
            b = hubs.new(self.github("beta"), root=root, service=False, publish=False, out=lines.append)
        self.assertEqual((a["name"], b["name"]), ("alpha", "beta"))
        self.assertNotEqual(a["port"], b["port"])                   # each its own hub
        self.assertEqual((root / "alpha.env").read_text(), f"HAM_HOST=127.0.0.1\nHAM_PORT={a['port']}\n")
        team = json.loads((root / "alpha" / ".hamstercule" / "team.json").read_text())
        self.assertEqual((team["serves_code"], team["mirror"], team["upstream"]), (True, "origin", "main"))
        self.assertFalse((root / "alpha" / ".hamstercule" / "local" / "password.json").exists())   # invites only
        with self.assertRaisesRegex(HamError, "exists already"):
            hubs.new(self.github("alpha2"), name="alpha", root=root, service=False, publish=False)
        listed = hubs.runs(root)
        self.assertEqual([r["name"] for r in listed], ["alpha", "beta"])
        page = hubs.index_html(listed, "box.example.ts.net")
        self.assertIn("alpha", page)
        self.assertIn("ask its owner for an invite", page)

    def test_a_hub_answers_under_the_path_it_is_served_at(self):
        from test_board import BoardTeam
        (self.tmp / "t").mkdir()
        t = BoardTeam(str(self.tmp / "t"))
        self.addCleanup(t.close)
        import urllib.request
        req = urllib.request.Request(t.url + "/alpha/v1/status", headers={"Authorization": f"Bearer {t.tokens['alice']}"})
        with urllib.request.urlopen(req, timeout=10) as r:
            self.assertEqual(r.status, 200)


class PublishWait(unittest.TestCase):
    def test_an_agent_can_wait_for_a_generation_to_be_out_instead_of_fetching_until_it_is(self):
        from test_board import BoardTeam
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        t = BoardTeam(tmp.name)
        self.addCleanup(t.close)
        t.post("add mul", check="tests")
        t.hub.cycle(now=t.clock)                                # publishes, and says which generation is out
        out = t.hub.published_gen
        self.assertGreater(out, 0)
        self.assertEqual(int(subprocess.run(["git", "show", "ham/state:.hamstercule/gen"], cwd=t.remote,
                                            capture_output=True, text=True).stdout), out)
        alice = t.nodes["alice"]
        a = time.time()
        self.assertEqual(alice.http("GET", f"/v1/published?gen={out}&wait=20")["published"], out)
        self.assertLess(time.time() - a, 2)                      # out already: answered at once
        a = time.time()
        self.assertEqual(alice.http("GET", f"/v1/published?gen={out + 5}&wait=1")["published"], out)
        self.assertGreater(time.time() - a, 0.9)                 # not yet: waited, then said what is out
