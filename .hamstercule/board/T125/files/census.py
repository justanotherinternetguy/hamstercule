#!/usr/bin/env python3
"""T125 read census (offline prototype, not project code).

Before the first project edit, what does each agent read and search, by target? Run from the job root (the
worktree at HEAD), with this folder's in/ holding: streams/ (saved Claude logs), prompts/ (task prompts),
events.jsonl, state.json (board state: each item's base commit) and repo.bundle (full history).

Method:
- The first project edit is found as stream.py finds it (K051): calls in log order, main thread and subagents
  alike, stream.classify + Activity.project_edit with the init event's cwd as root, the first that succeeded.
  The count of calls before it is cross-checked against `stream.replay`'s before_edit.calls for the same log.
- Every pre-edit call is split into units (K110): Bash calls by shell segment (T099 pack_eval.units_of_call,
  extended with ham, git, ls/find, python), Read/Grep/Glob/LS calls as one unit each.
- Each read/search/list unit gets one target class by its path; a unit naming several paths is shared out evenly.
- Module reads are checked against the task's own prompt seed ('## Where to start') and against the code map
  (codemap.build at the task's base commit, with that commit's own codemap.py) when the map was on.
- Bytes: a read unit costs the bytes of the lines it asked for at the base commit; a search or list unit costs
  its call's result bytes shared evenly over the call's units.
Second source, for tasks with no saved log (other nodes, agy): the events' agent_activity heartbeats (the last
6 calls of each beat, cut at about 100 characters) and agent_measure's before_edit contains counts.
"""
import collections
import json
import os
import re
import shlex
import statistics as stx
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
IN = HERE / "in"
OUT = HERE / "out"
OUT.mkdir(exist_ok=True)
sys.path.insert(0, os.getcwd())
from hamstercule import stream  # noqa: E402


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def sh(*cmd, cwd=None, check=False):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, errors="replace")
    if check and r.returncode:
        raise RuntimeError(f"{cmd}: {r.stderr}")
    return r


# ---------------------------------------------------------------- repository at each task's base
REPO = Path(tempfile.mkdtemp()) / "repo"
sh("git", "clone", "-q", str(IN / "repo.bundle"), str(REPO), check=True)
sh("git", "fetch", "-q", str(IN / "repo.bundle"), "+refs/*:refs/remotes/b/*", cwd=REPO)
_blob = {}


def file_lines(base, path):
    k = (base, path)
    if k not in _blob:
        r = sh("git", "show", f"{base}:{path}", cwd=REPO)
        _blob[k] = r.stdout.split("\n") if r.returncode == 0 else None
    return _blob[k]


MAPDIR = Path(tempfile.mkdtemp())


def code_map(base):
    """The code map an agent at `base` got, rebuilt with that commit's own codemap.py; '' if it had none."""
    wt = MAPDIR / base[:12]
    if not wt.exists():
        r = sh("git", "worktree", "add", "-q", "--detach", str(wt), base, cwd=REPO)
        if r.returncode:
            return None
    if not (wt / "hamstercule" / "codemap.py").exists():
        return ""
    code = ("import sys; sys.path.insert(0, '.'); from pathlib import Path; from hamstercule import codemap, "
            "instructions as i; print(codemap.build(Path('.'), getattr(i, 'MAP_BUDGET', 5000)))")
    r = sh(sys.executable, "-c", code, cwd=wt)
    return r.stdout if r.returncode == 0 else None


# ---------------------------------------------------------------- units of a call (after T099 pack_eval.py)
SEP = {";", "&&", "||", "|", "&", ";;"}
VALUED_GREP = {"-e", "-f", "-A", "-B", "-C", "-m", "--max-count", "-g", "--glob", "-t", "--type", "--include",
               "--exclude", "--exclude-dir", "-T"}
HAM_READ = {"notes", "read", "recall", "search", "status", "board", "show", "library", "ledger", "messages",
            "inbox", "tasks", "fetch", "capture", "compute"}       # compute: only `status` counts (below)


def segments(cmd):
    cmd = cmd.split("<<", 1)[0]
    cmd = re.sub(r"\d?>&\d", " ", cmd).replace("\n", " ; ")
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
            piped = tk == "|"
            cur = []
        else:
            cur.append(tk)
    if cur:
        segs.append((cur, piped))
    return segs


def resolve(p, cwd, root):
    if p.startswith("~"):
        return "<outside>"
    full = os.path.normpath(os.path.join(cwd, p))
    return os.path.relpath(full, root)


def heredoc_python(cmd):
    """Is this a python here-document or -c script (what it reads is not parsed)?"""
    return bool(re.search(r"python[\d.]*\s+(-\s*<<|-c\b|<<)", cmd))


def units_of_call(name, args, root):
    """[(kind, paths, a, b, detail)]: kind read | search | list | ham | git | other; paths relative to root."""
    if name in ("Read", "NotebookRead"):
        p = args.get("file_path") or args.get("notebook_path") or ""
        off = int(args.get("offset") or 1)
        lim = int(args.get("limit") or 2000)
        return [("read", [resolve(p, root, root)], off, off + lim - 1, name)]
    if name == "Grep":
        return [("search", [resolve(args.get("path") or ".", root, root)], 0, 0,
                 f"Grep|{str(args.get('pattern') or '')[:80]}")]
    if name in ("Glob", "LS"):
        return [("list", [resolve(args.get("path") or ".", root, root)], 0, 0, name)]
    if name in ("Task", "Agent"):
        return [("other", [], 0, 0, "subagent")]
    if name != "Bash":
        return [("other", [], 0, 0, name)]
    cmd = args.get("command") or ""
    segs = segments(cmd)
    if segs is None:
        return [("other", [], 0, 0, "unparsed")]
    out, cwd = [], root
    for words, piped in segs:
        while words and re.match(r"^[A-Za-z_]+=", words[0]):
            words = words[1:]
        if not words:
            continue
        prog = os.path.basename(words[0])
        a = words[1:]
        if prog == "cd":
            cwd = os.path.normpath(os.path.join(cwd, a[0])) if a else root
            continue
        if prog == "ham":
            sub = next((w for w in a if not w.startswith("-")), "")
            if sub == "compute":
                sub2 = [w for w in a if not w.startswith("-")][1:2]
                out.append(("ham" if sub2 == ["status"] else "other", [], 0, 0, "ham compute " + "".join(sub2)))
            elif sub in HAM_READ:
                out.append(("ham", [], 0, 0, "ham " + sub))
            else:
                out.append(("other", [], 0, 0, "ham " + sub))
            continue
        if prog == "git":
            gargs = [w for w in a if not w.startswith("-")]
            i = 0
            while i < len(a) and a[i].startswith("-"):     # git -C dir ...
                if a[i] == "-C" and i + 1 < len(a):
                    cwd = os.path.normpath(os.path.join(cwd, a[i + 1]))
                    i += 2
                    continue
                i += 1
            gargs = [w for w in a[i:]]
            sub = gargs[0] if gargs else ""
            if sub == "grep":
                out.append(("search", ["."], 0, 0, "git grep"))
            elif sub in ("log", "show", "blame", "annotate", "shortlog", "reflog"):
                out.append(("git", [], 0, 0, "git " + sub))
            elif sub in ("status", "diff", "rev-parse", "branch", "ls-files", "worktree", "remote", "describe",
                         "cat-file", "ls-tree", "merge-base", "rev-list", "config"):
                out.append(("git", [], 0, 0, "git " + sub))
            else:
                out.append(("other", [], 0, 0, "git " + sub))
            continue
        if prog == "sed":
            script, files, i, quiet = [], [], 0, False
            while i < len(a):
                w = a[i]
                if w in ("-n", "--quiet"):
                    quiet = True
                elif w == "-e" and i + 1 < len(a):
                    script.append(a[i + 1])
                    i += 1
                elif w.startswith("-i"):
                    quiet = False
                    script = ["<edit>"]
                elif w.startswith("-") and len(w) > 1:
                    quiet = quiet or "n" in w
                elif not script:
                    script.append(w)
                else:
                    files.append(w)
                i += 1
            s = ";".join(script)
            rngs = [(int(x), int(y)) for x, y in re.findall(r"(\d+)\s*,\s*(\d+)\s*p", s)]
            rngs += [(int(x), 10 ** 6) for x in re.findall(r"(\d+)\s*,\s*\$\s*p", s)]
            rngs += [(int(x), int(x)) for x in re.findall(r"(?:^|[;\s])(\d+)\s*p", s)]
            if not files:
                continue                          # filters a pipe
            if not quiet or not rngs:
                out.append(("search" if "/p" in s else "other", [resolve(f, cwd, root) for f in files], 0, 0,
                            "sed"))
                continue
            for f in files:
                for x, y in rngs:
                    out.append(("read", [resolve(f, cwd, root)], x, y, "sed"))
            continue
        if prog in ("cat", "nl", "less", "more", "bat", "batcat"):
            fs = [w for w in a if not w.startswith("-")]
            if not fs:
                continue
            out += [("read", [resolve(f, cwd, root)], 1, 10 ** 6, prog) for f in fs]
            continue
        if prog in ("head", "tail"):
            n, fs, i, plus = 10, [], 0, False
            while i < len(a):
                w = a[i]
                if w in ("-n", "-c") and i + 1 < len(a):
                    plus = a[i + 1].startswith("+")
                    try:
                        n = int(a[i + 1].lstrip("+-") or 10)
                    except ValueError:
                        n = 10
                    i += 1
                elif re.match(r"^-n?\+?\d+$", w):
                    plus = "+" in w
                    n = int(re.sub(r"\D", "", w))
                elif w.startswith("-"):
                    pass
                else:
                    fs.append(w)
                i += 1
            if not fs:
                continue
            for f in fs:
                rel = resolve(f, cwd, root)
                out.append(("read", [rel], 1, n, prog) if prog == "head" else
                           ("read", [rel], n if plus else -n, 10 ** 6, prog))
            continue
        if prog in ("awk", "gawk"):
            fs = [w for w in a[1:] if not w.startswith("-")]
            if not fs:
                continue
            m = re.search(r"NR\s*>=?\s*(\d+)\s*&&\s*NR\s*<=?\s*(\d+)", " ".join(a))
            if m:
                out += [("read", [resolve(f, cwd, root)], int(m.group(1)), int(m.group(2)), "awk") for f in fs]
            else:
                out.append(("search", [resolve(f, cwd, root) for f in fs], 0, 0, "awk"))
            continue
        if prog in ("grep", "egrep", "fgrep", "rg", "ag", "ack"):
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
                    if w in ("--files",):
                        pats.append("<files>")
                elif not pats:
                    pats.append(w)
                else:
                    files.append(w)
                i += 1
            if not files and piped:
                continue
            out.append(("search", [resolve(f, cwd, root) for f in files] or ["."], 0, 0,
                        f"{prog}|{(pats or [''])[0][:80]}"))
            continue
        if prog in ("ls", "find", "tree", "fd", "fdfind", "du", "wc", "stat", "file"):
            fs = [w for w in a if not w.startswith("-") and not re.match(r"^[(!)]$", w)]
            if prog == "find":
                fs = fs[:1]
            if prog in ("wc", "stat", "file") and not fs:
                continue
            out.append(("list", [resolve(f, cwd, root) for f in fs] or [os.path.relpath(cwd, root)], 0, 0, prog))
            continue
        if re.match(r"(python|pypy)[\d.]*$", prog):
            out.append(("other", [], 0, 0, "python-script" if heredoc_python(cmd) or "-c" in a else "python"))
            continue
        out.append(("other", [], 0, 0, prog))
    return out


# ---------------------------------------------------------------- target classes
CLASSES = ("module", "tests", "docs", "instructions", "board", "ham", "git", "other-project", "repo-wide",
           "outside")
DOCS = re.compile(r"^(INFO|README|ONBOARDING|plan|CHANGELOG|CONTRIBUTING)[^/]*$|^docs/|(^|/)README[^/]*$", re.I)
INSTR = re.compile(r"^(AGENTS|CLAUDE|GEMINI)\.md$|^\.hamstercule/(prompts/|problem\.md$)")


def target_class(p):
    p = os.path.normpath(p)
    if p == "<outside>" or p.startswith(".."):
        return "outside"
    if p in (".", "hamstercule", "tests") and False:
        return "repo-wide"
    if p == ".":
        return "repo-wide"
    if p.startswith("hamstercule/") or p == "hamstercule":
        return "module"
    if p.startswith("tests/") or p == "tests":
        return "tests"
    if INSTR.search(p):
        return "instructions"
    if p.startswith(".hamstercule") or p.startswith(".ham-node"):
        return "board"
    if DOCS.search(p):
        return "docs"
    return "other-project"


def unit_targets(u):
    kind, paths = u[0], u[1]
    if kind == "ham":
        return {"ham": 1.0}
    if kind == "git":
        return {"git": 1.0}
    if not paths:
        return {}
    w = 1.0 / len(paths)
    c = collections.Counter()
    for p in paths:
        c[target_class(p)] += w
    return dict(c)


# ---------------------------------------------------------------- inputs
def load_events():
    arms, measures, beats = {}, {}, collections.defaultdict(list)
    for line in open(IN / "events.jsonl"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        ev, t = e.get("event"), e.get("task")
        if ev == "task_open" and e.get("arms") is not None:
            arms[t.split(".")[0]] = e["arms"]
        elif ev == "agent_measure" and e.get("ended"):
            measures[(t, e.get("node"), e.get("run"))] = e
        elif ev == "agent_activity":
            beats[(t, e.get("node"))].append(e)
    return arms, measures, beats


def seed_of(tid):
    p = IN / "prompts" / f"{tid}.do.md"
    if not p.exists():
        return None
    text = p.read_text(errors="replace")
    m = re.search(r"^## Where to start\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return m.group(1) if m else ""


def result_text(b):
    c = b.get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "".join(x.get("text", "") for x in c if isinstance(x, dict))
    return ""


def calls_of(path):
    root, calls, res = None, [], {}
    for line in open(path, errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not isinstance(e, dict):
            continue
        if e.get("type") == "system" and e.get("subtype") == "init" and root is None:
            root = e.get("cwd")
        msg = e.get("message") if isinstance(e.get("message"), dict) else {}
        blocks = msg.get("content") if isinstance(msg.get("content"), list) else []
        if e.get("type") == "assistant":
            for b in blocks:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    calls.append({"id": b.get("id"), "name": b.get("name"), "args": b.get("input") or {},
                                  "child": e.get("parent_tool_use_id") is not None})
        if e.get("type") == "user":
            for b in blocks:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    res[b.get("tool_use_id")] = (bool(b.get("is_error")), len(result_text(b).encode()))
    act = stream.Activity(root)
    first = None
    for k, c in enumerate(calls):
        err, n = res.get(c["id"], (True, 0))
        c["out_bytes"], c["error"] = n, err
        if first is None and not err and act.project_edit(stream.classify(c["name"], c["args"])):
            first = k
    return root, calls, first


def replay_before(path):
    import io
    buf = io.StringIO()
    stream.replay("claude", [str(path)], out=buf)
    d = json.loads(buf.getvalue().strip().split("\n")[-1])
    return d.get("before_edit"), d.get("calls"), d.get("root_source")


# ---------------------------------------------------------------- census of one log
SYMLINE = re.compile(r"(\w[\w.]*):(\d+)")
SEEDSYM = re.compile(r"`([^`]+)` :(\d+)")


def map_index(text):
    """{path: [symbol lines]} named by a code map."""
    out, cur = {}, None
    for line in (text or "").split("\n"):
        m = re.match(r"^- `([^`]+)`", line)
        if m:
            cur = m.group(1)
            out[cur] = []
        elif cur and line.startswith("  "):
            out[cur] += [int(n) for _, n in SYMLINE.findall(line)]
    return out


def seed_index(text):
    out = {}
    for line in (text or "").split("\n"):
        m = re.match(r"^- `([^`]+)`", line)
        if m:
            out[m.group(1)] = [int(n) for _, n in SEEDSYM.findall(line)]
    return out


def census(tid, path, arms, base):
    root, calls, first = calls_of(path)
    if root is None:
        return None
    pre = calls[:first] if first is not None else calls
    seed = seed_of(tid)
    sidx = seed_index(seed)
    map_on = arms.get("map") if arms else None
    cmap = code_map(base) if base else None
    if map_on is None:      # before the A/B: the map was on wherever codemap.py had landed
        map_on = bool(cmap)
    midx = map_index(cmap) if map_on and cmap else {}
    units = []
    for ci, c in enumerate(pre):
        us = units_of_call(c["name"], c["args"], root)
        rs = [u for u in us if u[0] in ("read", "search", "list", "ham", "git")]
        share = c["out_bytes"] / max(1, len(rs))
        for u in us:
            kind, paths, a, b, detail = u
            rec = {"call": ci, "child": c["child"], "tool": c["name"], "kind": kind, "detail": detail,
                   "paths": paths, "targets": unit_targets(u) if kind != "other" else {}}
            if kind == "read" and paths:
                p = paths[0]
                L = file_lines(base, p) if base and not p.startswith("..") else None
                if L is not None:
                    n = len(L)
                    lo = max(1, n + a + 1 if a < 0 else a)
                    hi = min(n, b)
                    rec["lines"] = [lo, hi]
                    rec["bytes"] = len("\n".join(L[lo - 1:hi]).encode()) if hi >= lo else 0
                else:
                    rec["bytes"] = share
                if rec["targets"].get("module"):
                    rec["seed_file"] = p in sidx
                    rec["map_file"] = p in midx
                    lo, hi = rec.get("lines", [a, b])
                    rec["seed_sym"] = any(lo <= s <= hi for s in sidx.get(p, []))
                    rec["map_sym"] = any(lo <= s <= hi for s in midx.get(p, []))
                    rec["seed_on"] = bool(seed)
                    rec["map_on"] = bool(midx)
            elif kind in ("search", "list", "ham", "git"):
                rec["bytes"] = share
            units.append(rec)
    rb, rcalls, rsrc = replay_before(path)
    fe = calls[first] if first is not None else {}
    fe_paths = list(stream.classify(fe.get("name"), fe.get("args") or {}).paths) if fe else []
    fe_rel = [os.path.relpath(os.path.normpath(os.path.join(root, p)), root) for p in fe_paths if isinstance(p, str)]
    read_before = any(u["kind"] == "read" and u["paths"] and u["paths"][0] in fe_rel for u in units)
    return {"task": tid, "log": path.name, "root_source": rsrc, "calls_total": len(calls),
            "first_edit_tool": fe.get("name"), "first_edit_paths": fe_rel, "first_edit_file_read_before": read_before,
            "first_edit_call": first, "pre_calls": len(pre), "replay_before": rb,
            "arms": arms, "seed_on": bool(seed), "map_on": bool(midx), "base": base, "units": units}


# ---------------------------------------------------------------- heartbeat census (no log here)
BRIEF_PATH = re.compile(r"^(\w+): (.*)$")


def beat_units(line):
    m = BRIEF_PATH.match(line)
    if not m:
        nm = line.strip()
        if nm in ("read_file", "view_file", "Read"):
            return [("read", [], 0, 0, nm)], False
        if nm in ("grep_search", "list_dir", "find_by_name", "codebase_search", "Grep", "Glob"):
            return [("search", [], 0, 0, nm)], False
        if nm in ("edit_file", "write_file", "replace_file_content", "Write", "Edit"):
            return [("other", [], 0, 0, nm)], False
        return [("unknown", [], 0, 0, nm[:20])], False
    name, rest = m.groups()
    rest = rest.rstrip("…")
    cut = line.endswith("…")
    if name in ("Bash", "run_command", "command_execution"):
        rest = re.sub(r"^cd \S+/wt/T\d+\.\w+\s*(;|&&)\s*", "", rest)
        rest = re.sub(r"/\S*/wt/T\d+\.\w+/?", "", rest)
        rest = re.sub(r"\S*/bin/ham\b", "ham", rest)
        us = units_of_call("Bash", {"command": rest}, "/r")
        return us, cut
    if name in ("Read", "view_file", "read_file"):
        return ([("read", [rest.strip()], 1, 10 ** 6, name)] if rest.strip() else
                [("read", [], 0, 0, name)]), cut
    if name in ("Grep", "grep_search", "Glob", "list_dir", "find_by_name", "codebase_search"):
        return [("search", [rest.strip() or "."], 0, 0, name)], cut
    return [("other", [], 0, 0, name)], cut


def beat_census(task, node, beats, measure):
    be = (measure or {}).get("before_edit") or {}
    n_pre = be.get("calls")
    seen, vis = 0, []
    for bt in beats:
        rec = bt.get("recent") or []
        start = seen + int(bt.get("calls") or 0) - len(rec)
        for k, line in enumerate(rec):
            o = start + k
            if n_pre is not None and o >= n_pre:
                continue
            vis.append((o, line))
        seen += int(bt.get("calls") or 0)
    units, cut, pathless = [], 0, 0
    for o, line in vis:
        us, c = beat_units(line)
        cut += c
        for u in us:
            if u[0] in ("read", "search") and not u[1]:
                pathless += 1
            units.append({"call": o, "kind": u[0], "detail": u[4], "targets": unit_targets(u) if u[0] != "other"
                          else {}, "pathless": u[0] in ("read", "search") and not u[1]})
    return {"task": task, "node": node, "program": (measure or {}).get("program"), "pre_calls": n_pre,
            "visible_calls": len(vis), "cut_lines": cut, "pathless_reads": pathless,
            "before_edit": be, "units": units}


# ---------------------------------------------------------------- summaries
def q(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(len(xs) - 1, int(k) + 1)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (k - lo), 2)


def spread(xs):
    return {"n": len(xs), "median": q(xs, .5), "p25": q(xs, .25), "p75": q(xs, .75),
            "min": min(xs) if xs else None, "max": max(xs) if xs else None}


RS = ("read", "search", "list", "ham", "git")


def summarise(rows, label):
    out = {"label": label, "tasks": [r["task"] for r in rows]}
    per_task_units = [sum(1 for u in r["units"] if u["kind"] in RS) for r in rows]
    out["pre_calls"] = spread([r["pre_calls"] for r in rows])
    out["units"] = spread(per_task_units)
    out["units_by_kind"] = {k: spread([sum(1 for u in r["units"] if u["kind"] == k) for r in rows])
                            for k in RS + ("other",)}
    pooled = collections.Counter()
    bytes_c = collections.Counter()
    per_task_share = collections.defaultdict(list)
    per_task_bytes = collections.defaultdict(list)
    calls_whole = collections.Counter()
    for r in rows:
        c = collections.Counter()
        b = collections.Counter()
        bycall = collections.defaultdict(collections.Counter)
        for u in r["units"]:
            if u["kind"] not in RS:
                continue
            for k, w in u["targets"].items():
                c[k] += w
                b[k] += w * float(u.get("bytes") or 0)
                bycall[u["call"]][k] += w
        tot = sum(c.values()) or 1
        for k in CLASSES:
            per_task_share[k].append(c[k] / tot)
            per_task_bytes[k].append(b[k])
        pooled.update(c)
        bytes_c.update(b)
        for call, cc in bycall.items():
            top = max(cc, key=cc.get)
            if cc[top] >= sum(cc.values()) - 1e-9:
                calls_whole[top] += 1
            else:
                calls_whole["(mixed targets)"] += 1
    tot = sum(pooled.values()) or 1
    out["pooled_units"] = {k: round(pooled[k], 2) for k in CLASSES}
    out["pooled_share"] = {k: round(pooled[k] / tot, 3) for k in CLASSES}
    out["task_median_share"] = {k: q(per_task_share[k], .5) for k in CLASSES}
    out["bytes_per_task"] = {k: spread([round(x) for x in per_task_bytes[k]]) for k in CLASSES}
    out["calls_single_target"] = dict(calls_whole)
    mods = [u for r in rows for u in r["units"] if u["kind"] == "read" and u.get("targets", {}).get("module")]
    out["module_reads"] = {
        "n": len(mods),
        "in_seeded_task": sum(u.get("seed_on", False) for u in mods),
        "seed_named_file": sum(u.get("seed_file", False) for u in mods),
        "seed_named_symbol_in_range": sum(u.get("seed_sym", False) for u in mods),
        "in_map_task": sum(u.get("map_on", False) for u in mods),
        "map_named_file": sum(u.get("map_file", False) for u in mods),
        "map_named_symbol_in_range": sum(u.get("map_sym", False) for u in mods),
        "neither_named_file": sum(not u.get("seed_file") and not u.get("map_file") for u in mods)}
    # distinct lines read per class (overlapping and repeated reads of one file counted once), in bytes
    dist = collections.defaultdict(list)
    for r in rows:
        spans = collections.defaultdict(set)
        for u in r["units"]:
            if u["kind"] == "read" and u.get("lines") and u.get("paths"):
                lo, hi = u["lines"]
                spans[u["paths"][0]].update(range(lo, hi + 1))
        per = collections.Counter()
        for path, lines in spans.items():
            L = file_lines(r["base"], path) or []
            per[target_class(path)] += sum(len(L[i - 1].encode()) + 1 for i in lines if 0 < i <= len(L))
        for k in CLASSES:
            dist[k].append(per[k])
    out["distinct_read_bytes_per_task"] = {k: spread(dist[k]) for k in ("module", "tests")}
    # shape of reads: whole file, a file's head (from line 1), or a range elsewhere; and range length
    for cls in ("module", "tests"):
        rr = [u for r in rows for u in r["units"] if u["kind"] == "read" and u.get("lines")
              and target_class(u["paths"][0]) == cls]
        whole = sum(1 for u in rr if u["detail"] in ("cat", "Read", "nl") and u["lines"][0] == 1)
        head = sum(1 for u in rr if u["lines"][0] == 1 and u not in [] and u["detail"] not in ("cat", "Read", "nl"))
        lens = [u["lines"][1] - u["lines"][0] + 1 for u in rr]
        files = [len({u["paths"][0] for u in r["units"] if u["kind"] == "read" and u.get("paths")
                      and target_class(u["paths"][0]) == cls}) for r in rows]
        out[f"{cls}_read_shape"] = {"n": len(rr), "whole_file": whole, "from_line_1_partial": head,
                                    "range_lines": spread(lens), "distinct_files_per_task": spread(files)}
    # the classes a hub could answer from what it already holds: board/library, ham output, git history,
    # docs, AGENTS.md/prompt/problem.md
    HARNESS = ("board", "ham", "git", "docs", "instructions")
    hu, hb, hcalls, ncalls = [], [], 0, 0
    for r in rows:
        bycall = collections.defaultdict(collections.Counter)
        x = b = 0.0
        for u in r["units"]:
            if u["kind"] not in RS:
                continue
            for k, w in u["targets"].items():
                bycall[u["call"]][k] += w
                if k in HARNESS:
                    x += w
                    b += w * float(u.get("bytes") or 0)
        hu.append(x)
        hb.append(round(b))
        ncalls += len(bycall)
        hcalls += sum(1 for cc in bycall.values() if all(k in HARNESS for k in cc))
    out["harness_answerable"] = {"classes": HARNESS, "units_per_task": spread(hu), "bytes_per_task": spread(hb),
                                 "calls_wholly": hcalls, "calls_with_units": ncalls}
    # what a <= 6 KB prompt addition could answer at most: everything harness-held (HARNESS classes), plus the
    # head of a test file (a read from line 1 ending by line 120) and outline greps (patterns naming def/class)
    def outline(pat):
        """A grep for the shape of a file (every def/class), not for one named symbol: once the keywords and regex
        syntax are taken out, no name is left."""
        if not re.search(r"\b(def|class)\b", pat):
            return False
        rest = re.sub(r"\b(async|def|class|test_?|self)\b|\\[|sSwb()]|[\^\s*+?.|()\[\]\\:]", "", pat)
        return not re.search(r"[A-Za-z0-9_]", rest)

    def light(u, k):
        if k in HARNESS:
            return True
        if k == "tests" and u["kind"] == "read" and u.get("lines") and u["lines"][0] == 1 and u["lines"][1] <= 120:
            return True
        if k == "tests" and u["kind"] == "search" and outline(u["detail"].split("|", 1)[-1]):
            return True
        return False
    out["module_outline_greps"] = sum(1 for r in rows for u in r["units"] if u["kind"] == "search"
                                      and u["targets"].get("module") and outline(u["detail"].split("|", 1)[-1]))
    out["module_named_def_greps"] = sum(1 for r in rows for u in r["units"] if u["kind"] == "search"
                                        and u["targets"].get("module")
                                        and re.search(r"\b(def|class)\b", u["detail"].split("|", 1)[-1])
                                        and not outline(u["detail"].split("|", 1)[-1]))
    lu = lt = lc = 0
    kinds_light = collections.Counter()
    for r in rows:
        bycall = collections.defaultdict(list)
        for u in r["units"]:
            if u["kind"] not in RS:
                continue
            for k, w in u["targets"].items():
                ok = light(u, k)
                bycall[u["call"]].append(ok)
                lt += w
                if ok:
                    lu += w
                    kinds_light[k if k in HARNESS else f"{k}:{'head' if u['kind'] == 'read' else 'outline'}"] += w
        lc += sum(1 for v in bycall.values() if v and all(v))
    out["light_upper_bound"] = {"units": round(lu, 1), "of_units": round(lt, 1), "calls_wholly": lc,
                                "of_calls": ncalls, "by_class": {k: round(v, 1) for k, v in kinds_light.items()}}
    fet = collections.Counter(r.get("first_edit_tool") for r in rows)
    out["first_edit"] = {"tool": dict(fet), "file_read_before": sum(bool(r.get("first_edit_file_read_before"))
                                                                     for r in rows)}
    tot_u = sum(sum(1 for x in r["units"] if x["kind"] in ("read", "search", "list")) for r in rows)
    tot_c = sum(((r["replay_before"] or {}).get("read") or 0) + ((r["replay_before"] or {}).get("search") or 0)
                for r in rows)
    out["segment_units_vs_contains"] = {"segment_units_read_search_list": tot_u, "contains_read_plus_search": tot_c,
                                        "ratio": round(tot_u / max(1, tot_c), 2)}
    srow = [u for r in rows if r["seed_on"] for u in r["units"] if u["kind"] == "read"
            and u.get("targets", {}).get("module")]
    out["module_reads_seeded_tasks"] = {"n": len(srow), "seed_file": sum(u.get("seed_file", False) for u in srow),
                                        "seed_symbol_in_range": sum(u.get("seed_sym", False) for u in srow)}
    out["per_task"] = []
    for r in rows:
        c = collections.Counter()
        for u in r["units"]:
            if u["kind"] in RS:
                for k, w in u["targets"].items():
                    c[k] += w
        rb = r["replay_before"] or {}
        out["per_task"].append({"task": r["task"], "arms": r["arms"], "seed": r["seed_on"], "map": r["map_on"],
                                "pre_calls": r["pre_calls"], "units": round(sum(c.values()), 1),
                                "contains_r_s": (rb.get("read") or 0) + (rb.get("search") or 0),
                                **{k: round(c[k], 1) for k in CLASSES if c[k]}})
    det = collections.Counter()
    for r in rows:
        for u in r["units"]:
            if u["kind"] in ("ham", "git", "other"):
                det[u["detail"]] += 1
    out["ham_git_other_detail"] = dict(det.most_common(25))
    paths = collections.Counter()
    for r in rows:
        for u in r["units"]:
            if u["kind"] in RS:
                for p in u.get("paths", []):
                    cl = target_class(p)
                    if cl in ("docs", "instructions", "board", "other-project", "outside"):
                        paths[re.sub(r"T\d{3}", "T###", p)] += 1
    out["top_nonsource_paths"] = dict(paths.most_common(25))
    return out


def main():
    arms, measures, beats = load_events()
    st = json.load(open(IN / "state.json"))
    items = st.get("items") or {}
    logs = {}
    for f in sorted((IN / "streams").glob("T*.do.1.json")):
        logs.setdefault(f.name.split(".")[0], f)
    rows, skipped = [], []
    for tid, f in sorted(logs.items()):
        base = (items.get(tid) or {}).get("base")
        try:
            r = census(tid, f, arms.get(tid), base)
        except Exception as e:      # noqa: BLE001
            skipped.append({"task": tid, "why": f"error {e!r}"[:200]})
            continue
        if r is None:
            skipped.append({"task": tid, "why": "no init cwd"})
            continue
        if r["first_edit_call"] is None:
            skipped.append({"task": tid, "why": "no project edit", "calls": r["calls_total"]})
            continue
        rows.append(r)
        log(tid, "pre", r["pre_calls"], "replay", (r["replay_before"] or {}).get("calls"), "units",
            sum(1 for u in r["units"] if u["kind"] in RS), "base", bool(base))
    with open(OUT / "claude_logs.jsonl", "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    # an audit sample: 40 units drawn with a fixed seed, each with its call's command, for a hand check
    import random
    rnd = random.Random(125)
    pool = [(r, u) for r in rows for u in r["units"] if u["kind"] in RS]
    raw = {}
    for r in rows:
        _, calls, _ = calls_of(IN / "streams" / r["log"])
        raw[r["task"]] = calls
    with open(OUT / "audit_sample.txt", "w") as fh:
        for r, u in rnd.sample(pool, 40):
            c = raw[r["task"]][u["call"]]
            cmd = c["args"].get("command") or c["args"].get("file_path") or c["args"].get("pattern") or ""
            fh.write(f"{r['task']} call {u['call']} {u['kind']}/{u['detail']} -> {u['targets']} paths={u['paths']}"
                     f" lines={u.get('lines')}\n    {c['name']}: {stream.scrub(str(cmd))[:300]!r}\n")
    agree = [(r["task"], r["pre_calls"], (r["replay_before"] or {}).get("calls")) for r in rows]
    summ = {"skipped": skipped,
            "replay_agreement": {"same": sum(a == b for _, a, b in agree), "n": len(agree),
                                 "differ": [x for x in agree if x[1] != x[2]]},
            "claude_logs_all": summarise(rows, "claude, saved logs, every task with a project edit"),
            "claude_logs_window": summarise([r for r in rows if r["arms"]], "claude, saved logs, window (arms)"),
            "claude_logs_prewindow": summarise([r for r in rows if not r["arms"]], "claude, saved logs, before"),
            "claude_logs_seed_on": summarise([r for r in rows if r["seed_on"]], "claude logs, seed in prompt"),
            "claude_logs_seed_off": summarise([r for r in rows if not r["seed_on"]], "claude logs, no seed"),
            "claude_logs_map_on": summarise([r for r in rows if r["map_on"]], "claude logs, map on"),
            "claude_logs_map_off": summarise([r for r in rows if not r["map_on"]], "claude logs, map off")}
    # per-segment units against stream's contains counts for the same log (how much call kinds undercount)
    ratio = []
    for r in rows:
        rb = r["replay_before"] or {}
        u = sum(1 for x in r["units"] if x["kind"] in ("read", "search", "list"))
        c = (rb.get("read") or 0) + (rb.get("search") or 0)
        ratio.append({"task": r["task"], "segment_units_read_search_list": u, "contains_read_plus_search": c,
                      "pre_calls": r["pre_calls"]})
    summ["units_vs_contains"] = ratio
    # every v2 measure with a first edit: contains counts per program (all nodes, all programs)
    by_prog = collections.defaultdict(list)
    seen = set()
    for (t, node, run), e in sorted(measures.items()):
        if e.get("v") != 2 or not e.get("before_edit") or (t, node) in seen:
            continue
        seen.add((t, node))
        be = e["before_edit"]
        by_prog[e["program"]].append({"task": t, "node": node[:16], "arms": arms.get(t.split(".")[0]), **be})
    summ["measures_before_edit"] = {
        p: {"rows": v, "calls": spread([x["calls"] for x in v]), "read": spread([x["read"] for x in v]),
            "search": spread([x["search"] for x in v]),
            "read_plus_search": spread([x["read"] + x["search"] for x in v]),
            "window_read_plus_search": spread([x["read"] + x["search"] for x in v if x["arms"]]),
            "window_calls": spread([x["calls"] for x in v if x["arms"]])}
        for p, v in by_prog.items()}
    # heartbeats for measured runs with no saved log here
    have = set(logs)
    hb = []
    for (t, node, run), e in sorted(measures.items()):
        if e.get("v") != 2 or not e.get("before_edit"):
            continue
        tid = t.split(".")[0]
        if e["program"] == "claude" and tid in have and node.startswith("claude-laptop"):
            continue
        hb.append(beat_census(t, node[:16], beats.get((t, node), []), e))
    with open(OUT / "heartbeats.jsonl", "w") as fh:
        for r in hb:
            fh.write(json.dumps(r) + "\n")
    hbs = {}
    for prog in sorted({r["program"] for r in hb}):
        rr = [r for r in hb if r["program"] == prog]
        tc = collections.Counter()
        kinds = collections.Counter()
        for r in rr:
            for u in r["units"]:
                kinds[u["kind"]] += 1
                if u["kind"] in RS:
                    if not u["targets"]:
                        tc["(no path in brief)"] += 1
                    for k, w in u["targets"].items():
                        tc[k] += w
        hbs[prog] = {"tasks": [r["task"] for r in rr],
                     "pre_calls": sum(r["pre_calls"] or 0 for r in rr),
                     "visible_calls": sum(r["visible_calls"] for r in rr),
                     "cut_lines": sum(r["cut_lines"] for r in rr),
                     "pathless_reads": sum(r["pathless_reads"] for r in rr),
                     "unit_kinds": dict(kinds), "targets": {k: round(v, 2) for k, v in tc.most_common()}}
    summ["heartbeats"] = hbs
    json.dump(summ, open(OUT / "summary.json", "w"), indent=1)
    print(json.dumps({k: summ[k] for k in ("replay_agreement", "skipped")}, indent=1))
    for k in ("claude_logs_all", "claude_logs_window", "claude_logs_prewindow"):
        s = summ[k]
        print("\n==", s["label"], "n", len(s["tasks"]))
        print("pre_calls", s["pre_calls"])
        print("units", s["units"])
        print("pooled_share", s["pooled_share"])
        print("task_median_share", s["task_median_share"])
        print("bytes median", {c: s["bytes_per_task"][c]["median"] for c in CLASSES})
        print("bytes p75", {c: s["bytes_per_task"][c]["p75"] for c in CLASSES})
        print("calls_single_target", s["calls_single_target"])
        print("module_reads", s["module_reads"])
        print("ham_git_other", s["ham_git_other_detail"])
        print("distinct_read_bytes", s["distinct_read_bytes_per_task"])
        print("module_read_shape", s["module_read_shape"])
        print("tests_read_shape", s["tests_read_shape"])
        print("harness_answerable", s["harness_answerable"])
        print("units_by_kind", {k: v["median"] for k, v in s["units_by_kind"].items()})
        for k2 in ("light_upper_bound", "first_edit", "segment_units_vs_contains", "module_reads_seeded_tasks",
                   "module_outline_greps", "module_named_def_greps"):
            print(k2, s[k2])
        print("top_nonsource_paths", s["top_nonsource_paths"])
    print("\n== per task")
    for row in summ["claude_logs_all"]["per_task"]:
        print(json.dumps(row))
    print("\n== measures before_edit per program")
    for p, v in summ["measures_before_edit"].items():
        print(p, "n", len(v["rows"]), "calls", v["calls"], "r+s", v["read_plus_search"],
              "window r+s", v["window_read_plus_search"], "window calls", v["window_calls"])
    print("\n== heartbeats", json.dumps(hbs, indent=1))
    print("\n== units vs contains", json.dumps(ratio))


if __name__ == "__main__":
    main()
