## Code to start from

Cut from ham/main at 9b8daff0 by word match, not checked; line numbers are where the code was then.

`hamstercule/node.py` `Node.prepare` :752-794
```python
    def prepare(self, lease, held=False, tar=None) -> dict:
        """The worktree and prompt of a lease. A lease this node already holds is left exactly as it is: an agent
        may be at work in it."""
        tid = lease["task"]
        wt = self.dir / "wt" / tid
        if rev(self.proj, lease["base"] or "none") is None:
            raise HamError(f"base commit {lease['base']} of {tid} is not on the remote yet; run `ham work next` again")
        fresh = not (held and (wt / WS / "state.json").exists() and self.genuine(wt))
        if not fresh:
            ws = Workspace(wt)
        else:
            ws0 = Workspace(self.dir / "state")
            self.discard(wt)            # what an earlier lease left (its prompt, its drafts' trees) starts over
            self.worktree(wt, lease["base"], ws0.cfg["round"]["link"])
            ws = self.materialise(wt, tar=tar)
            instructions.write(wt, ws)      # AGENTS.md's shared section, from what the run trusts
        task, st, rec = board.find(ws, tid)
        if task is None:
            raise HamError(f"{tid} is not a current task on the hub any more; release it with `ham work release {tid}`")
        path = ws.p("prompts", f"{tid}.md")
        if fresh or not path.exists():         # a new worktree has the hub's copy, with the hub's own paths
            if "item" in rec:                       # the prompt shows the notes so far: later ones are news
                self.notes(tid)
            elif task.role == "prover":             # the results its slot starts from, and no others
                slot = task.ctx["slot"]
                self.draft_trees(ws, lease["base"], {str(k).replace("/", "-") for k in [slot.get("base"), *slot.get("also", [])]},
                                 tar)
            elif task.role != "verifier":
                self.draft_trees(ws, lease["base"], tar=tar)
            for out in task.outputs.values():       # git carries no empty directories: a fresh worktree lacks
                out.parent.mkdir(parents=True, exist_ok=True)       # the ones the prompt names
            if task.ctx.get("slot"):
                ws.abs(task.ctx["slot"]["work"]).mkdir(parents=True, exist_ok=True)
                (ws.abs(task.ctx["slot"]["dir"]) / "evidence").mkdir(parents=True, exist_ok=True)
            ws.write_text(path, self.prompt(ws, st, task, rec, rec.get("errors", [])))
        hint = ws.cfg["models"].get(task.role) or ws.cfg["models"].get("default") or {}
        # How hard a board task is says how much thinking it gets: an easy one should not spend a hard one's usage.
        effort = (ws.cfg["board"].get("effort") or {}).get(task.ctx.get("difficulty") or "") or hint.get("effort")
        return {"id": tid, "role": task.role, "attempt": lease["attempt"], "worktree": str(wt), "prompt_file": str(path),
                "prompt": f"Read {path} and follow it exactly.", "model": hint.get("model"), "effort": effort,
                **{k: v for k, v in hint.items() if k.endswith("_model")},
                "until": lease["until"], "lease": lease["lease"],
                **({"compute": task.ctx["compute"]} if task.ctx.get("compute") else {})}
```

`hamstercule/board.py` `prompt` :1585-1688 (signature)
```python
def prompt(ws, st, t, errors) -> str:
```

`hamstercule/render.py` `prompt` :133-170 (signature)
```python
def prompt(ws, st, t, errors) -> str:
    """The complete instructions for one task, written to .hamstercule/prompts/<task id>.md."""
```

`hamstercule/render.py` `portable` :117-128
```python
def portable(ws, text, keep=False) -> str:
    """Rewrite absolute paths under the repository root as relative ones, so the text reads the same on any
    machine. With keep=True the two places that must stay absolute (the root itself, the ham command) are
    restored from their placeholders, quoted for the shell: the prompts run them as commands (`cd {{root}}`),
    and a path may have a space in it. Only a path that starts at the root is rewritten: `/x/home/me/proj/a`,
    which merely contains the root, is left alone."""
    text = re.sub(r"(?<![\w./~-])" + re.escape(str(ws.root) + "/"), "", text)
    if keep:
        # The ham command carries no path: it finds the task's repository from the directory it runs in (and
        # from HAM_ROOT in an agent the node started), so it reads the same in every task's prompt.
        text = text.replace(ROOT, shlex.quote(str(ws.root))).replace(HAMCMD, shlex.quote(str(HAM)))
    return text
```

`tests/test_node_update.py` `StaleNodeGating.want` :587-590
```python
    def want(self, who, code=None):
        reply = self.send("want", {"n": 1, **({"code": code, "draining": False} if code else {})}, who)
        self.assertTrue(reply["ok"], reply)
        return reply
```

`hamstercule/board.py` `text` :2325-2350 (signature)
```python
def text(ws, st) -> str:
```

`hamstercule/node.py` `Node` :195-1618 (signature)
```python
class Node:
# methods: __init__ :204, __getattr__ :227, use :235, migrate :244, load :254, save :285, locked :291, edit :330, leases :339, genuine :344, sync :358, wait_published :385
```

`hamstercule/render.py` `other_code` :421-438 (signature)
```python
def other_code(ws) -> str:
    """Drafts whose code the task's worktree does not have, each with the checkout a node laid out for it."""
```

`hamstercule/node.py` `Node.submit` :800-837 (signature)
```python
    def submit(self, tid) -> dict:
        """Validate locally, commit exactly what the task may write, push it, and tell the hub."""
```
