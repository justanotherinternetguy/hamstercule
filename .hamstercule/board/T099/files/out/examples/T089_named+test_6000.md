## Code to start from

Cut from ham/main at 37ff5cd4 by word match, not checked; line numbers are where the code was then.

`hamstercule/board.py` `issue` :1151-1211
```python
def issue(ws, st, item_id, part, now, errors=()):
    """Open (or reopen) one leased task of an item, with everything the hub needs to lease and accept it."""
    from . import loop
    d, item, cfg = descriptor(ws, item_id), st["items"][item_id], ws.cfg["board"]
    tid, home = f"{item_id}.{part}", ws.rel(ws.p("board", item_id))
    old = st["tasks"].get(tid) or {}
    fresh = old.get("for") != item["attempt"] or old.get("state") == "done"    # a new attempt, not a retry
    n = old.get("attempt", 0) + 1
    rec = {"state": "open", "attempt": n,
           "try": 1 if fresh else old.get("try", 1) + 1,
           "for": item["attempt"], "item": item_id, "node": None, "lease": None, "until": 0,
           "expiries": 0 if fresh else old.get("expiries", 0), "base": None, "sub": None, "opened": now,
           "errors": list(errors)[:12], "last_node": old.get("node")}
    if part == "do" and d.get("avoid_family"):     # better done by a model of another family (see `Hub.on_want`)
        rec["avoid_family"] = d["avoid_family"]
    if part == "do" and d.get("compute"):           # better done on a machine that has it (see `Hub.on_want`)
        rec["compute"] = d["compute"]
    if d["kind"] in loop.ROLES:
        rec.update(role=loop.ROLES[d["kind"]], cap="plan", judges=[], files=[f"{home}/{d['kind']}.json"],
                   prefixes=[], code=False, minutes=cfg["research_minutes"])
    elif d["kind"] == "triage":
        rec.update(role="steward", cap="plan", judges=[], files=[f"{home}/plan.json"], prefixes=[], code=False,
                   minutes=cfg["research_minutes"])
    elif d["kind"] == "intake":
        rec.update(role="intake", cap="plan", judges=[], files=[f"{home}/intake.json"], prefixes=[], code=False,
                   minutes=max(cfg["research_minutes"], 45))
    elif d["kind"] == "scout":
        rec.update(role="scout", cap="research", judges=[], files=[f"{home}/finds.json"], prefixes=[], code=False,
                   minutes=cfg["research_minutes"])
    elif d["kind"] == "steer":
        rec.update(role="orchestrator", cap="plan", judges=[], files=[f"{home}/decision.json"], prefixes=[],
                   code=False, minutes=cfg["research_minutes"])
    else:
        rec.update(role="worker", cap=KINDS[d["kind"]], judges=[],
                   files=[f"{home}/report.md", f"{home}/lessons.json"],     # the lessons file is optional
                   prefixes=[f"{home}/files/"],         # what the report relies on is handed in with it
                   code=d["kind"] == "do", minutes=(cfg["do_minutes"] if d["kind"] == "do" else cfg["research_minutes"])
                   * (2 if d.get("difficulty") == "hard" else 1))        # a hard task is given the time it takes
        report = ws.p("board", item_id, "report.md")
        if fresh and item["attempt"] > 1 and report.exists():  # the last attempt's report is not this one's: kept
            report.replace(report.with_name(f"report.{item['attempt'] - 1}.md"))    # aside, never read as handed in
        if fresh:               # lessons left by an attempt that was sent back are not kept, nor read as this one's
            ws.p("board", item_id, "lessons.json").unlink(missing_ok=True)
        # Chosen once, here, and kept with the lease: the prompt a node writes shows the same ones, and the hub knows
        # which to credit or blame for how this attempt ends.
        rec["lessons"] = library.pick(ws, f"{d['title']}\n{d['body']}", int(ws.cfg["lessons"]["per_task"]))
        if d["kind"] == "do":       # where to start, chosen the same way and kept with the lease (seed.py)
            try:
                rec["seed"] = seed.choose(ws, st, d["title"], d["body"], int(cfg.get("seed_files", 5)),
                                          int(cfg.get("seed_symbols", 3)))
                if cfg.get("seed_ab", False) and int(re.sub(r"\D", "", item_id) or 0) % 2:
                    rec["seed_off"] = True      # the A/B split: chosen and scored, but not shown
            except Exception:       # a seed never stops a task from being issued
                rec["seed"] = {}
    st["tasks"][tid] = rec
    ws.event("task_open", task=tid, cap=rec["cap"])
    t = task(ws, st, tid)
    ws.write_text(ws.p("prompts", f"{tid}.md"), prompt(ws, st, t, rec["errors"]))
    ws.write_json(ws.p("prompts", f"{tid}.json"),
                  {"id": tid, "role": rec["role"], "attempt": rec["attempt"],
                   "outputs": {k: ws.rel(v) for k, v in t.outputs.items()}, "ctx": t.ctx})
```

`hamstercule/instructions.py` `write` :159-187 (signature)
```python
def write(wt, ws) -> list:
    """Write the shared section into AGENTS.md at the root of a task's worktree, and the imports that let Claude
```

`hamstercule/metrics.py` `arms_of` :162-177 (signature)
```python
def arms_of(opened, scored, task, upto) -> dict:
    """Which A/B arm a `do` run was in, for the seed and the code map: from the `arms` of the latest `task_open` or
```

`hamstercule/ws.py` `Workspace` :248-518 (signature)
```python
class Workspace:
# methods: __init__ :249, p :255, rel :258, abs :270, autonomous :274, team :279, lock :284, read_json :315, write_json :340, write_text :373, append_jsonl :385, read_jsonl :398
```

`hamstercule/ws.py` `load_config` :155-173 (signature)
```python
def load_config(path: Path) -> dict:
```

`hamstercule/board.py` `prompt` :1560-1663 (signature)
```python
def prompt(ws, st, t, errors) -> str:
```
