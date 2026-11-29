"""Agent programs other than Claude Code, reading posts through rsrc, and what MCP agents hear between calls."""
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
from pathlib import Path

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
