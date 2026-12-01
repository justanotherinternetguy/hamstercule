"""Every Bash call in the saved Claude logs of corpus/: the label CLASSIFIER=1 (stream_v1.py, T071's copy) gave it
next to the one this worktree's stream.py gives, and replay's first_edit_ms under each with the log's own root."""
import io
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, ".")
import stream_v1 as V1  # noqa: E402
from hamstercule import stream as V2  # noqa: E402

changed, moves, rules, broke = Counter(), Counter(), Counter(), []
for log in sorted((HERE / "corpus").glob("*.json")):
    for raw in log.read_bytes().split(b"\n"):
        try:
            e = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(e, dict) or e.get("type") != "assistant":
            continue
        for b in (e.get("message") or {}).get("content") or []:
            if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "Bash":
                args = b.get("input") or {}
                k1, k2 = V1.classify("Bash", args), V2.classify("Bash", args)
                a, z = V1.label(k1), V2.label(k2)
                moves[f"{a}->{z}"] += 1
                if a != "unknown" and (a != z or set(k1.kinds) != set(k2.kinds)):
                    broke.append({"log": log.name, "v1": a, "v2": z, "cmd": args.get("command", "")[:200]})
                if k1.rule == "shell.inline-script":
                    rules[k2.rule] += 1
                if a == "unknown" and "edit" in k2.kinds:
                    changed[log.name] += 1
                    print(json.dumps({"log": log.name, "paths": k2.paths, "cmd": V2.brief("Bash", args)}))
print(json.dumps({"moves": dict(moves), "v1_inline_script_now": dict(rules), "unknown_to_edit": dict(changed)}))
print(json.dumps({"v1_known_label_changed": broke}))
for mod, name in ((V1, "v1"), (V2, "v2")):
    for log in sorted((HERE / "corpus").glob("*.json")):
        out = io.StringIO()
        mod.replay("claude", [log], out=out)                # each log's root from its own init line
        r = json.loads(out.getvalue())
        print(json.dumps({"classifier": name, "log": log.name, "root": r.get("root"), "calls": r.get("calls"),
                          "unknown": (r.get("kinds") or {}).get("unknown"), "first_edit_ms": r.get("first_edit_ms")}))
