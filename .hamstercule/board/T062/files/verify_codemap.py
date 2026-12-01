#!/usr/bin/env python3
"""Cluster verification suite for Loop 1 track `codemap` (T062).

Measures every criterion in `.hamstercule/board/T054/blueprint.json` against the
landed `hamstercule/codemap.py` and `hamstercule/instructions.py` implementation:
  1. Budget enforcement across b in (3000, 5000, 6000, 8000)
  2. Exact 1-based AST line accuracy for all emitted symbols & INFO.md H2 TOC (0 fenced headings)
  3. Package coverage, symbol density, stop-set share, and top-10 ranking of cli.py / httpd.py
  4. Historical T001-T049 (and all Tnnn) edited production .py coverage
  5. 10-run latency benchmark (median, P95, max ms)
  6. Worktree/commit isolation (instructions.write, unchanged, keep_out, heavy ledger, tiny repo)
  7. Live post-codemap task telemetry inspection from events.jsonl + team.json
"""
from __future__ import annotations

import ast
import json
import os
import platform
import re
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hamstercule import codemap, instructions  # noqa: E402

FILES_DIR = Path(__file__).resolve().parent
INPUTS_DIR = FILES_DIR / "_inputs"
BUDGETS = (3000, 5000, 6000, 8000)
CODEMAP_COMMIT = "49a0e4e4cd4a16cfeb5d8774a236d3f5c018f466"


def git(wt: Path, *args: str, env: dict | None = None) -> str:
    full_env = {**os.environ, **(env or {})}
    p = subprocess.run(["git", *args], cwd=wt, capture_output=True, text=True, env=full_env, check=True)
    return p.stdout


def percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (p / 100.0) * (len(sorted_vals) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = pos - lo
    return sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo])


def parse_rendered_map(text: str) -> dict:
    """Parse modules, symbols, tests, and doc TOC sections from codemap.build() output."""
    lines = text.splitlines()
    modules = []  # [(path, line_count, doc, [(label, lineno)])]
    tests = []
    doc_tocs = {}  # {doc_name: [(heading, lineno)]}
    section = "modules"
    current_doc = None
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("### Tests (`tests/`)"):
            section = "tests"
            if i + 1 < len(lines):
                tests = re.findall(r"`([^`]+)`", lines[i + 1])
                i += 2
                continue
        m_doc = re.match(r"^### `([^`]+)` sections$", line)
        if m_doc:
            section = "doc"
            current_doc = m_doc.group(1)
            if i + 1 < len(lines):
                entries = []
                for part in lines[i + 1].split("; "):
                    m_ent = re.match(r"^(.*) \(:(\d+)\)$", part)
                    if m_ent:
                        entries.append((m_ent.group(1), int(m_ent.group(2))))
                    elif part.strip():
                        entries.append((part, -1))
                doc_tocs[current_doc] = entries
                i += 2
                continue
        if section == "modules":
            m_mod = re.match(r"^- `([^`]+)` \((\d+)L\)(?: — (.*))?$", line)
            if m_mod:
                syms = []
                if i + 1 < len(lines) and lines[i + 1].startswith("  ") and not lines[i + 1].startswith("  - "):
                    for tok in lines[i + 1].strip().split(", "):
                        m_sym = re.match(r"^(.+):(\d+)$", tok)
                        if m_sym:
                            syms.append((m_sym.group(1), int(m_sym.group(2))))
                        else:
                            syms.append((tok, -1))
                    i += 1
                modules.append((m_mod.group(1), int(m_mod.group(2)), m_mod.group(3) or "", syms))
        i += 1
    return {"modules": modules, "tests": tests, "doc_tocs": doc_tocs}


def verify_symbols_against_ast(repo_root: Path, parsed: dict) -> dict:
    """Verify every emitted module line count and symbol:line against ast.parse."""
    total_syms = 0
    exact_syms = 0
    mismatches = []
    line_count_mismatches = []

    for mod_path, emitted_lines, _doc, syms in parsed["modules"]:
        full = repo_root / mod_path
        if not full.is_file():
            mismatches.append({"file": mod_path, "error": "missing_file"})
            continue
        src = full.read_text(encoding="utf-8")
        actual_lines = src.count("\n") + (1 if src and not src.endswith("\n") else 0)
        if actual_lines != emitted_lines:
            line_count_mismatches.append({"file": mod_path, "emitted": emitted_lines, "actual": actual_lines})
        tree = ast.parse(src, filename=mod_path)
        valid_defs: dict[str, set[int]] = defaultdict(set)
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                valid_defs[node.name].add(node.lineno)
            elif isinstance(node, ast.ClassDef):
                valid_defs[f"class {node.name}"].add(node.lineno)
                if not node.name.startswith("_"):
                    for item in node.body:
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and not item.name.startswith("_"):
                            valid_defs[f"{node.name}.{item.name}"].add(item.lineno)
        for label, lineno in syms:
            total_syms += 1
            if lineno in valid_defs.get(label, set()):
                exact_syms += 1
            else:
                mismatches.append({
                    "file": mod_path,
                    "label": label,
                    "emitted_line": lineno,
                    "actual_lines": sorted(valid_defs.get(label, set())),
                })
    return {
        "total_symbols": total_syms,
        "exact_symbols": exact_syms,
        "accuracy_pct": round(100.0 * exact_syms / total_syms, 4) if total_syms else 0.0,
        "mismatches": mismatches,
        "line_count_mismatches": line_count_mismatches,
    }


def verify_info_md_toc(repo_root: Path, parsed: dict) -> dict:
    """Verify every emitted INFO.md H2 heading against INFO.md and assert 0 fenced headings."""
    info_path = repo_root / "INFO.md"
    lines = info_path.read_text(encoding="utf-8").splitlines()
    fenced_lines = set()
    real_h2 = {}
    fence = None
    for idx, line in enumerate(lines, 1):
        s = line.lstrip()
        m = re.match(r"(`{3,}|~{3,})", s)
        if m:
            mark = m.group(1)
            if fence is None:
                fence = mark
            elif mark[0] == fence[0] and len(mark) >= len(fence) and not s[len(mark):].strip():
                fence = None
            continue
        if fence is not None:
            fenced_lines.add(idx)
        elif line.startswith("## "):
            raw = line[3:].strip().rstrip("#").strip()
            real_h2[idx] = codemap._sanitize_line(raw, codemap.DOC_LIMIT)

    emitted = parsed["doc_tocs"].get("INFO.md", [])
    exact = 0
    fenced_hits = 0
    mismatches = []
    for title, lineno in emitted:
        if lineno in fenced_lines:
            fenced_hits += 1
            mismatches.append({"title": title, "line": lineno, "error": "inside_fenced_code_block"})
        elif real_h2.get(lineno) == title:
            exact += 1
        else:
            mismatches.append({
                "title": title,
                "line": lineno,
                "expected_at_line": real_h2.get(lineno),
            })
    return {
        "emitted_headings": len(emitted),
        "actual_non_fenced_h2": len(real_h2),
        "exact_headings": exact,
        "accuracy_pct": round(100.0 * exact / len(emitted), 4) if emitted else 0.0,
        "fenced_code_headings": fenced_hits,
        "mismatches": mismatches,
    }


def analyze_historical_coverage(repo_root: Path, emitted_mods: set[str]) -> dict:
    """Parse Tnnn: commits from git log -n 200 and measure coverage of T001-T049 (and all Tnnn)."""
    out = git(repo_root, "log", "-n", "200", "--pretty=format:COMMIT %s", "--name-only")
    t01_49_files = set()
    t01_49_commits = 0
    all_t_files = set()
    all_t_commits = 0
    t01_49_edits = Counter()

    cur_num = None
    for line in out.splitlines():
        if line.startswith("COMMIT "):
            m = re.match(r"^COMMIT T(\d+):", line)
            cur_num = int(m.group(1)) if m else None
            if cur_num is not None:
                all_t_commits += 1
                if 1 <= cur_num <= 49:
                    t01_49_commits += 1
            continue
        f = line.strip()
        if not f or cur_num is None:
            continue
        if f.endswith(".py") and not (codemap.NON_PROD & set(f.split("/")[:-1])):
            all_t_files.add(f)
            if 1 <= cur_num <= 49:
                t01_49_files.add(f)
                t01_49_edits[f] += 1

    existing_49 = {f for f in t01_49_files if (repo_root / f).is_file()}
    deleted_49 = sorted(t01_49_files - existing_49)
    covered_49 = sorted(existing_49 & emitted_mods)
    missing_49 = sorted(existing_49 - emitted_mods)

    existing_all = {f for f in all_t_files if (repo_root / f).is_file()}
    covered_all = sorted(existing_all & emitted_mods)
    missing_all = sorted(existing_all - emitted_mods)

    return {
        "t001_t049_commits": t01_49_commits,
        "t001_t049_prod_py_total": len(t01_49_files),
        "t001_t049_prod_py_existing": len(existing_49),
        "t001_t049_prod_py_deleted": deleted_49,
        "t001_t049_covered": len(covered_49),
        "t001_t049_missing": missing_49,
        "t001_t049_coverage_pct": round(100.0 * len(covered_49) / len(existing_49), 4) if existing_49 else 0.0,
        "all_tnnn_commits": all_t_commits,
        "all_tnnn_prod_py_existing": len(existing_all),
        "all_tnnn_covered": len(covered_all),
        "all_tnnn_missing": missing_all,
        "all_tnnn_coverage_pct": round(100.0 * len(covered_all) / len(existing_all), 4) if existing_all else 0.0,
        "top_edited_t001_t049": t01_49_edits.most_common(15),
    }


def run_isolation_checks(repo_root: Path) -> dict:
    """Step 6: Verify instructions.write, unchanged, keep_out, heavy ledger, and tiny repo."""
    import unittest.mock

    class MockWS:
        protected = staticmethod(lambda rel: False)

        def __init__(self, led=()):
            self._led = list(led)

        def ledger(self):
            return self._led

        def rel(self, p):
            return str(p)

    checks = {}
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        wt = tmp / "clone"
        git(tmp, "clone", "--quiet", str(repo_root), str(wt))
        base = git(wt, "rev-parse", "HEAD").strip()

        with unittest.mock.patch.object(instructions.library, "entries", return_value=[]), \
                unittest.mock.patch.object(instructions.skills, "approved", return_value=[]):
            empty_ws = MockWS()

            # 1-arg compatibility
            one_arg = instructions.section(empty_ws)
            checks["one_arg_empty_returns_empty"] = (one_arg == "")

            # Empty trust state with wt
            sec_empty = instructions.section(empty_ws, wt=wt)
            checks["empty_trust_section_len"] = len(sec_empty)
            checks["empty_trust_within_12k"] = (0 < len(sec_empty) <= instructions.BUDGET)
            checks["empty_trust_has_codemap"] = (codemap.HEADER in sec_empty)

            written = sorted(instructions.write(wt, empty_ws))
            checks["written_files"] = written
            checks["wrote_all_three"] = (written == ["AGENTS.md", "CLAUDE.md", "GEMINI.md"])
            checks["agents_has_header"] = (codemap.HEADER in (wt / "AGENTS.md").read_text(encoding="utf-8"))
            checks["claude_has_import"] = ("@AGENTS.md" in (wt / "CLAUDE.md").read_text(encoding="utf-8"))
            checks["gemini_has_import"] = ("@./AGENTS.md" in (wt / "GEMINI.md").read_text(encoding="utf-8"))

            unch = instructions.unchanged(wt, base)
            checks["unchanged_matches_all_three"] = (unch == {"AGENTS.md", "CLAUDE.md", "GEMINI.md"})

            idx = wt / ".git" / "ham-verify-index"
            idx_env = {"GIT_INDEX_FILE": str(idx)}
            git(wt, "read-tree", "HEAD", env=idx_env)
            git(wt, "add", "-A", env=idx_env)
            staged_before = set(git(wt, "ls-files", env=idx_env).split())
            instructions.keep_out(wt, base, idx_env)
            staged_after = set(git(wt, "ls-files", env=idx_env).split())
            checks["staged_before_had_files"] = bool(staged_before & set(instructions.FILES))
            checks["keep_out_stripped_all_three"] = not bool(staged_after & set(instructions.FILES))

            # Heavy ledger (still leaves headroom for shrunken codemap)
            med_led = [{"id": f"E{i:03d}", "kind": "fact", "statement": "x" * 240} for i in range(25)]
            sec_med = instructions.section(MockWS(med_led), wt=wt)
            checks["heavy_ledger_partial_len"] = len(sec_med)
            checks["heavy_ledger_partial_within_12k"] = (len(sec_med) <= instructions.BUDGET)
            checks["heavy_ledger_preserves_trusted_before_map"] = (
                "E000" in sec_med
                and "E024" in sec_med
                and codemap.HEADER in sec_med
                and sec_med.index("E024") < sec_med.index(codemap.HEADER)
            )

            # Overflow ledger (exhausts 12,000 budget, codemap must drop)
            full_led = [{"id": f"E{i:03d}", "kind": "fact", "statement": "y" * 300} for i in range(120)]
            sec_full = instructions.section(MockWS(full_led), wt=wt)
            checks["full_ledger_len"] = len(sec_full)
            checks["full_ledger_within_12k"] = (len(sec_full) <= instructions.BUDGET)
            checks["full_ledger_drops_codemap_keeps_trusted"] = (
                "E000" in sec_full and codemap.HEADER not in sec_full
            )

            # Tiny 2-file repo
            tiny = tmp / "tiny"
            tiny.mkdir()
            git(tiny, "init", "-q")
            git(tiny, "config", "user.email", "t@t")
            git(tiny, "config", "user.name", "t")
            (tiny / "a.py").write_text("def alpha():\n    return 1\n")
            (tiny / "b.py").write_text("def beta():\n    return 2\n")
            git(tiny, "add", "-A")
            git(tiny, "commit", "-qm", "init")
            tiny_map = codemap.build(tiny)
            tiny_written = instructions.write(tiny, empty_ws)
            checks["tiny_repo_map_empty"] = (tiny_map == "")
            checks["tiny_repo_writes_nothing"] = (
                tiny_written == []
                and not any((tiny / f).exists() for f in instructions.FILES)
            )

    all_bool_ok = all(v for v in checks.values() if isinstance(v, bool))
    checks["all_passed"] = all_bool_ok
    return checks


def inspect_telemetry(repo_root: Path) -> dict:
    """Step 7: Inspect events.jsonl and team.json for post-codemap tasks and pre-codemap baseline."""
    ev_path = INPUTS_DIR / "events.jsonl"
    if not ev_path.is_file():
        ev_path = ROOT / ".hamstercule" / "events.jsonl"
    team_path = INPUTS_DIR / "team.json"
    if not team_path.is_file():
        team_path = ROOT / ".hamstercule" / "team.json"

    if not ev_path.is_file():
        return {"events_found": False, "live_post_codemap_tasks": 0}

    team_members = {}
    if team_path.is_file():
        try:
            team_members = (json.loads(team_path.read_text(encoding="utf-8")) or {}).get("members", {})
        except (OSError, ValueError):
            pass

    def agent_of(node: str) -> str:
        if node in team_members and team_members[node].get("agent"):
            return str(team_members[node]["agent"])
        low = (node or "").lower()
        for prog in ("claude", "codex", "agy"):
            if prog in low:
                return prog
        return "other"

    events = []
    for line in ev_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except ValueError:
            continue

    codemap_t = None
    for e in events:
        if e.get("event") == "task_completed" and (
            e.get("task") == "T061" or str(e.get("commit", "")).startswith(CODEMAP_COMMIT[:12])
        ):
            codemap_t = e.get("t")
            break

    # Pre/post completed tasks & rework per agent program
    post_completed = []
    pre_completed = []
    pre_sent_back = Counter()
    post_sent_back = Counter()
    pre_comp_by_agent = Counter()
    post_comp_by_agent = Counter()

    # Track per-lease read calls before first edit and time-to-first-edit
    lease_start: dict[tuple[str, str], int] = {}
    first_edit: dict[tuple[str, str], dict] = {}
    reads_before_edit: dict[tuple[str, str], int] = Counter()

    def is_edit_call(tool_str: str) -> bool:
        s = str(tool_str).lower()
        return any(k in s for k in ("edit_file", "write_file", "edit:", "write:", "apply_patch", "replace_file"))

    def is_read_call(tool_str: str) -> bool:
        s = str(tool_str).lower()
        return any(k in s for k in ("read_file", "read:", "grep", "find_by_name", "glob", "bash: cat", "bash: sed", "bash: grep"))

    for e in events:
        ev = e.get("event")
        t = e.get("t")
        is_post = codemap_t is not None and t is not None and t > codemap_t

        if ev == "leased":
            key = (str(e.get("task", "")), str(e.get("node", "")))
            lease_start[key] = t
        elif ev == "agent_activity":
            key = (str(e.get("task", "")), str(e.get("node", "")))
            if key not in first_edit:
                recent = e.get("recent") or []
                files_touched = e.get("files") or []
                saw_edit = bool(files_touched) or any(is_edit_call(r) for r in recent)
                if saw_edit:
                    t0 = lease_start.get(key)
                    first_edit[key] = {
                        "agent": agent_of(key[1]),
                        "is_post": is_post,
                        "ttfe_sec": (t - t0) if (t is not None and t0 is not None and t >= t0) else None,
                        "reads_before_edit": reads_before_edit[key] + sum(1 for r in recent if is_read_call(r)),
                    }
                else:
                    reads_before_edit[key] += sum(1 for r in recent if is_read_call(r))
        elif ev == "task_completed":
            by = str(e.get("by", ""))
            prog = agent_of(by)
            if is_post:
                post_completed.append({"task": e.get("task"), "by": by, "agent": prog, "commit": e.get("commit")})
                post_comp_by_agent[prog] += 1
            else:
                pre_completed.append({"task": e.get("task"), "by": by, "agent": prog})
                pre_comp_by_agent[prog] += 1
        elif ev == "task_sent_back":
            by = str(e.get("by", e.get("node", "")))
            prog = agent_of(by)
            if is_post:
                post_sent_back[prog] += 1
            else:
                pre_sent_back[prog] += 1

    # Summarize pre-codemap baseline per agent program
    baseline_by_agent = {}
    for prog in ("claude", "codex", "agy"):
        comp = pre_comp_by_agent[prog]
        back = pre_sent_back[prog]
        ttfe_vals = [v["ttfe_sec"] for v in first_edit.values() if v["agent"] == prog and not v["is_post"] and v["ttfe_sec"] is not None]
        read_vals = [v["reads_before_edit"] for v in first_edit.values() if v["agent"] == prog and not v["is_post"]]
        baseline_by_agent[prog] = {
            "completed": comp,
            "sent_back": back,
            "rework_rate": round(back / (comp + back), 4) if (comp + back) else None,
            "leases_with_observed_edit": len(read_vals),
            "median_ttfe_sec": round(statistics.median(ttfe_vals), 1) if ttfe_vals else None,
            "median_observed_reads_before_edit": round(statistics.median(read_vals), 1) if read_vals else None,
        }

    return {
        "events_found": True,
        "total_events": len(events),
        "codemap_landed_t": codemap_t,
        "live_post_codemap_tasks": len(post_completed),
        "post_codemap_completed": post_completed,
        "pre_codemap_completed_total": len(pre_completed),
        "pre_codemap_baseline_by_agent": baseline_by_agent,
    }


def main() -> int:
    host = socket.gethostname()
    py_ver = platform.python_version()

    # Obtain a full git checkout of HEAD so _git_churn, git ls-files, git log, and git clone work accurately
    tmp_clone_dir = None
    repo_root = ROOT
    used_bundle = False
    if not (ROOT / ".git").exists():
        bundle = INPUTS_DIR / "repo.bundle"
        if bundle.is_file():
            tmp_clone_dir = tempfile.TemporaryDirectory()
            repo_root = Path(tmp_clone_dir.name) / "repo"
            subprocess.run(["git", "clone", "--quiet", str(bundle), str(repo_root)], check=True)
            used_bundle = True

    try:
        head_sha = git(repo_root, "rev-parse", "HEAD").strip() if (repo_root / ".git").exists() else "no-git"

        # (1) Budget sweep
        budget_sweep = {}
        map_6000 = ""
        for b in BUDGETS:
            out = codemap.build(repo_root, b)
            budget_sweep[str(b)] = {
                "chars": len(out),
                "lines": len(out.splitlines()),
                "within_budget": len(out) <= b and len(out) > 0,
            }
            if b == 6000:
                map_6000 = out

        (FILES_DIR / "codemap_6000.md").write_text(map_6000, encoding="utf-8")

        # Also check no-git fallback on ROOT if we ran with a bundle
        no_git_fallback = None
        if used_bundle:
            ng_out = codemap.build(ROOT, 6000)
            ng_parsed = parse_rendered_map(ng_out)
            ng_mods = [m[0] for m in ng_parsed["modules"]]
            no_git_fallback = {
                "chars": len(ng_out),
                "lines": len(ng_out.splitlines()),
                "cli_rank": (ng_mods.index("hamstercule/cli.py") + 1) if "hamstercule/cli.py" in ng_mods else None,
                "httpd_rank": (ng_mods.index("hamstercule/httpd.py") + 1) if "hamstercule/httpd.py" in ng_mods else None,
            }

        # (2) Factual accuracy at b=6000
        parsed_6000 = parse_rendered_map(map_6000)
        ast_check = verify_symbols_against_ast(repo_root, parsed_6000)
        info_check = verify_info_md_toc(repo_root, parsed_6000)
        has_marker_leak = bool(re.search(r"<!--\s*hamstercule", map_6000, re.I))

        # (3) Coverage, symbol density, stop-set share, and top-10 ranking
        emitted_mod_list = [m[0] for m in parsed_6000["modules"]]
        emitted_mod_set = set(emitted_mod_list)
        pkg_modules = sorted(p.relative_to(repo_root).as_posix() for p in (repo_root / "hamstercule").glob("*.py"))
        pkg_covered = sorted(set(pkg_modules) & emitted_mod_set)
        pkg_missing = sorted(set(pkg_modules) - emitted_mod_set)

        distinct_mods_with_syms = sum(1 for m in parsed_6000["modules"] if m[3])
        all_emitted_syms = [
            (m[0], label, ln) for m in parsed_6000["modules"] for label, ln in m[3]
        ]
        stop_hits = []
        for mod, label, ln in all_emitted_syms:
            bare = label.split(".")[-1] if "." in label else label.removeprefix("class ")
            if bare in codemap.STOP:
                stop_hits.append({"file": mod, "label": label, "line": ln, "bare": bare})
        stop_share_pct = round(100.0 * len(stop_hits) / len(all_emitted_syms), 4) if all_emitted_syms else 0.0

        cli_rank = (emitted_mod_list.index("hamstercule/cli.py") + 1) if "hamstercule/cli.py" in emitted_mod_list else None
        httpd_rank = (emitted_mod_list.index("hamstercule/httpd.py") + 1) if "hamstercule/httpd.py" in emitted_mod_list else None

        # (4) Historical task coverage
        hist = analyze_historical_coverage(repo_root, emitted_mod_set)

        # (5) Latency benchmark: 10 calls to codemap.build(repo_root, 6000)
        timings_ms = []
        for _ in range(10):
            t0 = time.perf_counter()
            _ = codemap.build(repo_root, 6000)
            timings_ms.append(round((time.perf_counter() - t0) * 1000.0, 2))
        sorted_t = sorted(timings_ms)
        median_ms = round(statistics.median(sorted_t), 2)
        p95_interp_ms = round(percentile(sorted_t, 95), 2)
        max_ms = sorted_t[-1]

        # (6) Isolation & instructions.py integration
        iso = run_isolation_checks(repo_root)

        # (7) Live post-codemap task telemetry
        telem = inspect_telemetry(repo_root)

        # Evaluate every blueprint success criterion
        criteria = {
            "budgets_all_within_limit": all(v["within_budget"] for v in budget_sweep.values()),
            "b6000_chars_le_6000": budget_sweep["6000"]["chars"] <= 6000,
            "b6000_lines_le_90": budget_sweep["6000"]["lines"] <= 90,
            "pkg_coverage_100pct": len(pkg_missing) == 0 and len(pkg_modules) > 0,
            "symbols_ge_80": ast_check["total_symbols"] >= 80,
            "distinct_modules_with_symbols_ge_25": distinct_mods_with_syms >= 25,
            "symbol_line_accuracy_100pct": ast_check["total_symbols"] > 0 and ast_check["exact_symbols"] == ast_check["total_symbols"],
            "info_md_accuracy_100pct_zero_fenced": (
                info_check["emitted_headings"] > 0
                and info_check["exact_headings"] == info_check["emitted_headings"]
                and info_check["fenced_code_headings"] == 0
            ),
            "historical_t001_t049_coverage_100pct": hist["t001_t049_prod_py_existing"] > 0 and len(hist["t001_t049_missing"]) == 0,
            "cli_in_top_10": cli_rank is not None and cli_rank <= 10,
            "httpd_in_top_10": httpd_rank is not None and httpd_rank <= 10,
            "stop_set_share_le_5pct": stop_share_pct <= 5.0,
            "latency_median_le_500ms": median_ms <= 500.0,
            "latency_p95_le_750ms": p95_interp_ms <= 750.0,
            "isolation_all_passed": iso["all_passed"],
            "zero_marker_leaks": not has_marker_leak,
        }
        passed = all(criteria.values())

        results = {
            "metrics": {
                "chars_3000": budget_sweep["3000"]["chars"],
                "lines_3000": budget_sweep["3000"]["lines"],
                "chars_5000": budget_sweep["5000"]["chars"],
                "lines_5000": budget_sweep["5000"]["lines"],
                "chars_6000": budget_sweep["6000"]["chars"],
                "lines_6000": budget_sweep["6000"]["lines"],
                "chars_8000": budget_sweep["8000"]["chars"],
                "lines_8000": budget_sweep["8000"]["lines"],
                "pkg_modules_total": len(pkg_modules),
                "pkg_modules_covered": len(pkg_covered),
                "pkg_coverage_pct": round(100.0 * len(pkg_covered) / len(pkg_modules), 2) if pkg_modules else 0.0,
                "total_symbols_6000": ast_check["total_symbols"],
                "distinct_modules_with_symbols_6000": distinct_mods_with_syms,
                "symbol_line_accuracy_pct": ast_check["accuracy_pct"],
                "info_md_headings_emitted": info_check["emitted_headings"],
                "info_md_accuracy_pct": info_check["accuracy_pct"],
                "info_md_fenced_headings": info_check["fenced_code_headings"],
                "stop_set_symbols": len(stop_hits),
                "stop_set_share_pct": stop_share_pct,
                "cli_rank": cli_rank if cli_rank is not None else -1,
                "httpd_rank": httpd_rank if httpd_rank is not None else -1,
                "t001_t049_prod_py_coverage_pct": hist["t001_t049_coverage_pct"],
                "all_tnnn_prod_py_coverage_pct": hist["all_tnnn_coverage_pct"],
                "latency_median_ms": median_ms,
                "latency_p95_ms": p95_interp_ms,
                "latency_max_ms": max_ms,
                "empty_trust_section_chars": iso["empty_trust_section_len"],
                "heavy_ledger_section_chars": iso["heavy_ledger_partial_len"],
                "full_ledger_section_chars": iso["full_ledger_len"],
                "live_post_codemap_tasks": telem.get("live_post_codemap_tasks", 0),
            },
            "passed": passed,
            "environment": {
                "host": host,
                "python": py_ver,
                "commit": head_sha,
                "used_git_bundle": used_bundle,
            },
            "criteria": criteria,
            "details": {
                "budget_sweep": budget_sweep,
                "ast_check": ast_check,
                "info_check": info_check,
                "top_15_modules": emitted_mod_list[:15],
                "pkg_missing": pkg_missing,
                "stop_hits": stop_hits,
                "historical_coverage": hist,
                "latency_runs_ms": timings_ms,
                "isolation": iso,
                "telemetry": telem,
                "no_git_fallback": no_git_fallback,
            },
        }

        out_path = FILES_DIR / "results.json"
        out_path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

        # Human-readable summary
        print(f"=== verify_codemap.py on {host} (Python {py_ver}, commit {head_sha[:12]}, bundle={used_bundle}) ===")
        print("\n[1] Budget sweep:")
        for b, v in budget_sweep.items():
            print(f"  b={b}: {v['chars']} chars, {v['lines']} lines, within={v['within_budget']}")
        print("\n[2] Factual accuracy (b=6000):")
        print(f"  Symbols: {ast_check['exact_symbols']}/{ast_check['total_symbols']} exact ({ast_check['accuracy_pct']}%), "
              f"line_count_mismatches={len(ast_check['line_count_mismatches'])}, mismatches={len(ast_check['mismatches'])}")
        print(f"  INFO.md H2 TOC: {info_check['exact_headings']}/{info_check['emitted_headings']} exact "
              f"({info_check['accuracy_pct']}%, actual_non_fenced={info_check['actual_non_fenced_h2']}), "
              f"fenced_headings={info_check['fenced_code_headings']}")
        print("\n[3] Coverage, density, stop-set, top-10 ranking (b=6000):")
        print(f"  hamstercule/*.py coverage: {len(pkg_covered)}/{len(pkg_modules)} ({results['metrics']['pkg_coverage_pct']}%) missing={pkg_missing}")
        print(f"  Symbols: {ast_check['total_symbols']} across {distinct_mods_with_syms} modules")
        print(f"  Stop-set symbols: {len(stop_hits)}/{len(all_emitted_syms)} ({stop_share_pct}%): {[s['label'] for s in stop_hits]}")
        print(f"  Ranks: cli.py=#{cli_rank}, httpd.py=#{httpd_rank}")
        print(f"  Top 15 modules: {emitted_mod_list[:15]}")
        if no_git_fallback:
            print(f"  (No-.git fallback on cluster root: chars={no_git_fallback['chars']}, lines={no_git_fallback['lines']}, "
                  f"cli=#{no_git_fallback['cli_rank']}, httpd=#{no_git_fallback['httpd_rank']})")
        print("\n[4] Historical task coverage:")
        print(f"  T001-T049 ({hist['t001_t049_commits']} commits): {hist['t001_t049_covered']}/{hist['t001_t049_prod_py_existing']} "
              f"existing prod .py files covered ({hist['t001_t049_coverage_pct']}%), missing={hist['t001_t049_missing']}, deleted={hist['t001_t049_prod_py_deleted']}")
        print(f"  All Tnnn ({hist['all_tnnn_commits']} commits): {hist['all_tnnn_covered']}/{hist['all_tnnn_prod_py_existing']} "
              f"({hist['all_tnnn_coverage_pct']}%), missing={hist['all_tnnn_missing']}")
        print("\n[5] Latency (10 calls, b=6000):")
        print(f"  median={median_ms} ms, P95={p95_interp_ms} ms, max={max_ms} ms; runs={timings_ms}")
        print("\n[6] Worktree/commit isolation & instructions.py:")
        for k, v in iso.items():
            print(f"  {k}: {v}")
        print("\n[7] Telemetry (events.jsonl):")
        print(f"  live_post_codemap_tasks={telem.get('live_post_codemap_tasks', 0)}, pre_codemap_completed={telem.get('pre_codemap_completed_total')}")
        for prog, stats in (telem.get("pre_codemap_baseline_by_agent") or {}).items():
            print(f"  baseline {prog}: {stats}")
        print("\n=== Criteria ===")
        for k, v in criteria.items():
            print(f"  {'PASS' if v else 'FAIL'} {k}")
        print(f"\nOVERALL verify_codemap passed={passed}")
        return 0 if passed else 1
    finally:
        if tmp_clone_dir is not None:
            tmp_clone_dir.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
