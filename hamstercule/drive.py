"""Headless driver: the orchestrator loop as plain code, each task a separate `claude -p` process."""
from __future__ import annotations

import shlex
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from . import engine


def run_task(ws, task) -> str:
    cfg = ws.cfg["drive"]
    base = cfg["claude"] if isinstance(cfg["claude"], list) else shlex.split(cfg["claude"])
    cmd = [*base, "-p", task["prompt"], "--output-format", "json", *cfg["args"]]
    if task.get("model"):
        cmd += ["--model", task["model"]]
    if task.get("effort"):
        cmd += ["--effort", task["effort"]]
    log = ws.p("logs", f"{task['id']}.{task['attempt']}.json")
    log.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=ws.root, capture_output=True, text=True, timeout=cfg["task_timeout"])
        log.write_text(p.stdout or p.stderr)
        note = "ok" if p.returncode == 0 else f"exit {p.returncode}"
    except subprocess.TimeoutExpired:
        note = "timed out"
    except OSError as e:
        note = f"could not start: {e}"
    return f"{task['id']} {note} ({time.time() - t0:.0f}s)"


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
