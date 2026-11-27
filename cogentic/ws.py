"""Workspace: the on-disk state every Cogentic agent shares (.cogentic/ in the target repo)."""
from __future__ import annotations

import glob
import hashlib
import json
import os
import time
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
WS = ".cogentic"
BIG = 64 * 1024 * 1024  # files above this are fingerprinted by size+mtime, not content

DEFAULTS = {
    "problem": {"name": "", "mode": "max"},
    "eval": {"cmd": "", "score_regex": "", "score_json": "", "timeout": 900, "min_delta": 0.0,
             "protected": [], "copy_champion": True},
    "round": {"provers": 3, "solo_verifiers": 1,
              "lenses": ["reproduction and validity", "methodology, leakage and scope"],
              "max_ledger_entries": 6, "retries": 1, "isolation": "dir", "link": []},
    "budget": {"rounds": 6, "calls": 150, "stall_rounds": 2, "survey": ["internal", "external"]},
    "limits": {"prover_minutes": 45, "verifier_minutes": 20},
    "models": {},
    "drive": {"claude": "claude", "args": ["--permission-mode", "acceptEdits"], "concurrency": 4,
              "task_timeout": 10800},
}


class CogError(Exception):
    pass


def find_root(start=None) -> Path:
    env = os.environ.get("COG_ROOT")
    if env:
        return Path(env).resolve()
    here = Path(start or os.getcwd()).resolve()
    for d in [here, *here.parents]:
        if (d / WS / "config.toml").exists():
            return d
    raise CogError(f"no {WS}/config.toml here or in any parent directory; run `cog init` first")


def load_config(path: Path) -> dict:
    try:
        user = tomllib.loads(path.read_text())
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise CogError(f"cannot read {path}: {e}")
    cfg = {k: dict(v) for k, v in DEFAULTS.items()}
    for section, values in user.items():
        if section not in cfg or not isinstance(values, dict):
            raise CogError(f"{path}: unknown section [{section}]")
        cfg[section].update(values)
    if cfg["problem"]["mode"] not in ("max", "min", "satisfy"):
        raise CogError(f"{path}: problem.mode must be max, min or satisfy")
    if cfg["round"]["isolation"] not in ("dir", "worktree"):
        raise CogError(f"{path}: round.isolation must be dir or worktree")
    return cfg


def fingerprint(path: Path, old: dict | None = None) -> dict:
    s = path.stat()
    fp = {"size": s.st_size, "mtime": s.st_mtime_ns}
    if old and old.get("size") == fp["size"] and old.get("mtime") == fp["mtime"]:
        return old
    if s.st_size <= BIG:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        fp["sha"] = h.hexdigest()
    return fp


class Workspace:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.dir = self.root / WS
        self.cfg = load_config(self.dir / "config.toml")

    # ---- paths and file io -------------------------------------------------
    def p(self, *parts) -> Path:
        return self.dir.joinpath(*map(str, parts))

    @staticmethod
    def read_json(path, default=None):
        try:
            return json.loads(Path(path).read_text())
        except (OSError, ValueError):
            return default

    @staticmethod
    def write_json(path, obj):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")
        os.replace(tmp, path)

    @staticmethod
    def write_text(path, text):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(text)
        os.replace(tmp, path)

    @staticmethod
    def append_jsonl(path, obj):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")

    @staticmethod
    def read_jsonl(path) -> list:
        out = []
        try:
            for line in Path(path).read_text().splitlines():
                if line.strip():
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        pass
        except OSError:
            pass
        return out

    # ---- state -------------------------------------------------------------
    def state(self) -> dict:
        st = self.read_json(self.p("state.json"))
        if st is None:
            raise CogError("state.json is missing or corrupt; restore it from git")
        return st

    def save_state(self, st):
        self.write_json(self.p("state.json"), st)

    def event(self, kind, **kw):
        self.append_jsonl(self.p("events.jsonl"), {"t": int(time.time()), "event": kind, **kw})

    # ---- shared stores -----------------------------------------------------
    def directions(self) -> dict:
        return self.read_json(self.p("directions.json"), {})

    def record(self) -> list:
        """Attempts, one per (round, slot); a later line for the same key replaces an earlier one."""
        seen = {}
        for e in self.read_jsonl(self.p("record.jsonl")):
            seen[(e.get("round"), e.get("slot"))] = e
        return list(seen.values())

    def ledger(self) -> list:
        seen = {}
        for e in self.read_jsonl(self.p("ledger.jsonl")):
            seen[e.get("id")] = e
        return list(seen.values())

    def literature(self) -> list:
        return self.read_json(self.p("literature", "index.json"), [])

    def standing(self, role) -> str:
        try:
            text = self.p("standing", f"{role}.md").read_text().strip()
        except OSError:
            text = ""
        return text or "(none yet)"

    # ---- protected files ---------------------------------------------------
    def protected_files(self) -> list[Path]:
        files = {f for f in (self.dir / "config.toml", self.dir / "problem.md") if f.exists()}
        for pat in self.cfg["eval"]["protected"]:
            for m in glob.glob(str(self.root / pat), recursive=True):
                if os.path.isfile(m):
                    files.add(Path(m))
        return sorted(files)

    def freeze(self) -> dict:
        old = self.read_json(self.p("frozen.json"), {})
        frozen = {}
        for f in self.protected_files():
            rel = str(f.relative_to(self.root))
            frozen[rel] = fingerprint(f, old.get(rel))
        self.write_json(self.p("frozen.json"), frozen)
        return frozen

    def tampered(self) -> list[str]:
        """Protected paths that differ from the frozen baseline (changed, added or removed)."""
        frozen = self.read_json(self.p("frozen.json"), {})
        now = {str(f.relative_to(self.root)): f for f in self.protected_files()}
        bad = [f"{rel} (removed)" for rel in frozen if rel not in now]
        for rel, f in now.items():
            if rel not in frozen:
                bad.append(f"{rel} (added)")
                continue
            old, new = frozen[rel], fingerprint(f, frozen[rel])
            if new is old:
                continue
            # small files compare by content; big ones (no sha) by size and mtime
            if new["size"] != old["size"] or new.get("sha") != old.get("sha") or "sha" not in new:
                bad.append(f"{rel} (changed)")
        return bad
