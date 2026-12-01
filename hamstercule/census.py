"""A census of what an agent read and searched before its first project edit, from a saved Claude stream-json log.
Offline and stdlib only (ported from T125's research prototype, board/T125/files/census.py).

Every tool call before the first project edit is split into units: a Bash call by shell segment (library K110), any
other tool as one unit. Each read, search or listing unit is given a target class by the paths it names, shared out
evenly over them. The first project edit is found as hamstercule.stream finds it (calls in log order, subagent calls
included, the first that did not fail and that stream.Activity.project_edit says changes the project), and the index
is checked against stream.replay's before_edit.calls for the same log: they must agree.

    python3 -m hamstercule.census LOG... [--root DIR]

prints one JSON line per log and a last line with the summary over all of them: units by target class, and how many
pre-edit calls an `answerable` predicate wholly answers (a call counts only when every unit in it is answered).
"""
from __future__ import annotations

import argparse
import collections
import io
import json
import os
import re
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path

from hamstercule import stream

KINDS = ("read", "search", "list", "ham", "git", "other")
RS = ("read", "search", "list", "ham", "git")        # the kinds the census counts
WHOLE = 10 ** 6                                      # the end of a file, for a read with no end


class CensusError(Exception):
    """The census's first edit and stream.replay's disagree on a log."""

    def __init__(self, log, first, replay_calls):
        super().__init__(f"{Path(log).name}: first project edit at call {first}, stream.replay's before_edit.calls "
                         f"is {replay_calls}")
        self.log, self.first, self.replay_calls = str(log), first, replay_calls


@dataclass(frozen=True)
class Unit:
    """One thing a call read, searched, listed or ran. `paths` root-relative ('<outside>' for ~ paths), `lo`/`hi`
    the line range asked for (0, 0 when none; a negative lo: the last -lo lines), `detail` the tool or program
    ('prog|pattern' for a search)."""
    kind: str
    paths: tuple
    lo: int
    hi: int
    detail: str


# ---------------------------------------------------------------- units of a call
SEP = {";", "&&", "||", "|", "&", ";;"}
VALUED_GREP = {"-e", "-f", "-A", "-B", "-C", "-m", "--max-count", "-g", "--glob", "-t", "--type", "--include",
               "--exclude", "--exclude-dir", "-T"}
HAM_READ = {"notes", "read", "recall", "search", "status", "board", "show", "library", "ledger", "messages",
            "inbox", "tasks", "fetch", "capture"}
GIT_READ = {"log", "show", "blame", "annotate", "shortlog", "reflog", "status", "diff", "rev-parse", "branch",
            "ls-files", "worktree", "remote", "describe", "cat-file", "ls-tree", "merge-base", "rev-list", "config"}
LISTS = {"ls", "find", "tree", "fd", "fdfind", "du", "wc", "stat", "file"}
GREPS = {"grep", "egrep", "fgrep", "rg", "ag", "ack"}
HEREDOC = re.compile(r"(?<!<)<<(?!<)-?[ \t]*(['\"]?)([^\s'\"<>|&;()]+)\1")


def _cut_bodies(cmd):
    """The command with every here-document body (and its end line) taken out."""
    out, ends = [], []
    for line in cmd.split("\n"):
        if ends:
            if line.strip() == ends[0]:
                ends.pop(0)
            continue
        out.append(line)
        ends += [m.group(2) for m in HEREDOC.finditer(line)]
    return "\n".join(out)


def segments(cmd):
    """[(words, piped)] of a shell command split on ; && || | & and newlines, redirections dropped; None when it
    does not parse."""
    cmd = re.sub(r"\d?>&\d", " ", _cut_bodies(cmd)).replace("\n", " ; ")
    try:
        lx = shlex.shlex(cmd, posix=True, punctuation_chars=";&|")
        lx.whitespace_split = True
        toks = list(lx)
    except ValueError:
        return None
    segs, cur, piped, skip = [], [], False, False
    for tk in toks:
        if skip:
            skip = False
            continue
        if re.match(r"^\d*[<>]{1,2}$", tk):
            skip = True
            continue
        if re.match(r"^\d*[<>]{1,2}\S", tk):
            continue
        if tk in SEP:
            if cur:
                segs.append((cur, piped))
            piped, cur = tk == "|", []
        else:
            cur.append(tk)
    if cur:
        segs.append((cur, piped))
    return segs


def _resolve(p, cwd, root):
    """`p` relative to the root; '<outside>' for a ~ path or under a cwd that is one."""
    if p.startswith("~") or cwd is None:
        return "<outside>"
    return os.path.relpath(os.path.normpath(os.path.join(cwd, p)), root)


def _chdir(cwd, d, root):
    if cwd is None or d.startswith("~"):
        return None
    return os.path.normpath(os.path.join(cwd, d))


def _heredoc_python(cmd):
    return bool(re.search(r"python[\d.]*\s+(-\s*<<|-c\b|<<)", cmd))


def _int(x, default):
    try:
        return int(x)
    except (TypeError, ValueError):
        return default


def _grep(prog, a, piped, cwd, root):
    pats, files, i = [], [], 0
    while i < len(a):
        w = a[i]
        if w == "--":
            files += a[i + 1:]
            break
        if w in VALUED_GREP and i + 1 < len(a):
            if w == "-e":
                pats.append(a[i + 1])
            i += 2
            continue
        if w.startswith("-") and len(w) > 1:
            if w == "--files":
                pats.append("<files>")
        elif not pats:
            pats.append(w)
        else:
            files.append(w)
        i += 1
    if not files and piped:
        return []                                   # filters a pipe
    paths = tuple(_resolve(f, cwd, root) for f in files) or (_resolve(".", cwd, root),)
    return [Unit("search", paths, 0, 0, f"{prog}|{(pats or [''])[0][:80]}")]


def _sed(a, cwd, root):
    script, files, i, quiet = [], [], 0, False
    while i < len(a):
        w = a[i]
        if w in ("-n", "--quiet"):
            quiet = True
        elif w == "-e" and i + 1 < len(a):
            script.append(a[i + 1])
            i += 1
        elif w.startswith("-i"):
            quiet, script = False, ["<edit>"]
        elif w.startswith("-") and len(w) > 1:
            quiet = quiet or "n" in w
        elif not script:
            script.append(w)
        else:
            files.append(w)
        i += 1
    if not files:
        return []                                   # filters a pipe
    s = ";".join(script)
    rngs = [(int(x), int(y)) for x, y in re.findall(r"(\d+)\s*,\s*(\d+)\s*p", s)]
    rngs += [(int(x), WHOLE) for x in re.findall(r"(\d+)\s*,\s*\$\s*p", s)]
    rngs += [(int(x), int(x)) for x in re.findall(r"(?:^|[;\s])(\d+)\s*p", s)]
    paths = tuple(_resolve(f, cwd, root) for f in files)
    if not quiet or not rngs:
        return [Unit("search" if "/p" in s else "other", paths, 0, 0, "sed" + (f"|{s[:80]}" if "/p" in s else ""))]
    return [Unit("read", (p,), x, y, "sed") for p in paths for x, y in rngs]


def _head_tail(prog, a, cwd, root):
    n, fs, i, plus = 10, [], 0, False
    while i < len(a):
        w = a[i]
        if w in ("-n", "-c") and i + 1 < len(a):
            plus = a[i + 1].startswith("+")
            n = _int(a[i + 1].lstrip("+-") or 10, 10)
            i += 1
        elif re.match(r"^-n?\+?\d+$", w):
            plus, n = "+" in w, int(re.sub(r"\D", "", w))
        elif not w.startswith("-"):
            fs.append(w)
        i += 1
    out = []
    for f in fs:
        rel = (_resolve(f, cwd, root),)
        out.append(Unit("read", rel, 1, n, prog) if prog == "head" else
                   Unit("read", rel, n if plus else -n, WHOLE, prog))
    return out


def _bash(cmd, root):
    segs = segments(cmd)
    if segs is None:
        return [Unit("other", (), 0, 0, "unparsed")]
    out, cwd, env = [], root, {}
    for words, piped in segs:
        if words and words[0] == "export":
            words = words[1:]
        bare = all(re.match(r"^[A-Za-z_]\w*=", w) for w in words)
        while words and re.match(r"^[A-Za-z_]\w*=", words[0]):
            if bare:                                # H=/path/bin/ham; $H notes: the program a variable names
                k, _, v = words[0].partition("=")
                env[k] = v
            words = words[1:]
        if not words:
            continue
        m = re.match(r"^\$\{?([A-Za-z_]\w*)\}?$", words[0])
        if m and m.group(1) in env:
            words = [env[m.group(1)], *words[1:]]
        prog, a = os.path.basename(words[0]), words[1:]
        if prog == "cd":
            cwd = _chdir(cwd, a[0], root) if a else root
        elif prog == "ham":
            subs = [w for w in a if not w.startswith("-")]
            sub = subs[0] if subs else ""
            if sub == "compute":
                sub2 = subs[1] if len(subs) > 1 else ""
                out.append(Unit("ham" if sub2 == "status" else "other", (), 0, 0, f"ham compute {sub2}".strip()))
            else:
                out.append(Unit("ham" if sub in HAM_READ else "other", (), 0, 0, f"ham {sub}".strip()))
        elif prog == "git":
            gcwd, i = cwd, 0
            while i < len(a) and a[i].startswith("-"):      # git -C DIR -c k=v ...
                if a[i] in ("-C", "-c") and i + 1 < len(a):
                    if a[i] == "-C":
                        gcwd = _chdir(gcwd, a[i + 1], root)
                    i += 2
                    continue
                i += 1
            sub = a[i] if i < len(a) else ""
            if sub == "grep":
                out += [Unit("search", u.paths, 0, 0, "git " + u.detail)
                        for u in _grep("grep", a[i + 1:], False, gcwd, root)]
            else:
                out.append(Unit("git" if sub in GIT_READ else "other", (), 0, 0, f"git {sub}".strip()))
        elif prog == "sed":
            out += _sed(a, cwd, root)
        elif prog in ("cat", "nl", "less", "more", "bat", "batcat"):
            out += [Unit("read", (_resolve(f, cwd, root),), 1, WHOLE, prog) for f in a if not f.startswith("-")]
        elif prog in ("head", "tail"):
            out += _head_tail(prog, a, cwd, root)
        elif prog in ("awk", "gawk"):
            fs = [w for w in a[1:] if not w.startswith("-")]
            if not fs:
                continue
            m = re.search(r"NR\s*>=?\s*(\d+)\s*&&\s*NR\s*<=?\s*(\d+)", " ".join(a))
            if m:
                out += [Unit("read", (_resolve(f, cwd, root),), int(m.group(1)), int(m.group(2)), "awk") for f in fs]
            else:
                out.append(Unit("search", tuple(_resolve(f, cwd, root) for f in fs), 0, 0, f"awk|{a[0][:80]}"))
        elif prog in GREPS:
            out += _grep(prog, a, piped, cwd, root)
        elif prog in LISTS:
            fs = [w for w in a if not w.startswith("-") and not re.match(r"^[(!)]$", w)]
            if prog == "find":
                fs = fs[:1]
            if prog in ("wc", "stat", "file") and not fs:
                continue
            out.append(Unit("list", tuple(_resolve(f, cwd, root) for f in fs) or (_resolve(".", cwd, root),), 0, 0,
                            prog))
        elif re.match(r"(python|pypy)[\d.]*$", prog):
            out.append(Unit("other", (), 0, 0, "python-script" if _heredoc_python(cmd) or "-c" in a else "python"))
        else:
            out.append(Unit("other", (), 0, 0, prog))
    return out


def units(name, args, root) -> list:
    """The units of one tool call `name` given `args`, its paths relative to `root`."""
    args = args if isinstance(args, dict) else {}
    if name in ("Read", "NotebookRead"):
        p = str(args.get("file_path") or args.get("notebook_path") or "")
        off = _int(args.get("offset") or 1, 1)
        return [Unit("read", (_resolve(p, root, root),), off, off + _int(args.get("limit") or 2000, 2000) - 1, name)]
    if name == "Grep":
        return [Unit("search", (_resolve(str(args.get("path") or "."), root, root),), 0, 0,
                     f"Grep|{str(args.get('pattern') or '')[:80]}")]
    if name in ("Glob", "LS"):
        return [Unit("list", (_resolve(str(args.get("path") or "."), root, root),), 0, 0, name)]
    if name in ("Task", "Agent"):
        return [Unit("other", (), 0, 0, "subagent")]
    if name != "Bash":
        return [Unit("other", (), 0, 0, str(name))]
    return _bash(str(args.get("command") or ""), root)


# ---------------------------------------------------------------- target classes
CLASSES = ("module", "tests", "docs", "instructions", "board", "ham", "git", "other-project", "repo-wide", "outside")
MODULE = re.compile(r"^hamstercule(/|$)")
TESTS = re.compile(r"^tests(/|$)")
INSTRUCTIONS = re.compile(r"^(AGENTS|CLAUDE|GEMINI)\.md$|^\.hamstercule/(prompts(/|$)|problem\.md$)")
BOARD = re.compile(r"^\.(hamstercule|ham-node)(/|$)")
DOCS = re.compile(r"(^|/)(INFO|README)[^/]*$|^(ONBOARDING|plan|CHANGELOG|CONTRIBUTING)[^/]*$|^docs(/|$)", re.I)


def target(path) -> str:
    """The class of one root-relative path."""
    if path == "<outside>":
        return "outside"
    p = os.path.normpath(path)
    if p.startswith(".."):
        return "outside"
    if p == ".":
        return "repo-wide"
    for cls, rx in (("module", MODULE), ("tests", TESTS), ("instructions", INSTRUCTIONS), ("board", BOARD),
                    ("docs", DOCS)):
        if rx.search(p):
            return cls
    return "other-project"


def targets(unit) -> dict:
    """{class: weight} of a unit: ham and git units their own class, a unit naming n paths 1/n to each path's."""
    if unit.kind in ("ham", "git"):
        return {unit.kind: 1.0}
    if unit.kind == "other" or not unit.paths:
        return {}
    w, c = 1.0 / len(unit.paths), collections.Counter()
    for p in unit.paths:
        c[target(p)] += w
    return dict(c)


# ---------------------------------------------------------------- the calls of a log, and its first edit
def _result_bytes(b):
    c = b.get("content")
    if isinstance(c, str):
        return len(c.encode())
    if isinstance(c, list):
        return len("".join(str(x.get("text", "")) for x in c if isinstance(x, dict)).encode())
    return 0


def _calls(log):
    """(init cwd or None, calls): every tool_use in log order, as stream.Stream counts them (one id once while it
    is open), with its result's error and size."""
    root, calls, open_ = None, [], {}
    for raw in Path(log).read_bytes().split(b"\n"):
        try:
            e = stream.flat(json.loads(raw))
        except (ValueError, TypeError, AttributeError):
            continue
        if not isinstance(e, dict):
            continue
        t = e.get("type")
        msg = e.get("message") if isinstance(e.get("message"), dict) else {}
        blocks = msg.get("content") if isinstance(msg.get("content"), list) else []
        if t == "system" and e.get("subtype") == "init" and root is None:
            if isinstance(e.get("cwd"), str) and os.path.isabs(e["cwd"]):
                root = e["cwd"]
        elif t == "system" and e.get("subtype") == "permission_denied" and e.get("tool_use_id") in open_:
            open_.pop(e["tool_use_id"])             # refused: it failed
        elif t == "assistant":
            for b in blocks:
                if isinstance(b, dict) and b.get("type") == "tool_use" and isinstance(b.get("id"), str) \
                        and b["id"] not in open_:
                    c = {"id": b["id"], "name": str(b.get("name") or "tool"), "args": b.get("input") or {},
                         "child": e.get("parent_tool_use_id") is not None, "error": True, "out_bytes": 0}
                    calls.append(c)
                    open_[b["id"]] = c
        elif t == "user":
            for b in blocks:
                if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in open_:
                    c = open_.pop(b["tool_use_id"])
                    c["error"], c["out_bytes"] = bool(b.get("is_error")), _result_bytes(b)
    return root, calls


def _pre_edit(log, root=None):
    found, calls = _calls(log)
    root = str(root) if root is not None else found
    if root is None:
        return None, calls, None, None
    act = stream.Activity(root)
    first = next((k for k, c in enumerate(calls)
                  if not c["error"] and act.project_edit(stream.classify(c["name"], c["args"]))), None)
    buf = io.StringIO()
    stream.replay("claude", [str(log)], out=buf, root=root)
    said = json.loads(buf.getvalue().strip().split("\n")[-1])
    before = said.get("before_edit")
    said_calls = before.get("calls") if isinstance(before, dict) else None
    if said_calls != first:
        raise CensusError(log, first, said_calls)
    return root, calls, first, before


def pre_edit(log, root=None):
    """(root, calls, first): the log's root (`root`, else its init event's cwd), every tool call in log order with
    its result's error and size, and the index of the first project edit (None: none, or no root). Raises
    CensusError when stream.replay counts another number of calls before the first edit."""
    return _pre_edit(log, root)[:3]


def row(task, log, root=None) -> dict:
    """One log's census: its pre-edit calls, its first edit and one dict per unit of every pre-edit call."""
    root, calls, first, before = _pre_edit(log, root)
    pre = calls[:first] if first is not None else calls
    out = []
    for ci, c in enumerate(pre if root is not None else []):
        for u in units(c["name"], c["args"], root):
            out.append({"call": ci, "child": c["child"], "tool": c["name"], "kind": u.kind, "detail": u.detail,
                        "paths": list(u.paths), "lo": u.lo, "hi": u.hi, "targets": targets(u)})
    fe = calls[first] if first is not None else None
    paths = []
    if fe is not None:
        paths = [os.path.relpath(os.path.normpath(os.path.join(root, p)), root)
                 for p in stream.classify(fe["name"], fe["args"]).paths if isinstance(p, str)]
    return {"task": task, "log": Path(log).name, "root": root, "calls_total": len(calls), "pre_calls": len(pre),
            "first_edit_call": first, "first_edit_tool": fe["name"] if fe else None, "first_edit_paths": paths,
            "replay_before": before, "units": out}


# ---------------------------------------------------------------- what a hub could answer
HARNESS = ("board", "ham", "git", "docs", "instructions")


def outline(pat) -> bool:
    """A grep for the shape of a file (every def/class), not for one named symbol: once the keywords and regex
    syntax are taken out, no name is left."""
    if not re.search(r"\b(def|class)\b", pat):
        return False
    rest = re.sub(r"\b(async|def|class|test_?|self)\b|\\[|sSwb()]|[\^\s*+?.|()\[\]\\:]", "", pat)
    return not re.search(r"[A-Za-z0-9_]", rest)


def LIGHT(u, cls) -> bool:
    """What a small hub-side prompt addition could answer at most: harness-held classes, a test file's head (a read
    from line 1 ending by line 120) and test outline greps."""
    if cls in HARNESS:
        return True
    if cls != "tests":
        return False
    if u["kind"] == "read":
        lo, hi = u.get("lines") or (u["lo"], u["hi"])
        return lo == 1 and hi <= 120
    return u["kind"] == "search" and outline(u["detail"].split("|", 1)[-1])


# ---------------------------------------------------------------- summaries
def q(xs, p):
    """The p quantile of xs, linear between ranks; None for none."""
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(len(xs) - 1, int(k) + 1)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (k - lo), 2)


def spread(xs) -> dict:
    return {"n": len(xs), "median": q(xs, .5), "p25": q(xs, .25), "p75": q(xs, .75),
            "min": min(xs) if xs else None, "max": max(xs) if xs else None}


def summary(rows, answerable=LIGHT) -> dict:
    """Pre-edit calls and units over the rows, units by target class, and the pre-edit units and calls that
    `answerable(unit, cls)` answers: a call wholly only when every (unit, class) pair in it is answered (K110)."""
    pooled, shares, single = collections.Counter(), collections.defaultdict(list), collections.Counter()
    au = at = ac = ncalls = 0
    by_class, per_task = collections.Counter(), []
    for r in rows:
        c, bycall, ok = collections.Counter(), collections.defaultdict(collections.Counter), {}
        for u in r["units"]:
            if u["kind"] not in RS:
                continue
            for k, w in u["targets"].items():
                c[k] += w
                bycall[u["call"]][k] += w
                yes = bool(answerable(u, k))
                ok[u["call"]] = ok.get(u["call"], True) and yes
                at += w
                if yes:
                    au += w
                    by_class[k] += w
        tot = sum(c.values()) or 1
        for k in CLASSES:
            shares[k].append(c[k] / tot)
        pooled.update(c)
        for cc in bycall.values():
            top = max(cc, key=cc.get)
            single[top if cc[top] >= sum(cc.values()) - 1e-9 else "(mixed targets)"] += 1
        wholly = sum(ok.values())
        ncalls += len(ok)
        ac += wholly
        rb = r.get("replay_before") or {}
        per_task.append({"task": r["task"], "pre_calls": r["pre_calls"], "units": round(sum(c.values()), 2),
                         "contains_r_s": (rb.get("read") or 0) + (rb.get("search") or 0), "calls_wholly": wholly,
                         **{k: round(c[k], 2) for k in CLASSES if c[k]}})
    tot = sum(pooled.values()) or 1
    seg = sum(1 for r in rows for u in r["units"] if u["kind"] in ("read", "search", "list"))
    con = sum(((r.get("replay_before") or {}).get("read") or 0) + ((r.get("replay_before") or {}).get("search") or 0)
              for r in rows)
    return {"tasks": len(rows),
            "pre_calls": spread([r["pre_calls"] for r in rows]),
            "units": spread([sum(1 for u in r["units"] if u["kind"] in RS) for r in rows]),
            "pooled_units": {k: round(pooled[k], 2) for k in CLASSES},
            "pooled_share": {k: round(pooled[k] / tot, 3) for k in CLASSES},
            "task_median_share": {k: q(shares[k], .5) for k in CLASSES},
            "calls_single_target": dict(sorted(single.items())),
            "answered": {"units": round(au, 2), "of_units": round(at, 2), "calls_wholly": ac, "of_calls": ncalls,
                         "by_class": {k: round(v, 2) for k, v in sorted(by_class.items())}},
            "segment_units_vs_contains": {"segment_units_read_search_list": seg, "contains_read_plus_search": con,
                                          "ratio": round(seg / max(1, con), 2)},
            "first_edit": {"tool": dict(sorted(collections.Counter(str(r.get("first_edit_tool"))
                                                                   for r in rows).items()))},
            "per_task": per_task}


# ---------------------------------------------------------------- command line
def _rounded(x):
    if isinstance(x, float):
        return round(x, 4)
    if isinstance(x, dict):
        return {k: _rounded(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_rounded(v) for v in x]
    return x


def _say(obj, out):
    print(json.dumps(_rounded(obj), sort_keys=True), file=out)


def main(argv=None, out=sys.stdout) -> int:
    p = argparse.ArgumentParser(prog="python3 -m hamstercule.census", description=__doc__.split("\n")[0])
    p.add_argument("logs", nargs="+", metavar="LOG", help="saved Claude stream-json logs (task id: the name's T<n>)")
    p.add_argument("--root", metavar="DIR", help="the worktree every log ran in (default: each log's init cwd)")
    a = p.parse_args(argv)
    rows, skipped, differ = [], [], []
    for log in a.logs:
        m = re.match(r"T\d+", Path(log).name)
        task = m.group(0) if m else Path(log).name
        try:
            r = row(task, log, a.root)
        except CensusError as e:
            differ.append({"task": task, "log": Path(log).name, "pre_calls": e.first, "replay_calls": e.replay_calls})
            _say({"task": task, "log": Path(log).name, "error": str(e)}, out)
            continue
        except OSError as e:
            skipped.append({"task": task, "why": f"unreadable: {e.strerror or e}"})
            continue
        if r["root"] is None:
            skipped.append({"task": task, "why": "no init cwd"})
        elif r["first_edit_call"] is None:
            skipped.append({"task": task, "why": "no project edit"})
        else:
            rows.append(r)
            _say(r, out)
    _say({"summary": summary(rows), "skipped": skipped,
          "replay_agreement": {"same": len(rows), "n": len(rows) + len(differ), "differ": differ}}, out)
    if differ:
        print(f"census: first edit differs from stream.replay on {', '.join(d['log'] for d in differ)}",
              file=sys.stderr)
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main())
