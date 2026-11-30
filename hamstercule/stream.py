"""What a running agent is doing, read from its program's JSON lines while it works.

Claude Code (`--output-format stream-json`), Antigravity (`agy --output-format stream-json`) and Codex (`exec
--json`) write one JSON object per line as they go: the session's id, each tool call and its result, an API retry,
a refused call, the end of a turn. The node reads those lines as they are written, for four things: a short
account of the agent's work for the hub's event log, the session's id (to resume it after a crash), whether the
agent is repeating itself, and whether the program has read a note the node gave it.

What leaves this module for the hub is a summary: tool names, the command or path a call was given (shortened,
with anything that looks like a credential taken out), file names, counts. Never what a file contains, and never
what a tool printed."""
from __future__ import annotations

import hashlib
import json
import re
import threading
from collections import deque
from pathlib import Path

# A call that names something worth showing names it under one of these. Anything else it was given (the text of an
# edit, a file's new contents) is left out.
NAMED = ("command", "cmd", "CommandLine", "file_path", "notebook_path", "path", "AbsolutePath", "TargetFile",
         "pattern", "url", "Url", "query", "Query", "description", "subagent_type", "skill")
EDITS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}          # Claude Code's tools that change a file
SECRET = re.compile(r"(?i)((?<![a-z0-9])(?:token|api[_-]?key|apikey|key|secret|password|passwd|pwd|auth|authorization)[\"']?\s*"
                    r"[=:]\s*[\"']?(?:bearer\s+|basic\s+)?|\b(?:bearer|basic)\s+)[^\s\"'&]{6,}"
                    r"|\b(?:sk|pk|rk)-[A-Za-z0-9_-]{12,}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_\w{20,}"
                    r"|\bxox[abpr]-[\w-]{10,}|\bAKIA[A-Z0-9]{12,}|\bAIza[\w-]{20,}|\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]*")
BRIEF = 100


def scrub(text) -> str:
    """One line, shortened, with what looks like a credential replaced by `…`."""
    text = " ".join(str(text).split())
    text = SECRET.sub(lambda m: (m.group(1) or "") + "…", text)
    return text if len(text) <= BRIEF else text[:BRIEF - 1] + "…"


def brief(name, args, root=None) -> str:
    """A tool call as one short line: its name and the command, path, pattern or address it was given."""
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = {}
    if isinstance(args, dict):
        for k in NAMED:
            v = args.get(k)
            if v and isinstance(v, (str, list)):
                v = " ".join(map(str, v)) if isinstance(v, list) else v
                return scrub(f"{name}: {relative(v, root)}")
    return scrub(name)


def relative(path, root) -> str:
    if root:
        try:
            return str(Path(path).relative_to(root))
        except (ValueError, TypeError):
            pass
    return str(path)


def digest(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:16]


class Activity:
    """What one agent did since the node last told the hub: calls started and how many failed, the last few of
    them, the files it changed, API retries and refused calls. The node takes it with every heartbeat, so the hub
    hears at most one summary per task per beat, whatever the agent does in between."""
    KEEP = 6

    def __init__(self, root=None):
        self.root, self.lock = root, threading.Lock()
        self.reset()

    def reset(self):
        self.calls, self.failed, self.retries, self.retry_error = 0, 0, 0, ""
        self.recent, self.files, self.denied = deque(maxlen=self.KEEP), {}, []

    def started(self, line):
        with self.lock:
            self.calls += 1
            self.recent.append(line)

    def finished(self, ok):
        if not ok:
            with self.lock:
                self.failed += 1

    def changed(self, path):
        with self.lock:
            if len(self.files) < 20:
                self.files[scrub(relative(path, self.root))] = None

    def retried(self, error):
        with self.lock:
            self.retries += 1
            self.retry_error = scrub(error or "")[:40]

    def refused(self, line):
        with self.lock:
            if len(self.denied) < 5:
                self.denied.append(scrub(line))

    def take(self) -> dict | None:
        """The summary so far, emptied; None when there is nothing to say."""
        with self.lock:
            out = {k: v for k, v in (("calls", self.calls), ("failed", self.failed), ("recent", list(self.recent)),
                                     ("files", list(self.files)), ("retries", self.retries),
                                     ("retry_error", self.retry_error), ("denied", self.denied)) if v}
            self.reset()
        return out or None


class Stream:
    """One run's JSON lines, fed as they are written. `kind` is the program's format: claude, agy or codex.
    `repeats` and `window`: a run whose last `window` tool calls hold one call (the tool, what it was given, what
    it got back) `repeats` times is going round in a circle, and `loop` says so. `repeats` 0 never says it."""

    def __init__(self, kind, activity=None, repeats=3, window=5, root=None):
        self.kind, self.activity = kind, activity or Activity(root)
        self.root, self.repeats = root, repeats
        self.steps = deque(maxlen=max(1, window))
        self.buf, self.session, self.results, self.status, self.loop = b"", None, 0, None, None
        self.pending, self.seen, self.acked = {}, set(), set()

    def feed(self, data: bytes):
        self.buf += data
        *lines, self.buf = self.buf.split(b"\n")
        for line in lines:
            self.line(line)

    def close(self):
        """The run is over: what is left without a newline is its last line."""
        if self.buf.strip():
            self.line(self.buf)
        self.buf = b""

    def line(self, raw):
        try:
            e = json.loads(raw)
        except ValueError:
            return
        if isinstance(e, dict):
            getattr(self, "on_" + self.kind, lambda e: None)(e)

    def step(self, name, args, output):
        """One finished tool call of the agent's own (not a subagent's)."""
        if not self.repeats or self.loop:
            return
        key = digest(name, args, output)
        self.steps.append((key, name, args))
        same = [s for s in self.steps if s[0] == key]
        if len(same) >= self.repeats:
            self.loop = (f"it made the same call with the same result {len(same)} times in its last "
                         f"{len(self.steps)} tool calls ({brief(name, args, self.root)})")

    # ---- Claude Code -------------------------------------------------------
    def on_claude(self, e):
        t, sub = e.get("type"), e.get("subtype")
        if not self.session and isinstance(e.get("session_id"), str) and e["session_id"]:
            self.session = e["session_id"]
        msg = e.get("message") if isinstance(e.get("message"), dict) else {}
        blocks = msg.get("content") if isinstance(msg.get("content"), list) else []
        main = e.get("parent_tool_use_id") is None
        if t == "assistant":
            for b in blocks:
                if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("id") not in self.pending:
                    name, args = str(b.get("name") or "tool"), b.get("input") or {}
                    self.pending[b.get("id")] = (name, args, main)
                    self.activity.started(brief(name, args, self.root))
                    if name in EDITS and isinstance(args, dict):
                        path = args.get("file_path") or args.get("notebook_path")
                        if path:
                            self.activity.changed(path)
        elif t == "user":
            if e.get("isReplay") and e.get("uuid"):
                self.acked.add(e["uuid"])
            for b in blocks:
                if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in self.pending:
                    name, args, own = self.pending.pop(b["tool_use_id"])
                    self.activity.finished(not b.get("is_error"))
                    if own:
                        self.step(name, args, b.get("content"))
        elif t == "system" and sub == "api_retry":
            self.activity.retried(e.get("error") or e.get("error_status"))
        elif t == "system" and sub == "permission_denied":
            name, args, _ = self.pending.get(e.get("tool_use_id"), (e.get("tool_name") or "tool", {}, True))
            self.activity.refused(brief(name, args, self.root))
        elif t == "result":
            self.results += 1
            self.status = e.get("subtype") or self.status

    # ---- Antigravity -------------------------------------------------------
    def on_agy(self, e):
        t = e.get("type") or e.get("event")
        if not self.session and isinstance(e.get("conversation_id"), str) and e["conversation_id"]:
            self.session = e["conversation_id"]
        if t == "step_update" and e.get("step_type") == "tool":
            info = e.get("tool_info") if isinstance(e.get("tool_info"), dict) else {}
            name, args = str(info.get("name") or e.get("tool_name") or "tool"), info.get("parameters") or {}
            idx = e.get("step_index")
            if ("started", idx) not in self.seen:
                self.seen.add(("started", idx))
                self.activity.started(brief(name, args, self.root))
            if str(e.get("state")).upper() == "DONE" and ("done", idx) not in self.seen:
                self.seen.add(("done", idx))
                self.activity.finished(not info.get("error"))
                self.step(name, args, [info.get("output"), info.get("error")])
        elif t == "result":
            self.results += 1
            self.status = e.get("status") or self.status

    # ---- Codex -------------------------------------------------------------
    def on_codex(self, e):
        t = e.get("type")
        if t == "thread.started" and isinstance(e.get("thread_id"), str):
            self.session = self.session or e["thread_id"]
        item = e.get("item") if isinstance(e.get("item"), dict) else {}
        kind = item.get("type")
        if kind == "command_execution":
            name, args = "shell", {"command": item.get("command")}
        elif kind == "mcp_tool_call":
            name, args = f"{item.get('server')}.{item.get('tool')}", item.get("arguments") or {}
        elif kind == "web_search":
            name, args = "web_search", {"query": item.get("query")}
        elif kind == "file_change" and t == "item.completed":
            for c in item.get("changes") or []:
                if isinstance(c, dict) and c.get("path"):
                    self.activity.changed(c["path"])
            return
        else:
            if t in ("turn.completed", "turn.failed"):
                self.results += 1
                self.status = "failed" if t == "turn.failed" else "completed"
            return
        if t == "item.started" and ("started", item.get("id")) not in self.seen:
            self.seen.add(("started", item.get("id")))
            self.activity.started(brief(name, args, self.root))
        elif t == "item.completed":
            if ("started", item.get("id")) not in self.seen:      # a call reported only once it was over
                self.seen.add(("started", item.get("id")))
                self.activity.started(brief(name, args, self.root))
            status = str(item.get("status") or "").lower()
            if status in ("declined", "rejected", "denied"):
                self.activity.refused(brief(name, args, self.root))
            self.activity.finished(status == "completed" and item.get("exit_code") in (0, None))
            self.step(name, args, [item.get("aggregated_output"), item.get("exit_code"), item.get("result"),
                                   item.get("error")])


def user_message(text, uuid=None) -> bytes:
    """A user message as Claude Code reads it on stdin with `--input-format stream-json`."""
    msg = {"type": "user", "message": {"role": "user", "content": text}, "parent_tool_use_id": None}
    if uuid:
        msg["uuid"] = uuid
    return (json.dumps(msg) + "\n").encode()
