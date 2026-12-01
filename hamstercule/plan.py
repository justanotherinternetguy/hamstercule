"""plan.md, the plan a run works from, and plan.json, what the hub reads of it.

plan.md is for people and agents: five sections (SECTIONS), the milestones as `### M1: title` headings under
`## Milestones`, each with task lines, and the done criteria as a checklist. A task line is one Markdown list item:

    - [ ] **M1.2** What is to be done · do · `src/a.py`, `tests/` · tests · the behaviour that shows it is done

after its id, fields apart by ` · `: the text; then, in any order, its kind (`do` or `research`), the files in
scope (backticked), `deps M1.1, M1.3`, the check that decides it (a name from [board.checks]) and the behaviours
that show it is done. `[x]` marks one that landed, and a backticked commit may end the line. Only these lines
become tasks: the hub never makes a task out of prose.
"""
from __future__ import annotations

import json
import re

FORMAT = """plan.md has exactly these five `##` sections, in this order:

## Goal & Non-Goals
## Architecture & Key Decisions
## Compute & Verification Strategy
## Milestones
## Done Criteria

Under Compute & Verification Strategy, name each automated check the project will have, one per line:
`- check: tests = python3 -m pytest -q` (a name of letters, digits, - and _, then the command, run from the
repository's root with no network). One quick check is usually enough. The hub tries each once the first
milestone has landed, and from then on runs it on every change. Then one line with the command that makes a member's machine ready to work on the
project and run those checks: `- setup: python3 -m pip install --user -q -r requirements.txt` (no sudo; safe to run
again). Every member's machine runs it when it joins, and again whenever plan.md changes it.

Under Milestones, each milestone is a `### M1: <title>` heading followed by its tasks, one list item each:

- [ ] **M1.1** What is to be done, in one or two sentences · do · `src/app.py` · tests · what one sees when it works

After the id and the text, the fields, apart by ` · `, are: the kind (`do`: a change; `research`: a written
answer); the files and folders in scope, each in backticks; `deps M1.1, M1.2` for the tasks it must wait for;
the name of the check that decides it; and what one sees when it works (one or two things, not a test list).
Only the text is required.
Number tasks M<milestone>.<n>. `[x]` marks a task that has landed; its commit may follow in backticks.

Under Done Criteria, a checklist: `- [ ] <a result anyone can check>`.

The first milestone sets the project up in as few tasks as it takes: a skeleton that runs, and the check above."""
SECTIONS = ("Goal & Non-Goals", "Architecture & Key Decisions", "Compute & Verification Strategy", "Milestones",
            "Done Criteria")
KINDS = ("do", "research")
HEAD = re.compile(r"^##\s+(.+?)\s*$")
MILESTONE = re.compile(r"^###\s+(M\d+)\s*[:.-]\s*(.+?)\s*$")
TASK = re.compile(r"^\s*-\s+\[( |x|X)\]\s+\*\*(M\d+\.\d+)\*\*\s*(.*)$")
CHECKBOX = re.compile(r"^\s*-\s+\[( |x|X)\]\s+(.*)$")
SETUP_LINE = re.compile(r"^\s*-?\s*setup\s*:\s*`?(.+?)`?\s*$", re.I)
CHECK_LINE = re.compile(r"^\s*-?\s*check\s*:\s*`?([A-Za-z0-9_-]{1,40})\s*=\s*(.+?)`?\s*$", re.I)
COMMIT = re.compile(r"^`?([0-9a-f]{7,40})`?$")


def parse(text, checks=None) -> dict:
    """plan.md as data: {"sections": [...], "milestones": [{"id", "title", "tasks": [...]}], "done": [...],
    "checks": {name: command}}. A task: {"id", "done", "text", "kind", "scope", "deps", "check", "behaviours",
    "commit"}. A wrapped task line (an indented continuation) is joined to it. With `checks` (the names
    [board.checks] has), a task's word that names no check there nor in the plan's own check lines is one of its
    behaviours."""
    lines, joined = str(text or "").splitlines(), []
    for line in lines:                  # a continuation of a list item: indented, not an item of its own
        if joined and line.startswith("  ") and line.strip() and not CHECKBOX.match(line) \
                and CHECKBOX.match(joined[-1]):
            joined[-1] += " " + line.strip()
        else:
            joined.append(line)
    out = {"sections": [], "milestones": [], "done": [], "checks": {}, "setup": ""}
    section, fence = "", False
    for line in joined:
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        h = HEAD.match(line)
        if h and not line.startswith("###"):
            section = h.group(1).strip()
            out["sections"].append(section)
            continue
        if section.lower().startswith("compute"):
            c = CHECK_LINE.match(line)
            if c:
                out["checks"][c.group(1)] = c.group(2).strip().strip("`")
            s = SETUP_LINE.match(line)
            if s and not c:
                out["setup"] = s.group(1).strip().strip("`")
        if section.lower() == "milestones":
            m = MILESTONE.match(line)
            if m:
                out["milestones"].append({"id": m.group(1), "title": m.group(2), "tasks": []})
                continue
            t = TASK.match(line)
            if t and out["milestones"]:
                out["milestones"][-1]["tasks"].append(task(t.group(2), t.group(1) != " ", t.group(3)))
        elif section.lower().startswith("done"):
            c = CHECKBOX.match(line)
            if c:
                out["done"].append({"text": " ".join(c.group(2).split()), "done": c.group(1) != " "})
    if checks is not None:
        names = set(checks) | set(out["checks"])
        for t in (t for m in out["milestones"] for t in m["tasks"]):
            if t["check"] and t["check"] not in names:
                t["behaviours"].insert(0, t["check"])
                t["check"] = None
    return out


def task(tid, done, rest) -> dict:
    parts = [p.strip() for p in rest.split(" · ")]
    t = {"id": tid, "done": done, "text": parts[0], "kind": "do", "scope": [], "deps": [], "check": None,
         "behaviours": [], "commit": None}
    for p in parts[1:]:
        if not p:
            continue
        word = p.split()[0].rstrip(",").lower()
        c = COMMIT.match(p)
        if c:
            t["commit"] = c.group(1)
        elif p.lower() in KINDS or re.fullmatch(r"(research|do)(, then (do|research))?", p.lower()):
            t["kind"] = "do" if "do" in p.lower().split(", then ")[-1] else p.lower().split(",")[0]
        elif word == "deps":
            t["deps"] = re.findall(r"M\d+\.\d+", p)
        elif not t["scope"] and re.fullmatch(r"(`[^`]+`(\s*\([^)]*\))?\s*,?\s*)+", p):     # only paths
            t["scope"] = [s for s in re.findall(r"`([^`]+)`", p) if not s.startswith(("http", "-"))]
        elif t["check"] is None and re.fullmatch(r"[A-Za-z0-9_-]{1,40}", word) and len(p.split()) <= 3 \
                and not t["behaviours"]:
            t["check"] = word
        else:
            t["behaviours"].append(p)
    return t


def validate(text, checks=()) -> list:
    """What keeps plan.md from being worked from, as short lines an agent can fix; [] when it can be. `checks`:
    the names [board.checks] has (a task may also name one the plan's own check lines define)."""
    p, errs = parse(text, checks), []
    have = [s.lower() for s in p["sections"]]
    for s in SECTIONS:
        if s.lower() not in have:
            errs.append(f"plan.md needs a `## {s}` section")
    if not p["milestones"]:
        errs.append("## Milestones needs at least one `### M1: <title>` with task lines under it")
    ids, known = set(), {t["id"] for m in p["milestones"] for t in m["tasks"]}
    for m in p["milestones"]:
        if not m["tasks"]:
            errs.append(f"{m['id']} has no task lines (`- [ ] **{m['id']}.1** what · do · ...`)")
        for t in m["tasks"]:
            if t["id"] in ids:
                errs.append(f"{t['id']} is used twice")
            ids.add(t["id"])
            if not t["id"].startswith(m["id"] + "."):
                errs.append(f"{t['id']} stands under {m['id']}: number it {m['id']}.<n>")
            if len(t["text"]) < 10:
                errs.append(f"{t['id']}: say what is to be done (at least a few words)")
            if len(t["text"]) > 600:
                errs.append(f"{t['id']}: at most 600 characters; put the detail in the architecture section")
            for d in t["deps"]:
                if d not in known:
                    errs.append(f"{t['id']}: deps names {d}, which is no task of the plan")
    if not p["done"]:
        errs.append("## Done Criteria needs at least one `- [ ] ...` line")
    return errs


def current(p) -> dict | None:
    """The first milestone with a task not done: the one the board works on."""
    return next((m for m in p["milestones"] if any(not t["done"] for t in m["tasks"])), None)


def finished(p) -> bool:
    return current(p) is None and all(d["done"] for d in p["done"])


def progress(p, board_st=None) -> dict:
    """Where a run stands on its plan, for the status page, the index and Discord: the board's plan phase and, per
    milestone, how many of its tasks plan.md has ticked."""
    phase = ((board_st or {}).get("plan") or {}).get("phase")
    if not p:
        return {"phase": phase, "milestones": []}
    return {"phase": phase, "milestones": [{"id": m["id"], "title": m["title"], "tasks": len(m["tasks"]),
                                            "done": sum(t["done"] for t in m["tasks"])} for m in p["milestones"]],
            "criteria": len(p["done"]), "criteria_met": sum(d["done"] for d in p["done"])}


def write_json(ws, p):
    ws.write_json(ws.p("plan.json"), p)


def read_json(ws) -> dict | None:
    got = ws.read_json(ws.p("plan.json"))
    return got if isinstance(got, dict) else None


def dumps(p) -> str:
    return json.dumps(p, indent=1)
