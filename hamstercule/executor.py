"""`ham executor serve`: a machine that runs the compute jobs a hub places on it (compute.py).

Every BEAT seconds it tells the hub what it sees and which jobs it runs, and is told which to start and which to
stop. A job runs in a scratch directory of its own: the job's files (a tar the hub keeps as a blob), the run's
linked data from this machine's data directory, and the command run there as it is. Where task-spooler (`tsp`) is
installed the command goes through this user's queue there, so the machine runs as many jobs at once as the hub
gives it slots and no more, and `tsp -l` on the machine lists them; a job's time limit counts from when it starts,
not from when it joins the queue. Its whole process group is ended at its time limit or when the hub says stop.
Its output streams to the hub as it comes; the files it declared come back as blobs. The executor logs in with a
key of its own (`ham cluster keys`), whose sha256 the hub's cluster.toml keeps.
"""
from __future__ import annotations

import contextlib
import json
import os
import shlex
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import compute, gate, selfupdate
from .ws import HamError

OUTPUT_FILES = 200        # files one --output folder brings back at most


class Executor:
    def __init__(self, hub, key, workdir=None, wrap=None, out=print, data=None):
        self.hub, self.key = hub.rstrip("/"), key
        self.dir = Path(workdir or Path.home() / ".cache" / "hamstercule" / "executor")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.wrap = wrap                # a line with {dir} {tmp} {cmd} to run a job with, in place of ours: tests
        self.tsp = None if wrap else shutil.which("tsp")       # Debian's name for task-spooler (`ts` is another tool)
        # One queue for this user on this machine, where `tsp -l` typed by hand finds it too. Said outright: tsp
        # would otherwise put its socket under TMPDIR, which is each job's own.
        self.env = {**os.environ, "TS_SOCKET": os.environ.get("TS_SOCKET") or f"/tmp/socket-ts.{os.getuid()}"}
        self.slots = None               # how many the queue runs at once, as the hub last said
        self.data = Path(data) if data else None
        self.out = out
        self.running, self.finished, self.mu = {}, [], threading.Lock()
        self.ended = threading.Event()  # a job ended: the hub is told at once, and so places the next one at once
        self.keep = selfupdate.Keep(self.dir, out=out)     # the code the hub runs, which this one follows
        self.draining, self.tried = False, 0.0  # on other code than the hub: no new job, then move to its code
        self.well = False

    # ---- the hub -----------------------------------------------------------
    def http(self, method, path, body=None, raw=None, timeout=60):
        data = raw if raw is not None else json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.hub + path, method=method, data=data, headers={
            "Authorization": f"Bearer {self.key}",
            "Content-Type": "application/octet-stream" if raw is not None else "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                got = r.read()
                return got if path.startswith(("/v1/blob/", "/v1/compute/code")) else json.loads(got or b"{}")
        except urllib.error.HTTPError as e:
            with e:
                raise HamError(f"the hub answered {e.code}: {e.read().decode(errors='replace')[:300]}")
        except (urllib.error.URLError, OSError) as e:
            raise HamError(f"cannot reach the hub at {self.hub}: {getattr(e, 'reason', e)}")

    def beat(self) -> dict:
        with self.mu:
            done, self.finished = self.finished, []
            running = list(self.running)
        try:
            return self.http("POST", "/v1/compute/beat", {**compute.here(), "running": running, "finished": done,
                                                            "code": self.keep.report(), "draining": self.draining})
        except HamError:
            with self.mu:                       # told again next time
                self.finished = done + self.finished
            raise

    def serve(self, stop=None, every=None) -> int:
        stop = stop or threading.Event()
        n, down = 0, None
        while not stop.is_set():
            try:
                reply = self.beat()
            except HamError as e:           # no run is served there just now, or the network: said once, then
                if str(e) != down:          # tried again quietly until it answers
                    down = str(e)
                    self.out(f"hub out of reach ({e}); trying again every {every or compute.BEAT}s")
                stop.wait(every or compute.BEAT)
                continue
            if down:
                down = None
                self.out("the hub answers again")
            if self.tsp and reply.get("slots") and reply["slots"] != self.slots:
                self.slots = int(reply["slots"])
                subprocess.run([self.tsp, "-S", str(self.slots)], capture_output=True, timeout=30, env=self.env)
            for jid in reply.get("stop") or []:
                self.stop(jid)
            for job in reply.get("start") or []:
                with self.mu:
                    if job["id"] in self.running:
                        continue
                    self.running[job["id"]] = {"proc": None, "stopped": False}
                threading.Thread(target=self.run, args=(job,), daemon=True).start()
                n += 1
            if not self.well:               # restarted onto new code: it has served
                self.well = True
                selfupdate.healthy(self.keep.path, self.keep.d)
            self.follow((reply.get("code") or {}).get("commit") if isinstance(reply.get("code"), dict) else None)
            wait = every or reply.get("every") or compute.BEAT
            for _ in range(int(wait / 0.1)):    # until the next beat is due, a job ends, or we are told to stop
                if stop.is_set() or self.ended.is_set():
                    break
                time.sleep(0.1)
            self.ended.clear()
        for jid in list(self.running):
            self.stop(jid)
        return n

    def follow(self, want):
        """The hub runs the commit `want`: while this executor runs other code it takes no new job (its beats say
        `draining`), and once its last job has ended it moves to that commit and restarts (selfupdate.py). A try
        that could not fetch is made again a minute later at most."""
        self.draining = self.keep.wants(want)
        with self.mu:
            idle = not self.running
        if not (self.draining and idle) or time.time() - self.tried < 60:
            return
        self.tried = time.time()
        why = self.keep.take(want, lambda: self.http("POST", "/v1/compute/code", {}, timeout=600))
        self.draining = self.keep.wants(want)      # not taken: back to work unless it is worth another try
        if why and self.draining:
            self.out(f"could not move to the hub's code {want[:10]} yet: {why}")

    def stop(self, jid):
        with self.mu:
            r = self.running.get(jid)
            if r:
                r["stopped"] = True
                if r["proc"] is not None:
                    self.kill(r["proc"], r.get("kids") or ())

    @staticmethod
    def kids(p) -> list:
        """The processes a job's own process started. tsp gives the command a session of its own, so ending the
        job's process group alone would leave the command running."""
        try:
            return [int(x) for x in Path(f"/proc/{p.pid}/task/{p.pid}/children").read_text().split()]
        except (OSError, ValueError):
            got = subprocess.run(["pgrep", "-P", str(p.pid)], capture_output=True, text=True).stdout.split()
            return [int(x) for x in got if x.isdigit()]

    def kill(self, p, kids=()):
        """End everything of one job: its process group, and the groups of what it started (see `kids`)."""
        for pid in {*kids, *self.kids(p), p.pid}:
            with contextlib.suppress(OSError):
                os.killpg(pid, signal.SIGKILL)

    # ---- one job -----------------------------------------------------------
    def line(self, job, wt, tmp) -> list | str:
        """The command line a job runs: its command in its files' folder, through the machine's task-spooler queue
        where there is one (`-f`: we wait for it; `-n`: its output comes to us, not to a file of tsp's). The first
        thing it does is leave `started`, which is when its time starts to count."""
        if self.wrap:
            return gate.fill(self.wrap, dir=shlex.quote(str(wt)), tmp=shlex.quote(str(tmp)),
                             cmd=shlex.quote(job["cmd"]))
        sh = ["sh", "-c", f": > {shlex.quote(str(tmp / 'started'))}\n{job['cmd']}"]
        return [self.tsp, "-n", "-f", "-L", job["id"], *sh] if self.tsp else sh

    def run(self, job):
        jid, result = job["id"], {"id": job["id"], "exit": None}
        tmp = Path(tempfile.mkdtemp(prefix=f"ham-job-{jid}-", dir=self.dir))
        wt = tmp / "files"
        try:
            wt.mkdir()
            (tmp / "home").mkdir()
            compute.untar(self.http("GET", f"/v1/blob/{job['tar']}", timeout=600), wt)
            data = self.data or (Path(job["data"]) if job.get("data") else None)
            for name in job.get("links") or []:         # the run's data, as this machine keeps it
                src = (data / name) if data else None
                if src and src.exists() and not os.path.lexists(wt / name):
                    (wt / name).parent.mkdir(parents=True, exist_ok=True)
                    (wt / name).symlink_to(src)
            env = {**self.env, "TMPDIR": str(tmp / "home"), "HAM_JOB": jid}
            with open(tmp / "log", "x+b") as log, open(tmp / "log", "rb") as tail:
                cmd = self.line(job, wt, tmp)
                p = subprocess.Popen(cmd, shell=isinstance(cmd, str), cwd=wt, env=env, stdout=log,
                                     stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
                with self.mu:
                    self.running[jid]["proc"] = p
                    stopped = self.running[jid]["stopped"]
                if stopped:
                    self.kill(p)
                end, sent, kids = None, time.time(), ()
                while p.poll() is None:
                    if end is None and (self.wrap or (tmp / "started").exists()):     # out of the queue: it runs
                        end, kids = time.time() + job["timeout"], self.kids(p)
                        with self.mu:
                            self.running[jid]["kids"] = kids
                    if end and time.time() > end:
                        self.kill(p, kids)
                        result["timed_out"] = True
                        break
                    time.sleep(0.2)
                    if time.time() - sent > 2:
                        self.send_log(jid, tail)
                        sent = time.time()
                p.wait()
                self.kill(p, kids)                      # what it left running ends with it
                self.send_log(jid, tail)
                result["exit"] = None if result.get("timed_out") else p.returncode
            if self.running.get(jid, {}).get("stopped"):
                result["error"] = "stopped by the hub"
            outs = {}
            for rel in job.get("want") or []:      # a file, or a folder: the files in it (a checkpoints/ folder)
                f = wt / rel
                files = sorted(x for x in f.rglob("*") if x.is_file()) if f.is_dir() and not f.is_symlink() else [f]
                for g in files[:OUTPUT_FILES]:
                    if g.is_file() and not g.is_symlink() and g.resolve().is_relative_to(wt.resolve()):
                        outs[g.relative_to(wt).as_posix()] = self.http("POST", "/v1/blob", raw=g.read_bytes(),
                                                                       timeout=600)["sha256"]
            result["outputs"] = outs
        except Exception as e:                 # the hub hears why, whatever it was
            result["error"] = f"{type(e).__name__}: {e}"[:500]
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            with self.mu:
                self.running.pop(jid, None)
                self.finished.append(result)
            self.ended.set()
            self.out(f"{jid} ended: exit {result.get('exit')}" + (f" ({result['error']})" if result.get("error") else ""))

    def send_log(self, jid, tail):
        data = tail.read(1 << 19)              # under the hub's limit for one request
        while data:
            with contextlib.suppress(HamError):
                self.http("POST", f"/v1/compute/jobs/{jid}/log", raw=data)
            data = tail.read(1 << 19)
