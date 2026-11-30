"""The library: what the run knows that is not yet verified, and where long material lives.

An entry is an idea, a paper, an open problem, a finding or a plain note. It has a title, a short summary, tags,
links, and a body of any length; a paper or a dataset description can carry attachments, stored once by content
hash. Entries are written by anyone on the run, attributed, never edited in place (a newer entry supersedes an
older one) and never trusted on their own: the ledger is the verified tier, and an entry gets there only through
independent verification. What the library adds is reach: one command shares a whole paper with every agent on
the run, one command finds it again, and a short index is what every agent is shown.

Agents repeat one another. An unchecked claim that a second agent cites and a third builds on reads, three entries
later, like something the run knows. So each entry carries two things its author cannot write. One is where it
came from: the member, its owner, the agent program the roster records, the task it held and the commit the
integration branch was at, stamped by the hub from what it knows of the sender and never from the request. The
other is how far it is trusted. Every entry starts `provisional`, a claim to check, and becomes `confirmed` only
when a person runs `ham library confirm` on the hub machine: the hub cannot tell a person from an agent using the
same member key, so no request from a node can raise it. Wherever an entry's words reach an agent they arrive
fenced, with who wrote them and how far they are trusted, so that an agent can tell a member's claim from the
hub's own words.

A lesson is the one kind no request can add. After a task lands or a draft passes verification, the hub keeps up
to three lessons its agent wrote down; after one is sent back, it keeps the reason as a pitfall. Each lesson counts
how often a task whose instructions included it then landed (`helped`) or was sent back (`hurt`). The counts come
from outcomes the hub saw, never from what an agent says about its own work, and a lesson that hurts clearly more
than it helps is retired. Lessons change only by small edits made here: a count, a new sentence, retirement.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
from collections import Counter

from .engine import next_id
from .ws import HamError

KINDS = ("idea", "paper", "problem", "finding", "note")      # what a member or an agent may share
LESSON = "lesson"                       # added by the hub's own code alone, from how a task ended
OPEN = ("open",)                       # other statuses: adopted (a task works on it), resolved, verified, superseded
MAX_BODY = 2_000_000
WORD = re.compile(r"[a-z0-9][a-z0-9_+-]{1,}")


ID = re.compile(r"K\d{3,}")
TRUST = ("provisional", "confirmed")       # lowest first
# Written by the hub alone: `share` takes them from its caller's arguments, never from what a member sent, and
# `mark` refuses them.
PROVENANCE = ("origin", "trust", "confirmed", "unconfirmed", "reviewed_by", "helped", "hurt", "seen", "amended",
              "retired")


def path(ws, entry_id, ext="json"):
    if not ID.fullmatch(str(entry_id)):         # an id from a member is never part of a path as it came
        raise HamError(f"no library entry {str(entry_id)[:40]!r}")
    return ws.p("library", f"{entry_id}.{ext}")


def plain_name(name) -> str:
    """An attachment's name as a single path component, whatever was sent."""
    name = str(name).replace("\\", "/").rsplit("/", 1)[-1].strip()
    if name in ("", ".", "..") or len(name) > 200:
        raise HamError("an attachment needs a plain file name")
    return name


def entries(ws) -> list:
    d = ws.p("library")
    if not d.exists():
        return []
    return [e for e in (ws.read_json(f) for f in sorted(d.glob("K*.json"))) if e]


def get(ws, entry_id):
    e = ws.read_json(path(ws, entry_id))
    if e is None:
        raise HamError(f"no library entry {entry_id}")
    return e


def body(ws, entry_id) -> str:
    f = path(ws, entry_id, "md")
    return f.read_text() if f.exists() else ""


def origin(ws, team, node, task=None, person=False) -> dict:
    """Where an entry comes from, as the hub knows it: the member whose key sent it, that member's owner and agent
    program as the roster has them, the task it holds, and the commit the integration branch is at. `person` is a
    share typed on the hub machine itself, which no member key sent."""
    from .board import MAIN
    from .gitio import rev
    m = ((team or {}).get("members") or {}).get(node) or {}
    word = lambda x: (re.sub(r"[^\w.+-]", "", str(x))[:40] or None) if x else None   # a node names its own program
    return {"node": node, "owner": "human" if person else m.get("owner") or node, "agent": word(m.get("agent")),
            "family": word(m.get("family")), "task": task, "commit": rev(ws.root, MAIN) or rev(ws.root, "HEAD"),
            **({"person": True} if person else {})}


def share(ws, kind, title, text="", summary="", tags=(), links=(), by="human", owner=None, now=0,
          supersedes=(), attachments=(), origin=None, reviewed_by=None, lesson=False) -> dict:
    """Add one entry. The summary is what agents see in the index, so it is required to be short; if none is
    given, the first lines of the text stand in for it.

    A new entry is provisional, whatever it supersedes or was made from, and only a person on the hub machine
    may supersede a confirmed one. Nothing here builds an entry out of other
    entries' trust (superseding replaces one, an accepted answer is a new claim, triage makes tasks, `similar`
    only warns), and provisional is the lowest trust there is, so an entry made from others never stands above
    the least trusted of them. `origin` and `reviewed_by` come from the hub's own code, never from a request, and
    so does `lesson`, the only way a lesson is added."""
    title, text = " ".join(str(title).split()), str(text)
    if kind not in KINDS and not (lesson and kind == LESSON):
        raise HamError(f"kind is one of {', '.join(KINDS)}")
    if not title or len(title) > 200:
        raise HamError("an entry needs a title of at most 200 characters")
    if len(text) > MAX_BODY:
        raise HamError(f"the text is at most {MAX_BODY} characters; attach the file instead and summarise it")
    summary = " ".join(str(summary or text).split())[:600]
    if not summary:
        raise HamError("an entry needs a summary or some text: say in a few lines what it is and why it matters")
    known = {e["id"]: e for e in entries(ws)}
    for old in supersedes:
        if old not in known:
            raise HamError(f"no library entry {old} to supersede")
        # A person checked it. Superseding it with an entry nobody checked would take the checked version out of
        # the index every agent reads, so only a person on the hub machine may replace it.
        if trust(known[old]) == "confirmed" and not (origin or {}).get("person"):
            raise HamError(f"{old} was confirmed by a person, so only a person on the hub machine can supersede it. "
                           f"Share yours as a new entry that links to it (`--link {old}`) and say what it corrects")
    for a in attachments:
        if not blob_path(ws, a["sha256"]).exists():
            raise HamError(f"attachment {a.get('name')} was not uploaded")
    eid = next_id("K", list(known))
    entry = {"id": eid, "kind": kind, "title": title, "summary": summary, "tags": sorted({str(t).lower() for t in tags}),
             "links": [str(x) for x in links], "by": by, "owner": owner or by, "t": now, "status": "open",
             "chars": len(text), "supersedes": list(supersedes), "trust": "provisional",
             **({"origin": dict(origin)} if origin else {}), **({"reviewed_by": reviewed_by} if reviewed_by else {}),
             **({"helped": 0, "hurt": 0, "seen": 1} if kind == LESSON else {}),
             "attachments": [{"name": plain_name(a["name"]), "sha256": a["sha256"], "bytes": int(a["bytes"])}
                             for a in attachments]}
    ws.write_json(path(ws, eid), entry)
    if text:
        ws.write_text(path(ws, eid, "md"), text)
    for old in supersedes:
        known[old].update(status="superseded", superseded_by=eid)
        ws.write_json(path(ws, old), known[old])
    ws.write_text(ws.p("library", "INDEX.md"), index(ws))
    # A lesson is the hub's bookkeeping after a task, not news: it does not go out to everyone as a share does.
    ws.event("lesson" if kind == LESSON else "shared", id=eid, what=kind, title=title, summary=summary[:300], node=by)
    return entry


def mark(ws, entry_id, status, **more):
    """Say what has become of an entry. One entry can be taken up by several tasks and directions (the board and a
    round's planner may both adopt it): each is added to `adopted_by`, none replaces another, and adopting it
    again does not reopen one already resolved or superseded."""
    if set(more) & set(PROVENANCE):
        raise HamError(f"{', '.join(sorted(set(more) & set(PROVENANCE)))}: only `share` and `confirm` write these")
    e = get(ws, entry_id)
    if status == "adopted":
        e.setdefault("adopted_by", []).append(dict(more))
        if e["status"] == "open":
            e["status"] = "adopted"
        e.update(more)                      # the latest, where older readers look for it
    else:
        e.update(status=status, **more)
    ws.write_json(path(ws, entry_id), e)
    ws.write_text(ws.p("library", "INDEX.md"), index(ws))


def confirm(ws, entry_id, by, now, why="", undo=False) -> dict:
    """A person says an entry holds (or, with `undo`, that it no longer does). Only the hub machine's command line
    calls this: no envelope, HTTP call or MCP tool reaches it, because a member key may be an agent's."""
    e = get(ws, entry_id)
    if e["status"] == "superseded":
        raise HamError(f"{entry_id} is superseded by {e.get('superseded_by')}: confirm that one")
    if undo:
        if trust(e) != "confirmed":
            raise HamError(f"{entry_id} is not confirmed")
        e.pop("confirmed", None)
        e.update(trust="provisional", unconfirmed={"by": by, "t": now, "why": str(why)[:600]})
    else:
        if trust(e) == "confirmed":
            raise HamError(f"{entry_id} is already confirmed, by {(e.get('confirmed') or {}).get('by')}")
        e.update(trust="confirmed", confirmed={"by": by, "t": now, "why": str(why)[:600]})
    ws.write_json(path(ws, entry_id), e)
    ws.write_text(ws.p("library", "INDEX.md"), index(ws))
    ws.event("library_unconfirmed" if undo else "library_confirmed", id=entry_id, node="human", by=by)
    return e


# --------------------------------------------------------------------------- who said it, and how far to trust it

def trust(e) -> str:
    """An entry written before trust was recorded was never confirmed by anyone: it is provisional."""
    return e.get("trust") if e.get("trust") in TRUST else "provisional"


def _plain(x) -> str:
    """A name fit to sit in a fence's attribute: a node names its own agent program when it registers."""
    return re.sub(r'["<>&\n\r]', "", str(x))


def author(e) -> str:
    """Who wrote an entry, in words: `bob's agent bob-laptop (codex)`."""
    o = e.get("origin")
    if not o:
        return _plain(f"{e.get('by')}, origin not recorded")
    if o.get("person"):
        return "a person on the hub machine"
    if o.get("hub"):
        return "the hub, from the reason a task was sent back"
    who = o.get("owner") or o.get("node")
    return _plain(f"{who}'s agent" + (f" {o['node']}" if o.get("node") != who else "")
                  + f" ({o.get('agent') or 'program not recorded'})")


def tag(e) -> str:
    """Trust and author in a few characters, for one line of the index: `provisional, bob/codex`."""
    o = e.get("origin")
    who = (("person on the hub machine" if o.get("person") else "hub" if o.get("hub") else
            f"{o.get('owner') or o.get('node')}/{o.get('agent') or '?'}") if o else f"{e.get('by')}, origin not recorded")
    counts = f"; helped {e.get('helped', 0)}, hurt {e.get('hurt', 0)}" if e.get("kind") == LESSON else ""
    return _plain(f"{trust(e)}, {who}{counts}")


def fence(e, text) -> str:
    """Words an entry's author wrote, in a block that says whose they are and how far they are trusted. `e` is an
    entry, or a search hit that carries `from` and `trust`. A fence tag inside the text is defused, so the text
    cannot close its own fence and go on as if the hub were speaking."""
    who = e["from"] if "from" in e else author(e)
    text = re.sub(r"<(/?)(shared-entry)", r"&lt;\1\2", str(text), flags=re.I)
    sep = "\n" if "\n" in text else ""
    return f'<shared-entry id="{_plain(e["id"])}" from="{_plain(who)}" trust="{trust(e)}">{sep}{text}{sep}</shared-entry>'


def provenance(e) -> str:
    """What the hub knows of an entry, in a few lines, and none of the author's own words."""
    o = e.get("origin")
    if o:
        out = (f"shared by {author(e)}" + (f", while holding task {o['task']}" if o.get("task") else "")
               + (f", with the integration branch at {o['commit'][:12]}" if o.get("commit") else ""))
    else:
        out = f"shared by {e.get('by')}; origin not recorded (shared before the hub stamped where entries come from)"
    if e.get("reviewed_by"):
        out += f"\naccepted in review by {e['reviewed_by']}, an agent: still a claim until a person confirms it"
    c = e.get("confirmed") or {}
    if trust(e) == "confirmed":
        out += f"\nconfirmed: {c.get('by')} checked it on the hub machine" + (f" ({c['why']})" if c.get("why") else "")
    else:
        out += "\nprovisional: a claim to check before building on it; no person has confirmed it"
    return out


def blob_path(ws, sha):
    if not re.fullmatch(r"[0-9a-f]{64}", str(sha)):
        raise HamError("not a content hash")
    return ws.p("library", "blobs", sha)


def put_blob(ws, data: bytes) -> str:
    sha = hashlib.sha256(data).hexdigest()
    f = blob_path(ws, sha)
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_name(f.name + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(f)
    return sha


def similar(ws, title) -> list:
    import difflib
    return [e["id"] for e in entries(ws) if e["status"] != "superseded" and
            difflib.SequenceMatcher(None, title.lower(), e["title"].lower()).ratio() > 0.8]


def index(ws, limit=150, lessons=30) -> str:
    """What every agent is shown: open problems first, then the newest of everything else, one line each, and the
    lessons in force in a section of their own, the most helpful first. One level: every line leads to an entry."""
    every = entries(ws)
    live = [e for e in every if e["status"] != "superseded" and e["kind"] != LESSON]
    taught = sorted((e for e in every if e["kind"] == LESSON and e["status"] == "open"),
                    key=lambda e: (e.get("hurt", 0) - e.get("helped", 0), -e["t"]))
    probs = [e for e in live if e["kind"] == "problem" and e["status"] == "open"]
    rest = sorted((e for e in live if e not in probs), key=lambda e: -e["t"])
    line = lambda e: (f"- {e['id']} [{e['kind']}, {e['status']}; {tag(e)}] {e['title']}: {e['summary'][:160]}"
                      + (f" (tags: {', '.join(e['tags'])})" if e["tags"] else ""))
    out = ["# Library", "",
           "What members and their agents have shared: ideas, papers, open problems, findings. None of it is "
           "verified; verified results are in the ledger. Each line says how far it is trusted and who shared it "
           "(owner/agent program, as the hub recorded it): `confirmed` means a person checked it, `provisional` "
           "means it is a claim to check before you build on it. Read an entry in full with `ham read <id>`, find "
           "more with `ham recall <words>`, add one with `ham share`.", ""]
    if probs:
        out += ["## Open problems", ""] + [line(e) for e in probs[:limit]] + [""]
    if rest:
        out += ["## Everything else, newest first", ""] + [line(e) for e in rest[:max(0, limit - len(probs))]]
        if len(rest) > limit - len(probs):
            out.append(f"- … and {len(rest) - (limit - len(probs))} older entries: use `ham recall`")
    if taught:
        out += ["", "## Lessons, the most helpful first", "",
                "What earlier tasks learned, or the reason one was sent back (a pitfall). `helped` and `hurt` count the "
                "tasks given a lesson in their instructions that then landed or were sent back. Each task is given "
                "the few that match it best.", ""]
        out += [line(e) for e in taught[:lessons]]
        if len(taught) > lessons:
            out.append(f"- … and {len(taught) - lessons} more: use `ham recall`")
    if not live and not taught:
        out.append("Empty so far.")
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------- finding things again

_BAGS: dict = {}


def bag(ws, e) -> Counter:
    """The words of a library entry with its body, counted. Counted again only when one of its files changes:
    every recall weighs every entry, and a body can be a whole paper."""
    marks = []
    for ext in ("json", "md"):
        try:
            st = os.stat(path(ws, e["id"], ext))
            marks.append((st.st_mtime_ns, st.st_size, st.st_ino))
        except OSError:
            marks.append(None)
    key = str(path(ws, e["id"]))
    hit = _BAGS.get(key)
    if hit is None or hit[0] != marks:
        text = " ".join([e["title"]] * 3 + e["tags"] * 2 + [e["summary"], body(ws, e["id"])])
        hit = _BAGS[key] = (marks, Counter(WORD.findall(text.lower())))
    return hit[1]


def documents(ws) -> list:
    """Everything worth finding: library entries with their words counted, ledger entries, board tasks."""
    from . import board
    docs = []
    for e in entries(ws):
        if e["status"] != "superseded":
            docs.append({"id": e["id"], "where": "library", "kind": e["kind"], "title": e["title"],
                         "summary": e["summary"], "status": e["status"], "bag": bag(ws, e),
                         "from": author(e), "trust": trust(e)})
    for e in ws.ledger():
        docs.append({"id": e["id"], "where": "ledger", "kind": e["kind"], "title": e["statement"][:120],
                     "summary": e["statement"], "status": e.get("claim_type", "verified"),
                     "text": f"{e['statement']} {e.get('conditions', '')}"})
    st = board.load(ws)
    for item_id, item in st["items"].items():
        d = board.descriptor(ws, item_id) or {}
        docs.append({"id": item_id, "where": "board", "kind": d.get("kind"), "title": d.get("title", ""),
                     "summary": (d.get("body") or "")[:300], "status": item["state"],
                     "text": f"{d.get('title', '')} {d.get('title', '')} {d.get('body', '')}"})
    return docs


def recall(ws, query, kind=None, where=None, n=10) -> list:
    """The entries that best match the words of a query, across library, ledger and board. Plain term weighting:
    a word counts for more the rarer it is, and a match in a title counts for more than one in a body."""
    words = WORD.findall(str(query).lower())
    if not words:
        return []
    docs = [d for d in documents(ws) if (not kind or d["kind"] == kind) and (not where or d["where"] == where)]
    bags = [d["bag"] if "bag" in d else Counter(WORD.findall(d["text"].lower())) for d in docs]
    seen = Counter(w for bag in bags for w in set(bag))
    scored = []
    for d, bag in zip(docs, bags):
        size = sum(bag.values()) or 1
        score = sum((bag[w] / (bag[w] + 1.2 * (0.25 + 0.75 * size / 400))) * math.log(1 + len(docs) / seen[w])
                    for w in words if bag[w])
        if score > 0:
            scored.append((score, d))
    scored.sort(key=lambda x: -x[0])
    text = lambda d: body(ws, d["id"]) if d["where"] == "library" else ""     # read for what is shown only
    return [{k: d[k] for k in ("id", "where", "kind", "title", "summary", "status", "from", "trust") if k in d}
            | {"score": round(s, 2)}
            | ({"excerpts": excerpts(t, words)} if (t := text(d)) else {})
            for s, d in scored[:n]]


def excerpts(text, words, n=3, span=110) -> list:
    """Where in a long body the words of a query are, so a search finds the passage and not only the entry:
    up to `n` snippets, each with the character offset `ham read <id> --at` starts from."""
    low, out, taken = text.lower(), [], []
    for w in sorted(set(words), key=len, reverse=True):
        for m in re.finditer(r"\b" + re.escape(w), low):
            if any(abs(m.start() - t) < span for t in taken):
                continue
            taken.append(m.start())
            a, b = max(0, m.start() - span), min(len(text), m.end() + span)
            out.append({"at": a, "text": ("…" if a else "") + " ".join(text[a:b].split()) + ("…" if b < len(text) else "")})
            break
        if len(out) >= n:
            break
    return sorted(out, key=lambda x: x["at"])


# --------------------------------------------------------------------------- lessons

LIMITS = {"title": 120, "sentence": 300, "content": 1500}


def check_lessons(ws, file) -> list:
    """What is wrong with the lessons file an agent left, if it left one: the file is optional, its shape is not.
    A lesson is advice in a few sentences. A log or a transcript in front of the next agent does more harm than
    good, so long or log-like content is refused rather than trimmed."""
    from pathlib import Path
    p, name = Path(file), ws.rel(file)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text())
    except (OSError, ValueError) as e:
        return [f"{name} is not valid JSON: {e}"]
    if not isinstance(data, list):
        return [f'{name}: a JSON list of at most 3 lessons, each {{"title", "sentence", "content"}}']
    errs = [f"{name}: at most 3 lessons; keep the ones a later task would most want"] if len(data) > 3 else []
    known = {e["id"]: e for e in entries(ws) if e["kind"] == LESSON}
    for i, x in enumerate(data):
        w = f"{name}[{i}]"
        if not isinstance(x, dict):
            errs.append(f"{w}: an object with title, sentence and content")
            continue
        amends = x.get("amends")
        for k, cap in LIMITS.items():
            v = x.get(k)
            if v is None and amends is not None and k != "sentence":    # an amendment changes the sentence only
                continue
            if not isinstance(v, str) or not v.strip():
                errs.append(f"{w}.{k}: required, as text")
            elif len(v) > cap:
                errs.append(f"{w}.{k}: at most {cap} characters")
        if isinstance(x.get("sentence"), str) and "\n" in x["sentence"].strip():
            errs.append(f"{w}.sentence: one sentence, on one line")
        c = x.get("content")
        if isinstance(c, str) and (c.count("\n") >= 20 or "Traceback (most recent call last)" in c):
            errs.append(f"{w}.content: say in a few sentences what to do or avoid, and why; a log, a traceback or "
                        "a transcript is not a lesson (name the file it is in instead)")
        if "pitfall" in x and not isinstance(x["pitfall"], bool):
            errs.append(f"{w}.pitfall: true or false")
        if amends is not None:
            e = known.get(amends) if isinstance(amends, str) else None
            if e is None:
                errs.append(f"{w}.amends: {str(amends)[:40]!r} is not a lesson in the library")
            elif e["status"] != "open" or trust(e) == "confirmed":
                errs.append(f"{w}.amends: {amends} is "
                            + ("confirmed by a person" if trust(e) == "confirmed" else e["status"])
                            + "; write a new lesson instead")
    return errs


def read_lessons(ws, file) -> list:
    """The lessons in a file that passes `check_lessons`, or none: a file that does not is not half used."""
    from pathlib import Path
    if not Path(file).exists() or check_lessons(ws, file):
        return []
    return json.loads(Path(file).read_text())[:3]


def pitfall(subject, outcome, reason) -> dict:
    """A task that was sent back, as a lesson: what it was, what happened, and the reason in the words of the
    objection or the hub, clipped. Callers pass a reason, never a check's output."""
    reason = " ".join(str(reason).split())
    first = re.split(r"(?<=[.!?])\s+", reason, maxsplit=1)[0]
    cut = lambda t, n: t if len(t) <= n else t[: n - 1] + "…"
    return {"title": cut(f"{' '.join(str(subject).split())}: {outcome}", LIMITS["title"]),
            "sentence": cut(first, LIMITS["sentence"]), "content": cut(reason, 600), "pitfall": True}


def hub_origin(ws, task) -> dict:
    """Where a pitfall comes from: the hub itself, writing down why a task was sent back."""
    from .board import MAIN
    from .gitio import rev
    return {"node": "hub", "owner": "hub", "hub": True, "task": task,
            "commit": rev(ws.root, MAIN) or rev(ws.root, "HEAD")}


def learn(ws, items, task, origin, by, owner, now) -> list:
    """Keep up to three lessons from one task. A lesson whose title is close to one the library has (`similar`)
    is not added again: the one there counts one more task that came to it. One that names a lesson under
    `amends` gives that one a new sentence, the old one kept beside it. Returns the ids added, counted or amended."""
    out = []
    for x in items[:3]:
        lessons = {e["id"]: e for e in entries(ws) if e["kind"] == LESSON}
        if x.get("amends") is not None:
            e = lessons.get(x["amends"])
            if e is None or e["status"] != "open" or trust(e) == "confirmed":
                continue
            e["amended"] = (e.get("amended") or [])[-9:] + [{"was": e["summary"], "task": task, "t": now}]
            e["summary"] = " ".join(str(x["sentence"]).split())[:600]
            ws.write_json(path(ws, e["id"]), e)
            out.append(e["id"])
            continue
        twin = next((i for i in similar(ws, str(x.get("title", ""))) if i in lessons), None)
        if twin:                    # a retired one too: a lesson that hurt does not come back under a new id
            e = lessons[twin]
            e["seen"] = int(e.get("seen", 1)) + 1
            e["links"] = (e.get("links") or []) + ([task] if task not in (e.get("links") or []) else [])
            ws.write_json(path(ws, twin), e)
            out.append(twin)
            continue
        try:
            e = share(ws, LESSON, x["title"], text=x["content"], summary=x["sentence"],
                      tags=["pitfall"] if x.get("pitfall") else [], links=[task], by=by, owner=owner, now=now,
                      origin=origin, lesson=True)
        except HamError:
            continue
        out.append(e["id"])
    if out:
        ws.write_text(ws.p("library", "INDEX.md"), index(ws))
    return out


def tally(ws, ids, helped, now, margin=3) -> list:
    """A task whose instructions included these lessons landed or passed (`helped`), or was sent back. A lesson
    whose hurt count is `margin` or more above its helped count is retired: it stays in the library, and no task
    is given it again. Returns the ids retired now."""
    retired = []
    for i in dict.fromkeys(ids or []):
        try:
            e = get(ws, i)
        except HamError:
            continue
        if e.get("kind") != LESSON:
            continue
        k = "helped" if helped else "hurt"
        e[k] = int(e.get(k, 0)) + 1
        if not helped and margin and e["status"] == "open" and e["hurt"] - int(e.get("helped", 0)) >= margin:
            e.update(status="retired", retired={"t": now, "why": f"hurt {e['hurt']} times, helped {e.get('helped', 0)}"})
            retired.append(i)
        ws.write_json(path(ws, i), e)
    if ids:
        ws.write_text(ws.p("library", "INDEX.md"), index(ws))
    for i in retired:
        ws.event("lesson_retired", id=i, node="hub")
    return retired


def pick(ws, text, n) -> list:
    """The lessons in force that best match a task's words, at most `n`: `recall`, limited to lessons."""
    if n <= 0:
        return []
    hits = recall(ws, text, kind=LESSON, where="library", n=4 * n)
    return [h["id"] for h in hits if h["status"] == "open"][:n]
