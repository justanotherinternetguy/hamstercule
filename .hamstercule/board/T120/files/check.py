#!/usr/bin/env python3
"""T120 verification script: checks live window arms, unit/exclusion accounting,
byte-identical determinism, replay run IDs, and extracts structured summaries for report.md.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from hamstercule import board, metrics, stream
from hamstercule.ws import Workspace

WINDOW_T = 1796153477  # T092 first task_open


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def item_num(item: str) -> int:
    m = re.sub(r"\D", "", str(item))
    return int(m) if m else 0


def bit_rule(item: str) -> dict[str, bool]:
    n = item_num(item)
    return {"seed": not (n & 1), "map": not ((n >> 1) & 1)}


def main() -> int:
    here = Path(__file__).resolve().parent
    ws_root = here / "ws"
    out_dir = here / "out"
    saved_dir = here / "saved"

    ws = Workspace(ws_root)
    ev = [e for e in ws.read_jsonl(ws.p("events.jsonl")) if isinstance(e, dict) and isinstance(e.get("event"), str)]
    m0 = json.loads((out_dir / "metrics.0.json").read_text())
    m0_txt = (out_dir / "metrics.0.txt").read_text()

    # Load all descriptors
    descs = {}
    for p in sorted((ws_root / ".hamstercule" / "board").glob("T*.json")):
        try:
            d = json.loads(p.read_text())
            descs[p.stem] = d
        except (OSError, ValueError):
            pass

    # --- 1. Window task_open arms check ---
    first_open: dict[str, dict] = {}
    all_opens: dict[str, list[dict]] = {}
    for idx, e in enumerate(ev):
        if e.get("event") != "task_open" or not e.get("task"):
            continue
        task = str(e["task"])
        if metrics.task_kind(ws, task) != "do":
            continue
        item = task.split(".")[0]
        rec = {"idx": idx, "t": e.get("t"), "task": task, "arms": e.get("arms")}
        all_opens.setdefault(item, []).append(rec)
        if item not in first_open:
            first_open[item] = rec

    runs = m0["agents"]["runs"]
    do_runs = [r for r in runs if r.get("kind") == "do"]
    runs_by_item: dict[str, list[dict]] = {}
    for r in do_runs:
        runs_by_item.setdefault(r["item"], []).append(r)

    window_items = []
    pre_window_reopened = []
    window_failures = []
    unknown_arm_window_runs = []

    for item in sorted(first_open, key=item_num):
        fo = first_open[item]
        t0 = fo.get("t") or 0
        if t0 < WINDOW_T:
            later = [o for o in all_opens[item] if (o.get("t") or 0) >= WINDOW_T]
            if later:
                pre_window_reopened.append({
                    "item": item, "first_open_t": t0, "first_open_arms": fo.get("arms"),
                    "later_opens_in_window": later,
                })
            continue

        want = bit_rule(item)
        arms = fo.get("arms")
        has_arms = isinstance(arms, dict) and all(isinstance(arms.get(a), bool) for a in ("seed", "map"))
        matches = has_arms and arms == want
        item_runs = runs_by_item.get(item, [])
        bad_runs = [
            {"run": r["run"], "task": r["task"], "program": r["program"], "v": r["v"],
             "arms": r.get("arms"), "outcome": r.get("outcome"), "started": r.get("started")}
            for r in item_runs
            if any((r.get("arms") or {}).get(a, "unknown") == "unknown" for a in ("seed", "map"))
        ]
        if not has_arms:
            window_failures.append(f"{item}: first task_open at t={t0} missing bool arms ({arms})")
        elif not matches:
            window_failures.append(f"{item}: arms {arms} != bit rule {want}")
        if bad_runs:
            window_failures.append(f"{item}: {len(bad_runs)} run(s) with unknown arm")
            unknown_arm_window_runs.extend(bad_runs)

        d = descs.get(item) or {}
        window_items.append({
            "item": item, "t": t0, "task": fo["task"], "arms": arms, "expected": want,
            "has_arms": has_arms, "matches_bit_rule": matches,
            "n_runs": len(item_runs), "unknown_arm_runs": len(bad_runs),
            "difficulty": d.get("difficulty") or "unlabelled",
            "loop": d.get("loop"),
            "title": d.get("title"),
        })

    all_unknown_do_runs = [
        {"item": r["item"], "task": r["task"], "program": r["program"], "v": r["v"],
         "arms": r.get("arms"), "outcome": r.get("outcome"), "started": r.get("started"),
         "first_open_t": (first_open.get(r["item"]) or {}).get("t")}
        for r in do_runs
        if any((r.get("arms") or {}).get(a, "unknown") == "unknown" for a in ("seed", "map"))
    ]

    # --- 2. Accounting check per program & version ---
    ab = m0["agents"]["ab"]
    accounting = {}
    accounting_failures = []
    for prog, vs in sorted(ab.items()):
        accounting[prog] = {}
        for v_str, block in sorted(vs.items()):
            v_int = int(v_str[1:]) if v_str.startswith("v") and v_str[1:].isdigit() else None
            pv_runs = [r for r in do_runs if r["program"] == prog and r["v"] == v_int]
            us, excl = metrics.units(runs, prog, v_int)
            n_units = len(block["units"])
            n_excl = sum(block["excluded"].values())
            ok = (n_units + n_excl == len(pv_runs)) and (block["units"] == [r["item"] for r in us])
            if not ok:
                accounting_failures.append(
                    f"{prog} {v_str}: units({n_units}) + excl({n_excl}) != do_runs({len(pv_runs)})"
                )
            # Organize units by cell with metadata
            by_cell: dict[str, list[dict]] = {c: [] for c in metrics.CELLS + ("unknown",)}
            for r in us:
                d = descs.get(r["item"]) or {}
                c = metrics._cell_of(r)
                by_cell[c].append({
                    "item": r["item"],
                    "task": r["task"],
                    "run": r["run"],
                    "difficulty": r["difficulty"],
                    "outcome": r["outcome"],
                    "reason": r.get("reason"),
                    "first_edit_ms": r["first_edit_ms"],
                    "elapsed_ms": r["elapsed_ms"],
                    "calls": r["calls"],
                    "before_edit": r["before_edit"],
                    "arms": r["arms"],
                    "loop": d.get("loop"),
                    "title": d.get("title"),
                })
            # List excluded runs with reason
            unit_run_ids = {r["run"] for r in us}
            seen_items = set()
            excl_detail = []
            for r in pv_runs:
                if not r.get("started"):
                    why = "never started"
                elif any((r.get("arms") or {}).get(a, "unknown") == "unknown" for a in metrics.ARMS):
                    why = "arms unknown"
                elif r.get("attempt", 1) > 1:
                    why = "attempt > 1"
                elif r.get("outcome") == "not_handed_in":
                    why = "not handed in"
                elif r.get("outcome") == "pending":
                    why = "pending"
                elif r["item"] in seen_items:
                    why = "duplicate"
                else:
                    seen_items.add(r["item"])
                    continue
                assert r["run"] not in unit_run_ids
                excl_detail.append({
                    "item": r["item"], "task": r["task"], "run": r["run"], "why": why,
                    "attempt": r.get("attempt"), "calls": r.get("calls"),
                    "outcome": r.get("outcome"), "arms": r.get("arms"),
                })
            accounting[prog][v_str] = {
                "do_runs": len(pv_runs),
                "units_count": n_units,
                "excluded_sum": n_excl,
                "excluded": block["excluded"],
                "ok": ok,
                "units_by_cell": by_cell,
                "excluded_detail": excl_detail,
            }

    # --- 3. Byte-identity and replay determinism ---
    txt_hashes = {s: sha256_file(out_dir / f"metrics.{s}.txt") for s in (0, 1, 2)}
    json_hashes = {s: sha256_file(out_dir / f"metrics.{s}.json") for s in (0, 1, 2)}
    txt_identical = len(set(txt_hashes.values())) == 1
    json_identical = len(set(json_hashes.values())) == 1

    replay_a = out_dir / "replay.a.jsonl"
    replay_b = out_dir / "replay.b.jsonl"
    replay_info = {"ran": replay_a.is_file() and replay_b.is_file()}
    replay_failures = []
    if replay_info["ran"]:
        ha, hb = sha256_file(replay_a), sha256_file(replay_b)
        replay_info["sha256_a"] = ha
        replay_info["sha256_b"] = hb
        replay_info["identical"] = (ha == hb)
        if ha != hb:
            replay_failures.append("replay.a.jsonl and replay.b.jsonl differ")
        rows = [json.loads(line) for line in replay_a.read_text().splitlines() if line.strip()]
        row_checks = []
        for row in rows:
            log_path = saved_dir / row["log"]
            want_run = sha256_file(log_path)[:12]
            ok_run = (row.get("run") == want_run)
            if not ok_run:
                replay_failures.append(f"{row['log']}: run={row.get('run')} != sha256[:12]={want_run}")
            row_checks.append({
                "log": row["log"], "run": row.get("run"), "expected_run": want_run, "ok": ok_run,
                "classifier": row.get("classifier"), "rules_digest": row.get("rules_digest"),
                "calls": row.get("calls"), "first_edit_ms": row.get("first_edit_ms"),
                "root_source": row.get("root_source"),
            })
        replay_info["rows"] = row_checks

    # --- 4. PREREG header check ---
    prereg_header = next((l.strip() for l in m0_txt.splitlines() if "A/B pre-registered:" in l), None)
    prereg_info = {
        "digest": metrics.PREREG_DIGEST,
        "commit": metrics.prereg_commit(),
        "header_line": prereg_header,
        "classifier": stream.CLASSIFIER,
        "rules_digest": stream.RULES_DIGEST,
    }

    # --- 5. Baseline checks ---
    bl = m0["agents"].get("baseline")
    baseline_summary = None
    if bl:
        baseline_summary = {
            "do_logs": bl["do_logs"],
            "lines": bl["lines"],
            "skipped": bl["skipped"],
            "skipped_kinds": bl["skipped_kinds"],
            "programs": {
                p: {
                    "logs": info["logs"],
                    "skipped_kinds": info["skipped_kinds"],
                    "units": info["units"],
                    "n_units": len(info["units"]),
                    "classifier": info["classifier"],
                    "rules_digest": info["rules_digest"],
                    "first_edit_ms": info["first_edit_ms"],
                    "elapsed_ms": info["elapsed_ms"],
                    "before_edit_read": info["before_edit_read"],
                    "calls": info["calls"],
                    "unknown_share": info["unknown_share"],
                }
                for p, info in bl["programs"].items()
            },
            "aa": bl["aa"],
            "before_after": bl["before_after"],
        }

    claude_v2 = accounting.get("claude", {}).get("v2")
    assertions = {
        "metrics_txt_identical": txt_identical,
        "metrics_json_identical": json_identical,
        "replay_identical": replay_info.get("identical"),
        "replay_run_ids_match_sha256": replay_info["ran"] and not replay_failures,
        "window_all_arms_match_bit_rule": len(window_failures) == 0,
        "window_zero_unknown_arm_runs": len(unknown_arm_window_runs) == 0,
        "all_accounting_ok": len(accounting_failures) == 0,
        "claude_v2_accounting_ok": bool(claude_v2 and claude_v2["ok"]),
        "claude_v2_units": claude_v2["units_count"] if claude_v2 else 0,
        "claude_v2_ge_10": bool(claude_v2 and claude_v2["units_count"] >= 10),
        "prereg_header_ok": bool(
            prereg_header
            and metrics.PREREG_DIGEST in prereg_header
            and metrics.prereg_commit() in prereg_header
            and metrics.prereg_commit() != "unknown"
        ),
    }

    # Load board state for unsettled window items
    bst = board.load(ws)
    settled_items = {
        item
        for vs in ab.values()
        for blk in vs.values()
        for item in blk.get("units", [])
    }
    unsettled_window_items = []
    for wi in window_items:
        if wi["item"] not in settled_items:
            st_rec = (bst.get("items") or {}).get(wi["item"]) or {}
            unsettled_window_items.append({
                "item": wi["item"],
                "arms": wi["arms"],
                "difficulty": wi["difficulty"],
                "board_state": st_rec.get("state"),
                "attempt": st_rec.get("attempt"),
                "by": st_rec.get("by"),
                "n_measured_runs": wi["n_runs"],
                "loop": wi["loop"],
            })

    summary = {
        "window_t": WINDOW_T,
        "assertions": assertions,
        "failures": {
            "window": window_failures,
            "accounting": accounting_failures,
            "replay": replay_failures,
        },
        "prereg": prereg_info,
        "determinism": {"txt": txt_hashes, "json": json_hashes},
        "replay": replay_info,
        "window_items_count": len(window_items),
        "window_items": window_items,
        "unsettled_window_items": unsettled_window_items,
        "pre_window_reopened": pre_window_reopened,
        "all_unknown_do_runs": all_unknown_do_runs,
        "accounting": accounting,
        "baseline": baseline_summary,
    }
    (out_dir / "check.json").write_text(json.dumps(summary, indent=2, sort_keys=False) + "\n")
    print(json.dumps({
        "assertions": assertions,
        "failures": summary["failures"],
        "prereg": prereg_info,
        "window_items_count": len(window_items),
        "claude_v2_units": assertions["claude_v2_units"],
        "all_unknown_do_runs": all_unknown_do_runs,
    }, indent=2))
    return 0 if (
        assertions["metrics_txt_identical"]
        and assertions["metrics_json_identical"]
        and assertions["window_all_arms_match_bit_rule"]
        and assertions["window_zero_unknown_arm_runs"]
        and assertions["all_accounting_ok"]
        and (not replay_info["ran"] or assertions["replay_run_ids_match_sha256"])
    ) else 1


if __name__ == "__main__":
    sys.exit(main())
