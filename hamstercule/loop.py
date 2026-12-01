"""Repeating R&D tracks, advanced by the board without running work on the hub."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import board, library, messages

ROLES = {"brainstorm": "brainstormer", "blueprint": "architect", "feedback": "analyst"}


def read_output(ws, item_id, name):
    path = ws.p("board", item_id, name)
    try:
        return path.read_text()
    except OSError:
        return "(no output)"


def output(ws, t, kind):
    path = t.outputs[kind]
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        return {}, [f"{ws.rel(path)}: {e}"]
    if not isinstance(data, dict):
        return {}, [f"{kind}.json must be an object"]
    return data, []


def required_text(data, keys, prefix=""):
    return [f"{prefix}{k}: non-empty text required" for k in keys
            if not isinstance(data.get(k), str) or not data[k].strip()]


def check_brainstorm(ws, st, t):
    data, errs = output(ws, t, "brainstorm")
    if errs:
        return errs
    errs += required_text(data, ("overview",))
    tracks = data.get("tracks")
    cap = ws.cfg["loop"]["tracks"]
    if not isinstance(tracks, list) or not 1 <= len(tracks) <= cap:
        return errs + [f"tracks: between 1 and {cap} tracks required"]
    keys, scopes = set(), []
    for i, track in enumerate(tracks):
        w = f"tracks[{i}]."
        if not isinstance(track, dict):
            errs.append(w + "an object required")
            continue
        errs += required_text(track, ("key", "title", "question", "why"), w)
        key = track.get("key")
        if isinstance(key, str):
            if key in keys:
                errs.append(w + "key: duplicate key")
            keys.add(key)
        errs += board.strings(track, ("builds_on", "search_hints", "scope"), w)
        scope = track.get("scope")
        if not isinstance(scope, list) or not scope or not all(isinstance(s, str) and s.strip() for s in scope):
            errs.append(w + "scope: at least one file, folder or glob required")
        else:
            scope = board.norm_scope(scope)
            if not scope:
                errs.append(w + "scope: paths within the repository required")
            if any(board.overlaps(scope, old) for old in scopes):
                errs.append(w + "scope: overlaps another track")
            scopes.append(scope)
    return errs


def check_blueprint(ws, st, t):
    data, errs = output(ws, t, "blueprint")
    if errs:
        return errs
    errs += required_text(data, ("approach",))
    tasks = data.get("tasks")
    if not isinstance(tasks, list):
        return errs + ["tasks: a list required"]
    if len(tasks) > ws.cfg["loop"]["max_build"]:
        errs.append(f"tasks: at most {ws.cfg['loop']['max_build']} tasks")
    for i, x in enumerate(tasks):
        w = f"tasks[{i}]."
        if not isinstance(x, dict):
            errs.append(w + "an object required")
            continue
        errs += required_text(x, ("title",), w)
        errs += board.proposal(ws.cfg["board"], st, x, w)
        after = x.get("after", [])
        if not isinstance(after, list) or not all(type(a) is int and 0 <= a < i for a in after):
            errs.append(w + "after: indexes of earlier tasks in this list")
        # Links that replace other board items would make a track's ownership ambiguous.
        if x.get("supersedes") or x.get("duplicates"):
            errs.append(w + "use after indexes, not supersedes or duplicates")
    test = data.get("test")
    if not isinstance(test, dict):
        errs.append("test: an object with what, how and success required")
    else:
        errs += required_text(test, ("what", "how", "success"), "test.")
        errs += board.shape({"compute": test.get("compute")}, "test.")
    errs += board.shape({"compute": data.get("compute")}, "")
    checks = data.get("checks", [])
    if not isinstance(checks, list):
        errs.append("checks: a list of {name, cmd}")
    else:
        for i, check in enumerate(checks):
            errs += (required_text(check, ("name", "cmd"), f"checks[{i}].") if isinstance(check, dict)
                     else [f"checks[{i}]: an object required"])
    return errs


def feedback_text(n, data):
    lines = [f"# Loop {n} feedback", data["summary"]]
    for key, track in data["tracks"].items():
        lines += [f"## {key}"]
        lines += [f"{k.capitalize()}: " + (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
                  for k, v in track.items()]
    for key in ("lessons", "next"):
        lines += [f"## {key.capitalize()}", json.dumps(data.get(key, []), ensure_ascii=False, indent=2)]
    lines += [f"Continue: {str(data['continue']).lower()}", data["why"]]
    return "\n\n".join(lines) + "\n"


def check_feedback(ws, st, t):
    data, errs = output(ws, t, "feedback")
    if errs:
        return errs
    errs += required_text(data, ("summary", "why"))
    if type(data.get("continue")) is not bool:
        errs.append("continue: true or false required")
    tracks = data.get("tracks")
    if not isinstance(tracks, dict) or set(tracks) != set(st["loop"]["tracks"]):
        errs.append("tracks: a verdict for every track in this loop required")
    else:
        for key, track in tracks.items():
            if not isinstance(track, dict):
                errs.append(f"tracks.{key}: an object required")
            else:
                errs += required_text(track, ("verdict",), f"tracks.{key}.")
                for field in ("evidence", "keep", "drop"):
                    if not isinstance(track.get(field), (str, list)):
                        errs.append(f"tracks.{key}.{field}: text or a list required")
    for key in ("lessons", "next"):
        if not isinstance(data.get(key, []), list):
            errs.append(f"{key}: a list required")
    # Leave room for the goal beside the full feedback in the next brainstorm's board body.
    if not errs and len(feedback_text(st["loop"]["n"], data)) > 16000:
        errs.append("feedback: at most 16000 characters; name files for additional evidence")
    return errs


CHECKERS = {"brainstorm": check_brainstorm, "blueprint": check_blueprint, "feedback": check_feedback}


def apply(ws, st, item_id, item, rec, t, now):
    """Accept structured output; loops() consumes each settled stage once on its next pass."""
    kind = t.ctx["kind"]
    if kind == "feedback" and not item.get("finding"):
        data = ws.read_json(t.outputs[kind])
        n = t.ctx["loop"]["n"]
        text = feedback_text(n, data)
        path = ws.p("loops", f"L{n:03}", "feedback.md")
        ws.write_text(path, text)
        team = ws.team() or {}
        entry = library.share(ws, "finding", f"Loop {n} feedback", text=text, summary=data["summary"][:600],
                              tags=["loop", "feedback"], links=[item_id], by=rec["node"],
                              owner=messages.owner(team, rec["node"]), now=now,
                              origin=library.origin(ws, team, rec["node"], t.id))
        item.update(finding=entry["id"], feedback=ws.rel(path))
    item.update(state="completed", done=now, by=rec["node"])
    ws.event("task_completed", task=item_id, by=rec["node"])


def loop_body(ws, st, stage, track=None):
    """Plain stage hand-over. Prompts can replace the wording without changing the state machine."""
    p = st["loop"]
    parts = [f"R&D loop {p['n']}: {stage}."]

    def include(label, item_id, filename, cap=5000):
        parts.append(f"{label} ({ws.rel(ws.p('board', item_id, filename))}):\n"
                     + read_output(ws, item_id, filename)[:cap])

    if stage == "brainstorm":
        parts.append("Goal (problem.md):\n" + ws.p("problem.md").read_text()[:2000])
        if p["history"]:
            previous = ws.p("loops", f"L{p['history'][-1]['n']:03}", "feedback.md")
            if previous.exists():
                parts.append("Previous loop's full feedback:\n" + previous.read_text())
        parts.append(f"Write brainstorm.json: overview, tracks (1..{ws.cfg['loop']['tracks']}), notes. "
                     "Each track has key, title, question, why, builds_on[], search_hints[], scope[]. "
                     "Keys must be distinct and scopes must not overlap.")
    elif stage == "research":
        include("Brainstorm", p["brainstorm"], "brainstorm.json")
        parts.append("Track:\n" + json.dumps(track["idea"], ensure_ascii=False)[:4000])
        parts.append("Write report.md with sections Short answer, Approaches compared, Recommendation, Sources.")
    elif stage == "blueprint":
        include("Research", track["research"], "report.md")
        parts.append("Track:\n" + json.dumps(track["idea"], ensure_ascii=False)[:4000])
        parts.append(f"Write blueprint.json: approach, tasks (at most {ws.cfg['loop']['max_build']}), "
                     "test {what, how, success, compute (optional)}, checks [{name, cmd}]. "
                     "Tasks use title, body, kind (do or research), check (a registered check), scope[], "
                     "difficulty, compute, behaviours[], after[] (zero-based indexes of earlier tasks).")
    elif stage == "test":
        include("Blueprint", track["blueprint"], "blueprint.json")
        for tid in track["builds"]:
            item = st["items"][tid]
            parts.append(f"{tid}: {item['state']}; landed={item.get('landed')}; check={item.get('check')}")
        parts.append("Write report.md with sections Results and Verdict. Run the blueprint's test and report evidence.")
    elif stage == "feedback":
        cap = max(300, 14000 // max(1, len(p["tracks"])) // 2)
        for key, tr in p["tracks"].items():
            include(f"Track {key} blueprint", tr["blueprint"], "blueprint.json", cap)
            include(f"Track {key} test ({st['items'][tr['test']]['state']})", tr["test"], "report.md", cap)
        parts.append("Write feedback.json: summary, tracks {key: {verdict, evidence, keep, drop}}, "
                     "lessons[], next[], continue (boolean), why. Give a verdict for every track. "
                     "Keep feedback under 16000 characters so the next brainstorm receives it in full.")
    return "\n\n".join(parts)[:board.MAX_TEXT]


def loops(ws, st, now):
    """Post only missing stages; tracks advance independently, and settled builds never block testing."""
    p = st.get("loop")
    if p is None or p.get("phase") == "done":
        return
    for key, value in {"n": 1, "phase": "brainstorm", "tracks": {}, "brainstorm": None,
                       "feedback": None, "history": []}.items():
        p.setdefault(key, value)
    if p["phase"] == "intake":
        intake = [x for i, x in st["items"].items() if (board.descriptor(ws, i) or {}).get("kind") == "intake"]
        if not intake or any(x["state"] not in board.SETTLED for x in intake):
            return
        p["phase"] = "brainstorm"

    def settled(tid):
        return bool(tid) and st["items"][tid]["state"] in board.SETTLED

    def absorb(tid):
        st["items"][tid]["absorbed"] = True

    def data(tid, name):
        if st["items"][tid]["state"] != "completed":
            return {}
        return ws.read_json(ws.p("board", tid, name + ".json")) or {}

    def post(stage, key=None, compute=None):
        tr = p["tracks"].get(key)
        kind = stage if stage in ROLES else "research"
        tid = board.post(ws, st, f"Loop {p['n']} {key + ': ' if key else ''}{stage}"[:board.MAX_TITLE],
                         loop_body(ws, st, stage, tr), kind, by="hub", now=now, compute=compute)
        tag(tid, stage, key)
        return tid

    def tag(tid, stage, key):
        d = board.descriptor(ws, tid)
        d["loop"] = {"n": p["n"], "track": key, "stage": stage}
        ws.write_json(ws.p("board", f"{tid}.json"), d)
        st["items"][tid]["auto"] = True

    def finish(reason):
        p["phase"] = "done"
        ws.event("loop_done", n=p["n"], reason=reason, history=p["history"])

    if p["phase"] == "brainstorm":
        if not p["brainstorm"]:
            p["brainstorm"] = post("brainstorm")
        if not settled(p["brainstorm"]):
            return
        ideas = data(p["brainstorm"], "brainstorm").get("tracks", [])
        absorb(p["brainstorm"])
        if not ideas:
            finish("brainstorm did not produce tracks")
            return
        p["tracks"] = {idea["key"]: {"idea": idea, "stage": "research", "research": None, "blueprint": None,
                                     "builds": [], "test": None, "verdict": None} for idea in ideas}
        p["phase"] = "tracks"
    if p["phase"] == "tracks":
        for key, tr in p["tracks"].items():
            if not tr["research"]:
                tr["research"] = post("research", key)
            if not settled(tr["research"]):
                continue
            absorb(tr["research"])
            if not tr["blueprint"]:
                tr["blueprint"], tr["stage"] = post("blueprint", key), "blueprint"
            if not settled(tr["blueprint"]):
                continue
            bp = data(tr["blueprint"], "blueprint")
            if not st["items"][tr["blueprint"]].get("absorbed"):
                for x in bp.get("tasks", [])[len(tr["builds"]):]:
                    tid = board.proposed(ws, st, x, "hub", True, now, [tr["builds"][a] for a in x.get("after", [])])
                    tag(tid, "build", key)
                    tr["builds"].append(tid)
                absorb(tr["blueprint"])
                tr["stage"] = "builds"
            if not tr.get("checks_tried") and any(st["items"][i].get("landed") for i in tr["builds"]):
                p.setdefault("pending_checks", {}).update({c["name"]: c["cmd"] for c in bp.get("checks", [])
                                                          if c["name"] not in ws.cfg["board"]["checks"]})
                tr["checks_tried"] = True
            if not all(settled(tid) for tid in tr["builds"]):
                continue
            for tid in tr["builds"]:
                absorb(tid)
            if not tr["test"]:
                compute = bp.get("test", {}).get("compute") or bp.get("compute")
                tr["test"], tr["stage"] = post("test", key, compute), "test"
            if settled(tr["test"]):
                absorb(tr["test"])
                tr["stage"] = "done"
                tr["verdict"] = st["items"][tr["test"]]["state"]
                if tr["verdict"] == "completed":
                    report = read_output(ws, tr["test"], "report.md")
                    verdict = re.search(r"^#{1,6}\s+Verdict[^\n]*\n(.*?)(?=^#{1,6}\s|\Z)", report,
                                        re.IGNORECASE | re.MULTILINE | re.DOTALL)
                    tr["verdict"] = verdict[1].strip() if verdict else "(no verdict text)"
        if not all(settled(tr["test"]) for tr in p["tracks"].values()):
            return
        p["phase"] = "feedback"
    if p["phase"] == "feedback":
        if not p["feedback"]:
            p["feedback"] = post("feedback")
        if not settled(p["feedback"]):
            return
        fb = data(p["feedback"], "feedback")
        for key, verdict in fb.get("tracks", {}).items():
            p["tracks"][key]["verdict"] = verdict["verdict"]
        absorb(p["feedback"])
        p["history"].append({"n": p["n"], "feedback": p["feedback"],
                             "feedback_entry": st["items"][p["feedback"]].get("finding"),
                             "continue": fb.get("continue", False)})
        if fb.get("continue") and p["n"] < ws.cfg["loop"]["max_loops"]:
            p.update(n=p["n"] + 1, phase="brainstorm", tracks={}, brainstorm=None, feedback=None)
        else:
            finish("max_loops" if fb.get("continue") else "feedback stopped")
