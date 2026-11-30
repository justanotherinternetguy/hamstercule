"""The library: what the run knows that is not yet verified, and where long material lives.

An entry is an idea, a paper, an open problem, a finding or a plain note. It has a title, a short summary, tags,
links, and a body of any length; a paper or a dataset description can carry attachments, stored once by content
hash. Entries are written by anyone on the run, attributed, never edited in place (a newer entry supersedes an
older one) and never trusted on their own: the ledger is the verified tier, and an entry gets there only through
independent verification. What the library adds is reach: one command shares a whole paper with every agent on
the run, one command finds it again, and a short index is what every agent is shown.
"""
from __future__ import annotations

import hashlib
import math
import os
import re
from collections import Counter

from .engine import next_id
from .ws import HamError

KINDS = ("idea", "paper", "problem", "finding", "note")
OPEN = ("open",)                       # other statuses: adopted (a task works on it), resolved, verified, superseded
MAX_BODY = 2_000_000
WORD = re.compile(r"[a-z0-9][a-z0-9_+-]{1,}")


ID = re.compile(r"K\d{3,}")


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


def share(ws, kind, title, text="", summary="", tags=(), links=(), by="human", owner=None, now=0,
          supersedes=(), attachments=()) -> dict:
    """Add one entry. The summary is what agents see in the index, so it is required to be short; if none is
    given, the first lines of the text stand in for it."""
    title, text = " ".join(str(title).split()), str(text)
    if kind not in KINDS:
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
    for a in attachments:
        if not blob_path(ws, a["sha256"]).exists():
            raise HamError(f"attachment {a.get('name')} was not uploaded")
    eid = next_id("K", list(known))
    entry = {"id": eid, "kind": kind, "title": title, "summary": summary, "tags": sorted({str(t).lower() for t in tags}),
             "links": [str(x) for x in links], "by": by, "owner": owner or by, "t": now, "status": "open",
             "chars": len(text), "supersedes": list(supersedes),
             "attachments": [{"name": plain_name(a["name"]), "sha256": a["sha256"], "bytes": int(a["bytes"])}
                             for a in attachments]}
    ws.write_json(path(ws, eid), entry)
    if text:
        ws.write_text(path(ws, eid, "md"), text)
    for old in supersedes:
        known[old].update(status="superseded", superseded_by=eid)
        ws.write_json(path(ws, old), known[old])
    ws.write_text(ws.p("library", "INDEX.md"), index(ws))
    ws.event("shared", id=eid, what=kind, title=title, summary=summary[:300], node=by)
    return entry


def mark(ws, entry_id, status, **more):
    """Say what has become of an entry. One entry can be taken up by several tasks and directions (the board and a
    round's planner may both adopt it): each is added to `adopted_by`, none replaces another, and adopting it
    again does not reopen one already resolved or superseded."""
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


def index(ws, limit=150) -> str:
    """What every agent is shown: open problems first, then the newest of everything else, one line each."""
    live = [e for e in entries(ws) if e["status"] != "superseded"]
    probs = [e for e in live if e["kind"] == "problem" and e["status"] == "open"]
    rest = sorted((e for e in live if e not in probs), key=lambda e: -e["t"])
    line = lambda e: (f"- {e['id']} [{e['kind']}, {e['status']}] {e['title']}: {e['summary'][:160]}"
                      + (f" (tags: {', '.join(e['tags'])})" if e["tags"] else ""))
    out = ["# Library", "",
           "What members and their agents have shared: ideas, papers, open problems, findings. None of it is "
           "verified; verified results are in the ledger. Read an entry in full with `ham read <id>`, find more "
           "with `ham recall <words>`, add one with `ham share`.", ""]
    if probs:
        out += ["## Open problems", ""] + [line(e) for e in probs[:limit]] + [""]
    if rest:
        out += ["## Everything else, newest first", ""] + [line(e) for e in rest[:max(0, limit - len(probs))]]
        if len(rest) > limit - len(probs):
            out.append(f"- … and {len(rest) - (limit - len(probs))} older entries: use `ham recall`")
    if not live:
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
                         "summary": e["summary"], "status": e["status"], "bag": bag(ws, e)})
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
    return [{k: d[k] for k in ("id", "where", "kind", "title", "summary", "status")} | {"score": round(s, 2)}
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
