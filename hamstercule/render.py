"""Everything the harness writes for agents and humans to read: prompts, digests, record and ledger views."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HAM = HERE.parent / "bin" / "ham"


def rid(n):
    return f"R{n:03d}"


def clip(text, n=240):
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def fill(text, values):
    for k, v in values.items():
        text = text.replace("{{" + k + "}}", str(v))
    return text


def metric_line(ws):
    mode, e = ws.cfg["problem"]["mode"], ws.cfg["eval"]
    if mode == "satisfy":
        return "The goal is pass/fail: a candidate succeeds when the frozen evaluator exits 0 on it."
    line = f"The score comes from the frozen evaluator; {'higher' if mode == 'max' else 'lower'} is better."
    if e["min_delta"]:
        line += f" A new champion must beat the old one by more than {e['min_delta']} (the noise floor)."
    if e.get("target") is not None:
        line += f" Target: {e['target']}."
    return line


def champion_line(st):
    c = st.get("champion")
    if not c:
        return "No champion yet."
    where = c.get("stored") or c["artifact"]
    line = f"Champion: score {c['score']} from {c['source']}; artifact at {where}"
    if c.get("branch"):
        line += f"; code on git branch {c['branch']}"
    if c.get("node"):
        line += f"; by {c['node']}"
    return line + "."


ROOT, HAMCMD = "\x00root\x00", "\x00ham\x00"


def portable(ws, text, keep=False) -> str:
    """Rewrite absolute paths under the repository root as relative ones, so the text reads the same on any
    machine. With keep=True the two places that must stay absolute (the root itself, the ham command) are
    restored from their placeholders."""
    text = text.replace(str(ws.root) + "/", "")
    if keep:
        text = text.replace(ROOT, str(ws.root)).replace(HAMCMD, f"{HAM} -C {ws.root}")
    return text


# --------------------------------------------------------------------------- prompts

def prompt(ws, st, t, errors) -> str:
    """The complete instructions for one task, written to .hamstercule/prompts/<task id>.md."""
    r = st["round"]
    rd = ws.p("rounds", rid(r))
    lim = ws.cfg["limits"]
    slot = t.ctx.get("slot") or {}
    d = ws.directions().get(slot.get("direction"), {})
    values = {
        "task_id": t.id, "role": t.role, "root": ROOT, "ws": ws.dir, "ham": HAMCMD, "round": r, "R": rid(r),
        "problem": ws.p("problem.md"), "metric": metric_line(ws), "champion": champion_line(st),
        "eval_cmd": ws.cfg["eval"]["cmd"], "record": ws.p("record.md"), "ledger": ws.p("ledger.md"),
        "literature": ws.p("literature"), "rounds": ws.p("rounds"), "rd": rd,
        "prover_minutes": lim["prover_minutes"], "verifier_minutes": lim["verifier_minutes"],
        "outputs": "\n".join(f"- `{p}`" for p in t.outputs.values()),
        "slot": slot.get("slot", ""), "slot_dir": ws.abs(slot["dir"]) if slot else "",
        "work": ws.abs(slot["work"]) if slot else "",
        "branch": slot.get("branch") or "", "note": slot.get("note") or "(none)",
        "direction_id": d.get("id", ""), "direction_title": d.get("title", ""), "direction_claim": d.get("claim", ""),
        "max_provers": ws.cfg["round"]["provers"], "max_entries": ws.cfg["round"]["max_ledger_entries"],
        "protected": ", ".join(ws.cfg["eval"]["protected"]) or "(none listed)",
    }
    for k, p in t.outputs.items():
        values[f"out_{k}"] = p
    for role in ("prover", "verifier", "summarizer"):
        values[f"standing_{role}"] = ws.standing(role)
    values.update(EXTRA.get(t.role, lambda *a: {})(ws, st, t, values))
    values["other_code"] = other_code(ws)
    body = fill((HERE / "prompts" / f"{TEMPLATE.get(t.role, t.role)}.md").read_text(), values)
    text = fill((HERE / "prompts" / "_frame.md").read_text(), {**values, "body": body})
    if errors:
        text += ("\n\n## This is a retry\n\nA previous attempt at this task left output the harness could not accept:\n\n"
                 + "\n".join(f"- {e}" for e in errors[:12])
                 + "\n\nKeep whatever earlier work is sound (files may already exist at the output paths) and fix these.\n")
    return portable(ws, text, keep=True)


def other_code(ws) -> str:
    """Drafts whose code the task's worktree does not have, each with the checkout a node laid out for it."""
    trees = ws.read_json(ws.p("trees", "index.json"), {}) or {}
    if not trees:
        return ""
    word = {"A": "added", "M": "changed", "D": "deleted"}
    out = ["## Code that is not in your worktree", "",
           "Your worktree has the project's code as of the commit this task started from. The drafts below changed "
           "code outside their own directories, and your worktree does not have those changes. Each one has a "
           "checkout of the whole project as that draft left it:", ""]
    for name, t in sorted(trees.items()):
        files = ", ".join(f"`{c.split(' ', 1)[1]}` ({word.get(c[0], 'changed')})" for c in t["changed"])
        more = f" and {t['more']} more" if t.get("more") else ""
        out.append(f"- {name.replace('-', '/')}: {files}{more}. Its tree: `{ws.p('trees', name)}`")
    out += ["", "A file one of these drafts names is in its tree. It is not missing, and its absence from your "
            "worktree is not an objection. To run a draft's commands, `cd` into its tree first: its paths are "
            "relative to that tree. Never edit a tree.", ""]
    return "\n".join(out)


def _isolation(ws, t, v):
    if ws.team():
        return ("You are in your own git worktree of the champion's code; this run is shared with other people's "
                f"agents. Put your draft, evidence and candidate artifact under `{v['slot_dir']}/`. You may also "
                "change the project's code anywhere outside the protected files. When the task is submitted, your "
                "code changes, that directory and the candidate are committed and sent to the hub, and a verifier on "
                "another machine must be able to reproduce your result from that commit alone: do not rely on files "
                f"elsewhere on this machine. `{v['work']}/` is scratch for bulky intermediate files: it is not sent "
                "(only the candidate artifact is, if you leave it there), so anything in it that a claim rests on "
                "needs a command in your draft that regenerates it. Data directories are symlinked in: read them, "
                "never write through them.")
    if v["branch"]:
        return (f"Your working directory is the git worktree `{v['work']}` on branch `{v['branch']}`, started from the "
                "champion's code. Change code only inside it, and commit your changes on that branch before you "
                "finish so the draft is reproducible from a commit. Large data directories are symlinked in: read "
                "them, never write through them.")
    return (f"Your scratch directory is `{v['work']}`. Write new code, builds, logs and outputs only there or under "
            f"`{v['slot_dir']}`. Treat the rest of the repository as read-only: to change an existing file, copy it "
            "into your scratch directory and change the copy. Other provers are working in parallel in sibling "
            "directories; never write there.")


def _prover(ws, st, t, v):
    return {"isolation": _isolation(ws, t, v), "briefing": Path(v["slot_dir"]) / "briefing.md"}


def _summarizer(ws, st, t, v):
    return {"isolation": _isolation(ws, t, v)}


def _verifier(ws, st, t, v):
    d = Path(v["slot_dir"])
    g = ws.read_json(d / "gate.json")
    if g is None:
        gate_text = "This draft carries no candidate artifact, so the gate did not run. Judge its claims."
    elif g.get("ok"):
        gate_text = (f"The harness ran the frozen evaluator on the candidate itself: score {g['score']}. "
                     f"Command: `{g['cmd']}`. Compare it with the score the draft claims.")
    else:
        gate_text = (f"The harness ran the frozen evaluator on the candidate and it FAILED: {g.get('error')}. "
                     "The candidate cannot be accepted; still check the claims, because sound fragments are kept.")
    return {"lens": t.ctx["lens"], "gate": gate_text, "draft": d / "draft.md", "claim": d / "claim.json"}


def _panel(ws, st, t, v):
    lines = []
    for s in t.ctx["slots"]:
        d = Path(v["rd"]) / s
        g = ws.read_json(d / "gate.json")
        gs = "no candidate" if g is None else (f"gate score {g['score']}" if g.get("ok") else f"gate FAILED: {g.get('error')}")
        lines.append(f"- {s}: `{d / 'draft.md'}`, `{d / 'claim.json'}` ({gs})")
    return {"drafts": "\n".join(lines)}


def _auditor(ws, st, t, v):
    return {"results": Path(v["rd"]) / "results.json"}


def _ledger_verifier(ws, st, t, v):
    e = t.ctx["entry"]
    return {"entry_kind": e.get("kind"), "entry_statement": e.get("statement"),
            "entry_conditions": e.get("conditions") or "(none stated)",
            "entry_evidence": "\n".join(f"- {x}" for x in e.get("evidence", [])) or "- (none given)"}


def _advisor(ws, st, t, v):
    return {"log": t.ctx["log"]}


def _planner(ws, st, t, v):
    dirs = ws.directions()
    n = 1
    while f"D{n}" in dirs:
        n += 1
    return {"digest": t.ctx["digest"], "next_direction": f"D{n}"}


def _reviewer(ws, st, t, v):
    e = t.ctx["lit"]
    scope = {
        "internal": ("Survey what this repository already knows. Read its instructions, reports, notes, work boards, "
                     "logs, result tables and the tools that produced them. Establish: the current state and score, "
                     "how results are measured here, what has been tried with what measured outcome, what is "
                     "explicitly closed, and what resources and rules apply."),
        "external": ("Survey the outside world. Search the web for the problem, its published variants, papers, public "
                     "write-ups, forum threads and public code. Establish: the known approaches and how well each is "
                     "reported to do, the relevant theory and bounds, and the techniques that top results use."),
        "targeted": "Answer one targeted question that current attempts are stuck on.",
    }.get(e["kind"], f"Survey the problem from the '{e['kind']}' angle.")
    q = e["question"] + (f"\n\nWhy it is being asked: {e['why']}" if e.get("why") else "")
    if e.get("direction"):
        d = ws.directions().get(e["direction"], {})
        q += f"\n\nIt concerns direction {e['direction']}: {d.get('title', '')}: {d.get('claim', '')}"
    return {"lit_id": e["id"], "lit_kind": e["kind"], "scope": scope, "question": q}


def _comparator(ws, st, t, v):
    ch = [c for c in t.ctx["choices"] if c]
    return {"choices": "\n".join(f"- {c}" for c in ch) or "- (no verified candidate exists; select null)",
            "choices_json": json.dumps(t.ctx["choices"]), "stop_reason": st.get("stop_reason", "")}


def _writer(ws, st, t, v):
    n = t.ctx["n"]
    prev = ""
    if n > 1:
        prev = (f"\n\nThis is rewrite {n}. The audit of the previous version (`{ws.p('final', f'report.v{n - 1}.md')}`) "
                f"found errors, listed in `{ws.p('final', f'audit.v{n - 1}.json')}`. Fix every one of them.")
    return {"selected": st.get("selected") or "none", "previous": prev,
            "comparison": ws.p("final", "comparison.json"), "stop_reason": st.get("stop_reason", "")}


def _final_auditor(ws, st, t, v):
    return {"report": t.ctx["report"], "selected": st.get("selected") or "none"}


TEMPLATE = {}
EXTRA = {"prover": _prover, "summarizer": _summarizer, "verifier": _verifier, "panel": _panel, "auditor": _auditor,
         "ledger_verifier": _ledger_verifier, "advisor": _advisor, "planner": _planner, "reviewer": _reviewer,
         "comparator": _comparator, "writer": _writer, "final_auditor": _final_auditor}


# --------------------------------------------------------------------------- views

def _attempt_line(e):
    score = ""
    if e.get("gate_score") is not None:
        score = f", gate {e['gate_score']}" + (f" (claimed {e['claimed_score']})" if e.get("claimed_score") != e.get("gate_score") else "")
    star = " ★champion" if e.get("champion") else ""
    return f"{rid(e['round'])}/{e['slot']} **{e['status']}**{score}{star}"


def record_md(ws) -> str:
    """All attempts, pooled by the direction they were trying to establish."""
    dirs, rec = ws.directions(), ws.record()
    out = ["# Record of attempts", "",
           "Pooled by direction. Each attempt gives the method used and the objections it failed on.", ""]
    for did, d in dirs.items():
        mine = [e for e in rec if e["direction"] == did]
        out += [f"## {did}: {d['title']} [{d['status']}]", "", f"Claim to establish: {d['claim']}", ""]
        if d["status"] == "excluded":
            out += [f"Excluded by ledger entry {d.get('excluded_by')}. Do not revisit.", ""]
        if not mine:
            out += ["No attempts yet.", ""]
        for e in mine:
            out += [f"### {_attempt_line(e)}", "", f"- Method: {clip(e['method'], 600) or '(none recorded)'}",
                    f"- Outcome: {clip(e['summary'], 600) or '(none recorded)'}", f"- Draft: `{e['draft']}`"]
            if e.get("resume"):
                out.append(f"- Unfinished work to collect: {clip(e['resume'], 600)}")
            for o in e["objections"]:
                if o.get("severity") != "minor":
                    out.append(f"- Objection ({o.get('by')}, {o.get('severity')}): {clip(o.get('text'), 500)}")
            out.append("")
    return portable(ws, "\n".join(out))


def ledger_md(ws) -> str:
    from .engine import superseded
    led = ws.ledger()
    gone = superseded(led)
    live = [e for e in led if e["id"] not in gone]
    label = lambda e: e.get("claim_type") or ("vouched" if e.get("verified_by") == "human" else "interpretive")
    out = ["# Verified ledger", "",
           "Each entry survived verification in isolation (or was vouched for by the human). Entries may be reused "
           "without re-establishing them, within their stated conditions. Dead ends are excluded: do not revisit.", "",
           "How an entry is known: **checked** (the harness's own evaluator established it), **reproduced** (a "
           "verifier re-ran the evidence and got it), **interpretive** (it rests on a reviewer's judgement: use it "
           "as a lead and say so when you build on it), **vouched** (a person said so).", ""]
    if live:
        out += ["## Index", ""] + [f"- {e['id']} [{e['kind']}, {label(e)}] {clip(e['statement'], 110)}" for e in live] + [""]
    names = {"result": "Results", "fact": "Facts", "dead_end": "Dead ends (excluded)"}

    def show(e):
        lines = [f"### {e['id']}", "", e["statement"], "", f"- Conditions: {e.get('conditions') or '(none stated)'}",
                 f"- Evidence: {'; '.join(e.get('evidence', [])) or '(none)'}",
                 f"- How it is known: {label(e)}",
                 f"- Origin: {e['origin']}, verified by {e['verified_by']}"]
        v = e.get("verifier")
        if v or e.get("produced_by"):
            made = ", ".join(sorted({w["owner"] for w in e.get("produced_by", [])})) or "unrecorded"
            lines.append(f"- Produced by {made}; verified by {v['owner'] if v else 'unrecorded'}"
                         + (" (a self-check: nobody independent was available)" if v and v.get("self_check") else ""))
        if e.get("excludes"):
            lines.append(f"- Excludes directions: {', '.join(e['excludes'])}")
        if e.get("supersedes"):
            lines.append(f"- Supersedes: {', '.join(e['supersedes'])}")
        return lines + [""]
    for kind in ("result", "fact", "dead_end"):
        mine = [e for e in live if e["kind"] == kind]
        if mine:
            out += [f"## {names[kind]}", ""]
            for e in mine:
                out += show(e)
    if gone:
        out += ["## Superseded (kept for the record; do not build on these)", ""]
        for e in led:
            if e["id"] in gone:
                out += [f"### {e['id']} (superseded by {gone[e['id']]})", "", e["statement"], ""]
    if not led:
        out.append("Empty so far.")
    return portable(ws, "\n".join(out) + "\n")


def digest(ws, st) -> str:
    """What the planner sees: the whole run's state, compact, with paths for anything long."""
    from .engine import budget
    r, b = st["round"], budget(ws, st)
    dirs, rec, led = ws.directions(), ws.record(), ws.ledger()
    out = [f"# Planning digest for round {r}", "",
           f"- Budget: round {r} of {b['rounds']}; {st['calls']} of {b['calls']} agent calls used.",
           f"- {champion_line(st)}",
           f"- Rounds since the champion last improved: {st['stall']}."]
    if st.get("lit_due"):
        out.append("- **Stalled: this plan must include at least one targeted literature request.**")
    out += ["", "## Directions", ""]
    if not dirs:
        out += ["None yet. This plan must open the first directions, each with a source.", ""]
    for did, d in dirs.items():
        mine = [e for e in rec if e["direction"] == did]
        counts = {}
        for e in mine:
            counts[e["status"]] = counts.get(e["status"], 0) + 1
        tally = ", ".join(f"{n} {s}" for s, n in counts.items()) or "no attempts"
        out += [f"### {did} [{d['status']}] {d['title']}", "", f"- Claim: {d['claim']}",
                f"- Source: {d['source']}; attempts: {tally}"]
        if d["status"] == "excluded":
            out.append(f"- Excluded by ledger entry {d.get('excluded_by')}.")
        if d.get("parked_reason") and d["status"] == "parked":
            out.append(f"- Parked: {d['parked_reason']}")
        for e in mine[-3:]:
            line = f"- {_attempt_line(e)}: {clip(e['summary'] or e['method'], 260)}"
            worst = [o for o in e["objections"] if o.get("severity") in ("fatal", "major")]
            if worst:
                line += f" Objection ({worst[0].get('by')}): {clip(worst[0].get('text'), 260)}"
            out.append(line)
            if e["status"] == "in_progress":
                out.append(f"  - Unfinished work waiting to be collected: {clip(e.get('resume'), 300)}")
        out.append("")
    out += ["## Directions proposed by agents, not yet adopted", ""]
    props = []
    for e in rec:
        if e["round"] >= r - 2:
            c = ws.read_json(ws.abs(e["draft"]).with_name("claim.json"), {})
            for p in (c.get("proposed_directions") or []) if isinstance(c, dict) else []:
                if isinstance(p, dict):
                    props.append(f"- From {rid(e['round'])}/{e['slot']}: {clip(p.get('title'), 100)}: {clip(p.get('claim'), 300)}")
    out += props[-12:] or ["None from drafts. The literature reviews below end with candidate directions."]
    out += ["", "## Verified ledger", "", f"Full text: `{ws.p('ledger.md')}`", ""]
    out += [f"- {e['id']} ({e['kind']}): {clip(e['statement'], 220)}" for e in led] or ["Empty."]
    out += ["", "## Literature", ""]
    lit = ws.literature()
    out += [f"- {e['id']} ({e['kind']}, round {e['round']}, {e['status']}): {clip(e['question'], 160)} → "
            f"`{ws.p('literature', e['file'])}`" for e in lit] or ["None."]
    out += ["", "## Process advice from the advisor", "", st.get("advice") or "None yet.", "",
            "## Where to read more", "", f"- Record of every attempt: `{ws.p('record.md')}`",
            f"- Last round's summary: `{ws.p('rounds', rid(r - 1), 'summary.md')}`" if r > 1 else "- (first round)"]
    ideas = ws.read_jsonl(ws.p("ideas.jsonl"))
    if ideas:
        out += ["", "## Ideas from team members", "",
                "Submitted by people or their agents. Unverified. Adopt one as a direction with "
                "`source: idea:<id>`; the full text is in `" + str(ws.p("ideas.jsonl")) + "`.", ""]
        adopted = " ".join(d.get("source", "") for d in dirs.values())
        for i in ideas[-20:]:
            mark = " (already adopted)" if f"idea:{i['id']}" in adopted else ""
            out.append(f"- {i['id']} from {i['node']} [{i.get('kind', 'direction')}]{mark}: "
                       f"{clip(i.get('title'), 100)}: {clip(i.get('claim'), 300)}")
    from . import library
    shared = [e for e in library.entries(ws) if e["status"] == "open" and e["kind"] != "note"]
    if shared:
        out += ["", "## Shared in the library", "",
                "Ideas, open problems, papers and findings that members put in the run's library. Unverified. Read "
                "one in full with `ham read <id>` before building on it; adopt one as a direction with "
                "`source: library:<id>`. Open problems come first.", ""]
        shared.sort(key=lambda e: (e["kind"] != "problem", -e["t"]))
        out += [f"- {e['id']} from {e['by']} [{e['kind']}]: {clip(e['title'], 100)}: {clip(e['summary'], 300)}"
                for e in shared[:25]]
    return portable(ws, "\n".join(out) + "\n")


def verification_log(ws, st) -> str:
    """What the advisor sees: every verdict of the whole run, so patterns across rounds are visible."""
    rec = ws.record()
    out = ["# Verification log for the whole run", "",
           "One block per attempt, oldest first. `by` says which checker raised an objection: the gate (the frozen "
           "evaluator), a solo verifier (P1, P1.v2 …) or the panel verifier.", ""]
    for e in sorted(rec, key=lambda e: (e["round"], e["slot"])):
        out += [f"## {_attempt_line(e)} on {e['direction']}", "", f"- Method: {clip(e['method'], 300)}"]
        solo_ok = not any(o.get("by") not in ("panel", "gate") and o.get("severity") in ("fatal", "major")
                          for o in e["objections"])
        panel_ok = not any(o.get("by") == "panel" and o.get("severity") in ("fatal", "major") for o in e["objections"])
        if e["status"] == "rejected" and solo_ok != panel_ok:
            out.append(f"- **Verifier disagreement**: {'the panel' if solo_ok else 'a solo verifier'} caught what "
                       f"{'the solo verifier' if solo_ok else 'the panel'} passed.")
        for o in e["objections"]:
            out.append(f"- {o.get('by')} [{o.get('severity')}]: {clip(o.get('text'), 600)}")
        out.append("")
    rounds = sorted({e["round"] for e in rec})
    out += ["## Ledger verification outcomes", ""]
    for r in rounds:
        for o in ws.read_json(ws.p("rounds", rid(r), "ledger_outcome.json"), []):
            out.append(f"- {o['origin']} {'confirmed' if o['confirmed'] else 'REJECTED'}: {clip(o['statement'], 200)}"
                       + ("" if o["confirmed"] else f" Reason: {clip(o.get('reason'), 300)}"))
    out += ["", "## Tasks whose agent never produced acceptable output", ""]
    out += [f"- {t}" for t in st["failed"]] or ["None."]
    out += ["", "## Panel notes on shared blind spots", ""]
    for r in rounds:
        p = ws.read_json(ws.p("rounds", rid(r), "panel.json"), {})
        for s in (p.get("shared_blind_spots") or []) if isinstance(p, dict) else []:
            out.append(f"- {rid(r)}: {clip(s, 500)}")
    out += ["", "## Standing instructions now in force", ""]
    for role in ("prover", "verifier", "summarizer"):
        out += [f"### {role}", "", ws.standing(role), ""]
    return portable(ws, "\n".join(out) + "\n")


def round_summary(ws, st) -> str:
    r = st["round"]
    rd = ws.p("rounds", rid(r))
    out = [f"# Round {r} summary", "", f"- {champion_line(st)}",
           f"- Champion improved this round: {'yes' if st.get('improved') else 'no'}; stall count {st['stall']}.", "",
           "## Attempts", ""]
    for e in ws.read_json(rd / "results.json", []):
        out.append(f"- {_attempt_line(e)} on {e['direction']}: {clip(e['summary'] or e['method'], 300)}")
        worst = [o for o in e["objections"] if o.get("severity") in ("fatal", "major")]
        if worst:
            out.append(f"  - Objection ({worst[0].get('by')}): {clip(worst[0].get('text'), 300)}")
    out += ["", "## Ledger", ""]
    outcome = ws.read_json(rd / "ledger_outcome.json", [])
    out += [f"- {'added' if o['confirmed'] else 'rejected'}: {clip(o['statement'], 240)}" for o in outcome] or ["No proposals."]
    failed = [t for t in st["failed"] if t.startswith(rid(r) + ".")]
    if failed:
        out += ["", "## Tasks that failed", ""] + [f"- {t}" for t in failed]
    return portable(ws, "\n".join(out) + "\n")


def fallback_briefing(ws, st, slot) -> str:
    d = ws.directions().get(slot["direction"], {})
    return "\n".join([
        f"# Briefing for {slot['slot']} (fallback)", "",
        "No summarizer briefing was produced for this slot, so this is a plain list of where to look.", "",
        f"- Direction {d.get('id')}: {d.get('title')}: {d.get('claim')}",
        f"- Planner's scope note: {slot.get('note') or '(none)'}",
        f"- Every earlier attempt and why it failed: `{ws.p('record.md')}`",
        f"- Results you may reuse without re-establishing, and excluded dead ends: `{ws.p('ledger.md')}`",
        f"- Literature reviews: `{ws.p('literature')}`", f"- {champion_line(st)}", ""]).replace(str(ws.root) + "/", "")


def outcome(ws, st) -> str | None:
    """How the rounds ended, in one line; None while they run."""
    if st["status"] == "halted":
        return f"HALTED: {st.get('halt_reason')}"
    if st["status"] == "done":
        return (f"Finished ({st.get('stop_reason')}). Result selected for the report: {st.get('selected') or 'none'}"
                + (f" ({st['selected_note']})" if st.get("selected_note") else "") + f". Report: {ws.p('final', 'report.md')}"
                + ("" if st.get("report_audited") else " (it did NOT pass its final audit; treat with care)"))
    return None


def status_text(ws, st) -> str:
    from .engine import budget
    b = budget(ws, st)
    dirs = ws.directions()
    counts = {}
    for d in dirs.values():
        counts[d["status"]] = counts.get(d["status"], 0) + 1
    from . import board
    name = ws.cfg["problem"]["name"] or ws.root.name
    if st["status"] == "off":
        return f"{name}: task board only, no rounds\n" + board.text(ws, board.load(ws))
    out = [f"{name}: {st['status']}, round {st['round']} of {b['rounds']}, "
           f"phase {st['phase']}, {st['calls']} of {b['calls']} agent calls",
           champion_line(st) + (f" Baseline was {st['baseline']}." if st.get("baseline") is not None else ""),
           f"Directions: {', '.join(f'{n} {s}' for s, n in counts.items()) or 'none'}. "
           f"Ledger: {len(ws.ledger())} entries. Attempts: {len(ws.record())}. Stall: {st['stall']} round(s)."]
    team = ws.team()
    if team:
        held = [f"{t} ({r['node']})" for t, r in sorted(st.get("tasks", {}).items()) if r["state"] == "leased"]
        opened = [t for t, r in sorted(st.get("tasks", {}).items()) if r["state"] == "open"]
        out.append(f"Shared run: a hub leases the tasks to {len(team['members'])} member(s). "
                   f"Held: {', '.join(held) or 'none'}. Open: {', '.join(opened) or 'none'}.")
    if outcome(ws, st):
        out.append(outcome(ws, st))
    if st["failed"]:
        out.append(f"Tasks that never produced acceptable output: {', '.join(st['failed'][-8:])}")
    if board.exists(ws) and board.load(ws)["items"]:
        out.append(board.text(ws, board.load(ws)))
    return "\n".join(out)


if __name__ == "__main__":
    sys.exit("render is a library; use bin/ham")
