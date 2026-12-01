"""Run under CLASSIFIER=1: print each shell command from tests/test_stream.py with the label v1 gives it."""
import sys
sys.path.insert(0, ".")
sys.path.insert(0, "tests")
from hamstercule import stream
import test_stream as T

cmds = [c for c, *_ in T.Classify.SHELL]
cmds += [next(iter(a.values())) if isinstance(a, dict) else a for n, a, *_ in T.Classify.TOOLS
         if n in stream.SHELL_TOOLS and isinstance(a, (dict, str))]
cmds += ["curl -H 'Authorization: Bearer abcdef123456789' https://api.example", "git push origin main",
         "bash -lc ls", "curl x.org", "cat a; rg x b; pytest", "git diff", "ls", "cat a.py; rg x", "cat a.py",
         "rm b.py", "rg -n x src", "pytest -q", "vi calc.py", "cat calc.py"]
seen = []
for c in cmds:
    if c not in seen:
        seen.append(c)
print("CLASSIFIER", stream.CLASSIFIER, "RULES_DIGEST", stream.RULES_DIGEST, "n", len(seen))
for c in seen:
    k = stream.classify("Bash", {"command": c})
    print(repr((c if len(c) < 200 else "x * (9 << 10)", stream.label(k))) + ",")
