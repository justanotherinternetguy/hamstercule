"""The gate: the harness, not an agent, runs the frozen evaluator and decides what a candidate scores."""
from __future__ import annotations

import json
import math
import re
import shlex
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

NUM = re.compile(r"[-+]?(?:\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?)")


def parse_score(stdout: str, cfg: dict):
    try:
        if cfg["score_json"]:
            for line in reversed(stdout.strip().splitlines()):
                try:
                    return float(json.loads(line)[cfg["score_json"]])
                except (ValueError, KeyError, TypeError):
                    continue
            return None
        if cfg["score_regex"]:
            hits = re.findall(cfg["score_regex"], stdout)
            if not hits:
                return None
            last = hits[-1]
            return float(last[0] if isinstance(last, tuple) else last)
        lines = [ln for ln in stdout.strip().splitlines() if ln.strip()]
        nums = NUM.findall(lines[-1]) if lines else []
        return float(nums[-1]) if nums else None
    except ValueError:
        return None


def run_eval(ws, artifact, cmd=None) -> dict:
    """Run the evaluator (eval.cmd, or the command given) on one artifact from the repo root. No state changes."""
    cfg, mode = ws.cfg["eval"], ws.cfg["problem"]["mode"]
    template = cmd or cfg["cmd"]
    if not template:
        return {"ok": False, "error": "eval.cmd is not set in config.toml"}
    path = Path(artifact)
    if not path.is_absolute():
        path = ws.root / path
    shown = ws.rel(path)   # the evaluator runs from the repository root, so a relative path is portable
    cmd = template.replace("{artifact}", shlex.quote(shown))
    res = {"cmd": cmd, "artifact": shown, "ok": False, "score": None}
    if "{artifact}" in template and not path.exists():
        return {**res, "error": "artifact path does not exist"}
    t0 = time.time()
    p = subprocess.Popen(cmd, shell=True, cwd=ws.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         errors="replace", start_new_session=True)   # its own group: a timeout ends all of it,
    try:                                                              # not only the shell
        out, err = p.communicate(timeout=cfg["timeout"])
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        return {**res, "error": f"evaluator timed out after {cfg['timeout']}s"}
    res.update(seconds=round(time.time() - t0, 1), returncode=p.returncode,
               stdout_tail=out[-1500:], stderr_tail=err[-1500:])
    if p.returncode != 0:
        return {**res, "error": f"evaluator exited {p.returncode} (candidate invalid or evaluator failed)"}
    if mode == "satisfy":
        return {**res, "ok": True, "score": 1.0}
    score = parse_score(out, cfg)
    if score is None or math.isnan(score) or math.isinf(score):
        return {**res, "error": "could not parse a finite score from evaluator stdout"}
    return {**res, "ok": True, "score": score}


def better(a, b, mode, min_delta=0.0) -> bool:
    """Is score a an improvement on score b (None = no incumbent)?"""
    if a is None:
        return False
    if b is None or mode == "satisfy":
        return True
    return a > b + min_delta if mode == "max" else a < b - min_delta


def reached(score, target, mode) -> bool:
    if score is None or target is None or mode == "satisfy":
        return False
    return score >= target if mode == "max" else score <= target


def store_copy(ws, artifact, tag, limit=500 * 1024 * 1024):
    """Keep a copy of a champion artifact under .hamstercule/champion/<tag>/ so later rounds cannot lose it."""
    src = Path(artifact)
    try:
        if src.is_file():
            size = src.stat().st_size
        else:
            size = sum(f.stat().st_size for f in src.rglob("*") if f.is_file())
        if size > limit:
            return None
        dst = ws.p("champion", tag, src.name)
        if dst.exists():
            return str(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_file():
            shutil.copy2(src, dst)
        else:
            shutil.copytree(src, dst, symlinks=True)
        return str(dst)
    except OSError:
        return None
