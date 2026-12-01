"""T071 prototype (not the build): what a CLASSIFIER=2 inline-Python rule would say about the inline scripts in
saved Claude logs, next to what CLASSIFIER=1 says. Stdlib only. Usage: python3 proto_inline.py LOG...

For every Bash call whose v1 rule is shell.inline-script it finds the Python source (a here-document body fed to
`python3 -`/`python3`, or the argument of `-c`), parses it with ast, and lists:
  writes   - literal paths written (open(p,'w'/'a'/'x'/'+'), Path(p).write_text/bytes, os.remove/rename/replace,
             shutil.copy*/move/rmtree, os.makedirs/mkdir), with names bound to string/Path constants resolved
             flow-sensitively (straight-line code; a name assigned in a loop/branch or reassigned is unresolved)
  unresolved_writes - write calls whose path is not a literal
  reads    - literal paths read
  opaque   - subprocess/os.system/exec/eval: cannot say what it does
and the label a v2 rule would give: edit (literal or unresolved write), read, run (no file effects seen, but runs
code), unknown (syntax error, opaque).
It also reports `cd DIR` before the interpreter in the same command, since a relative path then is not the root's.
"""
import ast
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import stream_v1 as S  # noqa: E402

WRITE_MODE = re.compile(r"[wax+]")
FS_WRITERS = {("os", "remove"), ("os", "unlink"), ("os", "rename"), ("os", "replace"), ("os", "makedirs"),
              ("os", "mkdir"), ("os", "rmdir"), ("shutil", "copy"), ("shutil", "copy2"), ("shutil", "copyfile"),
              ("shutil", "move"), ("shutil", "rmtree"), ("shutil", "copytree")}
PATH_WRITERS = {"write_text", "write_bytes", "unlink", "rename", "replace", "touch", "mkdir", "rmdir"}
OPAQUE = {("os", "system"), ("os", "popen"), ("subprocess", "run"), ("subprocess", "call"),
          ("subprocess", "check_call"), ("subprocess", "check_output"), ("subprocess", "Popen")}


def heredoc_bodies(cmd):
    """Here-document bodies in order: [(delimiter, body)]."""
    out, pending = [], []
    lines = cmd.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if pending:
            continue
        for m in S._HEREDOC.finditer(line):
            pending.append(m.group(2))
        while pending and i <= len(lines):
            delim = pending.pop(0)
            body = []
            while i < len(lines) and lines[i].strip() != delim:
                body.append(lines[i])
                i += 1
            i += 1
            out.append((delim, "\n".join(body)))
    return out


def python_sources(cmd):
    """The Python programs a shell command hands an interpreter inline."""
    srcs = []
    if re.search(r"(?:^|[\s;&|(])(?:\S*/)?(?:python|pypy)[\d.]*\b[^\n|;&]*<<", cmd):
        srcs += [b for _, b in heredoc_bodies(cmd)]
    try:
        toks = S._tokens(S._scan(cmd) or "")
    except ValueError:
        toks = []
    words = [t for t, op in toks if not op]
    for j, w in enumerate(words):
        if S._INTERPRETERS.fullmatch(w.rsplit("/", 1)[-1]) and w.rsplit("/", 1)[-1].startswith(("python", "pypy")):
            k = j + 1
            while k < len(words) and words[k].startswith("-") and words[k] != "-c":
                k += 1
            if k + 1 < len(words) and words[k] == "-c":
                srcs.append(words[k + 1])
    return srcs


class Effects(ast.NodeVisitor):
    def __init__(self):
        self.env, self.unstable = {}, set()
        self.writes, self.unresolved, self.reads, self.opaque, self.depth = [], 0, [], [], 0

    def const(self, node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.Name) and node.id in self.env and node.id not in self.unstable:
            return self.env[node.id]
        if isinstance(node, ast.Call) and self.dotted(node.func) in ("Path", "pathlib.Path", "os.path.join") \
                and node.args:
            parts = [self.const(a) for a in node.args]
            return "/".join(parts) if all(p is not None for p in parts) else None
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):     # Path(a) / 'b'
            a, b = self.const(node.left), self.const(node.right)
            return f"{a}/{b}" if a is not None and b is not None else None
        return None

    @staticmethod
    def dotted(f):
        parts = []
        while isinstance(f, ast.Attribute):
            parts.append(f.attr)
            f = f.value
        if isinstance(f, ast.Name):
            parts.append(f.id)
            return ".".join(reversed(parts))
        return None

    def _w(self, p):
        if p is None:
            self.unresolved += 1
        else:
            self.writes.append(p)

    def visit_Assign(self, node):
        self.generic_visit(node)
        for t in node.targets:
            if isinstance(t, ast.Name):
                v = self.const(node.value)
                if self.depth or t.id in self.env or v is None:
                    self.unstable.add(t.id)
                if v is not None:
                    self.env[t.id] = v

    def _block(self, node):
        # names bound inside a loop or a branch are not one known value
        for n in ast.walk(node):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                self.unstable.add(n.id)
        self.depth += 1
        self.generic_visit(node)
        self.depth -= 1

    visit_For = visit_While = visit_If = visit_Try = visit_FunctionDef = _block

    def visit_Call(self, node):
        name = self.dotted(node.func) or ""
        head = tuple(name.rsplit(".", 1)) if "." in name else ("", name)
        if name in ("open", "io.open", "codecs.open"):
            mode = node.args[1] if len(node.args) > 1 else next((k.value for k in node.keywords if k.arg == "mode"),
                                                                None)
            m = mode.value if isinstance(mode, ast.Constant) and isinstance(mode.value, str) else ("r" if mode is None
                                                                                                    else None)
            p = self.const(node.args[0]) if node.args else None
            if m is None:
                self.unresolved += 1
            elif WRITE_MODE.search(m):
                self._w(p)
            elif p is not None:
                self.reads.append(p)
        elif head in FS_WRITERS:
            p = self.const(node.args[-1] if head[1] in ("copy", "copy2", "copyfile", "move", "copytree", "rename",
                                                        "replace") and len(node.args) > 1 else node.args[0]) \
                if node.args else None
            self._w(p)
        elif head in OPAQUE or name in ("exec", "eval", "__import__"):
            self.opaque.append(name)
        elif isinstance(node.func, ast.Attribute) and node.func.attr in PATH_WRITERS:
            p = self.const(node.func.value)
            self._w(p)
        elif isinstance(node.func, ast.Attribute) and node.func.attr in ("read_text", "read_bytes"):
            p = self.const(node.func.value)
            if p is not None:
                self.reads.append(p)
        self.generic_visit(node)


def v2_label(src):
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return "unknown", {"error": "syntax"}
    e = Effects()
    e.visit(tree)
    info = {"writes": e.writes[:6], "unresolved_writes": e.unresolved, "reads": e.reads[:6], "opaque": e.opaque[:4]}
    if e.writes or e.unresolved:
        return "edit", info
    if e.opaque:
        return "unknown", info
    return ("read" if e.reads else "run"), info


def bash_calls(log):
    for raw in Path(log).read_bytes().split(b"\n"):
        try:
            e = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(e, dict) or e.get("type") != "assistant":
            continue
        for b in (e.get("message") or {}).get("content") or []:
            if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "Bash":
                yield (b.get("input") or {}).get("command") or ""


def init_cwd(log):
    for raw in Path(log).read_bytes().split(b"\n"):
        try:
            e = json.loads(raw)
        except ValueError:
            continue
        if isinstance(e, dict) and e.get("type") == "system" and e.get("subtype") == "init":
            return e.get("cwd")
    return None


def main(logs):
    total = Counter()
    rows = []
    for log in logs:
        root = init_cwd(log)
        for cmd in bash_calls(log):
            k = S.classify("Bash", {"command": cmd})
            v1 = S.label(k)
            total[f"v1:{v1}"] += 1
            if k.rule != "shell.inline-script":
                continue
            srcs = python_sources(cmd)
            labs = [v2_label(s) for s in srcs] or [("unknown", {"error": "no python source found"})]
            names = {lab for lab, _ in labs}
            v2 = "unknown" if "unknown" in names else ("edit" if "edit" in names else
                                                       "read" if "read" in names else "run")
            cd = re.match(r"\s*cd\s+(\S+)\s*&&", cmd)
            writes = [w for _, i in labs for w in i.get("writes", [])]
            in_root = [w for w in writes if root and (w.startswith(root) or not w.startswith("/"))]
            total[f"inline:{v2}"] += 1
            rows.append({"log": Path(log).name, "root_from_init": root, "v2": v2, "cd": cd.group(1) if cd else None,
                         "writes": writes[:6], "writes_in_root_or_relative": in_root[:6],
                         "detail": [i for _, i in labs][:3], "cmd": S.brief("Bash", {"command": cmd})})
    for r in rows:
        print(json.dumps(r))
    print(json.dumps({"totals": dict(total)}))


# synthetic cases: (source, expected v2 label, expected literal writes)
CASES = [
    ("p='hamstercule/x.py'\ns=open(p).read()\nopen(p,'w').write(s.replace('a','b'))", "edit", ["hamstercule/x.py"]),
    ("from pathlib import Path\nP=Path('a/b.py')\nP.write_text(P.read_text()+'x')", "edit", ["a/b.py"]),
    ("import json\nprint(json.load(open('.hamstercule/state.json'))['round'])", "read", []),
    ("import sys\nsys.path.insert(0,'.')\nfrom hamstercule import stream\nprint(stream.CLASSIFIER)", "run", []),
    ("for p in ['a.py','b.py']:\n    open(p,'w').write('')", "edit", []),            # unresolved: loop variable
    ("p='a.py'\np='/tmp/x'\nopen(p,'w').write('')", "edit", []),                     # reassigned: unresolved
    ("import subprocess\nsubprocess.run(['git','status'])", "unknown", []),
    ("with open('out.txt', mode='a') as f:\n    f.write('x')", "edit", ["out.txt"]),
    ("import os\nos.replace('a.tmp','a.py')", "edit", ["a.py"]),
    ("def f(:\n", "unknown", []),
]


def selftest():
    bad = 0
    for src, lab, writes in CASES:
        got, info = v2_label(src)
        ok = got == lab and info.get("writes", []) == writes
        bad += not ok
        print(json.dumps({"ok": ok, "want": [lab, writes], "got": [got, info.get("writes")], "src": src[:60]}))
    print(json.dumps({"selftest_failures": bad, "cases": len(CASES)}))


if __name__ == "__main__":
    selftest()
    main(sys.argv[1:])
