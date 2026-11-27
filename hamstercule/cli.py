"""ham: command-line surface of the Hamstercule harness."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from . import drive as driver
from . import engine, gate, render
from .ws import HamError, Workspace, find_root

JOIN_MD = """# Joining the shared run "{name}"

Give this file to your agent, or follow it yourself. It takes about ten minutes.

1. You need: git with push access to `{remote_url}`, Python 3.11 or newer, and a clone of that repository with
   the project's data in place (see the project's own setup notes).
2. Install the harness. With Claude Code:

       claude plugin marketplace add justanotherinternetguy/hamstercule
       claude plugin install hamstercule@hamstercule

   With any other agent: clone https://github.com/justanotherinternetguy/hamstercule and put its `bin/ham` on
   your PATH.
3. In your clone of the project, join (this checks your setup against the hub's and registers you):

       {join}

   If it reports mismatched files, your data or evaluator differs from the hub's: fix that and join again.
4. Work. With Claude Code: `/hamstercule:work`. With any agent, loop over:

       ham work next --wait 30  # leases a task; prints a worktree and a prompt file to follow
       ... the agent reads the prompt file and does what it says, inside that worktree ...
       ham work submit <task>   # validates, commits what the task may write, pushes it, tells the hub

   `ham work run --wait 60` does the same unattended with `claude -p`.
5. Have an idea for the run? `ham idea --title "..." --claim "..." --why "..."` (or `/hamstercule:idea`). Planners
   see every idea, with your name on it.

Your roles: {roles}. `ham team` shows the run. Rules of the run are in `.hamstercule/problem.md` of every task
worktree: read them once.
"""


def _ws(args) -> Workspace:
    if getattr(args, "_ws", None) is None:      # one instance per process: the workspace lock is tied to it
        args._ws = Workspace(find_root(args.C))
        if args._ws.legacy and not getattr(args, "json", False):
            print("note: this workspace uses the old .cogentic/ layout; `ham migrate` converts it", file=sys.stderr)
    return args._ws


def locked(fn):
    """Run a state-changing command under the workspace lock, so it cannot interleave with a hub or a driver."""
    def run(args):
        with _ws(args).lock():
            return fn(args)
    return run


def cmd_init(args):
    root = Path(args.C or ".").resolve()
    ws = engine.init(root, args.name or root.name, args.mode, args.eval or "")
    print(f"created {ws.dir}\n"
          f"next: 1. write {ws.p('problem.md')}\n"
          f"      2. set eval.cmd and eval.protected in {ws.p('config.toml')}\n"
          f"      3. ham doctor && ham freeze\n"
          f"      4. ham baseline <artifact>   (hill-climbing modes: the starting champion)\n"
          f"      5. ham step")


def cmd_doctor(args):
    ws = _ws(args)
    st = ws.state()
    cfg = ws.cfg
    bad = 0

    def say(level, msg):
        nonlocal bad
        bad += level == "FAIL"
        print(f"{level:4} {msg}")

    e = cfg["eval"]
    if not e["cmd"]:
        say("FAIL", "eval.cmd is empty: the harness has no way to score a candidate")
    elif "{artifact}" not in e["cmd"]:
        say("WARN", "eval.cmd has no {artifact} placeholder, so every candidate would get the same score")
    else:
        say("OK", f"evaluator: {e['cmd']}")
    if not e["protected"]:
        say("WARN", "eval.protected is empty: list the evaluator script and its data so no agent can change them")
    for pat in e["protected"]:
        import glob
        if not glob.glob(str(ws.root / pat), recursive=True):
            say("WARN", f"eval.protected pattern matches nothing: {pat}")
    if "What is to be achieved" in ws.p("problem.md").read_text():
        say("FAIL", "problem.md is still the template; agents know nothing else about the problem")
    else:
        say("OK", "problem.md is written")
    if not ws.p("frozen.json").exists():
        say("WARN", "not frozen yet: run `ham freeze` once config.toml and problem.md are final")
    elif ws.tampered():
        say("FAIL", "protected files differ from the frozen baseline: " + "; ".join(ws.tampered()[:6]))
    else:
        say("OK", f"{len(ws.protected_files())} protected file(s) match the frozen baseline")
    if cfg["problem"]["mode"] != "satisfy" and not st.get("champion"):
        say("WARN", "no baseline: run `ham baseline <artifact>` so improvements are measured from a known score")
    git = subprocess.run(["git", "rev-parse", "--git-dir"], cwd=ws.root, capture_output=True).returncode == 0
    if cfg["round"]["isolation"] == "worktree" and not git:
        say("FAIL", "round.isolation = worktree needs a git repository")
    if not shutil.which(str(cfg["drive"]["claude"]).split()[0]):
        say("WARN", f"`{cfg['drive']['claude']}` is not on PATH; `ham drive` will not work (in-session use still will)")
    print("ready" if not bad else f"{bad} problem(s) to fix")
    return 1 if bad else 0


def cmd_freeze(args):
    ws = _ws(args)
    frozen = ws.freeze()
    print(f"froze {len(frozen)} protected file(s)")


def cmd_baseline(args):
    ws = _ws(args)
    if not ws.p("frozen.json").exists():
        raise HamError("run `ham freeze` first, so the baseline is scored by the frozen evaluator")
    res = engine.set_baseline(ws, args.artifact)
    print(f"baseline score {res['score']} from {args.artifact}")


def cmd_step(args):
    ws = _ws(args)
    if ws.team() and not args.peek:
        raise HamError("this workspace is run by a hub: tasks are leased to nodes. Use `ham hub cycle` here, "
                       "or `ham work` on a node")
    v = engine.step(ws, peek=args.peek)
    if args.json:
        print(json.dumps(v))
        return 0
    head = f"[{v['status']}] round {v['round']}, phase {v['phase']}, champion {v['champion']}, {v['calls']} calls"
    print(head)
    if v["note"]:
        print(v["note"])
    for t in v["tasks"]:
        if args.peek:
            print(f"  pending {t['id']} ({t['role']}, issued {t['attempt']}x): " + "; ".join(t["problems"][:2]))
        else:
            hint = "".join(f" [{k}={t[k]}]" for k in ("model", "effort") if t.get(k))
            print(f"  {t['id']} ({t['role']}, attempt {t['attempt']}){hint}\n    {t['prompt']}")
    if v["tasks"] and not args.peek:
        print("Run every task above as its own agent, in parallel, then run `ham step` again.")
    return 0


def cmd_check(args):
    ws = _ws(args)
    st = ws.state()
    for t in engine.tasks_for(ws, st):
        if t.id == args.task:
            errs = t.check(ws, st, t)
            print("OK" if not errs else "NOT OK\n" + "\n".join(f"- {e}" for e in errs))
            return 1 if errs else 0
    print(f"{args.task} is not a task of the current phase ({st['phase']}, round {st['round']}); nothing to check")
    return 1


def cmd_score(args):
    ws = _ws(args)
    res = gate.run_eval(ws, args.artifact)
    if args.json:
        print(json.dumps(res))
    elif res["ok"]:
        print(f"score {res['score']}")
    else:
        print(f"INVALID: {res.get('error')}\n{res.get('stdout_tail', '')}{res.get('stderr_tail', '')}")
    return 0 if res["ok"] else 1


def cmd_status(args):
    ws = _ws(args)
    st = ws.state()
    if args.json:
        print(json.dumps({**engine.view(ws, st), "champion": st.get("champion"), "budget": engine.budget(ws, st),
                          "stall": st["stall"], "failed": st["failed"]}))
    else:
        print(render.status_text(ws, st))


def cmd_record(args):
    print(render.record_md(_ws(args)))


def cmd_ledger(args):
    ws = _ws(args)
    if args.action == "add":
        if not (args.kind and args.statement):
            raise HamError("ledger add needs --kind and --statement")
        eid = engine.ledger_add(ws, args.kind, args.statement, args.conditions or "", args.evidence or [],
                                args.excludes or [])
        print(f"added {eid} (vouched for by the human)")
    else:
        print(render.ledger_md(ws))


def cmd_direction(args):
    ws = _ws(args)
    print("added " + engine.direction_add(ws, args.title, args.claim, args.source))


def cmd_extend(args):
    ws = _ws(args)
    st = engine.extend(ws, args.rounds, args.calls)
    b = engine.budget(ws, st)
    print(f"budget is now {b['rounds']} rounds, {b['calls']} calls; status {st['status']}")


def cmd_stop(args):
    ws = _ws(args)
    st = ws.state()
    st["stop"] = True
    ws.save_state(st)
    print("the run will finish the current round, then compare, write and audit the final report")


def cmd_resume(args):
    ws = _ws(args)
    engine.resume(ws)
    print("resumed; run `ham step`")


def cmd_drive(args):
    ws = _ws(args)
    v = driver.drive(ws, args.max_steps)
    print(render.status_text(ws, ws.state()))
    return 0 if v["status"] != "halted" else 2


def cmd_gc(args):
    """Remove the git worktrees of closed rounds (their branches stay)."""
    ws = _ws(args)
    st = ws.state()
    keep = (st.get("champion") or {}).get("branch") or ""
    n = 0
    for wt in sorted(ws.p("wt").glob("R*-P*")):
        if wt.name.startswith(engine.rid(st["round"])) and st["status"] == "running" or keep.split("/", 1)[-1] == wt.name:
            continue
        p = subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=ws.root, capture_output=True)
        n += p.returncode == 0
    print(f"removed {n} worktree(s)")


def cmd_migrate(args):
    from . import migrate
    res = migrate.migrate(find_root(args.C))
    print(f"migrated to .hamstercule/: {res['files']} file(s) rewritten"
          + (f", {len(res['branches'])} branch(es) renamed to ham/" if res["branches"] else "")
          + (", protected files frozen again under their new paths" if res["refrozen"] else "")
          + ". Prompts written before this still name the old paths; `ham step` writes new ones.")


def cmd_hub(args):
    from . import httpd, hub as hubmod
    root = find_root(args.C)
    if args.action == "init":
        h = hubmod.init(root, args.remote, args.base)
        print(f"shared run created; state published to {args.remote} as ham/state.\n"
              f"next: ham hub invite <name>   then   ham hub serve")
        return 0
    h = hubmod.Hub(root)
    if args.action == "invite":
        if not args.name:
            raise HamError("usage: ham hub invite NAME [--roles plan,prove,verify,review] [--url HUB_URL]")
        roles = [r for r in args.roles.split(",") if r]
        token = h.invite(args.name, roles, args.maintainer, args.member_remote, args.owner, args.days)
        with h.ws.lock():
            h.publish()
        remote = h.team().get("remote") or "origin"
        remote_url = hubmod.git(h.root, "remote", "get-url", remote, check=False) or remote
        join = f"ham join --name {args.name}" + (f" --hub {args.url} --token {token}" if args.url else "")
        text = JOIN_MD.format(name=h.ws.cfg["problem"]["name"] or h.root.name, remote_url=remote_url, join=join,
                              roles=", ".join(roles))
        out = h.ws.p("local", f"JOIN-{args.name}.md")
        out.write_text(text)
        print(f"invited {args.name} ({', '.join(roles)}). Send them {out} (it holds their token; keep it private), "
              f"or just this line:\n\n  {join}\n")
        if not args.url:
            print("No --url given, so this member will use the git bus. Add --url http://host:port to offer HTTP.")
    elif args.action == "revoke":
        if not args.name:
            raise HamError("usage: ham hub revoke NAME")
        print(f"revoked {h.revoke(args.name)} token(s) of {args.name}; leases they hold run out on their own")
    elif args.action == "cycle":
        v = h.cycle()
        print(render.status_text(h.ws, h.ws.state()))
        for w in v["waiting"]:
            print(f"  {w['id']} ({w['role']}): {w['state']}" + (f" by {w['node']}" if w["node"] else ""))
    elif args.action == "serve":
        httpd.serve(h, args.host, args.port, args.every)
    elif args.action == "status":
        print(json.dumps(httpd.status_json(h), indent=1) if args.json else render.status_text(h.ws, h.ws.state()))
    return 0


def cmd_join(args):
    from . import node as nodemod
    proj = Path(args.C or ".").resolve()
    n, reply = nodemod.join(proj, args.name, args.remote, args.hub or "", args.token or "", args.push or "")
    how = "HTTP" if n.cfg.get("hub") else "the git bus"
    if n.cfg.get("hub_unreachable"):
        print(f"note: {n.cfg['hub_unreachable']}\n      continuing over the git bus")
    if reply is None:
        print(f"registration sent over {how}; the hub has not answered yet. Run `ham team` in a minute.")
        return 0
    if not reply.get("ok"):
        raise HamError(reply.get("error", "the hub refused the registration"))
    if not reply.get("qualified"):
        print("NOT QUALIFIED: these protected files differ from the hub's (or are missing here):")
        for p in reply.get("mismatched", []):
            print(f"  {p}")
        print("Bring them in line with the hub (same data, same evaluator), then run `ham join` again.")
        return 1
    rs = reply.get("rescore")
    if rs and not rs["match"]:
        print(f"warning: the champion scores {rs['here']} here but {rs['hub']} on the hub. The files match, so the "
              "environment differs (interpreter, libraries). Sort that out before trusting local scores.")
    print(f"joined as {args.name} over {how}; roles: {', '.join(reply.get('roles', []))}. Next: `ham work next`.")
    return 0


def cmd_work(args):
    from . import node as nodemod
    n = nodemod.Node(nodemod.find_node(args.C))
    if args.action == "next":
        got = n.next(args.n, args.wait * 60)
        if args.json:
            print(json.dumps(got))
            return 0
        if not got["tasks"]:
            print(f"no task for this node: {got['reason']}")
        for t in got["tasks"]:
            left = max(0, (t["until"] - int(__import__("time").time())) // 60)
            print(f"{t['id']} ({t['role']}, attempt {t['attempt']}, lease ends in {left} min)\n"
                  f"  worktree: {t['worktree']}\n  {t['prompt']}")
        if got["tasks"]:
            print("Run each task as its own agent inside its worktree, then `ham work submit <task>`.")
    elif args.action == "submit":
        res = n.submit(args.task)
        if res.get("ok"):
            print("submitted" + (" (the hub will pick it up on its next cycle)" if res.get("pending") else ""))
            return 0
        print(f"not submitted: {res.get('error')}")
        for p in res.get("problems", []):
            print(f"- {p}")
        return 1
    elif args.action == "release":
        n.release(args.task)
        print(f"released {args.task}")
    elif args.action == "run":
        done = n.run(max_tasks=args.max, wait=args.wait * 60)
        print(f"{done} task(s) done")
    return 0


def cmd_idea(args):
    from . import node as nodemod
    n = nodemod.Node(nodemod.find_node(args.C))
    reply = n.idea(args.title, args.claim, args.why or "", args.kind, args.evidence or "")
    if reply is None:
        print("idea sent; the hub will record it on its next cycle")
    elif reply.get("ok"):
        print(f"recorded as {reply['id']}; planners will see it in the next digest")
    else:
        raise HamError(reply.get("error", "the hub refused the idea"))


def cmd_team(args):
    from . import node as nodemod
    n = nodemod.Node(nodemod.find_node(args.C))
    n.sync()
    ws = n.materialise(n.dir / "state")
    st, team = ws.state(), ws.team()
    print(render.status_text(ws, st))
    for tid, r in sorted(st.get("tasks", {}).items()):
        print(f"  {tid} ({r['role']}): {r['state']}" + (f" by {r['node']}" if r.get("node") else ""))
    for name, m in team["members"].items():
        print(f"  member {name}: {', '.join(m['roles'])}"
              + (f", owner {m['owner']}" if m.get("owner", name) != name else "")
              + ("" if m.get("qualified") else " (not qualified yet)"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="ham", description="Hamstercule: multi-agent prove-verify rounds with a verified ledger")
    ap.add_argument("-C", metavar="DIR", help="repository root (default: search upward for .hamstercule/)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help):
        p = sub.add_parser(name, help=help)
        p.set_defaults(fn=fn)
        return p

    p = add("init", cmd_init, "create .hamstercule/ in a repository")
    p.add_argument("--name")
    p.add_argument("--mode", choices=("max", "min", "satisfy"), default="max")
    p.add_argument("--eval", help="evaluator command with an {artifact} placeholder")
    add("doctor", cmd_doctor, "check the setup")
    add("freeze", locked(cmd_freeze), "fingerprint the protected files (after editing config.toml or problem.md)")
    add("baseline", locked(cmd_baseline), "score an existing artifact as the starting champion").add_argument("artifact")
    p = add("step", cmd_step, "advance the run; prints the tasks to run next")
    p.add_argument("--peek", action="store_true", help="show what is pending without issuing or advancing")
    p.add_argument("--json", action="store_true")
    add("check", cmd_check, "validate the output files of a task (agents run this before finishing)").add_argument("task")
    p = add("score", cmd_score, "run the frozen evaluator on an artifact; changes nothing")
    p.add_argument("artifact")
    p.add_argument("--json", action="store_true")
    add("status", cmd_status, "where the run stands").add_argument("--json", action="store_true")
    add("record", cmd_record, "print the record of attempts")
    p = add("ledger", locked(cmd_ledger), "print the verified ledger, or add a human-vouched entry")
    p.add_argument("action", nargs="?", choices=("show", "add"), default="show")
    p.add_argument("--kind", choices=("result", "fact", "dead_end"))
    p.add_argument("--statement")
    p.add_argument("--conditions")
    p.add_argument("--evidence", action="append")
    p.add_argument("--excludes", action="append")
    p = add("direction", locked(cmd_direction), "add a direction by hand")
    p.add_argument("--title", required=True)
    p.add_argument("--claim", required=True)
    p.add_argument("--source", default="human")
    p = add("extend", locked(cmd_extend), "add budget; reopens a finished run")
    p.add_argument("--rounds", type=int, default=0)
    p.add_argument("--calls", type=int, default=0)
    add("stop", locked(cmd_stop), "finish after the current round")
    add("resume", locked(cmd_resume), "continue a halted run")
    add("drive", cmd_drive, "run unattended, each task as `claude -p`").add_argument("--max-steps", type=int, default=0)
    add("gc", cmd_gc, "remove worktrees of closed rounds")
    add("migrate", cmd_migrate, "convert a workspace made before the rename (.cogentic/, `cog`) to the current layout")

    p = add("hub", cmd_hub, "run a shared run: init | invite NAME | revoke NAME | cycle | serve | status")
    p.add_argument("action", choices=("init", "invite", "revoke", "cycle", "serve", "status"))
    p.add_argument("name", nargs="?")
    p.add_argument("--remote", default="origin", help="init: the git remote every member can reach")
    p.add_argument("--base", default="HEAD", help="init: the commit whose code the run starts from")
    p.add_argument("--roles", default="plan,prove,verify,review")
    p.add_argument("--maintainer", action="store_true")
    p.add_argument("--owner", help="invite: the person behind this node, when they run several (default: the name)")
    p.add_argument("--days", type=int, help="invite: how long the token lasts (default: team.token_days; 0: no expiry)")
    p.add_argument("--member-remote", help="invite: a fork this member pushes to instead of the shared remote")
    p.add_argument("--url", help="invite: the hub's HTTP address to put in the join line")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8790)
    p.add_argument("--every", type=int, help="serve: seconds between git-bus cycles")
    p.add_argument("--json", action="store_true")
    p = add("join", cmd_join, "join a shared run from a clone of the project")
    p.add_argument("--name", required=True)
    p.add_argument("--remote", default="origin")
    p.add_argument("--push", help="a remote to push to instead (your fork)")
    p.add_argument("--hub", help="the hub's HTTP address; omit to use the git bus")
    p.add_argument("--token")
    p = add("work", cmd_work, "do tasks of a shared run: next | submit TASK | release TASK | run")
    p.add_argument("action", choices=("next", "submit", "release", "run"))
    p.add_argument("task", nargs="?")
    p.add_argument("-n", type=int, default=1, help="next: how many tasks to hold at once")
    p.add_argument("--max", type=int, default=0, help="run: stop after this many tasks")
    p.add_argument("--wait", type=float, default=0, metavar="MINUTES",
                   help="next, run: wait this long for a task to open up before giving up (default: do not wait)")
    p.add_argument("--json", action="store_true")
    p = add("idea", cmd_idea, "propose a direction, a literature note or a candidate fact to the shared run")
    p.add_argument("--title", required=True)
    p.add_argument("--claim", required=True)
    p.add_argument("--why")
    p.add_argument("--evidence")
    p.add_argument("--kind", choices=("direction", "literature", "fact"), default="direction")
    add("team", cmd_team, "show the shared run from a node")

    args = ap.parse_args(argv)
    try:
        return args.fn(args) or 0
    except HamError as e:
        print(f"ham: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
