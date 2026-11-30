"""Posting what happens in a run to a Discord channel, through a webhook only the hub knows.

A webhook address is a password: whoever has it can post to the channel. So it is kept in the hub's `local/`,
which is never published, and members' agents never see it. An agent says where its task stands with
`ham progress <task> "..."`; that is an event like any other, and a relay in the serving hub reads the event log
and posts each one of interest: the agents' own progress, and the moments a team follows (a task taken, handed
in, landed or failed, a new champion, a round closed). The relay keeps its place in the log, so a hub that
restarts posts nothing twice and loses nothing, and a slow or refusing Discord never holds up a request."""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

from .ws import HamError

WEBHOOK = re.compile(r"https://(?:(?:canary|ptb)\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w-]+")
PROGRESS_MAX = 1200
# What a team following the run hears besides the agents' own progress: the event, its colour.
WATCHED = {"leased": 0x95A5A6, "submitted": 0x3498DB, "task_completed": 0x2ECC71, "task_failed": 0xE74C3C,
           "task_sent_back": 0xE67E22, "task_asked": 0xF1C40F, "task_flagged": 0xF1C40F, "champion": 0x9B59B6, "round_closed": 0x1ABC9C,
           "halted": 0xE74C3C, "done": 0x2ECC71, "shared": 0x5865F2, "ledger_added": 0x16A085,
           "intaken": 0x2ECC71, "joined": 0x95A5A6}
PROGRESS = 0x5865F2


def path(ws):
    return ws.p("local", "discord.json")


def settings(ws) -> dict:
    return ws.read_json(path(ws), {}) or {}


def configure(ws, url=None, events=None, off=False) -> dict:
    """Set (or clear) the webhook. The relay starts from the end of the log: nothing older is posted."""
    cur = settings(ws)
    if off:
        cur = {**cur, "webhook": ""}
    if url is not None:
        url = url.strip()
        if not WEBHOOK.fullmatch(url):
            raise HamError("not a Discord webhook address (https://discord.com/api/webhooks/<id>/<token>)")
        from .hub import Events
        cur.update(webhook=url, sent=len(Events(ws.p("events.jsonl")).read()))
    if events is not None:
        cur["events"] = bool(events)
    cur.setdefault("events", True)
    ws.p("local").mkdir(parents=True, exist_ok=True)
    if not path(ws).exists():           # the webhook is never readable by others, not even for a moment
        os.close(os.open(path(ws), os.O_CREAT | os.O_WRONLY, 0o600))
    ws.write_json(path(ws), cur)
    os.chmod(path(ws), 0o600)
    return cur


def post(url, payload, opener=urllib.request.urlopen) -> tuple[int, float]:
    """One message to a webhook: (HTTP status, seconds Discord asks to wait before the next)."""
    req = urllib.request.Request(url + "?wait=false", data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "hamstercule"})
    try:
        with opener(req, timeout=15) as r:
            left = r.headers.get("X-RateLimit-Remaining")
            reset = float(r.headers.get("X-RateLimit-Reset-After") or 0)
            return r.status, reset if left == "0" else 0.0
    except urllib.error.HTTPError as e:
        with e:
            try:
                wait = float(json.loads(e.read() or b"{}").get("retry_after") or 0)
            except ValueError:
                wait = 0.0
            return e.code, wait or float(e.headers.get("Retry-After") or 0)
    except (urllib.error.URLError, OSError):
        return 0, 5.0


def message(e, team, titles=None, run=None) -> dict | None:
    """The Discord message for one event, or None for one nobody follows there. Every text that came from a
    member is posted as it was written, with mentions switched off: nobody can ping a channel through a run."""
    k = e.get("event")
    node = e.get("node") or e.get("by") or ""
    m = (team.get("members") or {}).get(node) or {}
    who = f"{node} ({m['owner']})" if m.get("owner") and m["owner"] != node else node
    agent = m.get("agent") or ""
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(e.get("t") or time.time()))
    if k == "progress":
        title = f"{e.get('task')}" + (f" · {e['title']}" if e.get("title") else "")
        embed = {"author": {"name": f"{who}" + (f" · {agent}" if agent else "")}, "title": title[:256],
                 "description": str(e.get("text", ""))[:PROGRESS_MAX], "color": PROGRESS, "timestamp": stamp,
                 "footer": {"text": (e.get("role") or "task") + (" · milestone" if e.get("milestone") else "")}}
    elif k in WATCHED:
        from .hub import log_line
        line = log_line(e)
        if not line:
            return None
        text = line.split(" ", 1)[1] if " " in line else line         # the log line without its clock
        task = str(e.get("task") or "")
        extra = (titles or {}).get(task.split(".")[0]) if task else None
        embed = {"description": (text + (f"\n*{extra}*" if extra else ""))[:2000], "color": WATCHED[k],
                 "timestamp": stamp}
        if node:
            embed["author"] = {"name": who + (f" · {agent}" if agent else "")}
    else:
        return None
    if run:                             # several runs can share one channel: each post says which it is from
        embed["footer"] = {"text": " · ".join(x for x in (run, (embed.get("footer") or {}).get("text")) if x)}
    return {"username": f"Hamstercule · {run}"[:80] if run else "Hamstercule", "embeds": [embed],
            "allowed_mentions": {"parse": []}}


ROUTINE = {"leased", "submitted", "task_completed", "task_sent_back", "shared", "ledger_added", "joined"}


def plan(events, team, titles, run, events_on=True) -> list:
    """The messages for a stretch of the log. Agents' own updates and the moments that matter (a failure, a
    question for a person, a new champion, the run done) are each their own entry; routine events become one
    summary when there are many of them, so a busy run stays within what Discord takes (about 30 posts a
    minute). Up to 10 entries go in one message, and no more text than Discord takes in one."""
    embeds, routine = [], []
    for e in events:
        k = e.get("event")
        if k in WATCHED and not events_on:
            continue
        if k in ROUTINE:
            routine.append(e)
            continue
        m = message(e, team, titles, run)
        if m:
            embeds.append(m["embeds"][0])
    if len(routine) <= 4:
        embeds += [m["embeds"][0] for m in (message(e, team, titles, run) for e in routine) if m]
    else:
        counts, ids = {}, {}
        for e in routine:
            counts[e["event"]] = counts.get(e["event"], 0) + 1
            ids.setdefault(e["event"], []).append(str(e.get("task") or e.get("id") or e.get("node") or ""))
        said = {"leased": "taken", "submitted": "handed in", "task_completed": "landed", "task_sent_back": "sent back",
                "shared": "shared", "ledger_added": "ledger entries", "joined": "agents joined"}
        lines = [f"**{n} {said[k]}**: " + ", ".join(x for x in ids[k][:12] if x) + (" …" if len(ids[k]) > 12 else "")
                 for k, n in sorted(counts.items(), key=lambda kv: -kv[1])]
        embeds.append({"title": f"{len(routine)} things happened", "description": "\n".join(lines)[:2000],
                       "color": WATCHED["task_completed"], "footer": {"text": run}})
    name = f"Hamstercule · {run}"[:80] if run else "Hamstercule"
    batches, size = [], 0
    for embed in embeds:
        n = embed_chars(embed)
        if not batches or len(batches[-1]) == 10 or size + n > MESSAGE_CHARS:
            batches.append([])
            size = 0
        batches[-1].append(embed)
        size += n
    return [{"username": name, "embeds": b, "allowed_mentions": {"parse": []}} for b in batches]


MESSAGE_CHARS = 5900        # Discord refuses a message whose embeds hold more than 6000 characters in all


def embed_chars(embed) -> int:
    """An embed's text as Discord counts it towards a message's limit."""
    return (len(embed.get("title") or "") + len(embed.get("description") or "")
            + len((embed.get("footer") or {}).get("text") or "") + len((embed.get("author") or {}).get("name") or "")
            + sum(len(f.get("name") or "") + len(f.get("value") or "") for f in embed.get("fields") or []))


def relay(hub, stop, out=print, poll=3.0, opener=urllib.request.urlopen, once=False, spacing=2.0):
    """Post the run's events to the webhook as they are written, in order, from where the last post stopped."""
    from .hub import Events
    from . import board
    log = Events(hub.ws.p("events.jsonl"))
    while not stop.is_set():
        cfg = settings(hub.ws)
        url, sent = cfg.get("webhook"), int(cfg.get("sent") or 0)
        items = log.read()
        if url and sent < len(items):
            upto = min(len(items), sent + 500)
            team = hub.team() or {}
            st = board.load(hub.ws)
            titles = {i: (board.descriptor(hub.ws, i) or {}).get("title") for i in st["items"]}
            for msg in plan(items[sent:upto], team, titles, hub.ws.cfg["problem"]["name"] or hub.root.name,
                            cfg.get("events", True)):
                while not stop.is_set():
                    status, wait = post(url, msg, opener)
                    if status in (200, 204):
                        stop.wait(max(wait, spacing))       # well within Discord's rate
                        break
                    if status == 429 or status == 0 or status >= 500:      # Discord says wait, or is away
                        stop.wait(max(wait, 1.0))
                        continue
                    out(f"discord refused a post (HTTP {status}); check the webhook with `ham hub discord`")
                    break
                if stop.is_set():
                    return
            with hub.ws.lock():             # keep the place: a restart posts nothing twice
                cur = settings(hub.ws)
                if cur.get("webhook") == url:
                    cur["sent"] = upto
                    hub.ws.write_json(path(hub.ws), cur)
        if once:
            return
        stop.wait(poll)


def start(hub, out=print) -> threading.Event:
    stop = threading.Event()
    threading.Thread(target=relay, args=(hub, stop, out), daemon=True).start()
    return stop
