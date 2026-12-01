"""metrics.baseline() on T080's frozen v2 replay (61 logs) with the board's descriptors, no live runs."""
import json, sys
from pathlib import Path
sys.path.insert(0, ".")
from hamstercule import metrics

F = Path(__file__).resolve().parent / "in"


class WS:
    def p(self, *a):
        return {("measure", "baseline.jsonl"): F / "replay-v2.notrace.jsonl"}.get(a) or F.joinpath(*a)

    def read_jsonl(self, path):
        return [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]

    def read_json(self, path):
        try:
            return json.loads(Path(path).read_text())
        except (OSError, ValueError):
            return None

    def rel(self, path):
        return ".hamstercule/measure/baseline.jsonl"


b = metrics.baseline(WS(), {"runs": [], "by_program": {}})
a = {"baseline": b, "by_program": {}, "runs": []}
print("\n".join(metrics.baseline_lines(a)))
for prog, x in b["programs"].items():
    print(prog, {k: x[k] for k in ("logs", "calls", "elapsed_ms", "first_edit_ms", "skipped_kinds", "units")})
    print("  by_difficulty", json.dumps(x["by_difficulty"]))
print(json.dumps(b["aa"], indent=1))
