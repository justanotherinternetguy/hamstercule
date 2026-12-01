"""Print v2's RULES_DIGEST and v1's labels for the commands T076 adds to the V1 list."""
import importlib.util, sys
sys.path.insert(0, ".")
from hamstercule import stream
spec = importlib.util.spec_from_file_location("stream_v1", ".hamstercule/board/T076/files/stream_v1.py")
v1 = importlib.util.module_from_spec(spec); spec.loader.exec_module(v1)
print("CLASSIFIER", stream.CLASSIFIER, "RULES_DIGEST", stream.RULES_DIGEST, "v1 file", v1.CLASSIFIER)
for cmd in ("ssh host 'grep -rn x .'", "for f in a b; do ham read $f; done", "if [ -f a ]; then cat a; fi",
            "cd /tmp && sed -i s/a/b/ f", "cd sub && sed -i s/a/b/ f", "sort -o out.txt in.txt", "uniq a b",
            "sort a", "uniq -c a"):
    k1, k2 = v1.classify("Bash", {"command": cmd}), stream.classify("Bash", {"command": cmd})
    print(repr(cmd), "v1:", v1.label(k1), k1.paths, "v2:", stream.label(k2), k2.rule, k2.paths)
