#!/usr/bin/env python3
"""T091: loop 2 node-update, the end-to-end test of the blueprint (T079), parts 2-4, on one cluster machine.

A scratch Hamstercule run whose project is Hamstercule itself (commit C1 = 53bc0b3, from in/c1.tar.gz), its hub
served from a separate clean code clone H (so selfupdate.Follow is on), and two `ham agent` processes a and b,
each in its own joined clone, both running from ONE shared code clone HERE. The agent is tests/fake_agent.py,
wrapped to sleep 20 s first. Then:

  part 2a  post 4 research tasks; while tasks run, land C2 (a comment) on the run's ham/main; measure when each
           node reports C2, leases to nodes on C1 after the hub offered C2, interrupted tasks, the moved_head markers.
  part 3   (run before C3, so that up-to-date nodes exist) a legacy node from 9e96d04's tree (in/legacy.tar.gz)
           and a dirty node (C2 + a tracked uncommitted edit); /v1/status, the dashboard, `ham status`, node_stale
           events; who gets work with a and b idle, and with them stopped.
  part 4   a hub-only prompt section appended to the hub's rendered prompt before the lease; diff with the
           worker's localized prompt.
  part 2b  land C3, which imports but raises in Node.serve's first cycle; both nodes must go back to C2, report
           failed=C3 and complete their next task.

Writes everything to t091_out/ under the current directory, and t091_out.tar.gz of it.
"""
import difflib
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
FILES = JOB / ".hamstercule" / "board" / "T091" / "files"
OUT = JOB / "t091_out"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir()
T = Path(tempfile.mkdtemp(prefix="t091-"))
SLEEP = 20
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
(T / "home" / ".gitconfig").write_text("[user]\n\tname = t091\n\temail = t091@example.invalid\n"
                                        "[init]\n\tdefaultBranch = main\n[advice]\n\tdetachedHead = false\n")


def run(cmd, cwd, check=True, env=None, timeout=300):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env or ENV, timeout=timeout,
                       stdin=subprocess.DEVNULL)
    if check and p.returncode:
        raise RuntimeError(f"{cmd} in {cwd} exit {p.returncode}\n{p.stdout[-3000:]}\n{p.stderr[-3000:]}")
    return (p.stdout + p.stderr).strip()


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
git(SRC, "commit", "-qm", "C1: the tree of 53bc0b3 (T084, the track's last landing)")
C1 = rev(SRC)
RES["C0"], RES["C1"] = C0, C1
for d in (P, H, HERE):
    git(T, "clone", "-q", str(SRC), str(d))
say("C0", C0[:10], "C1", C1[:10])

HAM_H, HAM_N = str(H / "bin" / "ham"), str(HERE / "bin" / "ham")
FAKE = JOB / "tests" / "fake_agent.py"
AGENTLOG = T / "agents.jsonl"
(T / "slow_agent.py").write_text(f'''import json, os, re, runpy, sys, time
LOG, FAKE, SLEEP = {str(AGENTLOG)!r}, {str(FAKE)!r}, {SLEEP}
def put(**k):
    with open(LOG, "a") as f:
        f.write(json.dumps(k) + "\\n")
prompt = sys.argv[sys.argv.index("-p") + 1]
m = re.search(r"Read (/[^\\n]+?\\.md) and follow", prompt) or re.search(r"also in `([^`]+?\\.md)`", prompt)
md = m.group(1) if m else None
put(ev="start", pid=os.getpid(), md=md, t=time.time())
time.sleep(SLEEP)
code = 0
try:
    sys.argv = [FAKE] + sys.argv[1:]
    runpy.run_path(FAKE, run_name="__main__")
except SystemExit as e:
    code = e.code or 0
put(ev="end", pid=os.getpid(), md=md, t=time.time(), code=code)
sys.exit(code)
''')
AGENT_CMD = f"{sys.executable} {T / 'slow_agent.py'} -p {{prompt}}"

# ---- the run --------------------------------------------------------------------------------------------------
say(run([HAM_H, "-C", str(P), "init", "--mode", "none", "--name", "scratch"], P))
cfg = (P / ".hamstercule" / "config.toml").read_text()
cfg = cfg.replace("[team]\n", "[team]\nallow_unverified = true\n", 1)
(P / ".hamstercule" / "config.toml").write_text(cfg)
(P / ".hamstercule" / "problem.md").write_text("# scratch\n\nA scratch run of Hamstercule for T091: research tasks "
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

NODES = {}      # key -> {"dir", "name", "code"}


def join(key, code, owner):
    d = T / key
    env = {**ENV, "HAM_PASSWORD": PASSWORD}
    out = run([str(Path(code) / "bin" / "ham"), "join", URL, "--dir", str(d), "--name", key, "--owner", owner,
               "--no-setup", "--no-background", "--agent-cmd", AGENT_CMD], T, env=env)
    (OUT / f"join-{key}.txt").write_text(out)
    who = json.loads((d / ".ham-node" / "node.json").read_text())
    NODES[key] = {"dir": d, "name": who["name"], "code": Path(code), "token": who.get("token")}
    say("joined", key, "as", who["name"])


def agent(key, gen=1):
    n = NODES[key]
    start(key, [str(n["code"] / "bin" / "ham"), "agent", "--parallel", "1"], n["dir"])
    wait(lambda: said(key, "standing by for work"), 60, what=f"{key} standing by")


join("a", HERE, "owner-a")
join("b", HERE, "owner-b")
TOKEN = NODES["a"]["token"]
NAME = {k: v["name"] for k, v in NODES.items()}


def http(path):
    req = urllib.request.Request(URL + path, headers={"Authorization": f"Bearer {TOKEN}"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.read()


SAMPLES, POLL = [], threading.Event()


def poll():
    with open(OUT / "status_samples.jsonl", "w") as f:
        while not POLL.is_set():
            t = time.time()
            row = {"t": round(t, 2), "here": rev(HERE)[:10], "hubcode": rev(H)[:10],
                   "ham_main": rev(P, "refs/heads/ham/main")[:10]}
            try:
                s = json.loads(http("/v1/status"))
                row["offer"] = ((s.get("code") or {}).get("commit") or "")[:10] or None
                row["members"] = {k: {"commit": (m.get("code") or {}).get("commit"),
                                      "failed": ((m.get("code") or {}).get("failed") or {}).get("commit"),
                                      "draining": (m.get("code") or {}).get("draining"),
                                      "stale": (m.get("code") or {}).get("stale"),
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
                             f"source. (T091 scratch run, scripted agent, item {title} {i + 1})"], P)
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
    """The commit the node process `key` ran at time t: from the line every (re)start of `ham agent` prints."""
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
    git(L, "push", "-q", str(P), f"{new}:refs/ham/t091-incoming")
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


try:
    # ==== part 2a: C1 -> C2 while tasks run ====
    agent("a")
    agent("b")
    say("a:", said("a", r"\(code ")[-1:], "b:", said("b", r"\(code ")[-1:])
    wait(lambda: member("a").get("commit") == C1 and member("b").get("commit") == C1, 60, what="both report C1")
    ids = post("C2 phase task", 4)
    first = wait(lambda: [x for x in agents_log() if x["ev"] == "start"], 120, what="an agent at work")
    time.sleep(5)                                          # a task is running, 15 s of its 20 left
    running = [x for x in agents_log() if x["ev"] == "start"
               and not any(y["ev"] == "end" and y["pid"] == x["pid"] for y in agents_log())]
    C2, t_land2 = land("T091 C2: a comment-only change", lambda L: open(L / "hamstercule" / "gitio.py", "a").write(
        "\n# T091 C2: a comment-only change\n"))
    remaining = max([x["t"] + SLEEP - t_land2 for x in running] or [0.0])
    RES["C2"] = C2
    say("running at landing:", len(running), "remaining s:", round(remaining, 1))
    offered = wait(lambda: next((r for r in SAMPLES if r.get("offer") == C2[:10]), None), 300, what="hub offers C2")
    both = wait(lambda: member("a").get("commit") == C2 and member("b").get("commit") == C2, 400,
                what="both nodes report C2")
    t_both = time.time()

    def first_report(key, commit):
        return next((r["t"] for r in SAMPLES if r.get("members", {}).get(NAME[key], {}).get("commit") == commit), None)
    t_off2 = offered["t"] if offered else None
    hub_restart = said("hub", "restarting onto " + C2[:10])
    wait(lambda: settled(ids), 300, what="C2 phase tasks settled")
    t_end2 = time.time()
    ev = events()
    leases_after = [{"task": e["task"], "node": e["node"], "t": e["t"],
                     "node_code": code_at(next((k for k in NAME if NAME[k] == e["node"]), ""), e["t"] + 0.99)}
                    for e in ev if e["event"] == "leased" and t_off2 and e["t"] >= int(t_off2) - 1]
    leases_all = [{"task": e["task"], "node": e["node"], "t": e["t"],
                   "node_code": code_at(next((k for k in NAME if NAME[k] == e["node"]), ""), e["t"] + 0.99)}
                  for e in ev if e["event"] == "leased"]
    m2 = markers()
    RES["part2a"] = {
        "t_land": t_land2, "running_at_landing": len(running), "remaining_s": round(remaining, 1),
        "hub_restart_line": hub_restart[:1], "t_offer": t_off2,
        "offer_after_s": round(t_off2 - t_land2, 1) if t_off2 else None,
        "a_reports_C2_after_s": round(first_report("a", C2) - t_land2, 1) if first_report("a", C2) else None,
        "b_reports_C2_after_s": round(first_report("b", C2) - t_land2, 1) if first_report("b", C2) else None,
        "both_C2": bool(both), "limit_s": round(remaining + 60, 1),
        "leases": leases_all, "leases_after_offer": leases_after,
        "leases_to_C1_after_offer": [x for x in leases_after if x["node_code"] == C1[:10]],
        "tasks": {i: state_of(i) for i in ids},
        "trouble": trouble(t_land2, t_end2, ["a", "b"]),
        "markers": m2, "moved_head_true": sum(1 for m in m2.values() if m and m.get("moved_head") is True),
        "here_head": rev(HERE), "here_is_C2": rev(HERE) == C2, "hubcode_head": rev(H),
        "node_lines": {k: [ln for _, ln in said(k, r"hub runs|moving to|restart|running [0-9a-f]{10}|\(code |waiting for "
                                                   r"another|failed while starting|Back on|not moving")] for k in ("a", "b")},
    }
    say("part 2a:", json.dumps({k: v for k, v in RES["part2a"].items() if k not in ("leases", "node_lines", "markers")})[:1500])

    # ==== part 3: a legacy node and a dirty node ====
    LEG, DIRTY = T / "legacycode", T / "dirtycode"
    git(T, "clone", "-q", str(SRC), str(LEG))
    git(LEG, "checkout", "-q", "--detach", C0)
    git(T, "clone", "-q", str(P), str(DIRTY))
    git(DIRTY, "checkout", "-q", "--detach", C2)
    with open(DIRTY / "hamstercule" / "gitio.py", "a") as f:
        f.write("# T091: a developer's uncommitted edit\n")
    RES["part3"] = {"legacy_code": rev(LEG), "dirty_code": rev(DIRTY),
                    "dirty_status": git(DIRTY, "status", "--porcelain", "--untracked-files=no")}
    t3 = time.time()
    try:
        join("legacy", LEG, "owner-c")
    except Exception as e:
        RES["part3"]["legacy_join_error"] = str(e)[-2000:]
        say("legacy join failed:", str(e)[-500:])
    join("dirty", DIRTY, "owner-d")
    NAME.update({k: v["name"] for k, v in NODES.items()})
    if "legacy" in NODES:
        agent("legacy")
    agent("dirty")
    time.sleep(8)
    s = json.loads(http("/v1/status"))
    mem = {k: (s["members"].get(NAME[k]) or {}).get("code") for k in NODES}
    page = http("/").decode(errors="replace")
    (OUT / "dashboard.html").write_text(page)
    st_hub = run([HAM_H, "-C", str(P), "status"], P, check=False)
    st_node = run([HAM_N, "status"], NODES["a"]["dir"], check=False)
    (OUT / "ham-status-hub.txt").write_text(st_hub)
    (OUT / "ham-status-node-a.txt").write_text(st_node)
    stale_ev = [e for e in events() if e["event"] == "node_stale"]
    per = {}
    for e in stale_ev:
        per.setdefault(json.dumps([e.get("node"), e.get("commit"), e.get("offer")]), []).append(e["t"])
    look = lambda text, key: {"name": NAME.get(key) in text,
                              "no_code": "no code commit reported" in text,
                              "dirty": "uncommitted" in text or "dirty" in text}
    lines_of = lambda text, key: [ln for ln in text.splitlines() if NAME.get(key, "@@") in ln][:6]
    RES["part3"].update({
        "status_members": mem,
        "dashboard": {k: [m.group(0) for m in re.finditer(re.escape(NAME[k]) + r".{0,300}", page)][:4] for k in NODES},
        "dashboard_has": {"no code commit reported": "no code commit reported" in page,
                          "dirty:": "dirty:" in page, "uncommitted": "uncommitted" in page,
                          "stale": "stale" in page},
        "ham_status_hub": {k: lines_of(st_hub, k) for k in ("legacy", "dirty")},
        "ham_status_node": {k: lines_of(st_node, k) for k in ("legacy", "dirty")},
        "ham_status_hub_has": {"no code commit reported": "no code commit reported" in st_hub,
                               "uncommitted": "uncommitted" in st_hub, "stale": "stale" in st_hub},
        "ham_status_node_has": {"no code commit reported": "no code commit reported" in st_node,
                                "uncommitted": "uncommitted" in st_node, "stale": "stale" in st_node},
        "node_stale_events": stale_ev, "node_stale_per_key": {k: len(v) for k, v in per.items()},
    })
    # who gets work while a and b (up to date) are idle and online
    wait(lambda: not [x for x in agents_log() if x["ev"] == "start"
                      and not any(y["ev"] == "end" and y["pid"] == x["pid"] for y in agents_log())], 60)
    t3a = time.time()
    ids3a = post("all four online", 2)
    wait(lambda: settled(ids3a), 240, what="3a settled")
    l3a = [e for e in events() if e["event"] == "leased" and e["t"] >= int(t3a) - 1]
    RES["part3"]["with_a_b_idle"] = {"tasks": ids3a, "leases": [(e["task"], e["node"], e["t"] - int(t3a)) for e in l3a]}
    # alone: a and b stopped
    RES["part3"]["stop_a"], RES["part3"]["stop_b"] = stop("a"), stop("b")
    t3b = time.time()
    ids3b = post("lagging nodes alone", 2)
    wait(lambda: settled(ids3b), 400, what="3b settled")
    l3b = [e for e in events() if e["event"] == "leased" and e["t"] >= int(t3b) - 1]
    RES["part3"]["alone"] = {"tasks": ids3b, "states": {i: state_of(i) for i in ids3b},
                             "leases": [(e["task"], e["node"], e["t"] - int(t3b)) for e in l3b]}
    RES["part3"]["legacy_lines"] = [ln for _, ln in LINES.get("legacy", [])][-40:]
    RES["part3"]["dirty_lines"] = [ln for _, ln in said("dirty", r"code|hub runs|cannot follow|dirty|uncommitted")][:20]
    for k in ("legacy", "dirty"):
        RES["part3"][f"stop_{k}"] = stop(k)
    stale_ev = [e for e in events() if e["event"] == "node_stale"]
    per = {}
    for e in stale_ev:
        per.setdefault(json.dumps([e.get("node"), e.get("commit"), e.get("offer")]), []).append(e["t"])
    RES["part3"]["node_stale_per_key_end"] = {k: len(v) for k, v in per.items()}
    say("part 3:", json.dumps({k: RES["part3"][k] for k in ("status_members", "dashboard_has", "ham_status_hub_has",
                                                            "ham_status_node_has", "node_stale_per_key_end",
                                                            "with_a_b_idle", "alone")}, default=str)[:3000])

    # ==== part 4: a hub-only prompt section survives the worker ====
    ids4 = post("prompt kept", 1)
    X = ids4[0]
    hubp = P / ".hamstercule" / "prompts" / f"{X}.do.md"
    if not wait(lambda: hubp.exists(), 60, what="hub prompt rendered"):
        cand = sorted((P / ".hamstercule" / "prompts").glob(f"{X}*.md"))
        hubp = cand[0] if cand else hubp
    tid = hubp.stem
    with open(hubp, "a") as f:
        f.write("\n## Future Hub Section\n\nA section only the hub's templates have (T091).\n")
    hub_text = hubp.read_text()
    (OUT / "prompt-hub.md").write_text(hub_text)
    ids4b = post("publish bump", 1)
    time.sleep(4)
    agent("a")
    got = wait(lambda: [x for x in agents_log() if x["ev"] == "start" and x["md"] and f"/{tid}.md" in x["md"]], 120,
               what="worker prompt of " + tid)
    wp = Path(got[0]["md"]) if got else None
    work_text = wp.read_text() if wp and wp.exists() else ""
    (OUT / "prompt-worker.md").write_text(work_text)
    diff = list(difflib.unified_diff(hub_text.splitlines(), work_text.splitlines(), "hub", "worker", lineterm="", n=0))
    (OUT / "prompt.diff").write_text("\n".join(diff) + "\n")
    changed = [ln for ln in diff if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
    tt = lambda s: re.search(r"<task-text>.*?</task-text>", s, re.S)
    hub_ham, node_ham = str(H / "bin" / "ham"), str(HERE / "bin" / "ham")
    RES["part4"] = {"task": tid, "worker_prompt": str(wp), "changed_lines": len(changed),
                    "changed": changed[:20],
                    "changed_only_paths": all(str(P) in ln or hub_ham in ln or str(NODES["a"]["dir"]) in ln
                                              or node_ham in ln for ln in changed),
                    "future_section_in_worker": "## Future Hub Section" in work_text,
                    "future_section_identical": work_text.split("## Future Hub Section")[-1]
                    == hub_text.split("## Future Hub Section")[-1] if "## Future Hub Section" in work_text else False,
                    "task_text_identical": bool(tt(hub_text) and tt(work_text)
                                                and tt(hub_text).group(0) == tt(work_text).group(0))}
    say("part 4:", json.dumps(RES["part4"])[:2000])
    agent("b")
    wait(lambda: settled(ids4 + ids4b), 240, what="part 4 tasks settled")

    # ==== part 2b: C3 fails its first serve cycle ====
    wait(lambda: not [x for x in agents_log() if x["ev"] == "start"
                      and not any(y["ev"] == "end" and y["pid"] == x["pid"] for y in agents_log())], 90)
    wait(lambda: member("a").get("commit") == C2 and member("b").get("commit") == C2, 60, what="a, b on C2")

    def break_serve(L):
        f = L / "hamstercule" / "node.py"
        s = f.read_text()
        old = ("                with guard:\n                    busy = set(running)\n                try:\n")
        assert s.count(old) == 1, "serve loop anchor not found"
        f.write_text(s.replace(old, old + "                    if self.keep is not None:\n"
                                          "                        raise RuntimeError(\"T091 C3: this commit fails "
                                          "its first serve cycle\")\n"))
    C3, t_land3 = land("T091 C3: imports, but Node.serve raises in its first cycle", break_serve)
    RES["C3"] = C3
    off3 = wait(lambda: next((r for r in SAMPLES if r.get("offer") == C3[:10]), None), 300, what="hub offers C3")

    def back_ok():
        return all(member(k).get("commit") == C2 and member(k).get("failed") == C3 for k in ("a", "b"))
    ok3 = wait(back_ok, 400, what="a, b back on C2 with failed=C3")
    t_ok3 = time.time() if ok3 else None
    first_back = {k: next((r["t"] - t_land3 for r in SAMPLES if r["t"] >= t_land3
                           and r.get("members", {}).get(NAME[k], {}).get("failed") == C3
                           and r["members"][NAME[k]].get("commit") == C2), None) for k in ("a", "b")}
    alive = {k: PROCS[k].poll() for k in ("a", "b")}
    m3 = markers()
    t3n = time.time()
    ids3n = post("after C3", 2)
    wait(lambda: settled(ids3n), 300, what="after-C3 tasks settled")
    l3n = [e for e in events() if e["event"] == "leased" and e["t"] >= int(t3n) - 1]
    RES["part2b"] = {
        "t_land": t_land3, "offer_after_s": round(off3["t"] - t_land3, 1) if off3 else None,
        "back_on_C2_failed_C3": bool(ok3), "both_back_after_s": round(t_ok3 - t_land3, 1) if t_ok3 else None,
        "first_back_after_s": first_back, "exit_codes_after (None=alive)": alive,
        "markers": m3, "here_head": rev(HERE), "here_is_C2": rev(HERE) == C2,
        "member_codes": {k: member(k) for k in ("a", "b")},
        "next_tasks": {i: state_of(i) for i in ids3n},
        "next_leases": [(e["task"], e["node"]) for e in l3n],
        "completed_by": {k: [e["task"] for e in events() if e["event"] == "submitted" and e["t"] >= int(t3n) - 1
                             and e.get("node") == NAME[k]] for k in ("a", "b")},
        "node_lines": {k: [ln for _, ln in said(k, r"hub runs|moving to|restart|running [0-9a-f]{10}|\(code |waiting "
                                                   r"for another|failed while starting|Back on|not moving|rollback|"
                                                   r"Traceback|Error|loop failed", t_land3)] for k in ("a", "b")},
        "final_exit_codes": {k: PROCS[k].poll() for k in ("a", "b")},
    }
    say("part 2b:", json.dumps({k: v for k, v in RES["part2b"].items() if k not in ("node_lines", "markers")},
                               default=str)[:2500])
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
    with tarfile.open(JOB / "t091_out.tar.gz", "w:gz") as tf:
        tf.add(OUT, arcname="t091_out")
    say("done in", RES["t_total"], "s")
    shutil.rmtree(T, ignore_errors=True)
