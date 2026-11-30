"""Putting Hamstercule's skills and its notes hook where each agent program looks for them.

The skills in `skills/` are plain SKILL.md files in the shared Agent Skills format, written for any agent program.
Claude Code loads them through the plugin; every other program reads them from a directory of its own, or from
the shared `~/.agents/skills` that many of them read. `ham skills install` writes a copy for each program found
here, with the path of this `ham` filled in and the names made unique (`hamstercule-work`).

The hook hands a working agent the notes others left on its task, within a tool call or two. Claude Code, Codex
and Gemini CLI run a command after each tool call and pass what it prints back to the agent in the same shape
(`hookSpecificOutput.additionalContext`), so one script serves all three. The other programs read notes when
their task's instructions tell them to (`ham notes`, `ham check`). An urgent note can reach a Claude Code agent
sooner, written into its running session by its node (node.Steer); the hook leaves out the ones it has had."""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

from .ws import HamError

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"
MARK = ".hamstercule"

# Where each program reads skills from. Many read the shared ~/.agents/skills; one copy there serves them all, and a
# second copy in their own directory would only make two skills of one name.
SHARED = "~/.agents/skills"
SKILL_DIRS = {
    "codex": SHARED, "cursor": SHARED, "copilot": SHARED, "goose": SHARED, "amp": SHARED, "kimi": SHARED,
    "crush": SHARED, "opencode": SHARED,
    "claude": "$CLAUDE_CONFIG_DIR/skills|~/.claude/skills",       # only without the plugin, which has them already
    "agy": "~/.gemini/config/skills", "gemini": "~/.gemini/skills", "pi": "$PI_CODING_AGENT_DIR/skills|~/.pi/agent/skills",
    "omp": "~/.omp/agent/skills", "hermes": "$HERMES_HOME/skills|~/.hermes/skills", "qwen": "$QWEN_HOME/skills|~/.qwen/skills",
    "droid": "~/.factory/skills",
}


def where(spec) -> Path:
    for alt in spec.split("|"):
        m = re.match(r"\$(\w+)(.*)", alt)
        if m:
            if os.environ.get(m.group(1)):
                return Path(os.environ[m.group(1)] + m.group(2))
            continue
        return Path(os.path.expanduser(alt))
    raise HamError(f"no place for {spec}")


def programs_here() -> list:
    from . import drive
    return [n for n, h in drive.HARNESSES.items() if shutil.which(h.exe)]


def render(text, ham) -> str:
    """A skill as another program reads it: `ham` named by its path, sibling skills by their installed names,
    and nothing that only Claude Code fills in."""
    name = re.search(r"^name:\s*(\S+)", text, re.M).group(1)
    text = re.sub(r"^name:\s*\S+", f"name: hamstercule-{name}", text, count=1, flags=re.M)
    text = re.sub(r"^argument-hint:.*\n", "", text, flags=re.M)
    text = text.replace("`ham` if it is on your PATH, otherwise `bin/ham` in the Hamstercule folder "
                        "(in Claude Code, `${CLAUDE_PLUGIN_ROOT}/bin/ham`)", f"`{ham}` (or `ham`, if that is on your PATH)")
    text = re.sub(r"\s*\(in Claude Code it is also here:\s*`\$ARGUMENTS`\)", "", text)
    text = text.replace("${CLAUDE_PLUGIN_ROOT}", str(ROOT))
    return re.sub(r"\bhamstercule:([a-z]+)\b", r"hamstercule-\1", text)


def install_skills(programs=None, out=print) -> dict:
    """Write the skills for each program named (default: those installed here). Returns {directory: [skills]}."""
    programs = programs or [p for p in programs_here() if p != "claude"]
    unknown = [p for p in programs if p not in SKILL_DIRS]
    if unknown:
        raise HamError(f"no skills directory known for {', '.join(unknown)}: one of {', '.join(SKILL_DIRS)}")
    ham = ROOT / "bin" / "ham"
    done = {}
    for target in dict.fromkeys(str(where(SKILL_DIRS[p])) for p in programs):
        d = Path(target)
        for src in sorted(SKILLS.glob("*/SKILL.md")):
            dest = d / f"hamstercule-{src.parent.name}"
            if dest.exists() and not (dest / MARK).exists():
                out(f"left alone: {dest} exists and is not Hamstercule's")
                continue
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "SKILL.md").write_text(render(src.read_text(), ham))
            (dest / MARK).write_text(f"written by `ham skills install` from {src}\n")
            done.setdefault(str(d), []).append(dest.name)
    return done


def remove_skills(programs=None) -> list:
    programs = programs or list(SKILL_DIRS)
    gone = []
    for target in dict.fromkeys(str(where(SKILL_DIRS[p])) for p in programs if p in SKILL_DIRS):
        for dest in Path(target).glob("hamstercule-*"):
            if (dest / MARK).exists():
                shutil.rmtree(dest)
                gone.append(str(dest))
    return gone


# --------------------------------------------------------------------------- the notes hook

HOOKS = {   # program -> (its settings file, the event after a tool call, its timeout unit)
    "codex": ("$CODEX_HOME/hooks.json|~/.codex/hooks.json", "PostToolUse", ".*", 10),
    "gemini": ("~/.gemini/settings.json", "AfterTool", "*", 10000),
    "claude": ("$CLAUDE_CONFIG_DIR/settings.json|~/.claude/settings.json", "PostToolUse", "*", 10),
}


def hook_command(event) -> str:
    return f'"{ROOT / "bin" / "ham-hook"}"' + ("" if event == "PostToolUse" else f" --event {event}")


def install_hook(program) -> tuple[Path, bool]:
    """Add the notes hook to one program's settings, keeping everything else in them. (file, whether it changed)."""
    if program not in HOOKS:
        raise HamError(f"{program} has no hook that can hand an agent text; its agents read notes with `ham notes`. "
                       f"Hooks: {', '.join(HOOKS)}")
    spec, event, matcher, timeout = HOOKS[program]
    f = where(spec)
    try:
        cfg = json.loads(f.read_text()) if f.exists() else {}
    except ValueError:
        raise HamError(f"{f} is not valid JSON; fix it first, nothing was changed")
    cmd = hook_command(event)
    groups = cfg.setdefault("hooks", {}).setdefault(event, [])
    if any("ham-hook" in str(h.get("command", "")) for g in groups for h in g.get("hooks", [])):
        return f, False
    if f.exists():
        shutil.copyfile(f, f.with_name(f.name + ".before-hamstercule"))
    groups.append({"matcher": matcher, "hooks": [{"type": "command", "command": cmd, "timeout": timeout}]})
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(cfg, indent=2) + "\n")
    return f, True


def remove_hook(program) -> bool:
    if program not in HOOKS:
        raise HamError(f"{program} has no notes hook; hooks: {', '.join(HOOKS)}")
    spec, event, _, _ = HOOKS[program]
    f = where(spec)
    if not f.exists():
        return False
    try:
        cfg = json.loads(f.read_text())
    except ValueError:
        raise HamError(f"{f} is not valid JSON; fix it first, nothing was changed")
    if not isinstance(cfg, dict):
        return False
    groups = (cfg.get("hooks") or {}).get(event) or []
    kept = [g for g in groups if not any("ham-hook" in str(h.get("command", "")) for h in g.get("hooks", []))]
    if len(kept) == len(groups):
        return False
    cfg["hooks"][event] = kept
    f.write_text(json.dumps(cfg, indent=2) + "\n")
    return True
