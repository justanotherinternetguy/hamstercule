"""Agreement of the classifier's exclusive label with the hand labels in audit_labels.json."""
import json, sys
from pathlib import Path
F = Path(sys.argv[1])
lab = json.loads((F / "audit_labels.json").read_text())
sample = [json.loads(x) for x in (F / "audit_sample.jsonl").read_text().splitlines() if x.strip()]
out = {}
for p in ("claude", "codex", "agy"):
    got = [s["classifier_label"] for s in sample if s["program"] == p]
    assert len(got) == 30
    r = {}
    for k in ("codebook", "actual"):
        hand = lab[p][k]
        agree = sum(a == b for a, b in zip(got, hand))
        miss = [f"{p}-{i:02d}: classifier {a}, hand {b}" for i, (a, b) in enumerate(zip(got, hand)) if a != b]
        # a wrong kind: the classifier named a kind (not unknown) that the hand label does not have
        wrong = sum(a != b and a != "unknown" for a, b in zip(got, hand))
        r[k] = {"agree": agree, "n": 30, "rate": agree / 30, "wrong_kind": wrong, "disagreements": miss}
    out[p] = r
    print(f"  {p}: codebook {r['codebook']['agree']}/30 ({100*r['codebook']['rate']:.0f}%), actual "
          f"{r['actual']['agree']}/30 ({100*r['actual']['rate']:.0f}%), classifier named a wrong kind "
          f"{r['actual']['wrong_kind']}/30; disagreements on actual: {r['actual']['disagreements']}")
(F / "audit_result.json").write_text(json.dumps(out, indent=1))
