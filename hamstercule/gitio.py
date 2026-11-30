"""Git plumbing shared by the hub, the nodes and the workflows. Everything shells out to `git`."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .ws import WS, HamError

STATE, CHAMPION = "refs/heads/ham/state", "refs/heads/ham/champion"
IDENT = {"GIT_AUTHOR_NAME": "ham", "GIT_AUTHOR_EMAIL": "ham@localhost",
         "GIT_COMMITTER_NAME": "ham", "GIT_COMMITTER_EMAIL": "ham@localhost"}


NET = 120       # seconds a fetch or push may take before it is given up: a hung remote must not hang the hub


def git(cwd, *args, check=True, env=None, binary=False, timeout=600):
    try:
        p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, env={**os.environ, **(env or {})},
                           timeout=timeout)
    except subprocess.TimeoutExpired:
        if check:
            raise HamError(f"git {' '.join(args[:2])} did not finish within {timeout}s")
        return b"" if binary else ""
    if check and p.returncode:
        raise HamError(f"git {' '.join(args[:3])} failed: {p.stderr.decode(errors='replace').strip()[-400:]}")
    return p.stdout if binary else p.stdout.decode(errors="replace").strip()


def git_rc(cwd, *args, env=None, timeout=None) -> tuple[int, str, str]:
    """For commands whose exit code is an answer and not an error (merge-tree, merge-base --is-ancestor)."""
    try:
        p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, env={**os.environ, **(env or {})},
                           timeout=timeout)
    except subprocess.TimeoutExpired:
        return 124, "", f"git {' '.join(args[:2])} did not finish within {timeout}s"
    return p.returncode, p.stdout.decode(errors="replace").strip(), p.stderr.decode(errors="replace").strip()


def blob_sizes(cwd, shas) -> dict:
    """The sizes of many objects from one `git cat-file`, not one process per file: {sha: bytes}."""
    shas = list(dict.fromkeys(shas))
    if not shas:
        return {}
    p = subprocess.run(["git", "cat-file", "--batch-check=%(objectname) %(objectsize)"], cwd=cwd, capture_output=True,
                       input=("\n".join(shas) + "\n").encode(), timeout=600)
    out = {}
    for line in p.stdout.decode(errors="replace").splitlines():
        sha, _, size = line.partition(" ")
        if size.isdigit():
            out[sha] = int(size)
    return out


def read_blobs(cwd, shas) -> dict:
    """The contents of many blobs from one `git cat-file --batch`: {sha: bytes}. A missing one is left out."""
    shas = list(dict.fromkeys(shas))
    if not shas:
        return {}
    p = subprocess.run(["git", "cat-file", "--batch"], cwd=cwd, capture_output=True,
                       input=("\n".join(shas) + "\n").encode(), timeout=600)
    data, out, i = p.stdout, {}, 0
    for sha in shas:                    # each answer: "<sha> <type> <size>\n<content>\n", or "<sha> missing\n"
        j = data.find(b"\n", i)
        if j < 0:
            break
        head = data[i:j].split()
        if len(head) < 3:
            i = j + 1
            continue
        size = int(head[2])
        out[sha] = data[j + 1:j + 1 + size]
        i = j + 1 + size + 1
    return out


def rev(cwd, name):
    return git(cwd, "rev-parse", "-q", "--verify", f"{name}^{{commit}}", check=False) or None


def strip_workspace(cwd, sha, parent, message, index) -> str:
    """A commit with sha's tree minus the workspace: code and workspace state never share a commit."""
    env = {"GIT_INDEX_FILE": str(index), **IDENT}
    Path(index).unlink(missing_ok=True)
    git(cwd, "read-tree", sha, env=env)
    git(cwd, "rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", WS, env=env)
    tree = git(cwd, "write-tree", env=env)
    if parent and git(cwd, "rev-parse", f"{parent}^{{tree}}") == tree:
        return parent
    return git(cwd, "commit-tree", tree, *(["-p", parent] if parent else []), "-m", message, env=env)
