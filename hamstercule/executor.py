"""`ham executor serve`: a machine that runs the compute jobs a hub places on it (compute.py).

Every BEAT seconds it tells the hub what it sees and which jobs it runs, and is told which to start and which to
stop. A job runs in a scratch directory of its own: the job's files (a tar the hub keeps as a blob), the run's
linked data from this machine's data directory, and the command in the sandbox this machine can give
(drive.confine, with the GPU devices for a GPU job), with no network unless the job asks for it. Its whole process
group is ended at its time limit or when the hub says stop. Its output streams to the hub as it comes; the files
it declared come back as blobs. The executor logs in with a key of its own
(`ham hub key <owner> --agent-name <guest>`), which the hub's cluster.toml names.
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

from . import compute, drive, gate
from .ws import HamError


class Executor:
    def __init__(self, hub, key, workdir=None, wrap=None, out=print, data=None):
        self.hub, self.key = hub.rstrip("/"), key
        self.dir = Path(workdir or Path.home() / ".cache" / "hamstercule" / "executor")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.wrap = wrap                # a [runner]-style line with {dir} {tmp} {cmd} {net} in place of ours: tests
        self.data = Path(data) if data else None
        self.out = out
        self.running, self.finished, self.mu = {}, [], threading.Lock()

    # ---- the hub -----------------------------------------------------------
    def http(self, method, path, body=None, raw=None, timeout=60):
        data = raw if raw is not None else json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.hub + path, method=method, data=data, headers={
            "Authorization": f"Bearer {self.key}",
            "Content-Type": "application/octet-stream" if raw is not None else "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                got = r.read()
                return got if path.startswith("/v1/blob/") else json.loads(got or b"{}")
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
                                                          "sandbox": "wrap" if self.wrap else drive.probe_sandbox().level})
        except HamError:
            with self.mu:                       # told again next time
                self.finished = done + self.finished
            raise

    def serve(self, stop=None, every=None) -> int:
        stop = stop or threading.Event()
        n = 0
        while not stop.is_set():
            try:
                reply = self.beat()
            except HamError as e:
                self.out(f"hub out of reach ({e}); trying again")
                stop.wait(every or compute.BEAT)
                continue
            for jid in reply.get("stop") or []:
                self.stop(jid)
            for job in reply.get("start") or []:
                with self.mu:
                    if job["id"] in self.running:
                        continue
                    self.running[job["id"]] = {"proc": None, "stopped": False}
                threading.Thread(target=self.run, args=(job,), daemon=True).start()
                n += 1
            stop.wait(every or reply.get("every") or compute.BEAT)
        for jid in list(self.running):
            self.stop(jid)
        return n

    def stop(self, jid):
        with self.mu:
            r = self.running.get(jid)
            if r:
                r["stopped"] = True
                if r["proc"] is not None:
                    with contextlib.suppress(OSError):
                        os.killpg(r["proc"].pid, signal.SIGKILL)

    # ---- one job -----------------------------------------------------------
    def line(self, job, wt, tmp) -> list | str:
        """The command line a job runs in: this machine's sandbox, writable only in its files and its scratch
        home, the GPU devices for a GPU job, and no network unless it asked for it."""
        if self.wrap:
            return gate.fill(self.wrap, dir=shlex.quote(str(wt)), tmp=shlex.quote(str(tmp)),
                             cmd=shlex.quote(job["cmd"]), hide="")
        probe = drive.probe_sandbox()
        if not probe.level:
            raise HamError(f"this executor runs jobs only in a sandbox: {probe.error}")
        return [*drive.confine(gpu=job["gpu"]), "--bind", str(tmp / "home"), str(tmp / "home"),
                "--bind", str(wt), str(wt), *([] if job.get("network") else ["--unshare-net"]),
                "--chdir", str(wt), "sh", "-c", job["cmd"]]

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
            env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(tmp / "home"), "LANG": "C.UTF-8",
                   "TMPDIR": str(tmp / "home"), "HAM_JOB": jid}
            with open(tmp / "log", "x+b") as log, open(tmp / "log", "rb") as tail:
                cmd = self.line(job, wt, tmp)
                p = subprocess.Popen(cmd, shell=isinstance(cmd, str), cwd=wt, env=env, stdout=log,
                                     stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
                with self.mu:
                    self.running[jid]["proc"] = p
                    stopped = self.running[jid]["stopped"]
                if stopped:
                    os.killpg(p.pid, signal.SIGKILL)
                end, sent = time.time() + job["timeout"], time.time()
                while p.poll() is None:
                    if time.time() > end:
                        with contextlib.suppress(OSError):
                            os.killpg(p.pid, signal.SIGKILL)
                        result["timed_out"] = True
                        break
                    time.sleep(0.2)
                    if time.time() - sent > 2:
                        self.send_log(jid, tail)
                        sent = time.time()
                p.wait()
                with contextlib.suppress(OSError):      # what it left running ends with it
                    os.killpg(p.pid, signal.SIGKILL)
                self.send_log(jid, tail)
                result["exit"] = None if result.get("timed_out") else p.returncode
            if self.running.get(jid, {}).get("stopped"):
                result["error"] = "stopped by the hub"
            outs = {}
            for rel in job.get("want") or []:
                f = wt / rel
                if f.is_file() and not f.is_symlink() and f.resolve().is_relative_to(wt.resolve()):
                    outs[rel] = self.http("POST", "/v1/blob", raw=f.read_bytes(), timeout=600)["sha256"]
            result["outputs"] = outs
        except Exception as e:                 # the hub hears why, whatever it was
            result["error"] = f"{type(e).__name__}: {e}"[:500]
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            with self.mu:
                self.running.pop(jid, None)
                self.finished.append(result)
            self.out(f"{jid} ended: exit {result.get('exit')}" + (f" ({result['error']})" if result.get("error") else ""))

    def send_log(self, jid, tail):
        data = tail.read(1 << 19)              # under the hub's limit for one request
        while data:
            with contextlib.suppress(HamError):
                self.http("POST", f"/v1/compute/jobs/{jid}/log", raw=data)
            data = tail.read(1 << 19)
