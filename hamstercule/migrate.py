"""Convert a workspace made before the rename: .cogentic/ becomes .hamstercule/, `cog` becomes `ham`.

Offline and for solo runs only. A shared run has other machines reading its refs and its published layout, so it
is finished with the release that started it.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from .ws import LEGACY, WS, HamError, Workspace

TEXT = {".json", ".jsonl", ".md", ".toml", ".txt"}
SKIP = {"wt", "logs", "local"}                  # git worktrees and machine-local files: not ours to rewrite
OLD_NAME = re.compile(r"(?<![\w.])\.cogentic\b")
OLD_CMD = re.compile(r"(?<![\w./-])cog(?=[ /])")   # the command and the branch prefix, not `bin/cog` or a word


def rewrite(text: str) -> str:
    return OLD_CMD.sub("ham", OLD_NAME.sub(WS, text))


def migrate(root) -> dict:
    root = Path(root).resolve()
    old, new = root / LEGACY, root / WS
    if not (old / "config.toml").exists():
        raise HamError(f"nothing to migrate: {old} is not a workspace")
    if new.exists():
        raise HamError(f"{new} already exists; remove one of the two workspaces by hand")
    ws = Workspace(root)
    if ws.team() is not None:
        raise HamError("this is a shared run: finish it with the release that started it, then migrate")
    bad = ws.tampered() if ws.p("frozen.json").exists() else []
    if bad:
        raise HamError("protected files differ from the frozen baseline, so migrating now would hide that: "
                       + "; ".join(bad[:6]) + ". Resolve it first (`ham doctor`).")
    with ws.lock():
        pass                                    # nobody else is in the middle of a step
    os.rename(old, new)
    changed = 0
    for f in sorted(new.rglob("*")):
        rel = f.relative_to(new)
        if not f.is_file() or f.is_symlink() or f.suffix not in TEXT or rel.parts[0] in SKIP:
            continue
        try:
            text = f.read_text()
        except UnicodeDecodeError:
            continue
        out = rewrite(text)
        if out != text:
            f.write_text(out)
            changed += 1
    git = lambda *a: subprocess.run(["git", *a], cwd=root, capture_output=True, text=True)
    branches = []
    if git("rev-parse", "--git-dir").returncode == 0:
        git("worktree", "repair", *[str(p) for p in sorted((new / "wt").glob("*")) if p.is_dir()])
        for b in git("for-each-ref", "--format=%(refname:short)", "refs/heads/cog/").stdout.split():
            if git("branch", "-m", b, "ham/" + b[4:]).returncode == 0:
                branches.append(b)
    ws = Workspace(root)
    had_freeze = ws.p("frozen.json").exists()
    if had_freeze:
        ws.p("frozen.json").unlink()            # its keys were paths under the old name; nothing had changed
        ws.freeze()
    ws.event("migrated", files=changed, branches=branches)
    return {"files": changed, "branches": branches, "refrozen": had_freeze}
