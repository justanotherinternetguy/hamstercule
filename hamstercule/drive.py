"""Headless driver: the orchestrator loop as plain code, each task a separate `claude -p` process."""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import engine
from .ws import HamError


def can_run_commands(args) -> bool:
    """Do these flags let a headless agent run a command at all? Without an allow-list or a bypass, every shell
    command needs an approval nobody is there to give (unless the machine's own Claude Code settings allow it)."""
    flags = set(map(str, args))
    return bool(flags & {"bypassPermissions", "--dangerously-skip-permissions", "--allowedTools", "--allowed-tools"})


UNATTENDED = ("as [drive] args stand, a task's agent may edit files but is refused every command it tries to run "
              "(the evaluator, `ham check`), unless this machine's Claude Code settings allow them. Use "
              "`--sandbox` (agents may do anything, inside a sandbox that can write only to this clone), or put "
              "an allow-list in [drive] args (config.toml has an example)")


def sandbox(write=(), read=()) -> list:
    """The command prefix that runs an agent inside bubblewrap: the system read-only, the home directory and /tmp
    empty, the network as it is. Writable: `write` (the node's clone, where the worktrees are) and Claude Code's
    own state. Readable besides: `read`, and the agent executable if it lives under the home directory. What it
    does not keep in: what the agent can read (this clone, its own credentials) can leave over the network."""
    if not shutil.which("bwrap"):
        raise HamError("--sandbox needs bubblewrap (the `bwrap` command), which is not installed here")
    home = Path.home()
    out = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--tmpfs", str(home)]
    state = [home / ".claude", home / ".claude.json"]
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        state.append(Path(os.environ["CLAUDE_CONFIG_DIR"]))
    for path in [*map(Path, write), *state]:
        if path.exists():
            out += ["--bind", str(path), str(path)]
    for path in map(Path, read):
        if path.exists():
            out += ["--ro-bind", str(path), str(path)]
    return [*out, "--die-with-parent"]


def run_task(ws, task, logs=None, box=None) -> str:
    """Run one task as a headless agent. Its log (what the agent said, turns, cost, refused calls) goes to
    `logs`, or to the workspace's own logs/. With `box` (a prefix from `sandbox`) it runs inside the sandbox and
    with no permission prompts: the sandbox is the limit."""
    cfg = ws.cfg["drive"]
    base = cfg["claude"] if isinstance(cfg["claude"], list) else shlex.split(cfg["claude"])
    args = list(cfg["args"])
    if box:
        while "--permission-mode" in args:
            i = args.index("--permission-mode")
            del args[i:i + 2]
        exe = shutil.which(base[0])
        seen = [d for d in {Path(exe).parent, Path(exe).resolve().parent} if Path.home() in d.parents] if exe else []
        # The node runs git in this worktree afterwards, outside the sandbox: what tells git where its
        # repository and hooks are must not be the agent's to rewrite.
        pins = [g for g in [ws.root / ".git", *ws.p("trees").glob("*/.git")] if g.exists()]
        base = [*box, *[x for d in [*seen, *pins] for x in ("--ro-bind", str(d), str(d))],
                "--chdir", str(ws.root), *base]
        args += ["--permission-mode", "bypassPermissions"]
    cmd = [*base, "-p", task["prompt"], "--output-format", "json", *args]
    if task.get("model"):
        cmd += ["--model", task["model"]]
    if task.get("effort"):
        cmd += ["--effort", task["effort"]]
    log = (Path(logs) if logs else ws.p("logs")) / f"{task['id']}.{task['attempt']}.json"
    log.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=ws.root, capture_output=True, text=True, timeout=cfg["task_timeout"],
                           stdin=subprocess.DEVNULL)        # nothing to read: do not make the agent wait for it
        log.write_text(p.stdout or p.stderr)
        note = ("ok" if p.returncode == 0 else f"exit {p.returncode}") + usage(p.stdout)
    except subprocess.TimeoutExpired:
        note = "timed out"
    except OSError as e:
        note = f"could not start: {e}"
    return f"{task['id']} {note} ({time.time() - t0:.0f}s)"


def usage(stdout) -> str:
    """What the agent's own report says it used, for the one-line summary. Nothing when it reports none."""
    try:
        d = json.loads(stdout)
    except ValueError:
        return ""
    if not isinstance(d, dict):
        return ""
    parts = []
    if d.get("num_turns"):
        parts.append(f"{d['num_turns']} turns")
    if d.get("total_cost_usd"):
        parts.append(f"${d['total_cost_usd']:.2f}")
    refused = len(d.get("permission_denials") or [])
    if refused:
        parts.append(f"{refused} call(s) refused for lack of permission")
    return ", " + ", ".join(parts) if parts else ""


def drive(ws, max_steps=0, out=sys.stdout) -> dict:
    """Run until the harness is done or halted (or max_steps batches of tasks have run)."""
    n = 0
    while True:
        v = engine.step(ws)
        if v["done"] or (max_steps and n >= max_steps):
            return v
        n += 1
        print(f"[round {v['round']} {v['phase']}] {len(v['tasks'])} task(s): "
              + ", ".join(t["id"] for t in v["tasks"]), file=out, flush=True)
        with ThreadPoolExecutor(max_workers=max(1, int(ws.cfg["drive"]["concurrency"]))) as ex:
            for line in ex.map(lambda t: run_task(ws, t), v["tasks"]):
                print("  " + line, file=out, flush=True)
