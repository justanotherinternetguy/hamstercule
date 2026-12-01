"""End to end on a cluster guest: a hub (the tests' BoardTeam) and the real Executor with a real Podman (argv[1]),
through its own task-spooler queue. A project with a Dockerfile: its jobs run in the image built here, a second
job with the same inputs reuses it, a change to a copied file builds anew, a stopped job leaves no container, and
`ham compute status` prints the images. Run: python3 e2e.py <podman>"""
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
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[5]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
os.environ.pop("HAM_ROOT", None)

from hamstercule import cli, compute, executor  # noqa: E402
from hamstercule.ws import HamError  # noqa: E402
from test_board import BoardTeam  # noqa: E402
from test_compute_cluster import CLUSTER, NAMES  # noqa: E402

podman = sys.argv[1]
d = Path(tempfile.mkdtemp())
(d / "team").mkdir()
t = BoardTeam(d / "team", names=("alice",))
keys = {k: t.hub.issue("lab", name=n) for k, n in NAMES.items()}
t.hub.ws.p("local", "cluster.toml").write_text(CLUSTER.format(**{k: v["agent"] for k, v in keys.items()}))
broker, alice = t.hub.compute, t.nodes["alice"]

src = d / "project"
src.mkdir()
(src / "Dockerfile").write_text("FROM docker.io/library/busybox\nCOPY greeting.txt /etc/greeting.txt\n")
(src / "greeting.txt").write_text("hello from the image\n")
(src / "notes.txt").write_text("not copied by the Dockerfile\n")


def blob():
    return alice.put_blob(compute.tar_files(src, ["Dockerfile", "greeting.txt", "notes.txt"]))


CMD = "cat /etc/greeting.txt; echo job=$HAM_JOB; echo uid=$(id -u); grep -c . notes.txt; echo out > result.txt"
check = lambda ok, what: print(("PASS " if ok else "FAIL ") + what, flush=True) or ok
oks = []

try:                                    # no executor has a runtime yet: refused, with why
    broker.submit("alice", {"cmd": CMD, "tar": blob(), "ram_gb": 1})
    oks.append(check(False, "refused before any executor has a runtime"))
except HamError as e:
    oks.append(check("no executor of the cluster has a container runtime" in str(e), f"refused: {e}"))

lines = []
ex = executor.Executor(t.url, keys["gpu1"]["key"], d / "ex", runtime=podman, out=lines.append)
ex.env["TS_SOCKET"] = str(d / "tsp.sock")      # a queue of its own, not the guest's that runs this test
print(f"executor: runtime {ex.runtime} ({ex.version}), tsp {ex.tsp}", flush=True)
stop = threading.Event()
threading.Thread(target=ex.serve, kwargs={"stop": stop, "every": 0.2}, daemon=True).start()
end = time.time() + 30
while not broker.load()["executors"].get("pve1-gpu", {}).get("runtime") and time.time() < end:
    time.sleep(0.2)


def run(cmd=CMD, outputs=("result.txt",), wait=600):
    job = broker.submit("alice", {"cmd": cmd, "tar": blob(), "ram_gb": 1, "outputs": list(outputs)})
    got = broker.wait(job["id"], wait)
    log = broker.log(job["id"]).decode(errors="replace")
    print(f"--- {job['id']} container={job['container']} -> state={got['state']} exit={got.get('exit')} "
          f"executor={got.get('executor')} error={got.get('error')!r}\n    image={json.dumps(got.get('image'))}\n"
          + "\n".join("    | " + x for x in log.splitlines()[-12:]), flush=True)
    return got, log


first, log1 = run()
oks.append(check(first["exit"] == 0 and "hello from the image" in log1, "first job ran in the image, exit 0"))
oks.append(check("[ham] building ham-env:" in log1, "first job built the image here"))
oks.append(check(str((first.get("image") or {}).get("digest", "")).startswith("sha256:"),
                 "its result carries the image digest"))
oks.append(check("result.txt" in (first.get("outputs") or {}), "its output file came back"))
oks.append(check("uid=0" in log1, "inside the container as its root (ham, rootless)"))

(src / "notes.txt").write_text("changed, still not copied\nsecond line\n")
second, log2 = run()
oks.append(check(second["exit"] == 0 and "[ham] building" not in log2
                 and second["image"]["digest"] == first["image"]["digest"],
                 "same inputs: no build, same digest"))
oks.append(check("\n2\n" in log2, "the job sees its own files (notes.txt with two lines)"))

(src / "greeting.txt").write_text("a new greeting\n")
third, log3 = run()
oks.append(check(third["exit"] == 0 and "[ham] building" in log3 and "a new greeting" in log3
                 and third["image"]["digest"] != first["image"]["digest"], "a copied file changed: built anew"))

job = broker.submit("alice", {"cmd": "echo sleeping; sleep 300", "tar": blob(), "ram_gb": 1})
end = time.time() + 120
while b"sleeping" not in broker.log(job["id"]) and time.time() < end:
    time.sleep(0.5)
ps = subprocess.run([podman, "ps", "--format", "{{.Names}}"], capture_output=True, text=True, env=ex.env).stdout
oks.append(check(f"ham-{job['id']}" in ps, f"a running job is a container named ham-<job> ({ps.split()})"))
broker.cancel(job["id"], "alice")
end = time.time() + 60
while time.time() < end:
    ps = subprocess.run([podman, "ps", "-a", "--format", "{{.Names}}"], capture_output=True, text=True,
                        env=ex.env).stdout
    if f"ham-{job['id']}" not in ps and not ex.running:
        break
    time.sleep(0.5)
oks.append(check(f"ham-{job['id']}" not in ps, f"a stopped job leaves no container ({ps.split()})"))
if f"ham-{job['id']}" in ps:            # why: its state, its processes, and rm by hand
    pr = lambda *a: print(subprocess.run([podman, *a], capture_output=True, text=True, env=ex.env).stdout.strip()
                          + subprocess.run([podman, *a], capture_output=True, text=True, env=ex.env).stderr.strip()[-400:],
                          flush=True)
    pr("ps", "-a", "--format", "{{.Names}} {{.Status}} pid={{.Pid}}")
    pr("inspect", "--format", "{{.State.Status}} pid={{.State.Pid}} conmon={{.State.ConmonPid}}", f"ham-{job['id']}")
    print(subprocess.run(["ps", "-eo", "pid,ppid,pgid,sid,stat,args"], capture_output=True, text=True).stdout[-3000:])
    pr("rm", "-f", "-t", "0", f"ham-{job['id']}")
    pr("ps", "-a", "--format", "{{.Names}} {{.Status}}")

time.sleep(1.5)                          # a beat after the last job: the images listed anew
status = broker.status()
seen = status["executors"]["pve1-gpu"]["seen"]
print("beat images:", json.dumps(seen.get("images"), indent=1), flush=True)
oks.append(check(len(seen.get("images") or []) == 2, "the beat lists the two images built here"))
said = io.StringIO()
with patch("hamstercule.node.find_node"), patch("hamstercule.node.Node") as node, contextlib.redirect_stdout(said):
    node.return_value.http.return_value = json.loads(json.dumps(status))
    cli.cmd_compute(SimpleNamespace(C=None, action="status"))
print(said.getvalue(), flush=True)
oks.append(check("images (podman version" in said.getvalue() and "ham-env:" in said.getvalue(),
                 "ham compute status prints them"))

stop.set()
subprocess.run(["tsp", "-K"], env=ex.env, capture_output=True)
subprocess.run([podman, "rmi", "-af"], env=ex.env, capture_output=True)
t.close()
shutil.rmtree(d, ignore_errors=True)
print("\n".join(lines[-8:]))
print(f"{sum(oks)}/{len(oks)} passed")
sys.exit(0 if all(oks) else 1)
