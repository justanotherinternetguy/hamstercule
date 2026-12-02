"""Symbol counts of codemap.build on this repository, old (HEAD) vs new, budgets 4500..12000 step 500."""
import importlib.util, re, subprocess, sys, time
from pathlib import Path
here = Path(__file__).resolve().parent
root = Path("/tmp/t153repo")
if not root.exists():
    subprocess.run(["git", "clone", "-q", str(here / "in/repo.bundle"), str(root)], check=True)
newpath = here / "in/codemap_new.py"
old_src = subprocess.run(["git", "-C", str(root), "show", "HEAD:hamstercule/codemap.py"], capture_output=True, text=True).stdout
Path("/tmp/codemap_old.py").write_text(old_src)
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
old = load("cm_old", "/tmp/codemap_old.py"); new = load("cm_new", newpath)
def stats(out):
    lines = [x for x in out.splitlines() if x.startswith("  ")]
    syms = re.findall(r"[\w.]+(?: [\w.]+)?:\d+", "\n".join(lines))
    docs = sum(1 for x in out.splitlines() if x.startswith("- `") and " — " in x)
    mds = re.findall(r"### `([^`]+\.md)` sections", out)
    return len(syms), docs, mds, syms
print(f"commit {subprocess.run(['git','-C',str(root),'rev-parse','--short','HEAD'],capture_output=True,text=True).stdout.strip()}")
for label, m in (("old", old), ("new", new)):
    prev = -1; ok = True
    for b in range(4500, 12001, 500):
        t = time.time(); out = m.build(root, b); dt = time.time() - t
        n, d, mds, syms = stats(out)
        need = all(s in " ".join(syms) for s in ("class Hub:", "class Node:", "main:"))
        cmd = any(s.startswith("cmd_") for s in syms)
        flag = "" if n >= prev else "  <-- DROP"
        ok &= n >= prev
        print(f"{label} b={b:5d} len={len(out):5d} syms={n:3d} docs={d:2d} mds={mds} hub/node/main={need} cmd_={cmd} {dt:.2f}s{flag}")
        assert len(out) <= b
        prev = n
    print(label, "monotone" if ok else "NOT monotone")
