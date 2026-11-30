"""Headless agents: one task, one agent process (Claude Code, Codex, Antigravity, Gemini CLI, OpenCode or a
command of the member's own), optionally inside a sandbox.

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
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from . import stream
from .ws import HamError


@dataclass(frozen=True)
class Harness:
    """One agent program. `args` are its flags outside the sandbox; inside it, `strip` (flags that take one
    value) go and `bypass` comes in: the sandbox is the limit, so the program asks nobody. `state` are the
    directories under the home directory where it keeps its login and records (writable in the sandbox), except
    `guarded`: what a later session of it outside the sandbox would load or run. `copies` are files under the
    home directory it rewrites as it runs, given a private copy for each agent.
    `run` is the command line after the program: `{prompt}` is the task's prompt and `{args}` stands for its flags,
    then `add_dir` for each other place it may write, `model` and `effort` (each a flag with `{}` for the value)."""
    name: str
    exe: str
    family: str                     # whose models it runs: a check by another family sees more
    run: tuple = ("{args}", "{prompt}")
    model: tuple = ()
    effort: tuple = ()
    add_dir: str = ""
    args: tuple = ()
    bypass: tuple = ()
    strip: tuple = ()
    unset: tuple = ()               # `-c key=value` settings of its own sandbox, dropped inside ours
    runs: tuple = ()                # any of these in its flags lets it run commands unattended
    state: tuple = ()
    read: tuple = ()                # directories under the home directory it reads and must not change
    guarded: tuple = ()
    copies: tuple = ()
    efforts: dict = field(default_factory=dict)     # the task's effort -> the program's word for it; empty: none
    note: str = ""                  # said when its agents may not be able to run commands outside the sandbox
    always_runs: bool = False       # it runs commands headless whatever its flags (no approval step of its own)
    env: dict = field(default_factory=dict)         # set for every agent it runs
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
UNCONFINED = ("runs every command it is asked to, with no sandbox of its own: outside --sandbox a task's agent can "
              "do anything this user can")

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
            args=("--permission-mode", "acceptEdits"), bypass=("--permission-mode", "bypassPermissions"),
            strip=("--permission-mode",),
            runs=("bypassPermissions", "--dangerously-skip-permissions", "--allowedTools", "--allowed-tools"),
            state=("$CLAUDE_CONFIG_DIR|~/.claude",),
            guarded=("settings.json", "settings.local.json", "CLAUDE.md", "hooks", "plugins", "skills", "agents",
                     "commands", "keybindings.json"),
            copies=("~/.claude.json",), efforts=CLAUDE_EFFORTS),
    # Codex runs commands in a sandbox of its own, so outside ours it can work unattended as shipped. Inside ours
    # its own cannot nest, and its flag for that case says what it is for: "environments that are externally
    # sandboxed". The mode is set with `-c sandbox_mode=…`, not `--sandbox`: in Codex 0.172 the flag made it ignore
    # `network_access`, and a task's agent must reach the hub (`ham approach`, `ham notes`).
    # `codex exec --json` streams already; a session is resumed with `exec … resume <id>`, the flags before `resume`.
    Harness("codex", "codex", "gpt",
            run=("exec", "--json", "--skip-git-repo-check", "{args}", "--", "{prompt}"), add_dir="--add-dir",
            stream="codex",
            resume=("exec", "--json", "--skip-git-repo-check", "{args}", "resume", "{session}", "--", "{prompt}"),
            model=("-m", "{}"), effort=("-c", 'model_reasoning_effort="{}"'),
            args=("-c", 'sandbox_mode="workspace-write"', "-c", "sandbox_workspace_write.network_access=true",
                  "-c", 'web_search="live"'),     # headless, it does not search the web unless told to
            bypass=("--dangerously-bypass-approvals-and-sandbox",), strip=("--sandbox", "-s"), unset=("sandbox_",),
            runs=("workspace-write", 'sandbox_mode="workspace-write"', "danger-full-access",
                  'sandbox_mode="danger-full-access"', "--dangerously-bypass-approvals-and-sandbox",
                  "--full-auto", "--yolo"),
            state=("$CODEX_HOME|~/.codex",),
            guarded=("config.toml", "hooks.json", "AGENTS.md", "AGENTS.override.md", "rules", "skills", "prompts",
                     "plugins", "agents"),
            efforts={"low": "low", "medium": "medium", "high": "high", "xhigh": "xhigh", "max": "xhigh"}),
    # Antigravity's CLI replaced Gemini CLI in 2026. Headless, it runs in its own `auto` mode where the machine
    # supports it, which runs commands in its terminal sandbox and refuses, without asking, those it judges risky.
    # Its print mode waits without limit unless told otherwise (`--print-timeout`, 0s by default): streaming, it is
    # given the task's own limit, a minute early, so that it ends its turn and reports before the node ends it.
    Harness("agy", "agy", "gemini",
            run=("-p", "{prompt}", "--output-format", "json", "{args}"), model=("--model", "{}"), effort=("--effort", "{}"),
            stream="agy",
            streamed=("-p", "{prompt}", "--output-format", "stream-json", "--print-timeout", "{timeout}", "{args}"),
            resume=("-p", "{prompt}", "--output-format", "stream-json", "--print-timeout", "{timeout}",
                    "--conversation", "{session}", "{args}"),
            bypass=("--dangerously-skip-permissions",), strip=("--mode",),
            runs=("--dangerously-skip-permissions",),
            state=("~/.gemini",),
            guarded=("config", "AGENTS.md", "GEMINI.md", "skills", "antigravity-cli/settings.json",
                     "antigravity-cli/skills", "antigravity-cli/keybindings.json", "settings.json", "extensions",
                     "commands"),
            efforts=CLAUDE_EFFORTS,
            note="agy decides for itself which commands it runs headless (its `auto` mode); it refuses the ones it "
                 "judges risky without asking, and a task may then be handed in incomplete. --sandbox removes that"),
    Harness("gemini", "gemini", "gemini",
            run=("-p", "{prompt}", "--output-format", "json", "{args}"), model=("--model", "{}"),
            args=("--approval-mode", "auto_edit"), bypass=("--approval-mode", "yolo"), strip=("--approval-mode",),
            runs=("yolo", "--approval-mode=yolo", "--yolo", "-y"),
            state=("~/.gemini",),
            guarded=("settings.json", "GEMINI.md", "AGENTS.md", "commands", "extensions", "skills", "config",
                     "trustedFolders.json", "antigravity-cli/settings.json"),
            note="as shipped, Gemini CLI agents may edit files but run no command; use --sandbox"),
    # OpenCode talks to a background service unless told otherwise, and that service would run the agent's
    # commands outside the sandbox: so every agent gets a private one.
    Harness("opencode", "opencode", "opencode",
            run=("run", "--format", "json", "{args}", "{prompt}"), model=("--model", "{}"),
            args=("--standalone",), bypass=("--standalone", "--auto"),
            runs=("--auto",),
            state=("~/.local/share/opencode", "~/.local/state/opencode", "~/.cache/opencode"),
            read=("~/.config/opencode",),
            note="as shipped, OpenCode agents run with OpenCode's own permission settings; use --sandbox"),
    # The programs below were set up from their published documentation (2026-11) and have not been run here.
    Harness("pi", "pi", "pi", always_runs=True,
            run=("-p", "{prompt}", "--mode", "json", "{args}"), model=("--model", "{}"), effort=("--thinking", "{}"),
            state=("$PI_CODING_AGENT_DIR|~/.pi/agent",),
            guarded=("settings.json", "models.json", "mcp.json", "keybindings.json", "trust.json", "AGENTS.md",
                     "AGENTS.override.md", "CLAUDE.md", "SYSTEM.md", "APPEND_SYSTEM.md", "extensions", "skills",
                     "prompts", "themes"),
            efforts=CLAUDE_EFFORTS, note="pi " + UNCONFINED),
    Harness("omp", "omp", "pi", always_runs=True,           # oh-my-pi: pi's fork, approving everything by default
            run=("-p", "{prompt}", "--mode", "json", "{args}"), model=("--model", "{}"), effort=("--thinking", "{}"),
            bypass=("--yolo",), state=("~/.omp/agent",),
            guarded=("config.yml", "models.yml", "mcp.json", "extensions", "skills", "rules", "AGENTS.md", "CLAUDE.md"),
            efforts=CLAUDE_EFFORTS, note="omp " + UNCONFINED),
    # Hermes judges each command with a model call of its own headless: ordinary ones run, dangerous ones are
    # refused. Its program lives in its own directory (hermes-agent/), which an agent must not rewrite.
    Harness("hermes", "hermes", "hermes", always_runs=True,
            run=("chat", "-q", "{prompt}", "--oneshot", "--format", "stream-json", "{args}"), model=("-m", "{}"),
            bypass=("--yolo",), state=("$HERMES_HOME|~/.hermes",),
            guarded=("config.yaml", ".env", "SOUL.md", "memories", "skills", "plugins", "hooks", "cron",
                     "hermes-agent"),
            note="Hermes runs the commands its own check judges safe, with no sandbox of its own, and refuses the "
                 "rest without asking; use --sandbox"),
    Harness("cursor", "cursor-agent", "cursor",
            run=("-p", "{prompt}", "--output-format", "json", "--trust", "{args}"), model=("--model", "{}"),
            bypass=("--force", "--sandbox", "disabled"), strip=("--sandbox",),
            runs=("--force", "--yolo", "-f"), state=("$CURSOR_CONFIG_DIR|~/.cursor", "~/.config/cursor"),
            read=("~/.agents",),
            guarded=("cli-config.json", "mcp.json", "hooks.json", "sandbox.json", "skills", "rules", "extensions",
                     "cli.json"),
            note="as shipped, Cursor's agent runs only the commands its allow-list or its own sandbox permits, and "
                 "refuses the rest headless; use --sandbox"),
    Harness("copilot", "copilot", "copilot",
            run=("-p", "{prompt}", "--output-format", "json", "--no-ask-user", "{args}"), model=("--model", "{}"),
            effort=("--effort", "{}"), efforts=CLAUDE_EFFORTS,
            bypass=("--allow-all", "--no-sandbox"), strip=("--sandbox",),
            runs=("--allow-all", "--yolo", "--allow-all-tools", "--allow-tool"),
            state=("$COPILOT_HOME|~/.copilot",), read=("~/.agents",),
            guarded=("settings.json", "mcp-config.json", "lsp-config.json", "permissions-config.json", "providers.json",
                     "copilot-instructions.md", "instructions", "agents", "skills", "hooks", "extensions",
                     "installed-plugins"),
            note="as shipped, Copilot CLI agents run no command they were not allowed; use --sandbox"),
    Harness("qwen", "qwen", "qwen",
            run=("-p", "{prompt}", "--output-format", "json", "{args}"), model=("-m", "{}"),
            bypass=("--approval-mode", "yolo"), strip=("--approval-mode",), runs=("yolo", "--yolo"),
            state=("$QWEN_HOME|~/.qwen",),
            guarded=("settings.json", ".env", "QWEN.md", "AGENTS.md", "extensions", "skills", "agents", "commands",
                     "hooks"),
            note="as shipped, Qwen Code decides with its own approval mode which commands run headless; use --sandbox"),
    Harness("droid", "droid", "factory",
            run=("exec", "-o", "json", "{args}", "{prompt}"), model=("-m", "{}"), effort=("-r", "{}"),
            efforts=CLAUDE_EFFORTS, args=("--auto", "medium"), bypass=("--skip-permissions-unsafe",), strip=("--auto",),
            runs=("high", "--skip-permissions-unsafe"), state=("~/.factory",),
            guarded=("settings.json", "settings.local.json", "mcp.json", "hooks.json", "AGENTS.md", "specs", "skills",
                     "droids", "commands"),
            note="at `--auto medium` Droid stops at a command it rates riskier, and the task ends there; use "
                 "--sandbox, or `[drive.droid] args = [\"--auto\", \"high\"]`"),
    Harness("kimi", "kimi", "kimi", always_runs=True,
            run=("-p", "{prompt}", "--output-format", "stream-json", "{args}"), model=("-m", "{}"),
            state=("$KIMI_CODE_HOME|~/.kimi-code",), read=("~/.agents",),
            guarded=("config.toml", "tui.toml", "mcp.json", "AGENTS.md", "skills", "plugins", "bin"),
            note="Kimi Code " + UNCONFINED),
    Harness("goose", "goose", "goose", always_runs=True, env={"GOOSE_MODE": "auto"},
            run=("run", "--no-session", "--output-format", "json", "{args}", "-t", "{prompt}"), model=("--model", "{}"),
            state=("~/.local/share/goose", "~/.local/state/goose"), read=("~/.config/goose", "~/.agents"),
            note="Goose " + UNCONFINED),
    Harness("amp", "amp", "amp", always_runs=True,
            run=("-x", "{prompt}", "--stream-json", "{args}"), model=("--model", "{}"),
            state=("~/.local/share/amp", "~/.cache/amp"), read=("~/.config/amp", "~/.config/agents", "~/.agents"),
            note="Amp " + UNCONFINED),
    # Crush keeps its state and pasted API keys in one file, and runs any `$(...)` in it when it starts: each
    # agent gets a private copy of it.
    Harness("crush", "crush", "crush", always_runs=True,
            run=("run", "-q", "{args}", "{prompt}"), model=("-m", "{}"), effort=("--reasoning-effort", "{}"),
            efforts=TO_HIGH, state=("~/.local/share/crush",), read=("~/.config/crush", "~/.agents"),
            copies=("~/.local/share/crush/crush.json",), note="Crush " + UNCONFINED),
)}

ALIASES = {"claude-code": "claude", "claude_code": "claude", "antigravity": "agy", "antigravity-cli": "agy",
           "gemini-cli": "gemini", "oh-my-pi": "omp", "hermes-agent": "hermes", "cursor-agent": "cursor",
           "cursor-cli": "cursor", "copilot-cli": "copilot", "github-copilot": "copilot", "qwen-code": "qwen",
           "factory": "droid", "kimi-code": "kimi", "kimi-cli": "kimi"}

SCRIPTS = (".sh", ".bash", ".zsh", ".py", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl")
# Programs and runtimes people install under their home directory, readable to a sandboxed agent so that it can
# do what its program does outside: run node and npx, uv tools, MCP servers, a browser for Playwright. Only the
# programs: none of these holds a login (Cargo's and uv's credentials stay out).
TOOLCHAINS = ("~/.local/bin", "~/.local/lib", "~/.local/share/uv/tools", "~/.local/share/uv/python", "~/.nvm",
              "~/.bun", "~/.deno", "~/.cargo/bin", "~/.rustup", "~/.pyenv", "~/go/bin", "~/.npm-global", "~/.volta",
              "~/.local/share/pnpm", "~/.local/share/fnm", "~/.cache/ms-playwright", "~/.cache/puppeteer")
CACHES = ("~/.cache", "~/.npm")       # writable, but the node's own: downloads made by one task serve the next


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
                       args=tuple(words[1:]), runs=("{prompt}",),
                       note="a command of your own runs exactly as given: whether it can run commands unattended "
                            "is up to its flags")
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
    """The program to start and its flags outside the sandbox. A run's config.toml may set them: `[drive]
    claude` and `args` for Claude Code, as before, and `[drive.<program>] exe` and `args` for the others."""
    cfg = ws.cfg["drive"]
    if h.name == "claude":
        exe, args = cfg.get("claude", h.exe), cfg.get("args", list(h.args))
    elif h.name not in HARNESSES:                # a command of the member's own: exactly as they gave it
        return [h.exe], list(h.args)
    else:
        mine = cfg.get(h.name) if isinstance(cfg.get(h.name), dict) else {}
        exe, args = mine.get("exe", h.exe), mine.get("args", list(h.args))
    base = exe if isinstance(exe, list) else shlex.split(exe)
    return base, list(args)


def can_run_commands(args, h: Harness | None = None) -> bool:
    """Do these flags let a headless agent run a command at all? For Claude Code: without an allow-list or a
    bypass, every shell command needs an approval nobody is there to give (unless the machine's own Claude Code
    settings allow it)."""
    h = h or HARNESSES["claude"]
    words = set(map(str, args))
    return h.always_runs or bool(words & set(h.runs)) or any(r in w for r in h.runs if r.startswith("{") for w in words)


UNATTENDED = ("as [drive] args stand, a task's agent may edit files but is refused every command it tries to run "
              "(the evaluator, `ham check`), unless this machine's Claude Code settings allow them. Use "
              "`--sandbox` (agents may do anything, inside a sandbox that can write only to their task's worktree), or put "
              "an allow-list in [drive] args (config.toml has an example)")


def unattended_warning(ws, h: Harness) -> str | None:
    """What to tell a member whose agents, outside the sandbox, may be refused the commands their tasks need."""
    _, args = flags(ws, h)
    if can_run_commands(args, h):
        return None
    if h.name == "claude":
        return UNATTENDED
    return h.note or f"with these flags {h.name} agents may not be able to run commands unattended; use --sandbox"


def expand(spec) -> list:
    """`$VAR|~/path`: the directory the variable names, or else the path."""
    out = []
    for alt in spec.split("|"):
        if alt.startswith("$"):
            v = os.environ.get(alt[1:])
            if v:
                return [Path(v)]
            continue
        out.append(Path(os.path.expanduser(alt)))
    return out[:1]


def installed(exe) -> list:
    """What a sandboxed agent must be able to read to start a program installed under the home directory: the
    directory it is found in, the package it belongs to, and the interpreter a script of it starts with (an
    npm-installed CLI under nvm, a uv tool, a native install under ~/.local/share)."""
    home = Path.home()
    found = shutil.which(exe) if exe else None
    if not found:
        return []
    out = set()
    first, real = Path(found), Path(found).resolve()

    def keep(p):
        if p and home in Path(p).parents:
            out.add(Path(p))

    keep(first.parent)
    keep(real.parent)
    for d in real.parents:                      # the package or environment the program belongs to
        if home not in d.parents:
            break
        if (d / "package.json").exists() or (d / "pyvenv.cfg").exists() or (d / "Cargo.toml").exists():
            keep(d)
            cfg = d / "pyvenv.cfg"
            if cfg.exists():                    # a virtual environment's interpreter lives elsewhere
                for line in cfg.read_text().splitlines():
                    if line.split("=")[0].strip() == "home":
                        keep(Path(line.split("=", 1)[1].strip()).parent)
            if (d / "package.json").exists():
                break
    try:
        with real.open("rb") as f:
            head = f.readline(200).decode(errors="replace")
    except OSError:
        head = ""
    if head.startswith("#!"):                   # a script: the interpreter it names, wherever that is
        words = head[2:].split()
        interp = words[1] if words and Path(words[0]).name == "env" and len(words) > 1 else (words[0] if words else "")
        if interp:
            path = shutil.which(interp) or interp
            keep(Path(path).parent)
            keep(Path(path).resolve().parent.parent)
    return sorted(out)


def sandbox(cwd, read=(), write=(), pins=(), config=None, h: Harness | None = None, cache=None) -> list:
    """The command prefix that runs an agent inside bubblewrap. The system is read-only, the home directory and
    /tmp are empty, the network is as it is. Readable besides: `read`. Writable: `cwd` (the task's worktree) and
    `write`. `pins` stay read-only inside what is writable. The agent program's own directories are writable,
    because it keeps its login and its transcripts there, except for the parts a later session would load or
    run (and any script in them), which are made empty first where they are missing; a file it rewrites as it
    runs is a private copy at `config`.
    What this does not keep in: whatever the agent can read (the clone, the node's token, its own login) can
    leave over the network, and it can still write transcripts and new files into its program's directory."""
    if not shutil.which("bwrap"):
        raise HamError("--sandbox needs bubblewrap (the `bwrap` command), which is not installed here")
    h = h or HARNESSES["claude"]
    home = Path.home()
    ro = lambda path: ["--ro-bind", str(path), str(path)] if Path(path).exists() else []
    rw = lambda path: ["--bind", str(path), str(path)] if Path(path).exists() else []
    out = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--tmpfs", str(home)]
    if cache:                           # caches first: the toolchains under ~/.cache are mounted inside them
        for spec in CACHES:
            mine = Path(cache) / Path(spec).name.lstrip(".")
            for p in (Path(cache), mine):   # in var/, which an earlier agent could write: a link left there would
                if p.is_symlink() or p.exists() and not p.is_dir():     # mount what it points at, writable
                    p.unlink()
            mine.mkdir(parents=True, exist_ok=True)
            out += ["--bind", str(mine), os.path.expanduser(spec)]
    for spec in TOOLCHAINS:
        out += ro(os.path.expanduser(spec))
    for path in read:
        out += ro(path)
    for spec in h.read:
        for path in expand(spec):
            out += ro(path)
    for spec in h.state:
        for state in expand(spec):
            out += rw(state)
            for name in h.guarded:
                if state.is_dir():
                    hold(state / name)
                out += ro(state / name)
            if state.is_dir():                  # a script there is something a hook of a later session may run
                for f in state.iterdir():
                    if f.is_file() and (f.suffix in SCRIPTS or os.access(f, os.X_OK)):
                        out += ro(f)
    if config and h.copies:
        top = Path(os.path.expanduser(h.copies[0]))
        if top.exists():                # the copy is in var/, where an agent could have left a link by its name
            Path(config).unlink(missing_ok=True)
            with os.fdopen(os.open(config, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "wb") as f:
                f.write(top.read_bytes())
            out += ["--bind", str(config), str(top)]
    for path in [cwd, *write]:
        out += rw(path)
    for path in pins:
        out += ro(path)
    return [*out, "--die-with-parent", "--chdir", str(cwd)]


DIRS = {"hooks", "plugins", "skills", "agents", "rules", "prompts", "commands", "extensions", "memories", "cron",
        "specs", "bin", "themes", "modes"}     # guarded names that are directories in every program that has them


def hold(path):
    """Make a guarded path that is not there yet, so that it can be mounted read-only: otherwise an agent could
    create it (a CLAUDE.md, a hooks directory) and a later session outside the sandbox would load what it wrote.
    bubblewrap would leave an empty file there anyway, as the place to mount on. A name with a suffix is a file,
    empty (`{}` for JSON: no settings); a name without one is an empty directory."""
    path = Path(path)
    if os.path.lexists(path):
        return
    if not (path.suffix or path.name.startswith(".") or path.name in DIRS):
        return                          # a name that could be either (`config`): making the wrong kind of thing
    try:                                # would break the program outside the sandbox too, so it is left alone
        if path.suffix or path.name.startswith("."):
            path.parent.mkdir(parents=True, exist_ok=True)
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "w") as f:
                f.write("{}" if path.suffix == ".json" else "")
        else:
            path.mkdir(parents=True)
    except FileExistsError:             # another agent starting at the same moment made it
        pass


def mcp_commands(h: Harness) -> list:
    """The programs a Claude Code session starts as MCP servers: a sandboxed agent must be able to start them."""
    if h.name != "claude":
        return []
    try:
        d = json.loads(Path(os.path.expanduser("~/.claude.json")).read_text())
    except (OSError, ValueError):
        return []
    servers = list((d.get("mcpServers") or {}).values())
    for proj in (d.get("projects") or {}).values():
        servers += list(((proj or {}).get("mcpServers") or {}).values())
    return [str(x["command"]) for x in servers if isinstance(x, dict) and x.get("command")]


def command(h: Harness, base, args, prompt, model=None, effort=None, write=(), line=None, values=None) -> list:
    """The whole command line that runs one task headless. `line` is the program's command line to use (`run`
    unless said), and `values` fills its other places (`{session}`, `{timeout}`)."""
    if h.name not in HARNESSES:     # a command of the member's own: the words as given, with the prompt put in
        words = [w.replace("{prompt}", prompt).replace("{model}", model or "") for w in args]
        return [*base, *(w for w in words if w)]
    fill = lambda spec, value: [w.replace("{}", str(value)) for w in spec] if spec and value else []
    flags = [*args, *(x for d in write if h.add_dir for x in (h.add_dir, str(d))),
             *fill(h.model, model), *fill(h.effort, effort)]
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


STEER_MAX = 5           # notes given to one running agent; any more reach it the ordinary way, after a tool call


def run_task(ws, task, logs=None, box=None, stop=None, h: Harness | None = None, write=(), activity=None, steer=None,
             resume=None, started=None) -> str:
    """Run one task as a headless agent. Its log (what the agent said, turns, usage, refused calls) goes to
    `logs`, or to the workspace's own logs/. With `box` ({"read": [...], "write": [...]}) it runs inside the
    sandbox and with no permission prompts: the sandbox is the limit. `write` is where else, outside the
    sandbox, an agent program that confines itself may write. `stop` is an event: once it is set the agent is
    ended, because nobody is waiting for its work any more.
    A program that streams what it does (`[drive] stream`, on as shipped) is read while it works. `activity` (a
    stream.Activity) collects a summary of its calls for the hub. A run whose last `loop_window` tool calls hold
    one call with one result `loop_repeats` times is ended as stuck. `started` is told the process (`pid`,
    `start`) and the session's id as soon as each is known, so that a run cut off by a crash can be carried on:
    `resume` is such a session's id. `steer`, for a program that reads messages while it works, has `due()`, the
    urgent notes to give it now as [(ids, text)], and `delivered(ids)`, called once the program has read them."""
    h = h or HARNESSES["claude"]
    cfg = ws.cfg["drive"]
    streaming = bool(h.stream) and h.name in HARNESSES and cfg.get("stream", True) is not False
    base, args, copy = *flags(ws, h), None
    if box is not None:
        for flag in h.strip:
            while flag in args:
                i = args.index(flag)
                del args[i:i + 2]
        for i in reversed(range(len(args) - 1)):
            if args[i] == "-c" and any(str(args[i + 1]).startswith(u) for u in h.unset):
                del args[i:i + 2]
        seen = [p for exe in (base[0], "rsrc", "yt-dlp", "deno", "ham", *mcp_commands(h)) for p in installed(exe)]
        # The node runs git in this worktree afterwards, outside the sandbox: what tells git where its
        # repository and hooks are must not be the agent's to rewrite.
        pins = [g for g in [ws.root / ".git", *ws.p("trees").glob("*/.git")] if g.exists()]
        if box.get("write") and h.copies:       # this agent's own copy of the config, gone when it is done
            copy = Path(box["write"][0]) / f"{h.name}.{task['id']}.{task['attempt']}.json"
        cache = Path(box["write"][0]) / "home-cache" if box.get("write") else None
        base = [*sandbox(ws.root, [*box.get("read", []), *seen], box.get("write", []), pins, copy, h, cache), *base]
        args += [f for f in h.bypass if f not in args]
        write = ()
    model, effort = task_model(h, task)
    resumed = bool(streaming and resume and h.resume)
    line = h.resume if resumed else (h.streamed or h.run) if streaming else h.run
    session = resume if resumed else str(uuid.uuid4()) if "{session}" in line else None
    limit = ws.cfg["drive"]["task_timeout"]
    prompt = carry_on(task) if resumed else first_words(h, task)
    piped = streaming and h.stdin               # the prompt, and any note after it, go on stdin
    cmd = command(h, base, args, prompt, model, effort, write, line,
                  {"session": session, "timeout": f"{max(60, int(limit) - 60)}s"})
    log = new_log(Path(logs) if logs else ws.p("logs"), f"{task['id']}.{task['attempt']}")
    errs = log.with_suffix(".err")
    t0, limited, denied, feed = time.time(), None, [], None
    reader = stream.Stream(h.stream, activity, int(cfg.get("loop_repeats", 3) or 0),
                           int(cfg.get("loop_window", 5) or 5), root=ws.root) if streaming else None
    try:
        # The agent's report goes to files, not pipes: a process it leaves running (`server &`) would hold a pipe
        # open long after the agent is done, and a long report would sit in memory as it came. A streaming one is
        # read back from its file as it grows.
        with open(log, "x+b") as fo, open(errs, "x+b") as fe, open(log, "rb") as tail:
            p = subprocess.Popen(cmd, cwd=ws.root, stdout=fo, stderr=fe,
                                 env={**os.environ, **h.env, "HAM_ROOT": str(ws.root)},   # `ham` finds the task
                                                                                          # from anywhere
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
                        reader.feed(tail.read())
                        if reader.session and reader.session != session:
                            session = reader.session
                            if started:
                                started(session=session)
                        for u in [u for u in sent if u in reader.acked]:
                            steer.delivered(sent.pop(u))
                        if feed and reader.results:
                            # A turn has ended. With its input closed, the program finishes what it still has (another
                            # turn that a background task starts, a note it has read) and exits: the first result is not
                            # always the last, so the run is over when the process is, not before.
                            feed.close()
                        elif feed and steer and given < STEER_MAX:
                            for ids, text in steer.due()[:STEER_MAX - given]:
                                u = str(uuid.uuid4())
                                feed.put(stream.user_message(text, u))
                                sent[u], given = ids, given + 1
                    if ended(p):
                        note = ""
                    elif reader is not None and reader.loop:
                        note = f"stopped: {reader.loop}"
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
                limited = usage_limit(out, err, p.returncode)
                denied = list(dict.fromkeys(denials(out) + soft_denials(err)))
                # Antigravity exits 0 when its turn did not succeed too (cancelled, interrupted, a call refused
                # headless): its result's status says how the turn ended.
                status = str(reader.status or "") if reader is not None and h.stream == "agy" else ""
                ok = p.returncode == 0 and (not status or status.upper() == "SUCCESS")
                note = ("ok" if ok else f"exit {p.returncode}" if p.returncode else f"ended {status}") + usage(out)
                if denied:
                    note += "; refused: " + "; ".join(denied[:5]) + (" …" if len(denied) > 5 else "")
    except OSError as e:
        note = f"could not start: {e}"
    finally:
        if feed:
            feed.close()
        if copy:
            copy.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            if errs.stat().st_size == 0:
                errs.unlink()
    if limited:
        note += f"; usage limit reached, {limited['say']}"
    line = f"{task['id']} {note} ({time.time() - t0:.0f}s)"
    return Done(line, limited, denied, loop=reader.loop if reader is not None else None, session=session)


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
    if h.name not in HARNESSES or not path:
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
    def __new__(cls, line, limited=None, denied=(), loop=None, session=None):
        s = super().__new__(cls, line)
        s.limited = limited
        s.denied = list(denied)
        s.loop, s.session = loop, session
        return s


LIMIT = re.compile(r"usage limit|hit your (usage )?limit|out of (usage|credits)|quota (exceeded|exhausted)|"
                   r"RESOURCE_EXHAUSTED|rate[- ]limit(ed)? (reached|exceeded)|exceeded your current quota", re.I)


def usage_limit(out, err, code, now=None) -> dict | None:
    """Did the agent stop because its account ran out of usage? Only a run that failed is asked, so a task that
    is about rate limits is not mistaken for one. Returns when to try again: the reset time the program gave
    (Claude Code reports `usage limit reached|<unix time>`), or half an hour from now."""
    now = now or time.time()
    failed = code != 0
    for e in events(out)[-1:]:          # the last report of the run says how it ended
        failed = failed or bool(e.get("is_error") or str(e.get("status", "")).lower() == "error"
                                or e.get("stopReason") == "error" or (e.get("metadata") or {}).get("status") == "error")
    if not failed:
        return None
    text = f"{out or ''}\n{err or ''}"
    if not LIMIT.search(text):
        return None
    m = re.search(r"limit[^|\n]{0,40}\|(\d{10})", text)
    until = int(m.group(1)) if m and int(m.group(1)) > now else int(now + 1800)
    return {"until": until, "say": "taking no task until " + time.strftime("%H:%M", time.localtime(until))}


def events(stdout) -> list:
    """An agent's report as a list of JSON objects: one object, an array of them (Qwen Code), or one per line."""
    try:
        d = json.loads(stdout)
        return [d] if isinstance(d, dict) else [e for e in d if isinstance(e, dict)] if isinstance(d, list) else []
    except (ValueError, TypeError):
        out = []
        for line in (stdout or "").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict):
                out.append(e)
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
    totals = [e for e in evs if e.get("type") == "result"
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


def denials(stdout, unique=True) -> list:
    """The calls an agent program says it refused its agent for lack of permission, each as a short line (the
    command, or the tool and what it was given), without repeats. Each program says it its own way, when at all:
    Claude Code lists `permission_denials` on its result; Antigravity's result has a `denied_actions` field (found
    in its program, not yet seen in a run); Codex reports a command it declined, or one that failed with output
    saying the approval settings rejected it; Gemini CLI counts rejected calls per tool in `stats`. A program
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
        tools = e["stats"].get("tools") if isinstance(e.get("stats"), dict) else None
        by = tools.get("byName") if isinstance(tools, dict) else None
        for name, tool in (by.items() if isinstance(by, dict) else ()):
            n = _num(((tool or {}).get("decisions") or {}).get("reject")) if isinstance(tool, dict) else 0
            if n:
                out.append(f"{name} ({int(n)} time(s))")
    out = [x for x in out if x]
    return list(dict.fromkeys(out))[:50] if unique else out


SOFT_DENIED = re.compile(r"headless mode cannot prompt for")


def soft_denials(stderr) -> list:
    """Calls Antigravity refused headless without asking. It goes on and exits 0, and says so only on stderr, one
    line each ("... required approval that headless mode cannot prompt for, so ... auto-denied ..."; the wording
    is from agy 1.5's own program text, not its documentation)."""
    return [" ".join(line.split())[:200] for line in (stderr or "").splitlines() if SOFT_DENIED.search(line)][:50]


def called(d) -> str:
    """One refused call as a short line: the tool and the command, path or address it was given."""
    if not isinstance(d, dict):
        return str(d)[:200]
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
                return (f"{name}: {v}" if name and name != v else v)[:200]
    return name[:200] or json.dumps(d, sort_keys=True)[:200]
