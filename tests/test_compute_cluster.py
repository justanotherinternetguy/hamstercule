"""The compute cluster: where the broker places jobs on a mocked inventory of four guests on two physical hosts,
and a job run end to end, from a task's worktree through the hub to an executor and back."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from hamstercule import compute, executor  # noqa: E402
from hamstercule.ws import HamError  # noqa: E402
from test_board import BoardTeam, sh  # noqa: E402

CLUSTER = """
[hosts.pve1]
ram_gb = 31
reserve_gb = 4
mutual_exclude_heavy = true

[hosts.pve2]
ram_gb = 31
mutual_exclude_heavy = true

[executors.pve1-cpu]
host = "pve1"
agent = "{cpu1}"
cpus = 12
cpu_speed = 1.0
ram_gb = 16
slots = 2
hub = true

[executors.pve1-gpu]
host = "pve1"
agent = "{gpu1}"
cpus = 6
ram_gb = 12
gpus = [{{ name = "RTX 3080", vram_gb = 10, arch = "sm_86", temp_limit_c = 83 }}]

[executors.pve2-cpu]
host = "pve2"
agent = "{cpu2}"
cpus = 20
cpu_speed = 1.8
ram_gb = 20
slots = 2

[executors.pve2-gpu]
host = "pve2"
agent = "{gpu2}"
cpus = 6
ram_gb = 12
gpus = [{{ name = "RTX 5070", vram_gb = 12, arch = "sm_120", temp_limit_c = 83 }}]
"""
NAMES = {"cpu1": "pve1-cpu", "gpu1": "pve1-gpu", "cpu2": "pve2-cpu", "gpu2": "pve2-gpu"}


def tmpdir(test) -> Path:
    d = Path(tempfile.mkdtemp())
    test.addCleanup(shutil.rmtree, d, True)
    return d


class Placement(unittest.TestCase):
    def inv(self):
        ws = type("WS", (), {})()
        d = tmpdir(self)
        ws.p = lambda *a: d.joinpath(*a)
        ws.p("local").mkdir()
        ws.p("local", "cluster.toml").write_text(CLUSTER.format(**{k: k for k in NAMES}))
        return compute.inventory(ws)

    def job(self, n, **kw):
        return {"id": f"J{n:012x}", "state": "queued", "t": n, "gpu": False, "heavy": False, "vram_gb": 0.0,
                "ram_gb": 4.0, "arch": "", "priority": "train", **kw}

    def test_each_job_goes_where_the_rules_say(self):
        inv, now = self.inv(), 1000
        live = {n: {"t": now} for n in NAMES.values()}
        where = lambda jobs, live=live: {j: (n, i) for j, n, i in compute.place(
            {x["id"]: x for x in jobs}, inv, live, now)}
        small, big, large, new = (self.job(1, gpu=True, vram_gb=6), self.job(2, gpu=True, vram_gb=6, heavy=True),
                                  self.job(3, gpu=True, vram_gb=11), self.job(4, gpu=True, vram_gb=4, arch="sm_120"))
        got = where([small])
        self.assertEqual(got[small["id"]], ("pve1-gpu", 0))             # small: the 10 GB card, keeping the 12 free
        for j in (big, large, new):                                     # heavy, over 10 GB, sm_120: the 12 GB card
            self.assertEqual(where([j])[j["id"]][0], "pve2-gpu", j)
        heavy = self.job(5, heavy=True)
        self.assertEqual(where([heavy])[heavy["id"]][0], "pve2-cpu")   # the fast CPU, never the hub's guest
        # a GPU job and a heavy CPU job are never on one physical host together
        running = {**self.job(6, gpu=True, vram_gb=6, heavy=True), "state": "running", "executor": "pve2-gpu",
                   "gpu_index": 0}
        self.assertEqual(where([running, heavy])[heavy["id"]][0], "pve1-gpu")   # pve2 has a GPU job; pve1-cpu is
        self.assertEqual(where([running, {**heavy, "ram_gb": 13}]), {})          # the hub's; past pve1-gpu's RAM
        got = where([heavy, self.job(12, heavy=True), self.job(13)])    # two heavy CPU jobs: never one host, and
        self.assertEqual(sorted(n for n, _ in got.values()), ["pve1-gpu", "pve2-cpu"])
        self.assertNotIn(self.job(13)["id"], got)                       # both hosts are exclusive
        # the guests on one host reserve no more RAM than it has, less what it keeps
        hog = {**self.job(7, ram_gb=24), "state": "running", "executor": "pve1-cpu"}
        self.assertEqual(where([hog, small])[small["id"]][0], "pve2-gpu")
        # a hot card, or one not heard from, gets nothing
        hot = {**live, "pve1-gpu": {"t": now, "gpus": [{"index": 0, "temp_c": 90}]}}
        self.assertEqual(where([small], hot)[small["id"]][0], "pve2-gpu")
        gone = {**live, "pve1-gpu": {"t": now - 600}}
        self.assertEqual(where([small], gone)[small["id"]][0], "pve2-gpu")
        # a check before training, whatever came first; a card's free memory is shared out, not given twice
        train, check = self.job(8, gpu=True, vram_gb=6), self.job(9, gpu=True, vram_gb=6, priority="check")
        got = where([train, check, self.job(10, gpu=True, vram_gb=6)])
        self.assertEqual(got[check["id"]][0], "pve1-gpu")
        self.assertEqual(got[train["id"]][0], "pve2-gpu")
        self.assertEqual(len(got), 2)                                   # one slot each: the third waits
        self.assertIn("no GPU of the cluster has 16 GB", compute.fits({**self.job(11, gpu=True, vram_gb=16)}, inv))

    def test_a_project_image_is_cached_by_its_inputs_and_runs_only_where_a_runtime_is(self):
        d = tmpdir(self)
        (d / "Dockerfile").write_text('FROM python:3.12\n# COPY notes.txt /\nCOPY --chown=1:1 req.txt \\\n'
                                      '  src/ /app/\nCOPY --from=build /x /y\nADD ["conf/*.toml", "/etc/"]\n')
        for rel, text in {"req.txt": "numpy", "src/a.py": "1", "conf/a.toml": "a", "notes.txt": "n", "x": "x"}.items():
            (d / rel).parent.mkdir(exist_ok=True)
            (d / rel).write_text(text)
        self.assertEqual(executor.copied((d / "Dockerfile").read_text()), ["req.txt", "src/", "conf/*.toml"])
        first = executor.context_hash(d, "Dockerfile")
        (d / "notes.txt").write_text("not copied")
        (d / "x").write_text("not from this context")
        self.assertEqual(executor.context_hash(d, "Dockerfile"), first)
        for rel in ("src/a.py", "conf/b.toml", "req.txt"):                 # a copied file, a new one a glob takes
            (d / rel).write_text("changed")
            self.assertNotEqual(executor.context_hash(d, "Dockerfile"), first, rel)
            first = executor.context_hash(d, "Dockerfile")
        ws = SimpleNamespace(cfg={"compute": {"dockerfile": "", "image": ""}})
        self.assertEqual(compute.container(ws, {"Dockerfile", "a.py"}), {"dockerfile": "Dockerfile"})
        self.assertEqual(compute.container(ws, {"a.py"}), {})
        inv, now = self.inv(), 1000
        live = {n: {"t": now} for n in NAMES.values()}
        boxed = self.job(1, container={"dockerfile": "Dockerfile"})
        self.assertEqual(compute.place({boxed["id"]: boxed}, inv, live, now), [])
        live["pve1-gpu"]["runtime"] = "podman version 5.4.2"
        self.assertEqual(compute.place({boxed["id"]: boxed}, inv, live, now), [(boxed["id"], "pve1-gpu", None)])


    def test_light_slots_host_exclusion_and_one_job_per_card(self):
        inv, now = self.inv(), 1000
        self.assertEqual(inv["executors"]["pve1-gpu"]["slots"], 1)  # six cores, no override
        self.assertEqual(inv["executors"]["pve2-cpu"]["slots"], 2)  # explicit override
        for ex in inv["executors"].values():
            ex["slots"] = 2
        for host in inv["hosts"].values():
            host["mutual_exclude_heavy"] = False  # exclusivity is independent of slots and legacy flag
        live = {n: {"t": now} for n in NAMES.values()}
        def where(jobs):
            return compute.place({j["id"]: j for j in jobs}, inv, live, now)
        lights = [self.job(n, ram_gb=1) for n in range(1, 10)]
        got = where(lights)
        self.assertEqual([n for _, n, _ in got], ["pve2-cpu"] * 2 +
                         ["pve1-gpu", "pve2-gpu"] * 2 + ["pve1-cpu"] * 2)
        held = {**lights[0], "state": "placed", "executor": "pve2-gpu"}
        heavy = self.job(20, heavy=True)
        self.assertEqual(where([held, heavy])[0][1], "pve1-gpu")
        held = {**heavy, "state": "running", "executor": "pve2-cpu"}
        self.assertTrue(all(inv["executors"][n]["host"] != "pve2" for _, n, _ in where([held, *lights])))
        gpu_jobs = [self.job(n, gpu=True, vram_gb=0) for n in range(30, 34)]
        self.assertEqual(len(where(gpu_jobs)), 2)  # even zero VRAM jobs reserve their card
        inv["executors"]["pve1-gpu"]["gpus"] *= 2
        self.assertEqual({(n, i) for _, n, i in where(gpu_jobs)},
                         {("pve1-gpu", 0), ("pve1-gpu", 1), ("pve2-gpu", 0)})


class Cluster(unittest.TestCase):
    def cluster(self, names=("alice",), concurrent=False):
        """A hub with the four guests in its cluster.toml, and pve1-gpu's executor serving it."""
        t = BoardTeam(tmpdir(self), names=names)
        self.addCleanup(t.close)
        keys = {k: t.hub.issue("lab", name=n) for k, n in NAMES.items()}
        t.hub.ws.p("local", "cluster.toml").write_text(CLUSTER.format(**{k: v["agent"] for k, v in keys.items()}))
        if concurrent:
            path = t.hub.ws.p("local", "cluster.toml")
            path.write_text(path.read_text().replace('cpus = 6', 'cpus = 8'))
        t.hub.ws.write_json(t.hub.ws.p("cluster.json"), compute.published(t.hub.ws))    # as a hub does on start
        stop = threading.Event()
        self.addCleanup(stop.set)
        lines = []
        ex = executor.Executor(t.url, keys["gpu1"]["key"], tmpdir(self), wrap="sh -c {cmd}", out=lines.append)
        if concurrent:
            ex.wrap = None
            ex.tsp = shutil.which("tsp")
            ex.env["TS_SOCKET"] = str(ex.dir / "tsp.sock")
            print(f"Overlap executor uses: {ex.tsp or 'direct subprocesses'}", flush=True)
            if ex.tsp:
                import subprocess
                self.addCleanup(lambda: subprocess.run([ex.tsp, "-K"], env=ex.env, capture_output=True))
        worker = threading.Thread(target=ex.serve, kwargs={"stop": stop, "every": 0.2}, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 5)
        self.addCleanup(stop.set)
        return t, lines

    def test_two_light_jobs_overlap_and_status_shows_slots(self):
        from hamstercule import cli
        t, lines = self.cluster(concurrent=True)
        broker = t.hub.compute
        source = tmpdir(self)
        # The first job cannot finish until the second starts: a serial executor fails this check.
        rendezvous = tmpdir(self)
        (source / "overlap.py").write_text(
            "import os, pathlib, time\n"
            f"root = pathlib.Path({str(rendezvous)!r})\n"
            "(root / os.environ['HAM_JOB']).touch()\n"
            "end = time.monotonic() + 10\n"
            "while len(list(root.iterdir())) < 2 and time.monotonic() < end: time.sleep(.05)\n"
            "assert len(list(root.iterdir())) == 2, 'jobs did not overlap'\n"
            "print('overlap confirmed', flush=True)\n"
            "time.sleep(1)\n")
        blob = t.nodes["alice"].put_blob(compute.tar_files(source, ["overlap.py"]))
        jobs = [broker.submit("alice", {"cmd": "python3 overlap.py", "tar": blob, "ram_gb": 1}) for _ in range(2)]
        deadline = time.monotonic() + 15
        while len(list(rendezvous.iterdir())) < 2 and time.monotonic() < deadline:
            time.sleep(.05)
        self.assertEqual(len(list(rendezvous.iterdir())), 2, lines)
        status = broker.status()
        self.assertEqual((status["executors"]["pve1-gpu"]["slots"],
                          status["executors"]["pve1-gpu"]["slots_used"]), (2, 2))
        said = io.StringIO()
        def http(method, path):
            self.assertEqual(method, "GET")
            if path == "/v1/compute/status":
                return status
            self.assertTrue(path.startswith("/v1/compute/jobs/"), path)
            return broker.get(path.rsplit("/", 1)[1])
        with patch("hamstercule.node.find_node"), patch("hamstercule.node.Node") as node, contextlib.redirect_stdout(said):
            node.return_value.http.side_effect = http
            self.assertEqual(cli.cmd_compute(SimpleNamespace(C=None, action="status")), 0)
        self.assertIn("slots: 2/2 used", said.getvalue())
        for job in jobs:
            self.assertEqual(broker.wait(job["id"], 20)["exit"], 0, lines)
            self.assertIn(b"overlap confirmed", broker.log(job["id"]))
        self.assertEqual(broker.status()["executors"]["pve1-gpu"]["slots_used"], 0)

    def test_a_job_runs_on_an_executor_for_a_task_its_node_holds_and_its_files_come_back(self):
        t, lines = self.cluster()
        tid = t.post("train it")
        t.hub.cycle(now=t.clock)
        alice = t.nodes["alice"]
        (task,) = alice.next(1)["tasks"]
        wt = Path(task["worktree"])
        own = wt / ".hamstercule" / "board" / task["id"].split(".")[0] / "files"
        own.mkdir(parents=True, exist_ok=True)
        (own / "probe.txt").write_text("mine")                       # the task's own files go with the job
        (wt / "train.py").write_text("import os\nprint('epoch 1', os.environ['HAM_JOB'][:1])\n"
                                     f"print(open('.hamstercule/board/{task['id'].split('.')[0]}/files/probe.txt').read())\n"
                                     "open('model.txt', 'w').write('weights')\n"
                                     "os.makedirs('ckpt/sub'); open('ckpt/sub/best.pt', 'w').write('b')\n")
        said, dest = [], tmpdir(self) / "back"
        rc = alice.compute_run(task["id"], "python3 train.py", {"gpu": True, "vram_gb": 6, "outputs": [
            "model.txt", "ckpt", "nothing.txt"], "out": str(dest)}, out=said.append, poll=0.2)
        self.assertEqual(rc, 0, said)
        self.assertIn("epoch 1 J", "\n".join(said))                     # its output, as it ran
        self.assertIn("mine", "\n".join(said))
        self.assertTrue(any("on pve1-gpu" in s for s in said))
        self.assertTrue((dest / "model.txt").exists(), (said, lines, t.hub.compute.load()["jobs"]))
        self.assertEqual((dest / "model.txt").read_text(), "weights")
        self.assertEqual((dest / "ckpt" / "sub" / "best.pt").read_text(), "b")     # a folder: the files in it
        self.assertTrue(any("--output nothing.txt did not come back" in x for x in said), said)
        rc = alice.compute_run(task["id"], "exit 3", {}, out=said.append, poll=0.2)
        self.assertEqual(rc, 3)
        # only for a task it holds; and a job whose lease ends is stopped
        with self.assertRaisesRegex(HamError, "no lease"):
            alice.compute_run("T999.do", "true", {}, out=said.append)
        broker = t.hub.compute
        job = broker.submit("alice", {"cmd": "sleep 60", "tar": "0" * 64}, task=task["id"], lease="old")
        reply = broker.beat("pve2-cpu", {"running": []}, (), {task["id"]: "new"})
        self.assertEqual(broker.get(job["id"])["state"], "canceled")
        self.assertEqual(reply["start"], [])
        self.assertEqual(t.board()["items"][tid]["state"], "open")
        status = alice.http("GET", "/v1/compute/status")
        self.assertTrue(status["executors"]["pve1-gpu"]["online"])
        self.assertFalse(status["executors"]["pve2-gpu"]["online"])
        self.assertEqual(json.loads(json.dumps(status))["queued"], [])
        os.environ.pop("HAM_JOB", None)

    def test_checks_evaluations_gpu_tasks_and_mcp_agents_use_the_cluster(self):
        from hamstercule import board, gate, mcp
        t, _ = self.cluster(names=("alice", "bob"))
        ws, main = t.hub.ws, sh(t.ws.root, "rev-parse", "ham/main")
        ws.cfg["board"]["checks"]["gpu"] = {"cmd": "python3 check.py", "compute": "gpu", "vram_gb": 4, "timeout": 120}
        res = board.run_check(t.hub, "gpu", main)
        self.assertEqual((res["ok"], res["executor"]), (True, "pve1-gpu"), res)
        ws.cfg["board"]["checks"]["bad"] = {"cmd": "echo broken; exit 1", "compute": "gpu", "timeout": 60}
        res = board.run_check(t.hub, "bad", main)
        self.assertFalse(res["ok"])
        self.assertIn("broken", res["tail"])
        ws.cfg["eval"]["compute"] = "gpu"                            # the evaluator too, on the cluster
        got = t.hub.offload_eval("python3 -c \"print('score', 7)\"", "calc.py")
        self.assertEqual((got["exit"], gate.parse_score(got["log"], ws.cfg["eval"])), (0, 7.0))
        # a task that needs a GPU goes first to the node that has one
        team = t.hub.team()
        team["members"]["bob"]["hardware"] = {"cpus": 8, "gpus": [{"name": "RTX 5070", "vram_gb": 12, "arch": ""}]}
        t.hub.save_team(team)
        g = t.post("train the model", compute="gpu")
        t.hub.cycle(now=t.clock)
        t.nodes["bob"].next(0)                                       # bob is around
        self.assertEqual(t.nodes["alice"].next(1)["tasks"], [])
        (task,) = t.nodes["bob"].next(1)["tasks"]
        self.assertEqual(task["id"], f"{g}.do")
        said = Path(task["prompt_file"]).read_text()
        self.assertIn("compute run --gpu", said)
        self.assertIn("No run happens on this machine", said)         # every agent runs its code on the cluster
        self.assertNotIn("really minor", said)
        # an agent at work gets a second task only when no idle agent is around for it
        x = t.post("tidy calc.py")
        t.hub.cycle(now=t.clock)
        self.assertEqual([k["id"] for k in t.nodes["bob"].next(2)["tasks"]], [f"{g}.do"])
        self.assertEqual([k["id"] for k in t.nodes["alice"].next(1)["tasks"]], [f"{x}.do"])
        # an agent with no clone, over MCP: a job on the commit its task started from
        job = mcp.tool_compute_run(t.hub, "bob", task["id"], "cat calc.py | head -1", gpu=True)["job"]
        t.hub.compute.wait(job, 60)
        said = mcp.tool_compute_job(t.hub, "bob", job)
        self.assertEqual((said["state"], said["exit"]), ("done", 0))
        self.assertIn("def add", said["output"])
        # the setup: keys for executors that have none, known by the inventory and not by the run; then the doctor
        path = ws.p("local", "cluster.toml")
        path.write_text(path.read_text() + '\n[executors.extra]\nhost = "pve2"\ncpus = 4\n')
        made = compute.give_keys(ws, out=lambda *a: None)
        self.assertEqual([n for n, _ in made], ["extra"])
        self.assertEqual(t.hub.token_member(made[0][1]), ("extra", None))
        self.assertNotIn("extra", t.hub.team()["members"])
        self.assertEqual(compute.give_keys(ws, out=lambda *a: None), [])
        said = compute.doctor(ws, t.hub.compute)
        self.assertIn(("OK", "pve1-gpu: online"), [(lv, ln.split(",")[0]) for lv, ln in said
                                                   if ln.startswith("pve1-gpu:")])
        self.assertTrue([1 for lv, ln in said if lv == "FAIL" and ln.startswith("pve2-gpu: not heard from")])
        from hamstercule import httpd
        page = httpd.status_html(t.hub)
        self.assertIn("Compute cluster", page)
        self.assertIn("RTX 3080", page)


class SelfUpdate(unittest.TestCase):
    """The run that develops Hamstercule: what lands on ham/main reaches the hub's own clone and an executor's,
    and new code that does not import, or ends before it has served, leaves the old code running."""

    def test_landed_work_reaches_the_hub_and_an_executor_and_a_failed_start_goes_back(self):
        from hamstercule import selfupdate
        d, quiet = tmpdir(self), (lambda *_: None)
        proj, tool, ex = d / "proj", d / "tool", d / "ex"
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
        old = land("X = 1\n")
        sh(d, "clone", "-q", str(proj), str(tool))
        sh(d, "clone", "-q", str(proj), str(ex))
        events = []
        hub = SimpleNamespace(root=proj, cfg=lambda k: True, ws=SimpleNamespace(
            p=lambda *a: d.joinpath("ws", *a), event=lambda *a, **kw: events.append(a)))
        head = lambda c: sh(c, "rev-parse", "HEAD")

        follow = selfupdate.Follow(hub, tool, out=quiet)
        self.assertEqual((follow.why_off, follow.offer), ("", old))
        self.assertIsNone(follow.poll())                    # ham/main is what it runs
        bad = land("X = (\n")
        self.assertIsNone(follow.poll())                    # does not import: not taken, and said
        self.assertEqual(head(tool), old)
        self.assertEqual(follow.status()["failed"]["commit"], bad)
        self.assertIn("does not import", follow.status()["failed"]["why"])
        self.assertEqual(events, [("self_update_failed",)])

        good = land("X = 2\n")
        self.assertEqual(follow.poll(), good)
        with patch.object(selfupdate, "exec_again", side_effect=SystemExit("exec")):
            with self.assertRaises(SystemExit):
                selfupdate.switch(follow.path, good, tool)
            self.assertEqual(head(tool), good)
            selfupdate.boot(follow.path, tool, out=quiet)         # the new process starts...
            self.assertTrue(selfupdate.starting(follow.path))
            with self.assertRaises(SystemExit):                 # ...ends before it served, and is started again
                selfupdate.boot(follow.path, tool, out=quiet)
        self.assertEqual(head(tool), old)                       # back on the old code, and the page says why
        self.assertEqual(selfupdate.read(follow.path)["failed"]["commit"], good)

        third = land("X = 3\n")
        follow = selfupdate.Follow(hub, tool, out=quiet)        # the old process again
        self.assertEqual(follow.poll(), third)
        with patch.object(selfupdate, "exec_again", side_effect=SystemExit("exec")):
            with self.assertRaises(SystemExit):
                selfupdate.switch(follow.path, third, tool)
            selfupdate.boot(follow.path, tool, out=quiet)
            follow = selfupdate.Follow(hub, tool, out=quiet)    # the new process serves a cycle: it stays
            self.assertEqual(follow.served(None), "")
            self.assertFalse(selfupdate.starting(follow.path))
            self.assertEqual((head(tool), follow.offer, follow.status()["failed"]), (third, third, None))

            keep = selfupdate.Keep(d / "exwork", ex, out=quiet)  # an executor on the old code fetches the hub's
            self.assertTrue(keep.wants(third))
            with self.assertRaises(SystemExit):
                keep.take(third, follow.bundle)
        self.assertEqual(head(ex), third)

    def test_unmovable_names_every_uncommitted_path_whole(self):
        from hamstercule import selfupdate
        d = tmpdir(self)
        (d / "hamstercule").mkdir()
        for f in ("gitio.py", "hub.py"):
            (d / "hamstercule" / f).write_text("X = 1\n")
        sh(d, "init", "-q")
        sh(d, "add", "-A")
        sh(d, "commit", "-qm", "one")
        self.assertEqual(selfupdate.unmovable(d), "")
        (d / "hamstercule" / "gitio.py").write_text("X = 2\n")       # unstaged: the line starts " M"
        self.assertEqual(selfupdate.unmovable(d), f"{d} has uncommitted changes (hamstercule/gitio.py)")
        sh(d, "add", "hamstercule/gitio.py")                          # staged, then staged and changed again
        (d / "hamstercule" / "gitio.py").write_text("X = 3\n")
        (d / "hamstercule" / "hub.py").write_text("X = 2\n")
        self.assertEqual(selfupdate.unmovable(d),
                         f"{d} has uncommitted changes (hamstercule/gitio.py, hamstercule/hub.py)")


if __name__ == "__main__":
    unittest.main()
