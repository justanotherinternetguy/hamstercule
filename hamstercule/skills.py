"""Skills that agents on a run write for one another, and the person who lets them in.

A skill an agent writes for itself does not help on average: on SkillsBench, skills people curated added 16.2
points and skills agents wrote for themselves cost 1.3. So no agent's skill is installed for anyone on its word.
It is kept as a proposal in the run's workspace, `.hamstercule/skills/proposed/<name>/`, published with the rest
of the state so that every member can read it, and it becomes installable only when a person runs
`ham skills approve <name>` on the hub machine. As with `ham library confirm`, no request from a node can do
that: the hub cannot tell a person from an agent that holds the same member key.

The plan also allowed a second way in: the record showing that a skill helped on a task it was not written for.
That needs to know which tasks used which skill and what became of them without it, and the run records
neither, so approval by a person is the only way in.

An approved skill moves to `.hamstercule/skills/approved/<name>/`. `ham skills install` puts it where each agent
program reads skills, next to Hamstercule's own, and the shared section of every task worktree's AGENTS.md
lists it, which reaches the programs that have nothing installed.
"""
from __future__ import annotations

import hashlib
import posixpath
import re
import shutil

from .ws import HamError

NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
MAX_NAME = 40               # installed as `hamstercule-team-<name>`, within the 64 characters the skill format allows
MAX_DESCRIPTION = 1024      # the Agent Skills format's limit
MAX_SKILL_MD = 24_000       # Antigravity cuts a SKILL.md at 24 KB
MAX_FILES, MAX_BYTES = 20, 256_000
PART = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
# Files a program could run. A proposal may carry them, but a person must say so when approving it
# (`--scripts`), having read them. Nothing is ever installed with its executable bit set.
SCRIPTS = (".sh", ".bash", ".zsh", ".fish", ".py", ".pyw", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl", ".php",
           ".ps1", ".bat", ".cmd", ".lua", ".tcl", ".awk", ".command")
KEEP_REJECTED = 5


def index(ws) -> dict:
    return ws.read_json(ws.p("skills", "index.json"), {})


def where(ws, state, name):
    if state not in ("proposed", "approved") or not NAME.fullmatch(str(name)):
        raise HamError(f"no skill {str(name)[:40]!r}")
    return ws.p("skills", state, name)


def frontmatter(text) -> dict:
    """The `key: value` lines between the opening `---` lines of a SKILL.md. Values may be quoted; nested YAML is
    not read, and the two keys checked here are plain strings in every skill format."""
    m = re.match(r"---\r?\n(.*?)\r?\n---\s*(\r?\n|$)", text, re.S)
    if not m:
        return {}
    out = {}
    for line in m.group(1).splitlines():
        k, sep, v = line.partition(":")
        if sep and re.fullmatch(r"[A-Za-z][\w-]*", k.strip()) and not line[:1].isspace():
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]
            out[k.strip()] = v
    return out


def scripts(files) -> list:
    return sorted(p for p, text in files.items() if p.lower().endswith(SCRIPTS) or text.startswith("#!"))


def check(files) -> dict:
    """Whether a set of files {relative path: text} is a skill as the Agent Skills format and the agent programs
    that load it want one: a SKILL.md at the top with a name and a description, small enough to load, and plain
    text. Returns what is kept about it; raises with every problem found."""
    if not isinstance(files, dict) or not files:
        raise HamError("a skill is a folder with a SKILL.md in it (or a single SKILL.md)")
    problems = []
    if len(files) > MAX_FILES:
        problems.append(f"{len(files)} files: a skill has at most {MAX_FILES}")
    for p, text in files.items():
        parts = str(p).split("/")
        if not all(PART.fullmatch(x) for x in parts) or len(parts) > 4 or posixpath.normpath(str(p)) != p:
            problems.append(f"{str(p)[:80]!r}: a file is a plain relative path (letters, digits, `._-`), not "
                            "hidden, at most three folders deep")
        if not isinstance(text, str) or "\0" in text:
            problems.append(f"{str(p)[:80]}: only text files; a binary file does not travel with a skill")
    size = sum(len(str(t).encode()) for t in files.values())
    if size > MAX_BYTES:
        problems.append(f"{size} bytes in all: a skill is at most {MAX_BYTES}")
    md = files.get("SKILL.md")
    meta = {}
    if not isinstance(md, str):
        problems.append("there is no SKILL.md at the top of the skill")
    else:
        if len(md.encode()) > MAX_SKILL_MD:
            problems.append(f"SKILL.md is {len(md.encode())} bytes: at most {MAX_SKILL_MD}, or agent programs cut it")
        meta = frontmatter(md)
        if not meta:
            problems.append("SKILL.md starts with frontmatter: a `---` line, `name: …`, `description: …`, a `---` line")
        else:
            name, desc = meta.get("name", ""), " ".join(meta.get("description", "").split())
            if not NAME.fullmatch(name) or len(name) > MAX_NAME:
                problems.append(f"name {name[:60]!r}: lowercase letters, digits and single hyphens, at most "
                                f"{MAX_NAME} characters")
            if not desc:
                problems.append("description: say what the skill does and when to use it; agents choose a skill "
                                "by its description alone")
            elif len(desc) > MAX_DESCRIPTION:
                problems.append(f"description is {len(desc)} characters: at most {MAX_DESCRIPTION}")
    if problems:
        raise HamError("not a skill that can be proposed:\n- " + "\n- ".join(problems))
    h = hashlib.sha256()
    for p in sorted(files):
        h.update(p.encode() + b"\0" + files[p].encode() + b"\0")
    return {"name": meta["name"], "description": " ".join(meta["description"].split()), "files": sorted(files),
            "scripts": scripts(files), "bytes": size, "sha256": h.hexdigest()}


def _write(ws, state, name, files):
    d = where(ws, state, name)
    if d.is_symlink() or d.exists():
        shutil.rmtree(d) if d.is_dir() and not d.is_symlink() else d.unlink()
    for p, text in files.items():
        ws.write_text(d / p, text)          # a fresh file: no executable bit, whatever the sender's had


def read(ws, state, name) -> dict:
    """The files of a proposed or approved skill: {relative path: text}."""
    d = where(ws, state, name)
    if not d.is_dir() or d.is_symlink():
        return {}
    return {f.relative_to(d).as_posix(): f.read_text(errors="replace")
            for f in sorted(d.rglob("*")) if f.is_file() and not f.is_symlink()}


def propose(ws, files, by, owner, now, origin=None) -> dict:
    """Keep an agent's skill as a proposal. One proposal per name at a time: the same owner's agents may replace
    theirs, and anyone else must wait for a person to approve or reject it (or choose another name). An
    approved skill of that name stays installed until a person approves the new one."""
    meta = check(files)
    name = meta["name"]
    idx = index(ws)
    cur = idx.get(name) or {}
    pending = cur.get("proposed")
    if pending and pending.get("owner") != owner:
        raise HamError(f"a skill named {name} from {pending.get('owner')} waits for a person's decision; give "
                       "yours another name, or wait for it to be approved or rejected")
    entry = {**meta, "by": by, "owner": owner, "t": now, **({"origin": dict(origin)} if origin else {})}
    _write(ws, "proposed", name, files)
    idx[name] = {**cur, "proposed": entry}
    ws.write_json(ws.p("skills", "index.json"), idx)
    ws.event("skill_proposed", name=name, node=by, owner=owner, scripts=len(meta["scripts"]))
    return entry


def approve(ws, name, by, now, why="", allow_scripts=False) -> dict:
    """A person lets a proposed skill in, on the hub machine. Only the command line there calls this."""
    cur = index(ws).get(name) or {}
    p = cur.get("proposed")
    if not p:
        raise HamError(f"no proposed skill named {name}" + (" (it is approved already)" if cur.get("approved") else ""))
    files = read(ws, "proposed", name)
    if check(files)["sha256"] != p["sha256"]:
        raise HamError(f"the files of {name} are not the ones proposed; reject it and have it proposed again")
    if p["scripts"] and not allow_scripts:
        raise HamError(f"{name} carries files a program could run: {', '.join(p['scripts'])}. Read them "
                       f"(`ham skills show {name}`), then approve with --scripts if they may be installed")
    _write(ws, "approved", name, files)
    shutil.rmtree(where(ws, "proposed", name), ignore_errors=True)
    idx = index(ws)
    idx[name] = {**{k: v for k, v in idx.get(name, {}).items() if k != "proposed"},
                 "approved": {**p, "approved_by": by, "approved_t": now, "why": str(why)[:600]}}
    ws.write_json(ws.p("skills", "index.json"), idx)
    ws.event("skill_approved", name=name, node="human", by=by)
    return idx[name]["approved"]


def reject(ws, name, by, now, why="") -> dict:
    idx = index(ws)
    p = (idx.get(name) or {}).get("proposed")
    if not p:
        raise HamError(f"no proposed skill named {name}")
    shutil.rmtree(where(ws, "proposed", name), ignore_errors=True)
    gone = {k: p[k] for k in ("by", "owner", "t", "sha256")} | {"rejected_by": by, "rejected_t": now, "why": str(why)[:600]}
    idx[name] = {**{k: v for k, v in idx[name].items() if k != "proposed"},
                 "rejected": (idx[name].get("rejected", []) + [gone])[-KEEP_REJECTED:]}
    ws.write_json(ws.p("skills", "index.json"), idx)
    ws.event("skill_rejected", name=name, node="human", by=by)
    return gone


def withdraw(ws, name, by, now, why="") -> dict:
    """A person takes an approval back. Installed copies go at the next `ham skills install`."""
    idx = index(ws)
    a = (idx.get(name) or {}).get("approved")
    if not a:
        raise HamError(f"no approved skill named {name}")
    shutil.rmtree(where(ws, "approved", name), ignore_errors=True)
    idx[name] = {**{k: v for k, v in idx[name].items() if k != "approved"},
                 "withdrawn": {"by": by, "t": now, "why": str(why)[:600], "sha256": a["sha256"]}}
    ws.write_json(ws.p("skills", "index.json"), idx)
    ws.event("skill_withdrawn", name=name, node="human", by=by)
    return idx[name]["withdrawn"]


def approved(ws) -> list:
    """[(name, description, folder)] of the skills a person approved, whose files are where the index says."""
    out = []
    for name, e in sorted(index(ws).items()):
        a = e.get("approved")
        d = ws.p("skills", "approved", name) if NAME.fullmatch(name) else None
        if a and d and (d / "SKILL.md").is_file() and not d.is_symlink():
            out.append((name, a["description"], d))
    return out


def rows(ws) -> list:
    """One row per skill and state, for people: proposed first, since those wait for someone."""
    out = []
    for name, e in sorted(index(ws).items()):
        for state in ("proposed", "approved"):
            x = e.get(state)
            if x:
                out.append({"name": name, "state": state, "owner": x.get("owner"), "by": x.get("by"),
                            "description": x["description"], "scripts": x.get("scripts", []),
                            "files": len(x.get("files", [])), **({"approved_by": x["approved_by"]} if
                                                                  state == "approved" else {})})
    return sorted(out, key=lambda r: r["state"] != "proposed")


def files_from(path) -> dict:
    """A skill on disk, as {relative path: text}: a folder with a SKILL.md, or a SKILL.md alone. Links are not
    followed, and hidden files and caches are left out."""
    from pathlib import Path
    path = Path(path)
    if path.is_file():
        if path.name != "SKILL.md":
            raise HamError(f"{path} is not a SKILL.md; name the skill's folder, or its SKILL.md")
        return {"SKILL.md": path.read_text(errors="replace")}
    if not path.is_dir():
        raise HamError(f"{path}: there is no such folder or file")
    out = {}
    for f in sorted(path.rglob("*")):
        rel = f.relative_to(path)
        if any(p.startswith(".") or p == "__pycache__" for p in rel.parts) or f.is_symlink() or not f.is_file():
            continue
        data = f.read_bytes()
        try:
            out[rel.as_posix()] = data.decode()
        except UnicodeDecodeError:
            raise HamError(f"{rel} is not text: only text files travel with a skill")
        if len(out) > MAX_FILES:
            raise HamError(f"{path} has more than {MAX_FILES} files: a skill has at most {MAX_FILES}")
    return out
