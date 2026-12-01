#!/usr/bin/env python3
"""T121: loop 3 node-fixes, end-to-end multi-process test of all four fixes on one cluster machine.

Extends T091/files/rolling.py with:
  part 2a  (Fix 1) 20 s sleep on C1 tasks, 120 s sleep on first C2 task (T003) so the mover holds Active while the
           sibling becomes idle with HEAD=C2; measure sibling restart latency, moved_head, and Active-wait lines.
  part 3   (Fixes 3 & 4, a/b on C2) count node_stale events before/after hub `ham status` x2 and `ham status --json`;
           verify legacy & dirty status text/JSON; post 2 tasks with a, b, dirty and legacy idle; stop a/b and post 2.
  part c   (Fix 1 canary hazard, a/b idle on C2) land C3' sleeping 5 s then raising RuntimeError at top of Node.serve
           (before self.ask()/reached(), guarded by `if self.keep is not None:`); verify non-mover waits, never runs
           C3', copies failed=C3', stays alive, and both finish 2 tasks.
  part 2b  (Fix 2, a/b idle on C2) land C3 (immediate raise in Node.serve); count `moving to <C3[:10]>` across
           a.log + b.log, inspect `<git-common>/ham-selfupdate-commits.json`, and verify both finish 2 tasks.

Writes everything to t121_out/ under the current directory, and t121_out.tar.gz of it.
"""
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

JOB = Path.cwd()
FILES = JOB / ".hamstercule" / "board" / "T121" / "files"
OUT = JOB / "t121_out"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir()
T = Path(tempfile.mkdtemp(prefix="t121-"))
SLEEP = 20
LONG_SLEEP = 120
START = time.time()
RES = {"t_start": START, "machine": socket.gethostname()}
LOGF = open(OUT / "driver.log", "w")


def say(*a):
    line = f"{time.time() - START:8.1f}s " + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOGF.write(line + "\n")
    LOGF.flush()


ENV = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONSAFEPATH", "PYTHONHOME", "HAM_HARNESS",
                                                        "HAM_SELF_UPDATE", "HAM_PASSWORD", "HAM_KEY")}
ENV.update(HOME=str(T / "home"), HAM_NO_ASK="1", GIT_TERMINAL_PROMPT="0")
(T / "home").mkdir()
(T / "home" / ".gitconfig").write_text("[user]\n\tname = t121\n\temail = t121@example.invalid\n"
                                        "[init]\n\tdefaultBranch = main\n[advice]\n\tdetachedHead = false\n")


def run(cmd, cwd, check=True, env=None, timeout=300):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env or ENV, timeout=timeout,
                       stdin=subprocess.DEVNULL)
    if check and p.returncode:
        raise RuntimeError(f"{cmd} in {cwd} exit {p.returncode}\n{p.stdout[-3000:]}\n{p.stderr[-3000:]}")
    return (p.stdout + p.stderr).strip()


def run_split(cmd, cwd, check=True, env=None, timeout=300):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env or ENV, timeout=timeout,
                       stdin=subprocess.DEVNULL)
    if check and p.returncode:
        raise RuntimeError(f"{cmd} in {cwd} exit {p.returncode}\n{p.stdout[-3000:]}\n{p.stderr[-3000:]}")
    return p.returncode, p.stdout, p.stderr


def git(cwd, *a, check=True):
    return run(["git", *a], cwd, check=check)


def rev(cwd, ref="HEAD"):
    return git(cwd, "rev-parse", ref, check=False).splitlines()[-1].strip()


# ---- the repositories ---------------------------------------------------------------------------------------
SRC, P, H, HERE = T / "src", T / "proj", T / "hubcode", T / "nodecode"
SRC.mkdir()
git(SRC, "init", "-q")
with tarfile.open(FILES / "in" / "legacy.tar.gz") as tf:
    tf.extractall(SRC)
git(SRC, "add", "-A")
git(SRC, "commit", "-qm", "C0: the tree of 9e96d04 (T045), from before nodes reported their code")
C0 = rev(SRC)
for x in SRC.iterdir():
    if x.name != ".git":
        shutil.rmtree(x) if x.is_dir() else x.unlink()
with tarfile.open(FILES / "in" / "c1.tar.gz") as tf:
    tf.extractall(SRC)
git(SRC, "add", "-A")
git(SRC, "commit", "-qm", "C1: the tree of HEAD (T108, loop 3 node-fixes)")
C1 = rev(SRC)
RES["C0"], RES["C1"] = C0, C1
for d in (P, H, HERE):
    git(T, "clone", "-q", str(SRC), str(d))
HERE_COMMON = (HERE / git(HERE, "rev-parse", "--git-common-dir")).resolve()
COMMITS_FILE = HERE_COMMON / "ham-selfupdate-commits.json"
say("C0", C0[:10], "C1", C1[:10], "HERE_COMMON", HERE_COMMON)

HAM_H, HAM_N = str(H / "bin" / "ham"), str(HERE / "bin" / "ham")
FAKE = JOB / "tests" / "fake_agent.py"
AGENTLOG = T / "agents.jsonl"
SLEEPS_FILE = T / "sleeps.json"
SLEEPS_FILE.write_text(json.dumps({"T003": LONG_SLEEP}))

(T / "slow_agent.py").write_text(f'''import json, os, re, runpy, sys, time
from pathlib import Path
LOG, FAKE, DEFAULT_SLEEP, SLEEPS_FILE = {str(AGENTLOG)!r}, {str(FAKE)!r}, {SLEEP}, {str(SLEEPS_FILE)!r}
def put(**k):
    with open(LOG, "a") as f:
        f.write(json.dumps(k) + "\\n")
prompt = sys.argv[sys.argv.index("-p") + 1]
m = re.search(r"Read (/[^\\n]+?\\.md) and follow", prompt) or re.search(r"also in `([^`]+?\\.md)`", prompt)
md = m.group(1) if m else None
tm = re.search(r"\\b(T\\d{{3,}})\\b", md or "")
tid = tm.group(1) if tm else None
try:
    sleeps = json.loads(Path(SLEEPS_FILE).read_text())
except Exception:
    sleeps = {{}}
dur = sleeps.get(tid, DEFAULT_SLEEP)
put(ev="start", pid=os.getpid(), md=md, task=tid, sleep=dur, t=time.time())
time.sleep(dur)
code = 0
try:
    sys.argv = [FAKE] + sys.argv[1:]
    runpy.run_path(FAKE, run_name="__main__")
except SystemExit as e:
    code = e.code or 0
put(ev="end", pid=os.getpid(), md=md, task=tid, sleep=dur, t=time.time(), code=code)
sys.exit(code)
''')
AGENT_CMD = f"{sys.executable} {T / 'slow_agent.py'} -p {{prompt}}"

# ---- the run --------------------------------------------------------------------------------------------------
say(run([HAM_H, "-C", str(P), "init", "--mode", "none", "--name", "scratch"], P))
cfg = (P / ".hamstercule" / "config.toml").read_text()
cfg = cfg.replace("[team]\n", "[team]\nallow_unverified = true\n", 1)
(P / ".hamstercule" / "config.toml").write_text(cfg)
(P / ".hamstercule" / "problem.md").write_text("# scratch\n\nA scratch run of Hamstercule for T121: research tasks "
                                               "answered by a scripted agent.\n")
with open(P / ".git" / "info" / "exclude", "a") as f:
    f.write("\n.hamstercule/\n")
say(run([HAM_H, "-C", str(P), "freeze"], P))
say(run([HAM_H, "-C", str(P), "hub", "init", "--no-mirror"], P))
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    PORT = s.getsockname()[1]
URL = f"http://127.0.0.1:{PORT}"
pw_out = run([HAM_H, "-C", str(P), "hub", "password", "--url", URL], P)
PASSWORD = next(ln.split()[-1] for ln in pw_out.splitlines() if ln.startswith("the run's password:"))
RES["ham_main_at_init"] = rev(P, "refs/heads/ham/main")
say("ham/main after hub init", RES["ham_main_at_init"][:10])

# ---- processes, their output with a time on every line --------------------------------------------------------
PROCS, LINES = {}, {}


def start(key, cmd, cwd):
    f = open(OUT / f"{key}.log", "a")
    p = subprocess.Popen(cmd, cwd=cwd, env=ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         bufsize=1, stdin=subprocess.DEVNULL, start_new_session=True)
    LINES.setdefault(key, [])

    def read():
        for line in p.stdout:
            t = time.time()
            LINES[key].append((t, line.rstrip("\n")))
            f.write(f"{t:.2f} {line}")
            f.flush()
    threading.Thread(target=read, daemon=True).start()
    PROCS[key] = p
    return p


def stop(key, wait=60):
    p = PROCS.get(key)
    if p is None or p.poll() is not None:
        return None if p is None else p.returncode
    os.killpg(p.pid, signal.SIGTERM)
    try:
        p.wait(wait)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
    return p.returncode


def wait(pred, timeout, step=0.5, what=""):
    end = time.time() + timeout
    while time.time() < end:
        got = pred()
        if got:
            return got
        time.sleep(step)
    say("TIMEOUT waiting for", what)
    return None


def said(key, pattern, since=0.0):
    rx = re.compile(pattern)
    return [(t, ln) for t, ln in list(LINES.get(key, [])) if t >= since and rx.search(ln)]


start("hub", [HAM_H, "hub", "serve", "--port", str(PORT), "--every", "1"], P)
wait(lambda: said("hub", re.escape(URL)), 60, what="hub up")
say("hub up at", URL, said("hub", "running Hamstercule"))

NODES = {}      # key -> {"dir", "name", "code", "token"}


def join(key, code, owner):
    d = T / key
    env = {**ENV, "HAM_PASSWORD": PASSWORD}
    out = run([str(Path(code) / "bin" / "ham"), "join", URL, "--dir", str(d), "--name", key, "--owner", owner,
               "--no-setup", "--no-background", "--agent-cmd", AGENT_CMD], T, env=env)
    (OUT / f"join-{key}.txt").write_text(out)
    who = json.loads((d / ".ham-node" / "node.json").read_text())
    NODES[key] = {"dir": d, "name": who["name"], "code": Path(code), "token": who.get("token")}
    say("joined", key, "as", who["name"])


def agent(key):
    n = NODES[key]
    since = time.time()
    start(key, [str(n["code"] / "bin" / "ham"), "agent", "--parallel", "1"], n["dir"])
    wait(lambda: said(key, "standing by for work", since), 60, what=f"{key} standing by")


join("a", HERE, "owner-a")
join("b", HERE, "owner-b")
TOKEN = NODES["a"]["token"]
NAME = {k: v["name"] for k, v in NODES.items()}


def http(path):
    req = urllib.request.Request(URL + path, headers={"Authorization": f"Bearer {TOKEN}"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.read()


def read_commits():
    try:
        return json.loads(COMMITS_FILE.read_text())
    except (OSError, ValueError):
        return {}


SAMPLES, POLL = [], threading.Event()


def poll():
    with open(OUT / "status_samples.jsonl", "w") as f:
        while not POLL.is_set():
            t = time.time()
            row = {"t": round(t, 2), "here": rev(HERE)[:10], "hubcode": rev(H)[:10],
                   "ham_main": rev(P, "refs/heads/ham/main")[:10],
                   "commits": {k[:10]: v.get("state") for k, v in read_commits().items() if isinstance(v, dict)}}
            try:
                s = json.loads(http("/v1/status"))
                row["offer"] = ((s.get("code") or {}).get("commit") or "")[:10] or None
                row["members"] = {k: {"commit": (m.get("code") or {}).get("commit"),
                                      "failed": ((m.get("code") or {}).get("failed") or {}).get("commit"),
                                      "draining": (m.get("code") or {}).get("draining"),
                                      "stale": (m.get("code") or {}).get("stale"),
                                      "stale_why": (m.get("code") or {}).get("stale_why"),
                                      "dirty": (m.get("code") or {}).get("dirty"),
                                      "unmovable": (m.get("code") or {}).get("unmovable"),
                                      "seen_min": m.get("last_seen_minutes")}
                                  for k, m in (s.get("members") or {}).items()}
                row["tasks"] = {x.get("id"): x.get("state") for x in s.get("board") or [] if isinstance(x, dict)}
            except Exception as e:      # the hub restarting
                row["error"] = f"{type(e).__name__}: {e}"[:120]
            SAMPLES.append(row)
            f.write(json.dumps(row) + "\n")
            f.flush()
            POLL.wait(0.5)


threading.Thread(target=poll, daemon=True).start()


def member(key):
    for row in reversed(SAMPLES):
        if "members" in row and NAME[key] in row["members"]:
            return row["members"][NAME[key]]
    return {}


def events():
    f = P / ".hamstercule" / "events.jsonl"
    return [json.loads(ln) for ln in f.read_text().splitlines() if ln.strip()] if f.exists() else []


def agents_log():
    return [json.loads(ln) for ln in AGENTLOG.read_text().splitlines()] if AGENTLOG.exists() else []


def running_agents():
    log = agents_log()
    ended = {x["pid"] for x in log if x["ev"] == "end"}
    return [x for x in log if x["ev"] == "start" and x["pid"] not in ended]


TOPICS = iter(["hash tables", "red-black trees", "bloom filters", "skip lists", "tries", "B-trees", "heaps",
               "union-find", "ropes", "quadtrees", "suffix arrays", "Fenwick trees", "treaps", "splay trees",
               "cuckoo hashing", "van Emde Boas trees", "interval trees", "k-d trees", "radix sort", "timsort",
               "consistent hashing", "merkle trees", "LSM trees", "count-min sketches", "HyperLogLog"])


def post(title, n=1):
    ids = []
    for i in range(n):
        topic = next(TOPICS)
        out = run([HAM_H, "-C", str(P), "task", "add", "--kind", "research", "--title", f"{title} {i + 1}: {topic}",
                   "--body", f"Write one paragraph on {topic}: where {topic} beat the alternatives, with one "
                             f"source. (T121 scratch run, scripted agent, item {title} {i + 1})"], P)
        say("task add:", out[-200:])
        m = re.search(r"\bT\d{3,}\b", out)
        ids.append(m.group(0) if m else out[-200:])
    say("posted", ids)
    return ids


def state_of(tid):
    for row in reversed(SAMPLES):
        if "tasks" in row and tid in row["tasks"]:
            return row["tasks"][tid]
    return None


def settled(ids):
    return all(state_of(i) in ("completed", "failed", "canceled") for i in ids)


def code_at(key, t):
    got = None
    for tt, ln in LINES.get(key, []):
        if tt > t:
            break
        m = re.search(r"\(code ([0-9a-f]{10}|not a git clone)", ln)
        if m:
            got = m.group(1)
    return got


def land(msg, edit):
    L = T / "lander"
    if not L.exists():
        git(T, "clone", "-q", str(P), str(L))
    git(L, "fetch", "-q", str(P), "+refs/heads/ham/main:refs/remotes/p/main")
    git(L, "checkout", "-q", "--detach", "refs/remotes/p/main")
    old = rev(L)
    edit(L)
    git(L, "commit", "-qam", msg)
    new = rev(L)
    git(L, "push", "-q", str(P), f"{new}:refs/ham/t121-incoming")
    t = time.time()
    git(P, "update-ref", "refs/heads/ham/main", new, old)
    say("landed", new[:10], "on ham/main over", old[:10], ":", msg)
    return new, t


def markers():
    return {k: json.loads((NODES[k]["dir"] / ".ham-node" / "host" / "selfupdate.json").read_text())
            if (NODES[k]["dir"] / ".ham-node" / "host" / "selfupdate.json").exists() else None for k in NODES}


BAD_LINES = r"handed back|failed on this node|no longer this node's|could not be handed in|loop failed|Traceback"
BAD_EVENTS = ("lease_released", "lease_expired", "task_failed")


def trouble(t0, t1, keys):
    ev = [e for e in events() if t0 - 1 <= e["t"] <= t1 + 1 and e["event"] in BAD_EVENTS]
    lines = {k: [ln for _, ln in said(k, BAD_LINES, t0)] for k in keys}
    starts = {(x["pid"], x["md"]) for x in agents_log() if x["ev"] == "start" and x["t"] >= t0 - SLEEP - 5}
    ends = {(x["pid"], x["md"]) for x in agents_log() if x["ev"] == "end"}
    return {"events": ev, "node_lines": {k: v for k, v in lines.items() if v},
            "agents_started_not_ended": sorted(m for _, m in starts - ends)}


def first_report(key, commit, since=0.0):
    return next((r["t"] for r in SAMPLES if r["t"] >= since
                 and r.get("members", {}).get(NAME[key], {}).get("commit") == commit), None)


def first_failed_report(key, commit, failed_sha, since=0.0):
    return next((r["t"] for r in SAMPLES if r["t"] >= since
                 and r.get("members", {}).get(NAME[key], {}).get("commit") == commit
                 and r.get("members", {}).get(NAME[key], {}).get("failed") == failed_sha), None)


try:
    # ==== Part 2a (Fix 1): C1 -> C2 while tasks run; T003 sleeps 120 s so mover holds Active ====
    agent("a")
    agent("b")
    say("a:", said("a", r"\(code ")[-1:], "b:", said("b", r"\(code ")[-1:])
    wait(lambda: member("a").get("commit") == C1 and member("b").get("commit") == C1, 60, what="both report C1")
    ids = post("C2 phase task", 4)
    SLEEPS_FILE.write_text(json.dumps({ids[2]: LONG_SLEEP}))
    wait(lambda: len([x for x in agents_log() if x["ev"] == "start"]) >= 2, 120, what="both C1 tasks started")
    time.sleep(5)                                          # ~15 s left on C1 tasks
    running = running_agents()
    C2, t_land2 = land("T121 C2: a comment-only change", lambda L: open(L / "hamstercule" / "gitio.py", "a").write(
        "\n# T121 C2: a comment-only change\n"))
    remaining = max([x["t"] + x["sleep"] - t_land2 for x in running] or [0.0])
    RES["C2"] = C2
    say("running at landing:", len(running), "remaining s:", round(remaining, 1))
    offered = wait(lambda: next((r for r in SAMPLES if r.get("offer") == C2[:10]), None), 300, what="hub offers C2")
    both = wait(lambda: member("a").get("commit") == C2 and member("b").get("commit") == C2, 400,
                what="both nodes report C2")
    m2 = markers()
    commits_2a = read_commits()
    (OUT / "commits-after-2a.json").write_text(json.dumps(commits_2a, indent=1))
    wait(lambda: settled(ids), 400, what="C2 phase tasks settled")
    t_end2 = time.time()

    t_off2 = offered["t"] if offered else None
    t_head_c2 = next((r["t"] for r in SAMPLES if r["t"] >= t_land2 and r.get("here") == C2[:10]), None)
    t_ok_c2 = next((r["t"] for r in SAMPLES if r["t"] >= t_land2 and r.get("commits", {}).get(C2[:10]) == "ok"), None)
    t_a_c2 = first_report("a", C2, t_land2)
    t_b_c2 = first_report("b", C2, t_land2)
    # Identify mover (moved_head True) and follower (moved_head False)
    mover_2a = next((k for k in ("a", "b") if (m2.get(k) or {}).get("moved_head") is True), None)
    follower_2a = next((k for k in ("a", "b") if (m2.get(k) or {}).get("moved_head") is False), None)
    # When each node handed in its C1 task
    handed_in = {k: [t for t, _ in said(k, r"handed in", t_land2)][:1] for k in ("a", "b")}
    heard_c2 = {k: [t for t, _ in said(k, r"the hub runs " + C2[:10], t_land2)][:1] for k in ("a", "b")}
    t003_entries = [x for x in agents_log() if x.get("task") == ids[2]]
    t003_start = next((x["t"] for x in t003_entries if x["ev"] == "start"), None)
    t003_end = next((x["t"] for x in t003_entries if x["ev"] == "end"), None)
    t_fol_c2 = first_report(follower_2a, C2, t_land2) if follower_2a else None
    t_fol_idle = (handed_in[follower_2a][0] if follower_2a and handed_in[follower_2a] else None)
    t_fol_heard = (heard_c2[follower_2a][0] if follower_2a and heard_c2[follower_2a] else None)

    ev = events()
    leases_after = [{"task": e["task"], "node": e["node"], "t": e["t"],
                     "node_code": code_at(next((k for k in NAME if NAME[k] == e["node"]), ""), e["t"] + 0.99)}
                    for e in ev if e["event"] == "leased" and t_off2 and e["t"] >= int(t_off2) - 1]
    leases_all = [{"task": e["task"], "node": e["node"], "t": e["t"],
                   "node_code": code_at(next((k for k in NAME if NAME[k] == e["node"]), ""), e["t"] + 0.99)}
                  for e in ev if e["event"] == "leased"]
    wait_active_2a = {k: [(round(t - t_land2, 2), ln) for t, ln in said(k, r"waiting for another ham process", t_land2)]
                      for k in ("a", "b")}
    wait_trying_2a = {k: [(round(t - t_land2, 2), ln) for t, ln in said(k, r"finish starting", t_land2)]
                      for k in ("a", "b")}
    RES["part2a"] = {
        "t_land": t_land2, "running_at_landing": len(running), "remaining_s": round(remaining, 1),
        "t_offer": t_off2, "offer_after_s": round(t_off2 - t_land2, 1) if t_off2 else None,
        "t_head_c2_after_s": round(t_head_c2 - t_land2, 2) if t_head_c2 else None,
        "t_ok_c2_after_s": round(t_ok_c2 - t_land2, 2) if t_ok_c2 else None,
        "a_reports_C2_after_s": round(t_a_c2 - t_land2, 2) if t_a_c2 else None,
        "b_reports_C2_after_s": round(t_b_c2 - t_land2, 2) if t_b_c2 else None,
        "mover": mover_2a, "follower": follower_2a,
        "follower_reports_after_idle_s": round(t_fol_c2 - t_fol_idle, 2) if (t_fol_c2 and t_fol_idle) else None,
        "follower_reports_after_heard_c2_s": round(t_fol_c2 - t_fol_heard, 2) if (t_fol_c2 and t_fol_heard) else None,
        "follower_reports_after_head_c2_s": round(t_fol_c2 - t_head_c2, 2) if (t_fol_c2 and t_head_c2) else None,
        "follower_reports_after_ok_s": round(t_fol_c2 - t_ok_c2, 2) if (t_fol_c2 and t_ok_c2) else None,
        "t003_id": ids[2],
        "t003_start_after_land_s": round(t003_start - t_land2, 2) if t003_start else None,
        "t003_end_after_land_s": round(t003_end - t_land2, 2) if t003_end else None,
        "t003_duration_s": round(t003_end - t003_start, 2) if (t003_start and t003_end) else None,
        "follower_restarted_during_t003": bool(t_fol_c2 and t003_start and t003_end and t003_start <= t_fol_c2 < t003_end),
        "wait_active_lines": wait_active_2a,
        "wait_trying_lines": wait_trying_2a,
        "both_C2": bool(both),
        "leases": leases_all, "leases_after_offer": leases_after,
        "leases_to_C1_after_offer": [x for x in leases_after if x["node_code"] == C1[:10]],
        "tasks": {i: state_of(i) for i in ids},
        "trouble": trouble(t_land2, t_end2, ["a", "b"]),
        "markers": m2, "moved_head_true": sum(1 for k in ("a", "b") if (m2.get(k) or {}).get("moved_head") is True),
        "commits": commits_2a,
        "here_head": rev(HERE), "here_is_C2": rev(HERE) == C2, "hubcode_head": rev(H),
        "node_lines": {k: [(round(t - t_land2, 2), ln) for t, ln in said(
            k, r"hub runs|moving to|restart|running [0-9a-f]{10}|\(code |waiting for|failed while starting|Back on|not moving|handed in|started in",
            t_land2)] for k in ("a", "b")},
    }
    say("part 2a:", json.dumps({k: v for k, v in RES["part2a"].items() if k not in ("leases", "node_lines", "markers", "commits")})[:1800])

    # ==== Part 3 (Fixes 3 & 4): dirty-at-offer gating and hub ham status ====
    wait(lambda: not running_agents(), 60, what="a, b idle before part 3")
    LEG, DIRTY = T / "legacycode", T / "dirtycode"
    git(T, "clone", "-q", str(SRC), str(LEG))
    git(LEG, "checkout", "-q", "--detach", C0)
    git(T, "clone", "-q", str(P), str(DIRTY))
    git(DIRTY, "checkout", "-q", "--detach", C2)
    with open(DIRTY / "hamstercule" / "gitio.py", "a") as f:
        f.write("# T121: a developer's uncommitted edit\n")
    RES["part3"] = {"legacy_code": rev(LEG), "dirty_code": rev(DIRTY),
                    "dirty_status": git(DIRTY, "status", "--porcelain", "--untracked-files=no")}
    join("legacy", LEG, "owner-c")
    join("dirty", DIRTY, "owner-d")
    NAME.update({k: v["name"] for k, v in NODES.items()})
    agent("legacy")
    agent("dirty")
    wait(lambda: member("dirty").get("commit") == C2 and member("legacy").get("seen_min") is not None, 60,
         what="dirty and legacy online")
    time.sleep(5)
    s = json.loads(http("/v1/status"))
    (OUT / "v1-status-part3.json").write_text(json.dumps(s, indent=1))
    mem = {k: (s["members"].get(NAME[k]) or {}).get("code") for k in NODES}
    page = http("/").decode(errors="replace")
    (OUT / "dashboard.html").write_text(page)

    # Fix 4: count node_stale events before/after hub `ham status` x2 and `ham status --json`
    stale_before_cli = [e for e in events() if e["event"] == "node_stale"]
    rc1, st_hub1, err1 = run_split([HAM_H, "-C", str(P), "status"], P, check=False)
    rc2, st_hub2, err2 = run_split([HAM_H, "-C", str(P), "status"], P, check=False)
    rcj, st_hub_json_raw, errj = run_split([HAM_H, "-C", str(P), "status", "--json"], P, check=False)
    st_node = run([HAM_N, "status"], NODES["a"]["dir"], check=False)
    stale_after_cli = [e for e in events() if e["event"] == "node_stale"]

    (OUT / "ham-status-hub-1.txt").write_text(st_hub1 + err1)
    (OUT / "ham-status-hub-2.txt").write_text(st_hub2 + err2)
    (OUT / "ham-status-hub.json").write_text(st_hub_json_raw)
    (OUT / "ham-status-node-a.txt").write_text(st_node)
    try:
        st_hub_json = json.loads(st_hub_json_raw)
    except ValueError:
        st_hub_json = {"parse_error": st_hub_json_raw[:500]}

    lines_of = lambda text, key: [ln for ln in text.splitlines() if NAME.get(key, "@@") in ln][:6]
    json_mem = {k: ((st_hub_json.get("members") or {}).get(NAME[k]) or {}).get("code")
                for k in NODES if isinstance(st_hub_json, dict)}

    RES["part3"].update({
        "status_members": mem,
        "stale_events_before_cli": len(stale_before_cli),
        "stale_events_after_cli": len(stale_after_cli),
        "stale_events_added_by_cli": len(stale_after_cli) - len(stale_before_cli),
        "cli_rcs": {"status_1": rc1, "status_2": rc2, "status_json": rcj},
        "ham_status_hub_lines": {k: lines_of(st_hub1, k) for k in ("a", "b", "legacy", "dirty")},
        "ham_status_hub_2_same": st_hub1 == st_hub2,
        "ham_status_node_lines": {k: lines_of(st_node, k) for k in ("a", "b", "legacy", "dirty")},
        "ham_status_hub_json_members": json_mem,
        "hub_status_has_legacy_mark": "(stale: no code commit reported (pre-update node))" in st_hub1,
        "hub_status_has_dirty_mark": f"(stale: uncommitted changes on {C2[:10]})" in st_hub1,
    })

    # Fix 3: post 2 tasks with a, b, dirty, legacy idle
    wait(lambda: not running_agents(), 60, what="all idle before 3a")
    t3a = time.time()
    ids3a = post("all four online", 2)
    wait(lambda: settled(ids3a), 240, what="3a settled")
    l3a = [e for e in events() if e["event"] == "leased" and e["t"] >= int(t3a) - 1]
    RES["part3"]["with_a_b_idle"] = {
        "tasks": ids3a,
        "leases": [(e["task"], e["node"], round(e["t"] - t3a, 1)) for e in l3a],
        "dirty_leases": sum(1 for e in l3a if e["node"] == NAME["dirty"]),
        "legacy_leases": sum(1 for e in l3a if e["node"] == NAME["legacy"]),
        "ab_leases": sum(1 for e in l3a if e["node"] in (NAME["a"], NAME["b"])),
    }

    # Alone: stop a and b, post 2 tasks
    RES["part3"]["stop_a"], RES["part3"]["stop_b"] = stop("a"), stop("b")
    t3b = time.time()
    ids3b = post("lagging nodes alone", 2)
    wait(lambda: settled(ids3b), 400, what="3b settled")
    l3b = [e for e in events() if e["event"] == "leased" and e["t"] >= int(t3b) - 1]
    dirty_alone = [round(e["t"] - t3b, 1) for e in l3b if e["node"] == NAME["dirty"]]
    legacy_alone = [round(e["t"] - t3b, 1) for e in l3b if e["node"] == NAME["legacy"]]
    RES["part3"]["alone"] = {
        "tasks": ids3b, "states": {i: state_of(i) for i in ids3b},
        "leases": [(e["task"], e["node"], round(e["t"] - t3b, 1)) for e in l3b],
        "dirty_lease_after_s": dirty_alone,
        "legacy_lease_after_s": legacy_alone,
    }
    for k in ("legacy", "dirty"):
        RES["part3"][f"stop_{k}"] = stop(k)
    stale_ev3 = [e for e in events() if e["event"] == "node_stale"]
    per3 = {}
    for e in stale_ev3:
        per3.setdefault(json.dumps([e.get("node"), e.get("commit"), e.get("offer")]), []).append(e["t"])
    dirty_c2_key = json.dumps([NAME["dirty"], C2, C2])
    RES["part3"]["node_stale_per_key"] = {k: len(v) for k, v in per3.items()}
    RES["part3"]["node_stale_dirty_c2_c2"] = len(per3.get(dirty_c2_key, []))
    say("part 3:", json.dumps({k: RES["part3"][k] for k in (
        "stale_events_before_cli", "stale_events_after_cli", "stale_events_added_by_cli",
        "hub_status_has_legacy_mark", "hub_status_has_dirty_mark", "node_stale_dirty_c2_c2",
        "with_a_b_idle", "alone")}, default=str)[:2500])

    # ==== Part c (Fix 1 canary hazard): C3' sleeps 5 s then raises at top of Node.serve ====
    agent("a")
    agent("b")
    wait(lambda: member("a").get("commit") == C2 and member("b").get("commit") == C2, 60, what="a, b back on C2")
    time.sleep(5)   # let both enter self.idle(20) cleanly on C2
    t_pre_c3p = time.time()

    SERVE_ANCHOR = "                with guard:\n                    busy = set(running)\n                try:\n"
    C3P_SNIPPET = (
        "                    if self.keep is not None:\n"
        "                        time.sleep(5)\n"
        "                        raise RuntimeError(\"T121 C3': canary fails after 5s in first serve cycle\")\n"
    )
    C3_SNIPPET = (
        "                    if self.keep is not None:\n"
        "                        raise RuntimeError(\"T121 C3: this commit fails its first serve cycle\")\n"
    )

    def break_canary(L):
        f = L / "hamstercule" / "node.py"
        s = f.read_text()
        assert s.count(SERVE_ANCHOR) == 1, "serve loop anchor not found"
        f.write_text(s.replace(SERVE_ANCHOR, SERVE_ANCHOR + C3P_SNIPPET))

    C3P, t_land_c3p = land("T121 C3': canary sleeps 5s then raises in Node.serve", break_canary)
    RES["C3_canary"] = C3P
    off_c3p = wait(lambda: next((r for r in SAMPLES if r.get("offer") == C3P[:10]), None), 300,
                   what="hub offers C3'")
    ok_c3p = wait(lambda: all(member(k).get("commit") == C2 and member(k).get("failed") == C3P for k in ("a", "b")),
                  300, what="a, b back on C2 with failed=C3'")
    t_ok_c3p = time.time() if ok_c3p else None
    alive_c3p = {k: PROCS[k].poll() for k in ("a", "b")}
    m_c3p = markers()
    commits_c3p = read_commits()
    (OUT / "commits-after-c3p.json").write_text(json.dumps(commits_c3p, indent=1))

    t_c3p_tasks = time.time()
    ids_c3p = post("after C3 canary", 2)
    wait(lambda: settled(ids_c3p), 300, what="after-C3' tasks settled")
    l_c3p = [e for e in events() if e["event"] == "leased" and e["t"] >= int(t_c3p_tasks) - 1]
    sub_c3p = {k: [e["task"] for e in events() if e["event"] == "submitted" and e["t"] >= int(t_c3p_tasks) - 1
                   and e.get("node") == NAME[k]] for k in ("a", "b")}

    moving_c3p = {k: [(round(t - t_land_c3p, 2), ln) for t, ln in said(k, f"moving to {C3P[:10]}", t_pre_c3p)]
                  for k in ("a", "b")}
    running_c3p = {k: [(round(t - t_land_c3p, 2), ln) for t, ln in said(k, f"running {C3P[:10]}", t_pre_c3p)]
                   for k in ("a", "b")}
    trying_c3p = {k: [(round(t - t_land_c3p, 2), ln) for t, ln in said(k, f"finish starting {C3P[:10]}", t_pre_c3p)]
                  for k in ("a", "b")}
    not_moving_c3p = {k: [(round(t - t_land_c3p, 2), ln) for t, ln in said(k, f"not moving to {C3P[:10]}", t_pre_c3p)]
                      for k in ("a", "b")}
    mover_c3p = next((k for k in ("a", "b") if moving_c3p[k]), None)
    non_mover_c3p = next((k for k in ("a", "b") if k != mover_c3p), None) if mover_c3p else None
    RES["part_canary"] = {
        "C3_canary": C3P,
        "offer_after_s": round(off_c3p["t"] - t_land_c3p, 2) if off_c3p else None,
        "back_on_C2_failed_C3p": bool(ok_c3p),
        "both_back_after_s": round(t_ok_c3p - t_land_c3p, 2) if t_ok_c3p else None,
        "first_back_after_s": {k: round(first_failed_report(k, C2, C3P, t_land_c3p) - t_land_c3p, 2)
                               if first_failed_report(k, C2, C3P, t_land_c3p) else None for k in ("a", "b")},
        "mover": mover_c3p, "non_mover": non_mover_c3p,
        "moving_lines": moving_c3p,
        "running_lines": running_c3p,
        "non_mover_ran_c3p": bool(non_mover_c3p and running_c3p[non_mover_c3p]),
        "trying_wait_lines": trying_c3p,
        "not_moving_lines": not_moving_c3p,
        "exit_codes_after": alive_c3p,
        "exit_codes_after_tasks": {k: PROCS[k].poll() for k in ("a", "b")},
        "markers": {k: m_c3p.get(k) for k in ("a", "b")},
        "commits_entry": commits_c3p.get(C3P),
        "here_head": rev(HERE), "here_is_C2": rev(HERE) == C2,
        "next_tasks": {i: state_of(i) for i in ids_c3p},
        "next_leases": [(e["task"], e["node"]) for e in l_c3p],
        "completed_by": sub_c3p,
        "node_lines": {k: [(round(t - t_land_c3p, 2), ln) for t, ln in said(
            k, r"hub runs|moving to|restart|running [0-9a-f]{10}|\(code |waiting for|failed while starting|Back on|not moving|rollback|Traceback|Error|loop failed",
            t_pre_c3p)] for k in ("a", "b")},
    }
    say("part canary:", json.dumps({k: v for k, v in RES["part_canary"].items()
                                    if k not in ("node_lines", "markers")}, default=str)[:2500])

    # ==== Part 2b (Fix 2): C3 immediate raise in Node.serve ====
    wait(lambda: not running_agents(), 90, what="idle before C3")
    wait(lambda: member("a").get("commit") == C2 and member("b").get("commit") == C2, 60, what="a, b on C2 before C3")
    time.sleep(5)
    t_pre_c3 = time.time()

    def break_immediate(L):
        f = L / "hamstercule" / "node.py"
        s = f.read_text()
        assert s.count(C3P_SNIPPET) == 1, "C3' snippet not found when building C3"
        f.write_text(s.replace(C3P_SNIPPET, C3_SNIPPET))

    C3, t_land3 = land("T121 C3: immediate RuntimeError in Node.serve first cycle", break_immediate)
    RES["C3"] = C3
    off3 = wait(lambda: next((r for r in SAMPLES if r.get("offer") == C3[:10]), None), 300, what="hub offers C3")
    ok3 = wait(lambda: all(member(k).get("commit") == C2 and member(k).get("failed") == C3 for k in ("a", "b")),
               300, what="a, b back on C2 with failed=C3")
    t_ok3 = time.time() if ok3 else None
    alive3 = {k: PROCS[k].poll() for k in ("a", "b")}
    m3 = markers()
    commits_c3 = read_commits()
    (OUT / "commits-after-c3.json").write_text(json.dumps(commits_c3, indent=1))

    t3n = time.time()
    ids3n = post("after C3", 2)
    wait(lambda: settled(ids3n), 300, what="after-C3 tasks settled")
    l3n = [e for e in events() if e["event"] == "leased" and e["t"] >= int(t3n) - 1]
    sub3n = {k: [e["task"] for e in events() if e["event"] == "submitted" and e["t"] >= int(t3n) - 1
                 and e.get("node") == NAME[k]] for k in ("a", "b")}

    moving_c3 = {k: [(round(t - t_land3, 2), ln) for t, ln in said(k, f"moving to {C3[:10]}", t_pre_c3)]
                 for k in ("a", "b")}
    running_c3 = {k: [(round(t - t_land3, 2), ln) for t, ln in said(k, f"running {C3[:10]}", t_pre_c3)]
                  for k in ("a", "b")}
    not_moving_c3 = {k: [(round(t - t_land3, 2), ln) for t, ln in said(k, f"not moving to {C3[:10]}", t_pre_c3)]
                     for k in ("a", "b")}
    RES["part2b"] = {
        "t_land": t_land3,
        "offer_after_s": round(off3["t"] - t_land3, 2) if off3 else None,
        "back_on_C2_failed_C3": bool(ok3),
        "both_back_after_s": round(t_ok3 - t_land3, 2) if t_ok3 else None,
        "first_back_after_s": {k: round(first_failed_report(k, C2, C3, t_land3) - t_land3, 2)
                               if first_failed_report(k, C2, C3, t_land3) else None for k in ("a", "b")},
        "moving_lines": moving_c3,
        "total_moving_to_c3": sum(len(v) for v in moving_c3.values()),
        "running_lines": running_c3,
        "not_moving_lines": not_moving_c3,
        "exit_codes_after": alive3,
        "final_exit_codes": {k: PROCS[k].poll() for k in ("a", "b")},
        "markers": {k: m3.get(k) for k in ("a", "b")},
        "commits_entry": commits_c3.get(C3),
        "all_commits": commits_c3,
        "here_head": rev(HERE), "here_is_C2": rev(HERE) == C2,
        "member_codes": {k: member(k) for k in ("a", "b")},
        "next_tasks": {i: state_of(i) for i in ids3n},
        "next_leases": [(e["task"], e["node"]) for e in l3n],
        "completed_by": sub3n,
        "node_lines": {k: [(round(t - t_land3, 2), ln) for t, ln in said(
            k, r"hub runs|moving to|restart|running [0-9a-f]{10}|\(code |waiting for|failed while starting|Back on|not moving|rollback|Traceback|Error|loop failed",
            t_pre_c3)] for k in ("a", "b")},
    }
    say("part 2b:", json.dumps({k: v for k, v in RES["part2b"].items()
                                if k not in ("node_lines", "markers", "all_commits")}, default=str)[:2500])

except Exception as e:
    import traceback
    RES["error"] = traceback.format_exc()
    say("ERROR", traceback.format_exc())
finally:
    POLL.set()
    for k in list(PROCS):
        if k != "hub":
            stop(k)
    stop("hub")
    for src, dst in ((P / ".hamstercule" / "events.jsonl", "events.jsonl"),
                     (P / ".hamstercule" / "local" / "node_code.json", "node_code.json"),
                     (P / ".hamstercule" / "local" / "selfupdate.json", "hub-selfupdate.json"),
                     (COMMITS_FILE, "ham-selfupdate-commits.json"),
                     (AGENTLOG, "agents.jsonl")):
        if src.exists():
            shutil.copy(src, OUT / dst)
    for k, n in NODES.items():
        m = n["dir"] / ".ham-node" / "host" / "selfupdate.json"
        if m.exists():
            shutil.copy(m, OUT / f"selfupdate-{k}.json")
    RES["git_log_P"] = git(P, "log", "--oneline", "-6", "refs/heads/ham/main", check=False)
    RES["exit_codes"] = {k: p.returncode for k, p in PROCS.items()}
    RES["t_total"] = round(time.time() - START, 1)
    (OUT / "results.json").write_text(json.dumps(RES, indent=1, default=str))
    with tarfile.open(JOB / "t121_out.tar.gz", "w:gz") as tf:
        tf.add(OUT, arcname="t121_out")
    say("done in", RES["t_total"], "s")
    shutil.rmtree(T, ignore_errors=True)
