"""Workspace: the on-disk state every agent shares (.hamstercule/ in the target repository)."""
from __future__ import annotations

import contextlib
import fcntl
import glob
import hashlib
import json
import os
import pickle
import re
import threading
import time
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
WS = ".hamstercule"
_GUARD = threading.RLock()
_HELD: dict = {}            # workspace directory -> [its open .lock file, how deeply this process holds it]
_FILES: dict = {}           # path -> ((mtime_ns, size, inode), a pickled copy of what the file holds)  # one mutator at a time per process; flock extends that across processes

DEFAULTS = {
    "problem": {"name": "", "mode": "max"},
    "eval": {"cmd": "", "score_regex": "", "score_json": "", "timeout": 900, "min_delta": 0.0,
             "protected": [], "copy_champion": True, "confirm": 1, "final_cmd": "", "heldout_cmd": "",
             "heldout_margin": 0.0, "surprise": 3.0},
    "round": {"provers": 3, "solo_verifiers": 1,
              "lenses": ["reproduction and validity", "methodology, leakage and scope"],
              "max_ledger_entries": 4, "retries": 1, "link": [],
              "prove_deadline_minutes": 0, "explore": 1, "spread": 4, "control": ""},
    "budget": {"rounds": 6, "calls": 150, "stall_rounds": 2, "survey": ["internal", "external"]},
    "limits": {"prover_minutes": 45, "verifier_minutes": 20},
    "models": {},
    "team": {"remote": "origin", "lease_slack": 2.0, "lease_floor_minutes": 30, "max_expiries": 3,
             "solo_fallback_minutes": 30, "unclaimed_halt_hours": 48, "max_file_mb": 20, "poll_seconds": 30,
             "setup_cmd": "", "token_days": 30, "beat_minutes": 15, "stall_minutes": 90, "messages_per_hour": 30,
             "max_leases": 4,
             "public_status": False, "publish_seconds": 0.5, "spread_seconds": 15,
             "progress_per_hour": 40, "allow_unverified": False},
    "board": {"do_minutes": 45, "research_minutes": 30, "review_minutes": 20, "retries": 2,
              "check_timeout": 900, "checks": {}, "proposals_per_day": 6, "max_open": 8, "triage": True,
              "min_ready": 2, "triage_minutes": 30, "triage_max": 5, "max_rework": 3, "review": "unchecked",
              "intake": False, "intake_max": 10, "batch": 8, "hot": [], "hot_check": "",
              "guarded": ["**/conftest.py", "**/pytest.ini", "**/tox.ini", "**/noxfile.py", "**/setup.cfg",
                          "**/jest.config.*", "**/vitest.config.*", "**/vitest.workspace.*", "**/.mocharc*",
                          ".github/workflows/**"],
              "effort": {"easy": "medium", "hard": "high"}, "retry_elsewhere_seconds": 120,
              "acceptance_after": 5, "acceptance_range": [0.5, 2.0]},
    "runner": {"wrap": ""},
    "scout": {"every_hours": 24, "after_tasks": 10, "topics": [], "x_accounts": [], "subreddits": [], "max_finds": 5,
              "since_days": 14},
    "lessons": {"per_task": 3, "retire_margin": 3},
    "drive": {"claude": "claude", "args": ["--permission-mode", "acceptEdits"], "task_timeout": 10800,
              "stream": True, "loop_repeats": 3, "loop_window": 5, "resume": True, "steer": True,
              "activity_events": 40},
}


class HamError(Exception):
    pass


def fresh(tmp: Path, data: bytes):
    """Write a new file at `tmp`, never through what is there: in a worktree an agent can write, a link left at the
    temporary name would otherwise send the write to whatever it points at."""
    with contextlib.suppress(FileNotFoundError):
        os.unlink(tmp)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o644)
    with os.fdopen(fd, "wb") as f:
        f.write(data)


def keep_mode(path: Path, tmp: Path):
    """Give a replacement file the mode of the one it replaces: a secret written 0600 stays 0600 when rewritten."""
    try:
        os.chmod(tmp, os.stat(path).st_mode & 0o777)
    except OSError:
        pass


def find_root(start=None) -> Path:
    """The repository whose run a command is about: `-C`, else HAM_ROOT (set for every agent the node starts, so
    a task's `ham` commands work from any directory), else the nearest one above the current directory."""
    env = os.environ.get("HAM_ROOT")
    if env and not start:
        return Path(env).resolve()
    here = Path(start or os.getcwd()).resolve()
    for d in [here, *here.parents]:
        if (d / WS / "config.toml").exists():
            return d
    raise HamError(f"no {WS}/config.toml here or in any parent directory; run `ham init` first")


def ws_dir(root) -> Path:
    return Path(root) / WS


def load_config(path: Path) -> dict:
    try:
        user = tomllib.loads(path.read_text())
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise HamError(f"cannot read {path}: {e}")
    cfg = {k: dict(v) for k, v in DEFAULTS.items()}
    for section, values in user.items():
        if section not in cfg or not isinstance(values, dict):
            raise HamError(f"{path}: unknown section [{section}]")
        cfg[section].update(values)
    if cfg["problem"]["mode"] not in ("max", "min", "satisfy", "none"):
        raise HamError(f"{path}: problem.mode must be max, min, satisfy or none")
    if cfg["round"]["control"] not in ("", "independent", "random"):
        raise HamError(f'{path}: round.control must be "", "independent" or "random"')
    return cfg


_PATTERNS: dict = {}


def _pattern(pat):
    """A glob as a regular expression, with the meaning glob.glob(recursive=True) gives it."""
    if pat not in _PATTERNS:
        out, i = "", 0
        while i < len(pat):
            if pat.startswith("**/", i):
                out, i = out + "(?:.*/)?", i + 3
            elif pat.startswith("**", i):
                out, i = out + ".*", i + 2
            elif pat[i] == "*":
                out, i = out + "[^/]*", i + 1
            elif pat[i] == "?":
                out, i = out + "[^/]", i + 1
            elif pat[i] == "[" and "]" in pat[i + 1:]:
                j = pat.index("]", i + 1)
                out, i = out + "[" + pat[i + 1:j].replace("\\", "\\\\") + "]", j + 1
            else:
                out, i = out + re.escape(pat[i]), i + 1
        _PATTERNS[pat] = re.compile(out)
    return _PATTERNS[pat]


def globbed(patterns, rel) -> bool:
    """Does any of these globs cover this repo-relative path? `*` and `?` stay inside one path component, `**`
    spans any number of them, so `**/conftest.py` covers a conftest.py at any depth, the top included."""
    return any(_pattern(pat).fullmatch(rel) for pat in patterns or [])


def fingerprint(path: Path, old: dict | None = None) -> dict:
    """Content hash of a file. Size and mtime only serve as a local cache key for the hash."""
    s = path.stat()
    fp = {"size": s.st_size, "mtime": s.st_mtime_ns}
    if old and old.get("sha") and old.get("size") == fp["size"] and old.get("mtime") == fp["mtime"]:
        return old
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    fp["sha"] = h.hexdigest()
    return fp


class Workspace:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.dir = ws_dir(self.root)
        self.cfg = load_config(self.dir / "config.toml")

    # ---- paths and file io -------------------------------------------------
    def p(self, *parts) -> Path:
        return self.dir.joinpath(*map(str, parts))

    def rel(self, path) -> str:
        """Repo-relative form of a path: what gets stored and shown, so state means the same on any machine."""
        if path is None:
            return None
        p = Path(path)
        if not p.is_absolute():
            return p.as_posix()
        try:
            return p.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return str(p)

    def abs(self, path) -> Path:
        p = Path(path)
        return p if p.is_absolute() else self.root / p

    def team(self) -> dict | None:
        """Team roster when a hub runs this workspace; None for a single-player run."""
        return self.read_json(self.p("team.json"))

    @contextlib.contextmanager
    def lock(self):
        """Exclusive, re-entrant lock on the workspace: every command that changes state holds it."""
        key = os.path.realpath(self.dir)    # per directory, not per object: two Workspace objects for one
        with _GUARD:                        # directory in one process would otherwise wait on each other's flock
            held = _HELD.get(key)
            if held is None:
                f = open(self.dir / ".lock", "w")
                fcntl.flock(f, fcntl.LOCK_EX)
                held = _HELD[key] = [f, 0]
            held[1] += 1
            try:
                yield
            finally:
                held[1] -= 1
                if held[1] == 0:
                    del _HELD[key]
                    fcntl.flock(held[0], fcntl.LOCK_UN)
                    held[0].close()

    @staticmethod
    def read_json(path, default=None):
        """A JSON file, parsed. A hub reads the same few files on every request: while a file is unchanged on
        disk (same modification time and size), it comes from a snapshot in memory instead, as a fresh copy the
        caller may change."""
        path = str(path)
        try:
            st = os.stat(path)
        except OSError:
            return default
        hit = _FILES.get(path)
        if hit and hit[0] == (st.st_mtime_ns, st.st_size, st.st_ino):
            return pickle.loads(hit[1])
        try:
            obj = json.loads(Path(path).read_text())
        except (OSError, ValueError):
            return default
        _FILES[path] = ((st.st_mtime_ns, st.st_size, st.st_ino), pickle.dumps(obj, pickle.HIGHEST_PROTOCOL))
        return obj

    @staticmethod
    def write_json(path, obj):
        """Write a JSON file, unless it would say exactly what it says already."""
        snap = pickle.dumps(obj, pickle.HIGHEST_PROTOCOL)
        key = str(path)
        hit = _FILES.get(key)
        if hit and hit[1] == snap:
            try:
                st = os.stat(key)
                if hit[0] == (st.st_mtime_ns, st.st_size, st.st_ino):
                    return
            except OSError:
                pass
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        # Indented JSON goes through Python's slow pure-Python encoder: the big files a hub rewrites on every request
        # (the lease table, the run's state, the roster) are written compactly, which uses the C one.
        big = len(snap) > 32_768
        fresh(tmp, ((json.dumps(obj, ensure_ascii=False) if big else json.dumps(obj, indent=1, ensure_ascii=False))
                    + "\n").encode())
        keep_mode(path, tmp)
        os.replace(tmp, path)
        st = os.stat(path)
        _FILES[key] = ((st.st_mtime_ns, st.st_size, st.st_ino), snap)

    @staticmethod
    def write_text(path, text):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        fresh(tmp, text.encode())
        keep_mode(path, tmp)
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
    def tasks(self) -> dict:
        """The one lease table of the workspace: every task that is or was up for an agent, whichever workflow
        issued it. It is stored with the board; a round's state reads and writes the same table."""
        return (self.read_json(self.p("board", "state.json")) or {}).get("tasks", {})

    def state(self) -> dict:
        st = self.read_json(self.p("state.json"))
        if st is None:
            raise HamError("state.json is missing or corrupt; restore it from git")
        st["tasks"] = self.tasks()
        return st

    def save_state(self, st):
        self.write_json(self.p("state.json"), {k: v for k, v in st.items() if k != "tasks"})
        if "tasks" in st:
            held = self.read_json(self.p("board", "state.json")) or {"version": 1, "items": {}, "blocked": ""}
            held["tasks"] = st["tasks"]
            self.write_json(self.p("board", "state.json"), held)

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
            for m in glob.glob(str(self.root / pat), recursive=True, include_hidden=True):
                if os.path.isfile(m):
                    files.add(Path(m))
        return sorted(files)

    def protected(self, rel) -> bool:
        """Is this repo-relative path covered by eval.protected? The same reading of a pattern as freezing uses:
        `*` and `?` stay inside one path component, `**` spans any number of them."""
        return globbed(self.cfg["eval"]["protected"], rel)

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
            if new is not old and new["sha"] != old.get("sha"):
                bad.append(f"{rel} (changed)")
        return bad
