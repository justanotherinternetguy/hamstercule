"""Headless agents: one task, one agent process (Claude Code, Codex, Antigravity, Gemini CLI, OpenCode or a
command of the member's own), run as the member's own user with no permission prompts: every agent is trusted.

Every task is one prompt file. A known agent program is given the file's text itself, which opens with the same
words for every task so that a provider's prompt cache can reuse them; a command of the member's own is given
"Read <file> and follow it exactly." So an agent program needs only three
things to take part: a way to be given that prompt and run to the end without a person, a way to run commands
(the evaluator, `ham check`), and nothing else. What differs between programs is how to ask for that: the flags,
where each keeps its login, and what it reports when it is done. That is all this module knows about them."""
from __future__ import annotations

import contextlib
import json
import os
import queue
import re
import shlex
import signal
import shutil
import socket
import socketserver
import subprocess
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from . import stream
from .ws import HamError


@dataclass(frozen=True)
class Harness:
    """One agent program. `args` are its default flags; `bypass` are the flags that make it ask nobody, which
    every agent runs with: the flags of `strip` (each with its value), `drop` (alone) and `-c` settings starting
    with one of `unset` are taken out of a member's own flags first, because they would fight the bypass.
    `run` is the command line after the program: `{prompt}` is the task's prompt and `{args}` stands for its flags,
    then `model` and `effort` (each a flag with `{}` for the value)."""
    name: str
    exe: str
    family: str                     # whose models it runs: a check by another family sees more
    run: tuple = ("{args}", "{prompt}")
    model: tuple = ()
    effort: tuple = ()
    args: tuple = ()
    bypass: tuple = ()
    strip: tuple = ()
    drop: tuple = ()                # flags without a value that clash with `bypass`
    unset: tuple = ()               # `-c key=value` settings of its own sandbox, which the bypass turns off
    efforts: dict = field(default_factory=dict)     # the task's effort -> the program's word for it; empty: none
    env: dict = field(default_factory=dict)         # set for every agent it runs
    custom: bool = False            # a command of the member's own (--agent-cmd), whatever it is named
    # Streaming (`[drive] stream`): `stream` names the format of the JSON lines it writes as it works (see
    # stream.py), `streamed` is its command line for that when `run` is not it already, and `resume` the one that
    # carries on a session (`{session}`) cut off by a crash. With `stdin`, the prompt goes to the program as its
    # first stream-json user message instead of on the command line, and a note can follow while it works.
    stream: str = ""
    streamed: tuple = ()
    resume: tuple = ()
    stdin: bool = False


CLAUDE_EFFORTS = {e: e for e in ("low", "medium", "high", "xhigh", "max")}
TO_HIGH = {"low": "low", "medium": "medium", "high": "high", "xhigh": "high", "max": "high"}

HARNESSES = {h.name: h for h in (
    # Streaming, Claude Code reads its prompt, and any note sent while it works, as user messages on stdin; it
    # echoes each one back once read (--replay-user-messages), which is how the node knows a note arrived. The
    # session's id is chosen here (--session-id), so it is known before the program has said anything.
    Harness("claude", "claude", "claude",
            run=("-p", "{prompt}", "--output-format", "json", "{args}"), model=("--model", "{}"), effort=("--effort", "{}"),
            stream="claude", stdin=True,
            streamed=("-p", "--output-format", "stream-json", "--verbose", "--input-format", "stream-json",
                      "--replay-user-messages", "--session-id", "{session}", "{args}"),
            resume=("-p", "--output-format", "stream-json", "--verbose", "--input-format", "stream-json",
                    "--replay-user-messages", "--resume", "{session}", "{args}"),
            bypass=("--dangerously-skip-permissions",), strip=("--permission-mode",),
            efforts=CLAUDE_EFFORTS),
    # Codex's own sandbox goes with the bypass flag; a `-c sandbox_mode=…` of the member's is taken out with it.
    # `codex exec --json` streams already; a session is resumed with `exec … resume <id>`, the flags before `resume`.
    Harness("codex", "codex", "gpt",
            run=("exec", "--json", "--skip-git-repo-check", "{args}", "--", "{prompt}"),
            stream="codex",
            resume=("exec", "--json", "--skip-git-repo-check", "{args}", "resume", "{session}", "--", "{prompt}"),
            model=("-m", "{}"), effort=("-c", 'model_reasoning_effort="{}"'),
            args=("-c", 'web_search="live"'),     # headless, it does not search the web unless told to
            bypass=("--dangerously-bypass-approvals-and-sandbox",), strip=("--sandbox", "-s"), unset=("sandbox_",),
            drop=("--approve-for-me", "--not-so-yolo"),     # refused together with the bypass flag
            efforts={"low": "low", "medium": "medium", "high": "high", "xhigh": "xhigh", "max": "xhigh"}),
    # Antigravity's CLI replaced Gemini CLI in 2026. Its print mode waits without limit unless told otherwise
    # (`--print-timeout`, 0s by default): streaming, it is given the task's own limit, a minute early, so that it
    # ends its turn and reports before the node ends it.
    Harness("agy", "agy", "gemini",
            run=("-p", "{prompt}", "--output-format", "json", "{args}"), model=("--model", "{}"), effort=("--effort", "{}"),
            stream="agy",
            streamed=("-p", "{prompt}", "--output-format", "stream-json", "--print-timeout", "{timeout}", "{args}"),
            resume=("-p", "{prompt}", "--output-format", "stream-json", "--print-timeout", "{timeout}",
                    "--conversation", "{session}", "{args}"),
            bypass=("--dangerously-skip-permissions",), strip=("--mode",),
            efforts=CLAUDE_EFFORTS),
    Harness("gemini", "gemini", "gemini",
            run=("-p", "{prompt}", "--output-format", "json", "{args}"), model=("--model", "{}"),
            bypass=("--approval-mode", "yolo"), strip=("--approval-mode",),
            # Headless, it stops at once in a folder it has not been told to trust, and every task's worktree is new.
            env={"GEMINI_CLI_TRUST_WORKSPACE": "true"}),
    # OpenCode talks to a background service unless told otherwise: every agent gets a private one.
    Harness("opencode", "opencode", "opencode",
            run=("run", "--format", "json", "{args}", "{prompt}"), model=("--model", "{}"),
            bypass=("--standalone", "--auto")),
    # The programs below were set up from their published documentation (2026-11) and have not been run here.
    # pi asks nothing as shipped: it has no bypass flag.
    Harness("pi", "pi", "pi",
            run=("-p", "{prompt}", "--mode", "json", "{args}"), model=("--model", "{}"), effort=("--thinking", "{}"),
            efforts=CLAUDE_EFFORTS),
    # oh-my-pi, pi's fork: it approves calls by default, but for what the member's own deny rules and restricted
    # folders refuse, which --yolo lets through.
    Harness("omp", "omp", "pi",
            run=("-p", "{prompt}", "--mode", "json", "{args}"), model=("--model", "{}"), effort=("--thinking", "{}"),
            bypass=("--yolo",), efforts=CLAUDE_EFFORTS),
    # Hermes, given one query (`-q`), refuses at once the commands its dangerous-command patterns match; `--yolo`
    # lets those run too, but never its "hardline" ones or the member's `approvals.deny` rules.
    Harness("hermes", "hermes", "hermes",
            run=("chat", "-q", "{prompt}", "--oneshot", "--format", "stream-json", "{args}"), model=("-m", "{}"),
            bypass=("--yolo",)),
    Harness("cursor", "cursor-agent", "cursor",
            run=("-p", "{prompt}", "--output-format", "json", "--trust", "{args}"), model=("--model", "{}"),
            bypass=("--force", "--sandbox", "disabled"), strip=("--sandbox",)),
    Harness("copilot", "copilot", "copilot",
            run=("-p", "{prompt}", "--output-format", "json", "--no-ask-user", "{args}"), model=("--model", "{}"),
            effort=("--effort", "{}"), efforts=CLAUDE_EFFORTS,
            bypass=("--allow-all", "--no-sandbox"), drop=("--sandbox",)),     # a flag with no value
    Harness("qwen", "qwen", "qwen",
            run=("-p", "{prompt}", "--output-format", "json", "{args}"), model=("-m", "{}"),
            bypass=("--approval-mode", "yolo"), strip=("--approval-mode",)),
    Harness("droid", "droid", "factory",
            run=("exec", "-o", "json", "{args}", "{prompt}"), model=("-m", "{}"), effort=("-r", "{}"),
            efforts=CLAUDE_EFFORTS, bypass=("--skip-permissions-unsafe",), strip=("--auto",)),
    # Kimi Code asks nothing in prompt mode, and refuses `-p` together with `--yolo` or `--auto`: no bypass.
    Harness("kimi", "kimi", "kimi",
            run=("-p", "{prompt}", "--output-format", "stream-json", "{args}"), model=("-m", "{}")),
    Harness("goose", "goose", "goose", env={"GOOSE_MODE": "auto"},
            run=("run", "--no-session", "--output-format", "json", "{args}", "-t", "{prompt}"), model=("--model", "{}")),
    Harness("amp", "amp", "amp",
            run=("-x", "{prompt}", "--stream-json", "{args}"), model=("--model", "{}")),
    Harness("crush", "crush", "crush",
            run=("run", "-q", "{args}", "{prompt}"), model=("-m", "{}"), effort=("--reasoning-effort", "{}"),
            efforts=TO_HIGH),
)}

ALIASES = {"claude-code": "claude", "claude_code": "claude", "antigravity": "agy", "antigravity-cli": "agy",
           "gemini-cli": "gemini", "oh-my-pi": "omp", "hermes-agent": "hermes", "cursor-agent": "cursor",
           "cursor-cli": "cursor", "copilot-cli": "copilot", "github-copilot": "copilot", "qwen-code": "qwen",
           "factory": "droid", "kimi-code": "kimi", "kimi-cli": "kimi"}

def installed_default() -> str:
    """The agent program a clone uses when its member names none: $HAM_HARNESS, else the first one installed here
    (Claude Code first, then the others in the order of the table), else Claude Code."""
    env = os.environ.get("HAM_HARNESS", "").strip()
    if env:
        return env
    return next((n for n, h in HARNESSES.items() if shutil.which(h.exe)), "claude")


def harness(name=None, cmd=None) -> Harness:
    """The agent program named, or a command of the member's own: `cmd` with `{prompt}` where the prompt goes
    (and optionally `{model}`)."""
    if cmd:
        words = shlex.split(cmd) if isinstance(cmd, str) else list(cmd)
        if not any("{prompt}" in w for w in words):
            raise HamError("an agent command needs {prompt} where the task's prompt goes, e.g. "
                           "--agent-cmd 'my-agent --yes --prompt {prompt}'")
        return Harness(name or "custom", words[0], os.environ.get("HAM_FAMILY") or Path(words[0]).name,
                       args=tuple(words[1:]), custom=True)
    name = (name or "claude").lower()
    name = ALIASES.get(name, name)
    if name == "aider":
        raise HamError("aider cannot run shell commands unattended (with --yes-always it declines every one), so it "
                       "cannot run the evaluator or `ham check` that every task ends with")
    if name not in HARNESSES:
        raise HamError(f"unknown agent program {name!r}: one of {', '.join(HARNESSES)}, or --agent-cmd '<command "
                       "with {prompt}>'")
    return HARNESSES[name]


def flags(ws, h: Harness) -> tuple[list, list]:
    """The program to start and the member's flags for it (the bypass is added when it runs: see `trusted`). A
    run's config.toml may set them: `[drive] claude` and `args` for Claude Code, as before, and `[drive.<program>]
    exe` and `args` for the others."""
    cfg = ws.cfg["drive"]
    if h.custom:                                # a command of the member's own: exactly as they gave it, whatever
        return [h.exe], list(h.args)            # it is named (`--harness codex --agent-cmd ...` too)
    if h.name == "claude":
        exe, args = cfg.get("claude", h.exe), cfg.get("args", list(h.args))
    else:
        mine = cfg.get(h.name) if isinstance(cfg.get(h.name), dict) else {}
        exe, args = mine.get("exe", h.exe), mine.get("args", list(h.args))
    base = exe if isinstance(exe, list) else shlex.split(exe)
    return base, list(args)


def agent_env(h: Harness, root) -> dict:
    """The environment an agent runs in: the node's own, the program's own settings, and where the task is."""
    return {**os.environ, **h.env, "HAM_ROOT": str(root)}      # `ham` finds the task from anywhere


def command(h: Harness, base, args, prompt, model=None, effort=None, line=None, values=None) -> list:
    """The whole command line that runs one task headless. `line` is the program's command line to use (`run`
    unless said), and `values` fills its other places (`{session}`, `{timeout}`)."""
    if h.custom:                    # a command of the member's own: the words as given, with the prompt put in, in
        put = {"{prompt}": prompt, "{model}": model or ""}      # one pass: a prompt that says `{model}` stays as it is
        words = [re.sub(r"\{prompt\}|\{model\}", lambda m: put[m.group()], w) for w in args]
        return [*base, *(w for w in words if w)]
    fill = lambda spec, value: [w.replace("{}", str(value)) for w in spec] if spec and value else []
    flags = [*args, *fill(h.model, model), *fill(h.effort, effort)]
    values = values or {}
    out = list(base)
    for w in line or h.run:
        out += flags if w == "{args}" else [prompt] if w == "{prompt}" else \
            [str(values[w[1:-1]])] if w[:1] == "{" and w[1:-1] in values else [w]
    return out


def task_model(h: Harness, task) -> tuple[str | None, str | None]:
    """The model and effort a task asks for, in this program's terms. A run's [models] names Claude models
    (`model`); `<program>_model` names one for another program. A model meant for another program is not
    passed on: the program's own default is used instead."""
    hint_model = task.get(f"{h.name}_model") if h.name != "claude" else None
    model = hint_model or (task.get("model") if h.name == "claude" else None)
    effort = task.get("effort")
    effort = h.efforts.get(str(effort)) if effort and h.efforts else None
    return model, effort


def strip(args, h: Harness) -> list:
    """The member's flags without those the bypass replaces: each of `h.strip` with its value (`--flag value` or
    `--flag=value`), each of `h.drop` alone, and each `-c key=value` of the program's own sandbox."""
    args, out, i = list(args), [], 0
    while i < len(args):
        w = str(args[i])
        if w in h.strip:
            i += 2
        elif w in h.drop:
            i += 1
        elif any(w.startswith(f + "=") for f in h.strip if f.startswith("--")):
            i += 1
        elif w == "-c" and i + 1 < len(args) and any(str(args[i + 1]).startswith(u) for u in h.unset):
            i += 2
        else:
            out.append(args[i])
            i += 1
    return out


def units(words) -> list:
    """Flags as they go together: a flag with the values after it (`--sandbox disabled`) is one."""
    out = []
    for w in map(str, words):
        if w.startswith("-") or not out:
            out.append([w])
        else:
            out[-1].append(w)
    return out


def bypassing(args, h: Harness) -> list:
    """The bypass flags still to add to `args`: each flag with its value, unless that same pair is there already
    (a value that happens to be among the member's words is no reason to leave its flag out)."""
    have = units(args)
    return [w for u in units(h.bypass) if u not in have for w in u]


def trusted(args, h: Harness) -> list:
    """The flags every agent runs with: the member's own, less what would fight the bypass, then the bypass. A
    command of the member's own runs exactly as given."""
    if h.custom:
        return list(args)
    args = strip(args, h)
    return args + bypassing(args, h)


def refuse_root(h: Harness, args):
    """Claude Code will not skip its permission prompts for root, so an agent started as root with them skipped
    ends at once with nothing done, task after task: say so before any task is taken."""
    if h.name == "claude" and not h.custom and hasattr(os, "geteuid") and os.geteuid() == 0 and (
            "bypassPermissions" in map(str, args) or "--dangerously-skip-permissions" in map(str, args)):
        raise HamError("Claude Code refuses to run without permission prompts as root, which is how agents run: "
                       "run `ham` as an ordinary user (on a server, make one: `useradd -m ham`)")


STEER_MAX = 5           # notes given to one running agent; any more reach it the ordinary way, after a tool call


def run_task(ws, task, logs=None, stop=None, h: Harness | None = None, activity=None, steer=None,
             resume=None, started=None, deadline=None, copies=True) -> str:
    """Run one task as a headless agent, with no permission prompts (`trusted`). Its log (what the agent said,
    turns, usage, refused calls) goes to `logs`, or to the workspace's own logs/. `stop` is an event: once it is
    set the agent is ended, because nobody is waiting for its work any more.
    A program that streams what it does (`[drive] stream`, on as shipped) is read while it works. `activity` (a
    stream.Activity) collects a summary of its calls for the hub. A run whose last `loop_window` tool calls hold
    one call with one result `loop_repeats` times is ended as stuck. `started` is told the process (`pid`,
    `start`) and the session's id as soon as each is known, so that a run cut off by a crash can be carried on:
    `resume` is such a session's id. `steer`, for a program that reads messages while it works, has `due()`, the
    urgent notes to give it now as [(ids, text)], and `delivered(ids)`, called once the program has read them."""
    h = h or HARNESSES["claude"]
    cfg = ws.cfg["drive"]
    streaming = bool(h.stream) and not h.custom and cfg.get("stream", True) is not False
    base, args = flags(ws, h)
    args = trusted(args, h)
    refuse_root(h, args)
    model, effort = task_model(h, task)
    resumed = bool(streaming and resume and h.resume)
    line = h.resume if resumed else (h.streamed or h.run) if streaming else h.run
    session = resume if resumed else str(uuid.uuid4()) if "{session}" in line else None
    limit = ws.cfg["drive"]["task_timeout"]
    if deadline is not None:
        limit = min(limit, max(0, deadline - time.time()))
    prompt = carry_on(task) if resumed else first_words(h, task)
    piped = streaming and h.stdin               # the prompt, and any note after it, go on stdin
    cmd = command(h, base, args, prompt, model, effort, line,
                  {"session": session, "timeout": f"{max(60, int(limit) - 60)}s"})
    log = new_log(Path(logs) if logs else ws.p("logs"), f"{task['id']}.{task['attempt']}")
    errs = log.with_suffix(".err")
    t0, limited, denied, feed, login = time.time(), None, [], None, None
    grace = float(cfg.get("result_grace", 300) or 0)
    quiet, idle, rest = None, None, b""     # since when it has shown no progress after its result; how long it did
    pool = None
    env = agent_env(h, ws.root)
    env.pop("HAM_COPY_SOCKET", None)
    reader = stream.Stream(h.stream, activity, int(cfg.get("loop_repeats", 3) or 0),
                           int(cfg.get("loop_window", 5) or 5), root=ws.root) if streaming else None
    try:
        if copies and task.get("role") == "worker":
            pool = WorkerCopies(ws, task, h, logs, t0 + limit)
            env["HAM_COPY_SOCKET"] = pool.path
        # The agent's report goes to files, not pipes: a process it leaves running (`server &`) would hold a pipe
        # open long after the agent is done, and a long report would sit in memory as it came. A streaming one is
        # read back from its file as it grows.
        with open(log, "x+b") as fo, open(errs, "x+b") as fe, open(log, "rb") as tail:
            p = subprocess.Popen(cmd, cwd=ws.root, stdout=fo, stderr=fe, env=env,
                                 stdin=subprocess.PIPE if piped else subprocess.DEVNULL,  # otherwise nothing to read:
                                                                                # do not make the agent wait for it
                                 start_new_session=True)        # its own group: ending it ends what it started
            try:
                if started:
                    started(pid=p.pid, start=proc_start(p.pid), session=session)
                if piped:
                    feed = Feed(p.stdin)
                    feed.put(stream.user_message(prompt))
                note, sent, given = None, {}, 0
                while note is None:
                    if reader is not None:
                        data = tail.read()
                        reader.feed(data)
                        if quiet is not None:
                            *lines, rest = (rest + data).split(b"\n")
                            if any(map(progress, lines)) or len(rest) > 1 << 20:     # no keep_alive is that long
                                quiet, rest = time.time(), b"" if len(rest) > 1 << 20 else rest
                        if reader.session and reader.session != session:
                            session = reader.session
                            if started:
                                started(session=session)
                        for u in [u for u in sent if u in reader.acked]:
                            steer.delivered(sent.pop(u))
                        if feed and reader.results:
                            # A turn has ended. With its input closed, the program finishes what it still has (another
                            # turn that a background task starts, a note it has read) and exits: the first result is not
                            # always the last, so the run is over when the process is, not before. Unless all it
                            # still has is something of its own left running (Claude Code stays up while a background
                            # task does, saying only `keep_alive`): with no progress for `result_grace` seconds the run
                            # is over, with its result, and its group is ended below.
                            feed.close()
                            if quiet is None and grace > 0:
                                quiet = time.time()
                        elif feed and steer and given < STEER_MAX:
                            for ids, text in steer.due()[:STEER_MAX - given]:
                                u = str(uuid.uuid4())
                                feed.put(stream.user_message(text, u))
                                sent[u], given = ids, given + 1
                    if ended(p):
                        note = ""
                    elif reader is not None and reader.loop:
                        note = f"stopped: {reader.loop}"
                    elif quiet is not None and time.time() - quiet > grace:
                        note, idle = "", time.time() - quiet
                        left = left_running(p.pid)
                        print(f"  {task['id']}: ended {idle:.0f} s after its result; it had left running: "
                              + ("; ".join(left[:5]) + (" …" if len(left) > 5 else "") if left else "nothing"),
                              flush=True)
                    elif time.time() - t0 > limit:
                        note = "timed out"
                    elif stop is not None and stop.is_set():
                        note = "stopped before it finished"
                    else:
                        (stop.wait if stop is not None else time.sleep)(0.5)
            finally:          # however the watching ends, the agent and whatever it left running end too
                with contextlib.suppress(OSError):
                    os.killpg(p.pid, signal.SIGKILL)
                p.wait()
            if feed:
                feed.close()
            if reader is not None:
                reader.feed(tail.read())
                reader.close()
                for u in [u for u in sent if u in reader.acked]:
                    steer.delivered(sent.pop(u))
            if not note:
                fo.seek(0)
                fe.seek(0)
                out, err = fo.read().decode(errors="replace"), fe.read().decode(errors="replace")
                evs = events(out)               # read once: the checks below all look at the same report
                # Ended here after its result (`result_grace`): it finished as its result says, not as killed.
                rc = p.returncode if idle is None else 0 if str(reader.status or "success").lower() == "success" else 1
                limited = usage_limit(evs if evs else out, err, rc)
                login = None if limited else login_needed(out, err, rc, evs=evs)
                denied = list(dict.fromkeys(denials(evs) + soft_denials(err)))
                # Antigravity exits 0 when its turn did not succeed too (cancelled, interrupted, a call refused
                # headless): its result's status says how the turn ended.
                status = str(reader.status or "") if reader is not None and h.stream == "agy" else ""
                ok = rc == 0 and not limited and not login and (not status or status.upper() == "SUCCESS")
                note = ("ok" if ok else f"exit {rc}" if rc else f"ended {status or 'error'}") + usage(evs)
                if denied:
                    note += "; refused: " + "; ".join(denied[:5]) + (" …" if len(denied) > 5 else "")
    except OSError as e:
        note = f"could not start: {e}"
    finally:
        if pool is not None:
            pool.close()
        if feed:
            feed.close()
        with contextlib.suppress(OSError):
            if errs.stat().st_size == 0:
                errs.unlink()
    if limited:
        note += f"; usage limit reached, {limited['say']}"
    if login:
        note += f"; not logged in: {login}"
    line = f"{task['id']} {note} ({time.time() - t0:.0f}s)"
    done = Done(line, limited, denied, loop=reader.loop if reader is not None else None, session=session,
                login=login)
    done.log = log
    return done


class WorkerCopies:
    """One worker's local copy service. The node owns every copy and waits for their cleanup before returning
    the task. A semaphore is shared by all callers; no task or lease is created on the hub."""

    def __init__(self, ws, task, h, logs, deadline):
        self.stop = threading.Event()
        self.slots = threading.BoundedSemaphore(max(0, int(ws.cfg.get("board", {}).get("copies", 2))))
        self.directory = tempfile.TemporaryDirectory(prefix="ham-copy-")
        self.path = str(Path(self.directory.name) / "socket")
        pool = self

        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                self.connection.settimeout(10)    # an unfinished request must not delay task cleanup
                try:
                    request = json.loads(self.rfile.readline(INLINE_MAX + 1))
                    prompt = request["prompt"]
                    if not isinstance(prompt, str) or not prompt.strip() or len(prompt.encode()) > INLINE_MAX:
                        raise ValueError("give a nonempty part of the task, at most 100000 bytes")
                    if pool.stop.is_set() or time.time() >= deadline:
                        raise ValueError("the worker task has ended")
                    if not pool.slots.acquire(blocking=False):
                        raise ValueError("worker copy cap reached; wait for a running copy to finish")
                    try:
                        sub = {**task, "id": task["id"] + ".copy-" + uuid.uuid4().hex,
                               "prompt": ("You are a copy helping the worker that holds this task. Work only on "
                                          "the part below in this shared worktree; other agents may edit it too. "
                                          "Do not hand in the task, write its report, or commit. Return your findings "
                                          "to the worker. Read the original task instructions at "
                                          f"{task.get('prompt_file', '(ask the worker for task context)')}.\n\n"
                                          + prompt)}
                        sub.pop("prompt_file", None)
                        done = run_task(ws, sub, logs=logs, stop=pool.stop, h=h, deadline=deadline, copies=False)
                        reply = {"summary": str(done), "output": done.log.read_text(errors="replace")}
                    finally:
                        pool.slots.release()
                except (OSError, ValueError, KeyError, TypeError) as e:
                    reply = {"error": str(e)}
                with contextlib.suppress(OSError):
                    self.wfile.write(json.dumps(reply).encode() + b"\n")

        class Server(socketserver.ThreadingUnixStreamServer):
            daemon_threads = False          # server_close waits until each run_task has killed its process group

        self.server = Server(self.path, Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.directory.cleanup()


def worker_copy(prompt):
    """Ask the node running this worker for a copy and return its report. The environment points only at this
    task's socket, inside a private temporary directory; copies cannot start further copies."""
    path = os.environ.get("HAM_COPY_SOCKET")
    if not path:
        raise HamError("ham copy is available only inside a worker started by a node")
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.connect(path)
            sock.sendall(json.dumps({"prompt": prompt}).encode() + b"\n")
            with sock.makefile("rb") as response:
                reply = json.loads(response.readline())
    except (OSError, ValueError) as e:
        raise HamError(f"worker copy unavailable: {e}") from e
    if "error" in reply:
        raise HamError(reply["error"])
    return reply


class Feed:
    """What the node writes to an agent program's stdin, written by a thread of its own: a program slow to read
    (or one that never does) must not hold up the loop that watches it and ends it."""

    def __init__(self, pipe):
        self.pipe, self.q, self.closed = pipe, queue.Queue(), False
        threading.Thread(target=self.run, daemon=True).start()

    def put(self, data):
        if not self.closed:
            self.q.put(data)

    def close(self):
        if not self.closed:
            self.closed = True
            self.q.put(None)

    def run(self):
        try:
            while (data := self.q.get()) is not None:
                self.pipe.write(data)
                self.pipe.flush()
        except (OSError, ValueError):       # the program has gone
            pass
        finally:
            with contextlib.suppress(OSError, ValueError):
                self.pipe.close()


def proc_start(pid):
    """When a process started, in the kernel's clock ticks since boot (Linux), or None: with its number, this tells
    the process apart from a later one given the same number."""
    try:
        return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19])
    except (OSError, ValueError, IndexError):
        return None


def carry_on(task) -> str:
    """What an agent whose session is resumed after a crash is told."""
    where = f"`{task['prompt_file']}`" if task.get("prompt_file") else "the prompt that started this session"
    return (f"This session was cut off before it finished: the machine running it stopped, and it has been started "
            f"again. Carry on with the same task, {task['id']}, from where you were. Its instructions are in {where}; "
            "read them again if you need them. Check what you already changed (`git status`, `git diff`) before you go "
            "on, and finish the task as those instructions say.")


INLINE_MAX = 100_000    # bytes: one command-line argument may be at most 128 KiB on Linux


def first_words(h, task) -> str:
    """What the agent is told first. A known program gets the prompt file's own text: every task's prompt opens
    with the same rules, and a provider reuses what it has cached of an opening it has seen, so the task's own
    details come last, the file's path among them. A command of the member's own (its words may be a shell line)
    and a very long prompt get the one-line pointer to the file."""
    path = task.get("prompt_file")
    if h.custom or not path:
        return task["prompt"]
    try:
        text = Path(path).read_text()
    except OSError:
        return task["prompt"]
    if len(text.encode()) > INLINE_MAX:
        return task["prompt"]
    return (text.rstrip() + f"\n\n(These instructions are also in `{path}`. If your work is sent back, read that "
            "file again: it will say why.)\n")


def new_log(d, stem) -> Path:
    """A name in `d` for one run's report (stdout; stderr goes beside it as .err) that nothing has yet: a second
    run of the same attempt keeps the first one's."""
    d.mkdir(parents=True, exist_ok=True)
    k = 1
    while True:
        log = d / (f"{stem}.json" if k == 1 else f"{stem}.{k}.json")
        if not (os.path.lexists(log) or os.path.lexists(log.with_suffix(".err"))):
            return log
        k += 1


HOUSEKEEPING = {"keep_alive", "system", "rate_limit_event"}


def progress(line: bytes) -> bool:
    """Is this line of a streaming program real progress (a message, a tool call or its result, another result),
    not housekeeping (`keep_alive`, a system notice) nor a stray line?"""
    try:
        e = json.loads(line)
    except ValueError:
        return False
    return isinstance(e, dict) and isinstance(e.get("type"), str) and e["type"] not in HOUSEKEEPING


def left_running(group) -> list:
    """The command lines of what is still in process group `group` other than its leader, shortened, each once: a
    command that another one listed holds (`tail` of `sh -c 'tail -F x | grep y'`) is not said again."""
    cmds = []
    with contextlib.suppress(OSError):
        for d in sorted((d for d in Path("/proc").iterdir() if d.name.isdigit()), key=lambda d: int(d.name)):
            if int(d.name) == group:
                continue
            try:
                if int((d / "stat").read_bytes().rsplit(b")", 1)[1].split()[2]) != group:
                    continue
                words = [w.decode(errors="replace") for w in (d / "cmdline").read_bytes().split(b"\0") if w]
            except (OSError, ValueError, IndexError):
                continue
            if words:
                cmds.append(" ".join(words))
    cmds = [c for c in dict.fromkeys(cmds) if not any(c != o and c in o for o in cmds)]
    return [c if len(c) <= 100 else c[:99] + "…" for c in cmds]


def ended(p) -> bool:
    """Has the agent's process ended? It is left unreaped, so its number still names its process group and
    nothing else, for the group to be ended after it."""
    if not hasattr(os, "waitid"):       # a system without it: reaped, and its number free a moment early
        return p.poll() is not None
    try:
        return os.waitid(os.P_PID, p.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None
    except ChildProcessError:
        return True


class Done(str):
    """The one-line summary of a run, which also says whether the agent program hit its account's usage limit
    (`limited`: when to try again, and what to say), which calls it was refused for lack of permission
    (`denied`, as the program named them; empty when it names none), why it was stopped as stuck (`loop`), and
    its session's id (`session`) when its program said one."""
    def __new__(cls, line, limited=None, denied=(), loop=None, session=None, login=None):
        s = super().__new__(cls, line)
        s.limited, s.login = limited, login
        s.denied = list(denied)
        s.loop, s.session = loop, session
        return s


LIMIT = re.compile(r"usage limit|hit your (usage )?limit|out of (usage|credits)|quota (exceeded|exhausted)|"
                   r"RESOURCE_EXHAUSTED|rate[- ]limit(ed)? (reached|exceeded)|exceeded your current quota", re.I)


LOGIN = re.compile(
    r"authentication required|please visit the url to log ?in|not logged in|please (run|use) /?login|"
    r"login required|not authenticated|please log ?in|invalid[_ ]api[_ ]key|invalid x-api-key|"
    r"no credentials found|waiting for authentication|failed to authenticate|authentication[_ ](failed|error)|"
    r"oauth (session|token) (has )?expired|(access|refresh|auth|session) token (has )?expired|"
    r"session expired|credentials (have )?expired|invalid( authentication)? credentials|"
    r"re-?authenticate|could not authenticate|unable to authenticate|unauthenticated",
    re.I,
)

AUTH_ERRORS = {"authentication_failed", "authentication_error", "unauthenticated", "invalid_api_key"}


def _has_auth_error(e) -> bool:
    err = e.get("error")
    if isinstance(err, str) and err.lower() in AUTH_ERRORS:
        return True
    if isinstance(err, dict) and str(err.get("type") or err.get("code") or "").lower() in AUTH_ERRORS:
        return True
    return False


def _is_api_error(e) -> bool:
    return bool(e.get("is_api_error_message") or e.get("isApiErrorMessage"))


def _failed(evs, code) -> bool:
    if code != 0:
        return True
    for e in evs[-1:]:                  # the last report of the run says how it ended
        if (e.get("is_error") or str(e.get("status", "")).lower() in ("error", "failed")
                or str(e.get("subtype", "")).lower().startswith("error")
                or e.get("stopReason") == "error" or e.get("type") in ("turn.failed", "error")
                or _is_api_error(e) or _has_auth_error(e)
                or isinstance(e.get("metadata"), dict) and e["metadata"].get("status") == "error"):
            return True
    assistants = [e for e in evs if e.get("type") == "assistant"]
    if assistants and (_has_auth_error(assistants[-1]) or _is_api_error(assistants[-1])):
        return True
    return False


def _event_texts(e) -> list[str]:
    """Human-readable text from a harness's error or result event, without JSON syntax around it."""
    out = []
    for k in ("result", "message", "error", "errorMessage", "error_message", "detail"):
        v = e.get(k)
        if isinstance(v, str) and v.strip():
            out.append(v.strip())
        elif isinstance(v, dict):
            content = v.get("content")
            if isinstance(content, list):
                for b in content:
                    if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str) and b["text"].strip():
                        out.append(b["text"].strip())
            elif isinstance(content, str) and content.strip():
                out.append(content.strip())
            for sub in ("message", "error", "detail", "type", "code"):
                sv = v.get(sub)
                if isinstance(sv, str) and sv.strip():
                    out.append(sv.strip())
    if isinstance(e.get("errors"), list):
        for item in e["errors"]:
            if isinstance(item, str) and item.strip():
                out.append(item.strip())
            elif isinstance(item, dict):
                for sub in ("message", "error", "detail"):
                    sv = item.get(sub)
                    if isinstance(sv, str) and sv.strip():
                        out.append(sv.strip())
    return out


def login_needed(out, err, code, evs=None) -> str | None:
    """Did the agent program stop because it is not logged in where it ran (expired OAuth, invalid key, or a
    login prompt nobody is there to answer)? Only a failed run is asked, and only its stderr, its error/result
    events (including structured auth errors such as Claude Code's `authentication_failed` / `is_api_error_message`),
    and any non-JSON tail of stdout: never tool output or a successful run's transcript."""
    evs = events(out) if evs is None else evs
    if not _failed(evs, code):
        return None
    for line in (err or "").splitlines():
        if LOGIN.search(line):
            return stream.redact(line.strip())[:160]
    said = [e for e in evs if e.get("type") not in ("tool_result", "tool_execution_end", "user")
            and e.get("role") != "tool"
            and (e.get("type") in ("result", "error", "turn.failed") or e.get("is_error")
                 or _is_api_error(e) or _has_auth_error(e) or bool(e.get("error"))
                 or str(e.get("status", "")).lower() in ("error", "failed")
                 or e.get("stopReason") == "error"
                 or isinstance(e.get("metadata"), dict) and e["metadata"].get("status") == "error")]
    for e in said[-5:]:
        texts = _event_texts(e)
        if _has_auth_error(e):
            picked = next((t for t in texts if LOGIN.search(t)), None) or (texts[0] if texts else "authentication_failed")
            return stream.redact(picked)[:160]
        api_err = _is_api_error(e)
        for text in texts:
            if LOGIN.search(text) or (api_err and re.search(r"\b401\b", text)):
                return stream.redact(text)[:160]
    if isinstance(out, str):
        for line in out[-2000:].splitlines():
            s = line.strip()
            if evs and s[:1] in ("{", "["):
                continue
            if LOGIN.search(s):
                return stream.redact(s)[:160]
    return None


def usage_limit(out, err, code, now=None) -> dict | None:
    """Did the agent stop because its account ran out of usage? Only a run that failed is asked, so a task that
    is about rate limits is not mistaken for one, and only where a program says how it ended: its stderr and its
    final, result and error reports, never the transcript of its work (code that mentions "quota exceeded").
    Returns when to try again: the reset time the program gave (Claude Code reports `usage limit reached|<unix
    time>`, in seconds or milliseconds), or half an hour from now; never more than LIMIT_WAIT away."""
    now = now or time.time()
    evs = events(out)
    failed = code != 0
    for e in evs[-1:]:                  # the last report of the run says how it ended
        failed = failed or bool(e.get("is_error") or str(e.get("status", "")).lower() == "error"
                                or e.get("stopReason") == "error" or e.get("type") in ("turn.failed", "error")
                                or isinstance(e.get("metadata"), dict) and e["metadata"].get("status") == "error")
    if not failed:
        return None
    said = [e for e in evs if e.get("type") in ("result", "error", "turn.failed") or e.get("is_error")
            or "error" in e or e is evs[-1]]
    tail = "" if evs or not isinstance(out, str) else out[-2000:]     # a program that writes no JSON: its last words
    text = "\n".join([err or "", tail, *(json.dumps(e)[-4000:] for e in said[-5:])])
    if not LIMIT.search(text):
        return None
    m = re.search(r"limit[^|\n]{0,40}\|(\d{13}|\d{10})\b", text, re.I)
    until = int(m.group(1)) / (1000 if len(m.group(1)) == 13 else 1) if m else 0
    until = int(min(until, now + LIMIT_WAIT)) if until > now else int(now + 1800)
    return {"until": until, "say": "taking no task until " + time.strftime("%H:%M", time.localtime(until))}


LIMIT_WAIT = 6 * 3600       # seconds: the longest a reset time a program reports is believed


def events(stdout) -> list:
    """An agent's report as a list of JSON objects: one object, an array of them (Qwen Code), or one per line.
    A list is taken as read already."""
    if isinstance(stdout, list):
        return stdout
    try:
        d = json.loads(stdout)
        return [stream.flat(d)] if isinstance(d, dict) else \
            [stream.flat(e) for e in d if isinstance(e, dict)] if isinstance(d, list) else []
    except (ValueError, TypeError):
        out = []
        for line in (stdout or "").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict):
                out.append(stream.flat(e))
        return out


def _num(x) -> float:
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else 0


def usage(stdout) -> str:
    """What the agent's own report says it used, for the one-line summary. Nothing when it reports none. Each
    program says it differently: Claude Code a cost, Codex tokens per turn, pi usage per message, Goose a
    `metadata` total, Hermes a `tokens` total on its result."""
    evs = events(stdout)
    if not evs:
        return ""
    turns = max((_num(e.get("num_turns")) for e in evs), default=0)
    # Claude Code's `total_cost_usd` is the session's running total, on each turn's result.
    cost = max((_num(e.get("total_cost_usd")) for e in evs), default=0)
    # A streamed report counts usage on each step and again, in total, on its results: only the results count then.
    totals = [e for e in evs if "result" in (e.get("type"), e.get("event"))
              and (isinstance(e.get("usage"), dict) or "total_cost_usd" in e)]
    evs = totals if len(totals) < len(evs) and totals else evs
    tokens = 0
    for e in evs:
        holders = [e, e.get("message"), e.get("part"), e.get("metadata")]
        for h in [x for x in holders if isinstance(x, dict)]:
            for u in (h.get("usage"), h.get("tokens"), h if h is e.get("metadata") else None):
                if not isinstance(u, dict):
                    continue
                cost += _num(u.get("cost_usd")) + (_num((u.get("cost") or {}).get("total")) if isinstance(u.get("cost"), dict) else 0)
                tokens += _num(u.get("total_tokens")) or _num(u.get("totalTokens")) or _num(u.get("total")) or sum(
                    _num(u.get(k)) for k in ("input_tokens", "output_tokens", "input", "output"))
    refused = len(denials(stdout, unique=False))
    parts = ([f"{int(turns)} turns"] if turns else []) + ([f"${cost:.2f}"] if cost else []) \
        + ([f"{int(tokens)} tokens"] if tokens and not cost else []) \
        + ([f"{refused} call(s) refused for lack of permission"] if refused else [])
    return ", " + ", ".join(parts) if parts else ""


REJECTED = re.compile(r"rejected by user|declined by (the )?user|approval (was )?(denied|declined)", re.I)
# What programs that keep no list of refusals put in the result of a call they refused headless (oh-my-pi, Hermes,
# Kimi Code, Goose), from their own source (2026-11). Looked for only in a tool's result, never in what it printed.
TOOL_REFUSED = re.compile(r"requires approval but no interactive UI available|is blocked by user policy"
                          r"|BLOCKED: Command flagged as dangerous|was denied by permission rule"
                          r"|Tool approval required in non-interactive mode")


def tool_refusal(e) -> str:
    """A refused call as a short line, when this event is a tool's result that says it was refused; else ""."""
    if not (e.get("type") in ("tool_result", "tool_execution_end") or e.get("role") == "tool"):
        return ""
    said = []
    for k in ("output", "content", "result", "error"):
        v = e.get(k)
        said.append(v if isinstance(v, str) else json.dumps(v)[:4000] if v is not None else "")
    m = TOOL_REFUSED.search(" ".join(said))
    if not m:
        return ""
    name = next((str(e[k]) for k in ("name", "tool_name", "toolName", "tool") if isinstance(e.get(k), str)), "tool")
    return called({"tool": name, **({"args": e["args"]} if isinstance(e.get("args"), dict) else {})}) + f" ({m.group(0)})"


def denials(stdout, unique=True) -> list:
    """The calls an agent program says it refused its agent for lack of permission, each as a short line (the
    command, or the tool and what it was given), without repeats. Each program says it its own way, when at all:
    Claude Code (and Qwen Code) list `permission_denials` on the result; Antigravity's result has a
    `denied_actions` field (found in its program, not yet seen in a run); Codex reports a command it declined, or
    one that failed with output saying the approval settings rejected it; Gemini CLI counts rejected calls per tool
    in `stats`, and streaming marks a refused call's result `policy_violation`; Copilot CLI ends a refused request
    `denied-…`; and some say it only in the refused call's result (TOOL_REFUSED). A program
    that says none of these gives an empty list, which is not a claim that nothing was refused. `unique=False`
    keeps every one, for counting."""
    out, ids = [], set()
    for e in events(stdout):
        for key in ("permission_denials", "denied_actions"):
            if isinstance(e.get(key), list):
                for d in e[key]:            # each turn's result may list the session's refusals so far
                    if isinstance(d, dict) and d.get("tool_use_id"):
                        if d["tool_use_id"] in ids:
                            continue
                        ids.add(d["tool_use_id"])
                    out.append(called(d))
        item = e.get("item") if isinstance(e.get("item"), dict) else {}
        if item.get("type") == "command_execution" and (
                str(item.get("status")).lower() in ("declined", "rejected", "denied")
                or item.get("status") == "failed" and REJECTED.search(str(item.get("aggregated_output") or "")[-2000:])):
            out.append(called(item))
        err = e.get("error") if isinstance(e.get("error"), dict) else {}
        if e.get("type") == "tool_result" and err.get("type") == "policy_violation":      # Gemini CLI, streaming
            out.append(called({"tool": e.get("tool_name") or e.get("tool_id") or "tool"}))
        data = e.get("data") if isinstance(e.get("data"), dict) else e
        kind = (data.get("result") or {}).get("kind") if isinstance(data.get("result"), dict) else None
        if e.get("type") == "permission.completed" and str(kind).startswith("denied"):     # Copilot CLI
            out.append(called(data.get("request") if isinstance(data.get("request"), dict) else data))
        out.append(tool_refusal(e))
        tools = e["stats"].get("tools") if isinstance(e.get("stats"), dict) else None
        by = tools.get("byName") if isinstance(tools, dict) else None
        for name, tool in (by.items() if isinstance(by, dict) else ()):
            n = _num(((tool or {}).get("decisions") or {}).get("reject")) if isinstance(tool, dict) else 0
            if n:
                out.append(f"{name} ({int(n)} time(s))")
    out = [x for x in out if x]
    return list(dict.fromkeys(out))[:50] if unique else out


SOFT_DENIED = re.compile(r"headless mode cannot prompt for|^! permission requested: .*auto-rejecting")


def soft_denials(stderr) -> list:
    """Calls Antigravity or OpenCode refused headless without asking. Each goes on, and says so only on stderr,
    one line each (agy: "... required approval that headless mode cannot prompt for, so ... auto-denied ...", from
    agy 1.5's own program text; OpenCode: "! permission requested: <action> (<what>); auto-rejecting")."""
    return [stream.redact(line)[:200] for line in (stderr or "").splitlines() if SOFT_DENIED.search(line)][:50]


def called(d) -> str:
    """One refused call as a short line: the tool and the command, path or address it was given, with what looks
    like a credential taken out (the line goes to the hub, on the task's thread)."""
    return stream.redact(_called(d))[:200]


def _called(d) -> str:
    if not isinstance(d, dict):
        return str(d)[:1000]
    name = next((str(d[k]) for k in ("tool_name", "tool", "name", "action", "step_type") if d.get(k)), "")
    for holder in (d, d.get("tool_input"), d.get("input"), d.get("tool_info"), d.get("args"), d.get("arguments"),
                   d.get("parameters")):
        if isinstance(holder, str):
            try:
                holder = json.loads(holder)
            except ValueError:
                continue
        if not isinstance(holder, dict):
            continue
        for k in ("command", "cmd", "file_path", "path", "url", "pattern"):
            v = holder.get(k)
            if v:
                v = " ".join(map(str, v)) if isinstance(v, list) else str(v)
                v = " ".join(v.split())
                return (f"{name}: {v}" if name and name != v else v)[:1000]
    return name[:1000] or json.dumps(d, sort_keys=True)[:1000]
