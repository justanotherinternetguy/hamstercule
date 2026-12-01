"""T080 step (4), second half: the hand labels in F/audit_labels.json (made from audit_blind.jsonl alone) against
the v1 and v2 labels in F/out/audit_key.json. Writes F/out/audit_result.json and prints the agreement.

A hand label is one of read/search/edit/run/other, or `mixed:k1+k2` for a call that did several kinds; its exclusive
form is `mixed`. A new `edit` is precise when the hand kinds contain edit."""
import json
import sys
from collections import Counter
from pathlib import Path

F = Path(sys.argv[1])
key = json.loads((F / "out" / "audit_key.json").read_text())
hand = json.loads((F / "audit_labels.json").read_text())["labels"]
assert set(hand) == set(key), (set(key) - set(hand), set(hand) - set(key))


def kinds(h):
    return set(h.split(":", 1)[1].split("+")) if h.startswith("mixed:") else {h}


def excl(h):
    return "mixed" if h.startswith("mixed:") else h


out = {"programs": {}, "new_edit": {}}
for p in ("claude", "codex", "agy"):
    ids = [a for a, k in key.items() if k["program"] == p and k["random"]]
    r = {}
    for tag in ("v1", "v2"):
        agree = [a for a in ids if key[a][tag] == excl(hand[a])]
        wrong = [a for a in ids if key[a][tag] not in (excl(hand[a]), "unknown")]
        r[tag] = {"agree": len(agree), "n": len(ids), "wrong_kind": len(wrong),
                  "disagreements": [f"{a}: {tag} {key[a][tag]} [{key[a][tag + '_rule']}], hand {hand[a]}"
                                    for a in ids if a not in agree]}
    out["programs"][p] = r
    print(f"  {p}: v2 agrees {r['v2']['agree']}/{len(ids)} (wrong kind {r['v2']['wrong_kind']}), "
          f"v1 agrees {r['v1']['agree']}/{len(ids)} (wrong kind {r['v1']['wrong_kind']})")
    for d in r["v2"]["disagreements"]:
        print("     v2 miss:", d)

new = [a for a, k in key.items() if k["v2"] == "edit" and k["v1"] != "edit"]
ok = [a for a in new if "edit" in kinds(hand[a])]
out["new_edit"] = {"n": len(new), "edit_in_hand": len(ok), "precision": len(ok) / len(new) if new else None,
                   "false": [f"{a}: v2 edit [{key[a]['v2_rule']}] paths {key[a]['v2_paths']}, hand {hand[a]}"
                             for a in new if a not in ok],
                   "project_edit": sum(key[a]["v2_pe"] for a in new),
                   "by_rule": dict(Counter(key[a]["v2_rule"] for a in new))}
print(f"== new edit labels: {len(ok)}/{len(new)} have edit in the hand label "
      f"(precision {out['new_edit']['precision']}); by rule {out['new_edit']['by_rule']}; "
      f"project edits among them {out['new_edit']['project_edit']}")
for d in out["new_edit"]["false"]:
    print("   false new edit:", d)
(F / "out2" / "audit_result.json").write_text(json.dumps(out, indent=1))
