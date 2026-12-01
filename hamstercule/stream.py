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
                    r"[=:]\s*[\"']?(?:bearer\s+|basic\s+)?|\b(?:bearer|basic)\s+"
                    # a secret given as the next word of its flag (`--password hunter22`): one with a digit or a
                    # symbol in it, or a long one, so that `--key option` stays as it is
                    r"|(?<![\w-])--?(?:password|passwd|token|api[_-]?key|key|secret|auth)\s+"
                    r"(?=[^\s\"'&]*[0-9_+/=.~-]|[^\s\"'&]{16}))[^\s\"'&]{6,}"
                    r"|(?<=://)[^/\s@:]+:[^/\s@]+(?=@)"           # the user and password of a URL: https://user:pw@host
                    r"|\b(?:sk|pk|rk)-[A-Za-z0-9_-]{12,}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_\w{20,}"
                    r"|\bxox[abpr]-[\w-]{10,}|\b(?-i:AKIA|ASIA)[A-Z0-9]{12,}|\bAIza[\w-]{20,}|\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]*"
                    r"|\btskey-[a-z]+-[\w-]{8,}|\bnpm_[A-Za-z0-9]{30,}|\bpypi-[\w-]{30,}|\bhf_[A-Za-z0-9]{30,}")
BRIEF = 100


def flat(e) -> dict:
    """One event with its fields at the top. Antigravity 1.5 writes `{"event": "step_update", "step_update":
    {...}}`: the fields under the event's own name, beside the conversation id."""
    k = e.get("event") or e.get("type")
    inner = e.get(k) if isinstance(k, str) else None
    return {**e, **inner} if isinstance(inner, dict) else e


def redact(text) -> str:
    """One line with what looks like a credential replaced by `…`, at its full length."""
    return SECRET.sub(lambda m: (m.group(1) or "") + "…", " ".join(str(text).split()))


def scrub(text) -> str:
    """One line, shortened, with what looks like a credential replaced by `…`."""
    text = redact(text)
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
    it got back) `repeats` times is going round in a circle, and `loop` says so. `repeats` 0 never says it.
    What is kept of a call is a digest of what it was given and its one-line summary, never the call itself (a
    Write's whole file), and the calls still open, the events already counted and an unfinished line are capped."""
    MAX_LINE = 32 << 20             # bytes: a longer line than this is no event the node needs, and is skipped
    MAX_OPEN = 1000                 # calls started and not yet finished, and events remembered as counted

    def __init__(self, kind, activity=None, repeats=3, window=5, root=None):
        self.kind, self.activity = kind, activity or Activity(root)
        self.root, self.repeats = root, repeats
        self.steps = deque(maxlen=max(1, window))
        self.buf, self.session, self.results, self.status, self.loop = b"", None, 0, None, None
        self.pending, self.seen, self.acked, self.skipping = {}, {}, set(), False

    def feed(self, data: bytes):
        self.buf += data
        *lines, self.buf = self.buf.split(b"\n")
        for line in lines:
            if self.skipping:           # the rest of a line too long to keep
                self.skipping = False
                continue
            self.line(line)
        if len(self.buf) > self.MAX_LINE:
            self.buf, self.skipping = b"", True

    def close(self):
        """The run is over: what is left without a newline is its last line."""
        if self.buf.strip() and not self.skipping:
            self.line(self.buf)
        self.buf = b""

    def line(self, raw):
        try:
            e = json.loads(raw)
        except ValueError:
            return
        if isinstance(e, dict):
            try:
                getattr(self, "on_" + self.kind, lambda e: None)(flat(e))
            except (TypeError, ValueError, AttributeError, KeyError):
                pass                    # a field of a kind the program never wrote before: not worth the agent

    def mark(self, key) -> bool:
        """Count an event once: True the first time `key` is seen."""
        if key in self.seen:
            return False
        self.seen[key] = None
        if len(self.seen) > self.MAX_OPEN:
            del self.seen[next(iter(self.seen))]
        return True

    def opened(self, key, name, args, main=True):
        """A call started: remember what the loop check and a refusal need of it, not the call itself."""
        self.pending[key] = (name, digest(args), brief(name, args, self.root), main)
        if len(self.pending) > self.MAX_OPEN:
            del self.pending[next(iter(self.pending))]

    def step(self, name, args, output, line=None):
        """One finished tool call of the agent's own (not a subagent's). `args` may be the digest of what it was
        given; `line` is its summary when known already."""
        if not self.repeats or self.loop:
            return
        key = digest(name, args, output)
        self.steps.append((key, line or brief(name, args, self.root)))
        same = [s for s in self.steps if s[0] == key]
        if len(same) >= self.repeats:
            self.loop = (f"it made the same call with the same result {len(same)} times in its last "
                         f"{len(self.steps)} tool calls ({same[-1][1]})")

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
                if isinstance(b, dict) and b.get("type") == "tool_use" and isinstance(b.get("id"), str) \
                        and b["id"] not in self.pending:
                    name, args = str(b.get("name") or "tool"), b.get("input") or {}
                    self.opened(b["id"], name, args, main)
                    self.activity.started(self.pending[b["id"]][2])
                    if name in EDITS and isinstance(args, dict):
                        path = args.get("file_path") or args.get("notebook_path")
                        if path and isinstance(path, str):
                            self.activity.changed(path)
        elif t == "user":
            if e.get("isReplay") and isinstance(e.get("uuid"), str):
                self.acked.add(e["uuid"])
            for b in blocks:
                if isinstance(b, dict) and b.get("type") == "tool_result" and isinstance(b.get("tool_use_id"), str) \
                        and b["tool_use_id"] in self.pending:
                    name, args, line, own = self.pending.pop(b["tool_use_id"])
                    self.activity.finished(not b.get("is_error"))
                    if own:
                        self.step(name, args, b.get("content"), line)
        elif t == "system" and sub == "api_retry":
            self.activity.retried(e.get("error") or e.get("error_status"))
        elif t == "system" and sub == "permission_denied":
            key = e.get("tool_use_id") if isinstance(e.get("tool_use_id"), str) else None
            if key in self.pending:     # refused: no result will finish it
                self.activity.refused(self.pending.pop(key)[2])
                self.activity.finished(False)
            else:
                self.activity.refused(brief(str(e.get("tool_name") or "tool"), {}, self.root))
        elif t == "result":
            self.results += 1
            self.status = e.get("subtype") or self.status

    # ---- Antigravity -------------------------------------------------------
    AGY_ENDED = {"DONE", "ERROR", "FAILED", "CANCELLED", "CANCELED"}

    def on_agy(self, e):
        t = e.get("type") or e.get("event")
        if not self.session and isinstance(e.get("conversation_id"), str) and e["conversation_id"]:
            self.session = e["conversation_id"]
        if t == "step_update" and e.get("step_type") == "tool":
            info = e.get("tool_info") if isinstance(e.get("tool_info"), dict) else {}
            name, args = str(info.get("name") or e.get("tool_name") or "tool"), info.get("parameters") or {}
            idx = e.get("step_index")
            if idx is None or isinstance(idx, (dict, list)):     # no number to tell it by: what it was given
                idx = str(info.get("id") or digest(name, args))
            if self.mark(("started", idx)):
                self.activity.started(brief(name, args, self.root))
                self.opened(("agy", idx), name, args)
            state = str(e.get("state")).upper()
            if state in self.AGY_ENDED and self.mark(("done", idx)):
                self.activity.finished(state == "DONE" and not info.get("error"))
                was = self.pending.pop(("agy", idx), None)
                said = [info.get("output"), info.get("error")]
                # Antigravity 1.5 ends a step with neither what it was given nor what came of it: four different
                # edits of one file would look like one call repeated. With no result there is no loop to tell.
                if any(x not in (None, "", {}, []) for x in said):
                    self.step(name, args or (was[1] if was else {}), [*said, state])
        elif t == "result":
            self.results += 1
            self.status = e.get("status") or self.status
        for d in e.get("denied_actions") if isinstance(e.get("denied_actions"), list) else ():
            if isinstance(d, dict) and self.mark(("denied", digest(d))):    # refused without asking (`auto`)
                name = str(d.get("tool_name") or d.get("action") or d.get("name") or "tool")
                self.activity.refused(brief(name, d.get("parameters") or d.get("args") or {}, self.root))

    # ---- Codex -------------------------------------------------------------
    def on_codex(self, e):
        t = e.get("type")
        if t == "thread.started" and isinstance(e.get("thread_id"), str):
            self.session = self.session or e["thread_id"]
        item = e.get("item") if isinstance(e.get("item"), dict) else {}
        kind, iid = item.get("type"), item.get("id")
        iid = iid if isinstance(iid, (str, int)) else None
        if kind == "command_execution":
            name, args = "shell", {"command": item.get("command")}
        elif kind == "mcp_tool_call":
            name, args = f"{item.get('server')}.{item.get('tool')}", item.get("arguments") or {}
        elif kind == "web_search":
            name, args = "web_search", {"query": item.get("query")}
        elif kind == "file_change" and t == "item.completed":
            if iid is None or self.mark(("done", iid)):
                for c in item.get("changes") or []:
                    if isinstance(c, dict) and isinstance(c.get("path"), str):
                        self.activity.changed(c["path"])
            return
        else:
            if t in ("turn.completed", "turn.failed"):
                self.results += 1
                self.status = "failed" if t == "turn.failed" else "completed"
            return
        if t == "item.started" and self.mark(("started", iid)):
            self.activity.started(brief(name, args, self.root))
        elif t == "item.completed" and (iid is None or self.mark(("done", iid))):     # once, however often said
            if self.mark(("started", iid)):         # a call reported only once it was over
                self.activity.started(brief(name, args, self.root))
            status = str(item.get("status") or "").lower()
            if status in ("declined", "rejected", "denied"):
                self.activity.refused(brief(name, args, self.root))
            self.activity.finished(status == "completed" and item.get("exit_code") in (0, None)
                                   and not item.get("error"))
            self.step(name, args, [item.get("aggregated_output"), item.get("exit_code"), item.get("result"),
                                   item.get("error")])


def user_message(text, uuid=None) -> bytes:
    """A user message as Claude Code reads it on stdin with `--input-format stream-json`."""
    msg = {"type": "user", "message": {"role": "user", "content": text}, "parent_tool_use_id": None}
    if uuid:
        msg["uuid"] = uuid
    return (json.dumps(msg) + "\n").encode()
