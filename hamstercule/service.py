"""A joined clone's standing agent in the background, kept running by what this machine has: a systemd user
service on Linux, a launchd agent on macOS, or else a plain background process (until the machine restarts).
`ham join` starts it when the person says yes; `ham agent --background` and `ham agent --stop` do it later."""
from __future__ import annotations

import hashlib
import os
import plistlib
import shutil
import signal
import subprocess
import sys
from pathlib import Path

from .ws import HamError

HERE = Path(__file__).resolve().parent.parent
HAM = HERE / "bin" / "ham"
UNIT = "ham-agent@.service"


def _run(*cmd) -> tuple:
    try:
        p = subprocess.run(list(cmd), capture_output=True, text=True, timeout=60)
        return p.returncode, (p.stderr or p.stdout).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, str(e)


def how() -> str:
    """How this machine keeps a program running: 'systemd', 'launchd' or 'process'."""
    if os.environ.get("HAM_BACKGROUND"):
        return os.environ["HAM_BACKGROUND"]
    if sys.platform == "darwin" and shutil.which("launchctl"):
        return "launchd"
    if shutil.which("systemctl") and _run("systemctl", "--user", "show-environment")[0] == 0:
        return "systemd"
    return "process"


def sandboxed() -> bool:
    """The agents run in bubblewrap when it is here (Linux): each can write only to its task's folder."""
    return sys.platform.startswith("linux") and bool(shutil.which("bwrap"))


def flags(harness="") -> list:
    return [*(["--sandbox"] if sandboxed() else []), *(["--harness", harness] if harness else [])]


def _instance(proj) -> str:
    p = subprocess.run(["systemd-escape", "--path", str(proj)], capture_output=True, text=True)
    if p.returncode:
        raise HamError(f"systemd-escape failed: {p.stderr.strip()}")
    return p.stdout.strip()


def _label(proj) -> str:
    return f"com.hamstercule.agent.{hashlib.sha1(str(proj).encode()).hexdigest()[:10]}"


def _plist(proj) -> Path:
    return Path("~/Library/LaunchAgents").expanduser() / f"{_label(proj)}.plist"


def start(proj, harness="", parallel=1) -> str:
    """Start the clone's standing agent in the background, to keep running. Returns what was done and how to stop."""
    proj = Path(proj).resolve()
    node = proj / ".ham-node"
    if not (node / "node.json").exists():
        raise HamError(f"{proj} is not a joined clone: `ham join` first")
    args = ["agent", "--parallel", str(parallel), *flags(harness)]
    path = os.environ.get("PATH", "")
    via = how()
    if via == "systemd":
        dest = Path("~/.config/systemd/user").expanduser()
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HERE / "deploy" / UNIT, dest / UNIT)
        env = node / "agent.env"
        env.write_text(f"HAM_PARALLEL={parallel}\nHAM_AGENT_FLAGS={' '.join(args[3:])}\nHAM_BIN={HAM}\nPATH={path}\n")
        os.chmod(env, 0o600)
        name = f"ham-agent@{_instance(proj)}.service"
        for cmd in (["daemon-reload"], ["enable", "--now", name], ["restart", name]):
            code, out = _run("systemctl", "--user", *cmd)
            if code:
                raise HamError(f"systemctl --user {' '.join(cmd)} failed: {out[-300:]}")
        user = os.environ.get("USER") or ""
        linger = _run("loginctl", "show-user", user, "-p", "Linger")[1].strip() == "Linger=yes"
        return (f"working in the background as the systemd service {name}"
                + ("" if linger else f" (it stops when you log out; to keep it running: sudo loginctl enable-linger {user})")
                + f".\n  logs: journalctl --user -u '{name}' -f\n  stop: ham agent --stop (in {proj})")
    if via == "launchd":
        plist = _plist(proj)
        plist.parent.mkdir(parents=True, exist_ok=True)
        log = node / "agent.log"
        with open(plist, "wb") as f:
            plistlib.dump({"Label": _label(proj), "ProgramArguments": [str(HAM), *args], "WorkingDirectory": str(proj),
                           "EnvironmentVariables": {"PATH": path}, "RunAtLoad": True, "KeepAlive": {"SuccessfulExit": False},
                           "StandardOutPath": str(log), "StandardErrorPath": str(log)}, f)
        uid = os.getuid()
        _run("launchctl", "bootout", f"gui/{uid}/{_label(proj)}")
        code, out = _run("launchctl", "bootstrap", f"gui/{uid}", str(plist))
        if code:
            code, out = _run("launchctl", "load", "-w", str(plist))
        if code:
            raise HamError(f"launchctl could not start it: {out[-300:]}")
        return (f"working in the background (launchd agent {_label(proj)}; it starts again when you log in).\n"
                f"  logs: {log}\n  stop: ham agent --stop (in {proj})")
    stop(proj, quiet=True)
    log = node / "agent.log"
    with open(log, "ab") as f:
        p = subprocess.Popen([str(HAM), *args], cwd=proj, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                             start_new_session=True)
    (node / "agent.pid").write_text(str(p.pid))
    return (f"working in the background (process {p.pid}; it does not start again after a restart: run "
            f"`ham agent --background` in {proj} then).\n  logs: {log}\n  stop: ham agent --stop (in {proj})")


def stop(proj, quiet=False) -> str:
    """Stop the clone's background agent, whichever way it was started, and take it away. Its tasks go back."""
    proj = Path(proj).resolve()
    node, done = proj / ".ham-node", []
    if shutil.which("systemctl") and shutil.which("systemd-escape"):
        name = f"ham-agent@{_instance(proj)}.service"
        if _run("systemctl", "--user", "is-enabled", name)[0] == 0 or _run("systemctl", "--user", "is-active", name)[0] == 0:
            _run("systemctl", "--user", "disable", "--now", name)
            done.append(f"stopped the service {name}")
        (node / "agent.env").unlink(missing_ok=True)
    if _plist(proj).exists():
        _run("launchctl", "bootout", f"gui/{os.getuid()}/{_label(proj)}")
        _plist(proj).unlink()
        done.append(f"stopped the launchd agent {_label(proj)}")
    pid_file = node / "agent.pid"
    if pid_file.exists():
        try:
            os.kill(int(pid_file.read_text()), signal.SIGTERM)
            done.append(f"stopped process {pid_file.read_text().strip()}")
        except (OSError, ValueError):
            pass
        pid_file.unlink()
    if not done and not quiet:
        return "nothing was working in the background here"
    return "; ".join(done)
