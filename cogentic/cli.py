"""cog: command-line surface of the Hamstercule harness."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from . import drive as driver
from . import engine, gate, render
from .ws import CogError, Workspace, find_root


def _ws(args) -> Workspace:
    if getattr(args, "_ws", None) is None:      # one instance per process: the workspace lock is tied to it
        args._ws = Workspace(find_root(args.C))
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
          f"      3. cog doctor && cog freeze\n"
          f"      4. cog baseline <artifact>   (hill-climbing modes: the starting champion)\n"
          f"      5. cog step")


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
        say("WARN", "not frozen yet: run `cog freeze` once config.toml and problem.md are final")
    elif ws.tampered():
        say("FAIL", "protected files differ from the frozen baseline: " + "; ".join(ws.tampered()[:6]))
    else:
        say("OK", f"{len(ws.protected_files())} protected file(s) match the frozen baseline")
    if cfg["problem"]["mode"] != "satisfy" and not st.get("champion"):
        say("WARN", "no baseline: run `cog baseline <artifact>` so improvements are measured from a known score")
    git = subprocess.run(["git", "rev-parse", "--git-dir"], cwd=ws.root, capture_output=True).returncode == 0
    if cfg["round"]["isolation"] == "worktree" and not git:
        say("FAIL", "round.isolation = worktree needs a git repository")
    if not shutil.which(str(cfg["drive"]["claude"]).split()[0]):
        say("WARN", f"`{cfg['drive']['claude']}` is not on PATH; `cog drive` will not work (in-session use still will)")
    print("ready" if not bad else f"{bad} problem(s) to fix")
    return 1 if bad else 0


def cmd_freeze(args):
    ws = _ws(args)
    frozen = ws.freeze()
    print(f"froze {len(frozen)} protected file(s)")


def cmd_baseline(args):
    ws = _ws(args)
    if not ws.p("frozen.json").exists():
        raise CogError("run `cog freeze` first, so the baseline is scored by the frozen evaluator")
    res = engine.set_baseline(ws, args.artifact)
    print(f"baseline score {res['score']} from {args.artifact}")


def cmd_step(args):
    ws = _ws(args)
    if ws.team() and not args.peek:
        raise CogError("this workspace is run by a hub: tasks are leased to nodes. Use `cog hub cycle` here, "
                       "or `cog work` on a node")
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
        print("Run every task above as its own agent, in parallel, then run `cog step` again.")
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
            raise CogError("ledger add needs --kind and --statement")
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
    print("resumed; run `cog step`")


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
        if wt.name.startswith(engine.rid(st["round"])) and st["status"] == "running" or f"cog/{wt.name}" == keep:
            continue
        p = subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=ws.root, capture_output=True)
        n += p.returncode == 0
    print(f"removed {n} worktree(s)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="cog", description="Hamstercule: multi-agent prove-verify rounds with a verified ledger")
    ap.add_argument("-C", metavar="DIR", help="repository root (default: search upward for .cogentic/)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help):
        p = sub.add_parser(name, help=help)
        p.set_defaults(fn=fn)
        return p

    p = add("init", cmd_init, "create .cogentic/ in a repository")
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

    args = ap.parse_args(argv)
    try:
        return args.fn(args) or 0
    except CogError as e:
        print(f"cog: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
