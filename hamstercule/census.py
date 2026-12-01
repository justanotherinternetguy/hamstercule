"""A census of what an agent read and searched before its first project edit, from a saved Claude stream-json log.
Offline and stdlib only (ported from T125's research prototype, board/T125/files/census.py).

Every tool call before the first project edit is split into units: a Bash call by shell segment (library K110), any
other tool as one unit. Each read, search or listing unit is given a target class by the paths it names, shared out
evenly over them. The first project edit is found as hamstercule.stream finds it (calls in log order, subagent calls
included, the first that did not fail and that stream.Activity.project_edit says changes the project), and the index
is checked against stream.replay's before_edit.calls for the same log: they must agree.

    python3 -m hamstercule.census LOG... [--root DIR] [--repo DIR|BUNDLE] [--state PATH] [--prompts DIR]
                                         [--events PATH]

prints one JSON line per log and a last line with the summary over all of them: units by target class, and how many
pre-edit calls an `answerable` predicate wholly answers (a call counts only when every unit in it is answered).

With the board's inputs it also says whether the hub had already named what was read, and what the reads cost (the
method of board/T125/report.md, 'Data and method'): --prompts gives each task's prompt and so its seed ('## Where to
start'), --events the task_open arms {seed, map} (a task with arms is in the A/B window), --state each task's base
commit and --repo the history holding it. A read is then clamped to its file at the base and costs those lines'
bytes; a search, list, ham or git unit costs its call's result bytes shared over the call's units. Module reads are
checked against the seed and against the code map the task saw, rebuilt at its base with that commit's own
codemap.py. A field whose input was not given is null or absent, never guessed.
"""
from __future__ import annotations

import argparse
import collections
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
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


def _clamp(lo, hi, n):
    """[lo, hi] of a read clamped to a file of n lines; a negative lo counts from the end."""
    return [max(1, n + lo + 1 if lo < 0 else lo), min(n, hi)]


def _line_bytes(lines, lo, hi):
    """The bytes of lines lo..hi (1-based, inclusive) of `lines`, each with its newline."""
    return sum(len(x) + 1 for x in lines[max(1, lo) - 1:max(0, hi)])


def row(task, log, root=None, src=None) -> dict:
    """One log's census: its pre-edit calls, its first edit and one dict per unit of every pre-edit call. With
    `src` (a Sources) each read gets its clamped 'lines' and every read/search/list/ham/git unit its 'bytes' at the
    task's base, and each module read what the seed and the code map named (`named`)."""
    root, calls, first, before = _pre_edit(log, root)
    pre = calls[:first] if first is not None else calls
    ctx = src.task(task) if src is not None else {}
    base = ctx.get("base")
    out, spans = [], collections.defaultdict(set)
    for ci, c in enumerate(pre if root is not None else []):
        us = units(c["name"], c["args"], root)
        share = c["out_bytes"] / max(1, sum(1 for u in us if u.kind in RS))
        for u in us:
            rec = {"call": ci, "child": c["child"], "tool": c["name"], "kind": u.kind, "detail": u.detail,
                   "paths": list(u.paths), "lo": u.lo, "hi": u.hi, "targets": targets(u)}
            if base and u.kind == "read" and u.paths:
                L = src.repo.file_lines(base, u.paths[0])
                if L is not None:
                    lo, hi = rec["lines"] = _clamp(u.lo, u.hi, len(L))
                    rec["bytes"] = _line_bytes(L, lo, hi)
                    rec["whole"] = lo == 1 and hi == len(L)
                    spans[u.paths[0]].update(range(lo, hi + 1))
                else:                                   # not a file at the base: what the call returned
                    rec["bytes"] = share
            elif base and u.kind in RS:
                rec["bytes"] = share
            if u.kind == "read" and rec["targets"].get("module"):
                rec.update(seed_on=ctx.get("seed_on"), map_on=ctx.get("map_on"),
                           **named(rec, ctx.get("seed_idx"), ctx.get("map_idx")))
            out.append(rec)
    fe = calls[first] if first is not None else None
    paths = []
    if fe is not None:
        paths = [os.path.relpath(os.path.normpath(os.path.join(root, p)), root)
                 for p in stream.classify(fe["name"], fe["args"]).paths if isinstance(p, str)]
    r = {"task": task, "log": Path(log).name, "root": root, "calls_total": len(calls), "pre_calls": len(pre),
         "first_edit_call": first, "first_edit_tool": fe["name"] if fe else None, "first_edit_paths": paths,
         "first_edit_file_read_before": bool(paths) and any(u["kind"] == "read" and u["paths"]
                                                             and u["paths"][0] in paths for u in out),
         "replay_before": before, "base": base, "arms": ctx.get("arms"), "window": ctx.get("window"),
         "seed_on": ctx.get("seed_on"), "map_on": ctx.get("map_on"), "units": out}
    if base:
        dist = collections.Counter()
        for p in sorted(spans):
            L = src.repo.file_lines(base, p)
            dist[target(p)] += sum(len(L[i - 1]) + 1 for i in spans[p])
        r["distinct_read_bytes"] = dict(sorted(dist.items()))
    return r


# ---------------------------------------------------------------- what the hub named: seed and code map
WHERE = re.compile(r"^## Where to start[ \t]*$(.*?)(?=^## |\Z)", re.S | re.M)
ITEM = re.compile(r"^- `([^`]+)`")
SEED_SYM = re.compile(r"`[^`]+` :(\d+)")
MAP_SYM = re.compile(r"(?<![\w.])[A-Za-z_][\w.]*:(\d+)")


def where_to_start(prompt_text) -> str:
    """The body of a prompt's '## Where to start' section (up to the next '## ' heading), stripped; '' if none."""
    m = WHERE.search(prompt_text or "")
    return m.group(1).strip() if m else ""


def seed_index(prompt_text) -> dict:
    """{path: [lines]} a prompt's seed names, in hamstercule/seed.py text()'s format:
    - `path` (why): `sym` :12, `other` :40"""
    out = {}
    for line in where_to_start(prompt_text).split("\n"):
        m = ITEM.match(line)
        if m:
            out[m.group(1)] = [int(n) for n in SEED_SYM.findall(line[m.end():])]
    return out


def map_index(map_text) -> dict:
    """{path: [lines]} a code map names, in hamstercule/codemap.py build()'s format: a line - `path` (NL) — doc,
    then indented lines of `name:line` items."""
    out, cur = {}, None
    for line in (map_text or "").split("\n"):
        m = ITEM.match(line)
        if m:
            cur = m.group(1)
            out[cur] = []
        elif cur is not None and line.startswith("  "):
            out[cur] += [int(n) for n in MAP_SYM.findall(line)]
        else:
            cur = None
    return out


def named(unit, seed_idx, map_idx) -> dict:
    """For a module read (a census row's unit dict, or a Unit): seed_file / map_file, its path is in the index;
    seed_sym / map_sym, a line the index names for that path falls inside the read's range (its clamped 'lines'
    when it has them). None where the index is not known (None), or the range is not (a read from the end of a
    file whose length is not known)."""
    get = unit.get if isinstance(unit, dict) else (lambda k, d=None: getattr(unit, k, d))
    paths = list(get("paths") or ())
    lo, hi = get("lines") or (get("lo"), get("hi"))
    out = {}
    for name, idx in (("seed", seed_idx), ("map", map_idx)):
        if idx is None or not paths:
            out[f"{name}_file"] = out[f"{name}_sym"] = None
        elif paths[0] not in idx:
            out[f"{name}_file"], out[f"{name}_sym"] = False, False
        else:
            out[f"{name}_file"] = True
            out[f"{name}_sym"] = any(lo <= s <= hi for s in idx[paths[0]]) if lo is not None and lo > 0 else None
    return out


# ---------------------------------------------------------------- inputs: base commits, prompts, events
def _git(repo, *a, **kw):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, **kw)


MAP_CODE = ("import sys; sys.path.insert(0, '.'); from pathlib import Path; from hamstercule import codemap, "
            "instructions as i; sys.stdout.write(codemap.build(Path('.'), getattr(i, 'MAP_BUDGET', None) or 5000))")


class Repo:
    """A git history holding every task's base: a repository, or a bundle cloned into a temporary directory."""

    def __init__(self, path):
        self._tmp = None
        path = Path(path)
        if path.is_file():
            self._tmp = tempfile.mkdtemp(prefix="census-repo-")
            self.path = Path(self._tmp) / "repo.git"
            r = _git(".", "clone", "-q", "--mirror", str(path.resolve()), str(self.path), text=True)
            if r.returncode:
                self.close()
                raise OSError(f"cannot clone {path}: {r.stderr.strip()}")
        else:
            self.path = path
        self._lines, self._maps, self._has = {}, {}, {}

    def close(self):
        if self._tmp:
            shutil.rmtree(self._tmp, ignore_errors=True)
            self._tmp = None

    def has(self, base, path=None) -> bool:
        """Is `base` a commit here (and `path` a file in it)?"""
        k = (base, path)
        if k not in self._has:
            spec = f"{base}^{{commit}}" if path is None else f"{base}:{path}"
            r = _git(self.path, "cat-file", "-t", spec, text=True)
            self._has[k] = r.returncode == 0 and r.stdout.strip() == ("commit" if path is None else "blob")
        return self._has[k]

    def file_lines(self, base, path):
        """The lines (bytes, no newline) of `path` at `base` (git show base:path), cached; None for no such file."""
        k = (base, path)
        if k not in self._lines:
            L = None
            if path != "<outside>" and not os.path.normpath(path).startswith("..") and self.has(base, path):
                r = _git(self.path, "show", f"{base}:{path}")
                if r.returncode == 0:
                    L = r.stdout.split(b"\n")
                    if L and L[-1] == b"":
                        L.pop()
            self._lines[k] = L
        return self._lines[k]

    def code_map(self, base):
        """The code map a task at `base` saw, built with that commit's own hamstercule/codemap.py in a detached
        worktree (removed after); None when that commit had no codemap.py or the build failed."""
        if base not in self._maps:
            self._maps[base] = None
            if self.has(base, "hamstercule/codemap.py"):
                tmp = tempfile.mkdtemp(prefix="census-map-")
                wt = Path(tmp) / "wt"
                try:
                    r = _git(self.path, "worktree", "add", "-q", "--detach", str(wt), base, text=True)
                    if r.returncode == 0:
                        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
                        env["PYTHONDONTWRITEBYTECODE"] = "1"
                        b = subprocess.run([sys.executable, "-c", MAP_CODE], cwd=wt, capture_output=True, text=True,
                                           env=env, timeout=600)
                        if b.returncode == 0:
                            self._maps[base] = b.stdout
                        else:
                            print(f"census: code map at {base[:12]} failed: {b.stderr.strip()[-300:]}",
                                  file=sys.stderr)
                finally:
                    _git(self.path, "worktree", "remove", "--force", str(wt))
                    shutil.rmtree(tmp, ignore_errors=True)
                    _git(self.path, "worktree", "prune")
        return self._maps[base]


class Sources:
    """What the census knows of each task beyond its log: base commit (--state, --repo), prompt (--prompts) and
    A/B arms (--events). Each is None where its input was not given."""

    def __init__(self, repo=None, state=None, prompts=None, events=None):
        self.repo = Repo(repo) if repo else None
        self.items = None
        if state:
            self.items = (json.loads(Path(state).read_text()) or {}).get("items") or {}
        self.prompts = Path(prompts) if prompts else None
        self.arms = None
        if events:
            self.arms = {}
            for raw in Path(events).read_bytes().split(b"\n"):
                try:
                    e = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(e, dict) and e.get("event") == "task_open" and isinstance(e.get("task"), str) \
                        and isinstance(e.get("arms"), dict):
                    self.arms[e["task"].split(".")[0]] = e["arms"]

    def close(self):
        if self.repo:
            self.repo.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def base(self, tid):
        """The task's base commit when --state names it and --repo holds it; else None."""
        if self.items is None or self.repo is None:
            return None
        b = (self.items.get(tid) or {}).get("base")
        if not isinstance(b, str) or not b:
            return None
        if not self.repo.has(b):
            print(f"census: {tid}'s base {b[:12]} is not in the repository", file=sys.stderr)
            return None
        return b

    def task(self, tid) -> dict:
        """{base, arms, window, seed_on, seed_idx, map_on, map_idx} of a task."""
        base, arms = self.base(tid), None
        window = None
        if self.arms is not None:
            arms = self.arms.get(tid)
            window = arms is not None
        seed_on = seed_idx = None
        if self.prompts is not None and (self.prompts / f"{tid}.do.md").is_file():
            text = (self.prompts / f"{tid}.do.md").read_text(errors="replace")
            seed_on, seed_idx = bool(where_to_start(text)), seed_index(text)
        map_on = map_idx = None
        if arms is not None:
            map_on = bool(arms.get("map"))
        elif window is False and base:                  # before the A/B: on wherever codemap.py had landed
            map_on = self.repo.has(base, "hamstercule/codemap.py")
        if map_on is False:
            map_idx = {}
        elif map_on and base:
            cmap = self.repo.code_map(base)
            map_idx = map_index(cmap) if cmap is not None else None
        return {"base": base, "arms": arms, "window": window, "seed_on": seed_on, "seed_idx": seed_idx,
                "map_on": map_on, "map_idx": map_idx}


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
                                                                   for r in rows).items())),
                           "file_read_before": sum(bool(r.get("first_edit_file_read_before")) for r in rows)},
            **_named_summary(rows), **_bytes_summary(rows),
            "per_task": per_task}


def _is(u, k):
    return sum(1 for x in u if x.get(k) is True)


def _named_summary(rows) -> dict:
    """Module reads against what the seed and the code map named: a count only of reads where it is known (True);
    `unknown_seed` / `unknown_map` count the reads where it is not (an input was not given)."""
    mods = [u for r in rows for u in r["units"] if u["kind"] == "read" and u["targets"].get("module")]
    seeded = [u for r in rows if r.get("seed_on") is True for u in r["units"]
              if u["kind"] == "read" and u["targets"].get("module")]
    return {"module_reads": {
                "n": len(mods), "in_seeded_task": _is(mods, "seed_on"), "seed_named_file": _is(mods, "seed_file"),
                "seed_named_symbol_in_range": _is(mods, "seed_sym"), "in_map_task": _is(mods, "map_on"),
                "map_named_file": _is(mods, "map_file"), "map_named_symbol_in_range": _is(mods, "map_sym"),
                "neither_named_file": sum(1 for u in mods if u.get("seed_file") is False
                                          and u.get("map_file") is False),
                "unknown_seed": sum(1 for u in mods if u.get("seed_file") is None),
                "unknown_map": sum(1 for u in mods if u.get("map_file") is None)},
            "module_reads_seeded_tasks": {"n": len(seeded), "seed_file": _is(seeded, "seed_file"),
                                          "seed_symbol_in_range": _is(seeded, "seed_sym")}}


def _bytes_summary(rows) -> dict:
    """What the reads cost, over the rows read at their base commit (the others have no bytes)."""
    rows = [r for r in rows if r.get("base")]
    per = {k: [] for k in CLASSES}
    harness = []
    for r in rows:
        b = collections.Counter()
        for u in r["units"]:
            if u["kind"] in RS:
                for k, w in u["targets"].items():
                    b[k] += w * float(u.get("bytes") or 0)
        for k in CLASSES:
            per[k].append(round(b[k]))
        harness.append(round(sum(b[k] for k in HARNESS)))
    out = {"tasks_at_base": len(rows),
           "bytes_per_task": {k: spread(per[k]) for k in CLASSES},
           "harness_bytes_per_task": spread(harness),
           "distinct_read_bytes_per_task": {k: spread([(r.get("distinct_read_bytes") or {}).get(k, 0) for r in rows])
                                            for k in ("module", "tests")}}
    for cls in ("module", "tests"):
        rr = [u for r in rows for u in r["units"] if u["kind"] == "read" and u.get("lines") and target(u["paths"][0])
              == cls]
        files = [len({u["paths"][0] for u in r["units"] if u["kind"] == "read" and u["paths"]
                      and target(u["paths"][0]) == cls}) for r in rows]
        out[f"{cls}_read_shape"] = {
            "n": len(rr), "whole_file": sum(1 for u in rr if u.get("whole")),
            "from_line_1_partial": sum(1 for u in rr if u["lines"][0] == 1 and not u.get("whole")),
            "range_lines": spread([max(0, u["lines"][1] - u["lines"][0] + 1) for u in rr]),
            "distinct_files_per_task": spread(files)}
    return out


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
    p.add_argument("--repo", metavar="DIR", help="a git repository, or a bundle file, holding every task's base")
    p.add_argument("--state", metavar="PATH", help="a board state.json: items[tid]['base'] is the task's base")
    p.add_argument("--prompts", metavar="DIR", help="the tasks' prompts, DIR/<tid>.do.md")
    p.add_argument("--events", metavar="PATH", help="an events.jsonl: the task_open events' arms")
    a = p.parse_args(argv)
    with Sources(a.repo, a.state, a.prompts, a.events) as src:
        return _main(a, src, out)


def _main(a, src, out) -> int:
    rows, skipped, differ = [], [], []
    for log in a.logs:
        m = re.match(r"T\d+", Path(log).name)
        task = m.group(0) if m else Path(log).name
        try:
            r = row(task, log, a.root, src)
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
    splits = {"all": rows, "window": [r for r in rows if r.get("window") is True],
              "prewindow": [r for r in rows if r.get("window") is False]}
    for k in ("seed", "map"):
        splits[f"{k}_on"] = [r for r in rows if r.get(f"{k}_on") is True]
        splits[f"{k}_off"] = [r for r in rows if r.get(f"{k}_on") is False]
    _say({"summary": summary(rows), "skipped": skipped, "splits": {k: summary(v) for k, v in splits.items()},
          "replay_agreement": {"same": len(rows), "n": len(rows) + len(differ), "differ": differ}}, out)
    if differ:
        print(f"census: first edit differs from stream.replay on {', '.join(d['log'] for d in differ)}",
              file=sys.stderr)
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main())
