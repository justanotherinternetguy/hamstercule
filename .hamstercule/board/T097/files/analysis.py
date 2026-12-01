"""T097 (loop 3 live-ab research): evidence for the report. Run from the worktree root on the cluster:
    python3 .hamstercule/board/T097/files/analysis.py .hamstercule/board/T097/files > F/out/analysis.txt
Inputs under F/in: ws/ (copy of the live run's events.jsonl, config, board descriptors and state at T097's lease),
replay-v2.notrace.jsonl (T080's frozen v2 replay without traces), and F/landed_diff.txt (git diff --shortstat of
main_at..landed per landed item, made on the laptop: id files insertions deletions attempt state).
Parts: (1) K077 on the real event log; (2) the frozen baseline split by task kind; (3) how first edit, elapsed and
calls track task size; (4) power of three tests at n = 12, 16, 24 by simulation; (5) metrics text as it is now.
Everything is seeded: a second run prints the same bytes."""
import copy, json, math, os, random, statistics, sys
from pathlib import Path

F = Path(sys.argv[1])
sys.path.insert(0, os.getcwd())      # the worktree copy, not an installed hamstercule
os.environ.pop("HAM_ROOT", None)
from hamstercule import metrics, board
from hamstercule.ws import Workspace

ws = Workspace(F / "in" / "ws")
ev = [e for e in ws.read_jsonl(ws.p("events.jsonl")) if isinstance(e, dict) and isinstance(e.get("event"), str)]
DIFF = {"easy": 0, "medium": 1, "hard": 2}


def desc(item):
    return board.descriptor(ws, item) or {}


print("== (1) K077: arms of a do run on the real event log")
opens = [(i, e) for i, e in enumerate(ev) if e["event"] in ("task_open", "leased") and str(e.get("task")).startswith(("T092", "T093", "T095"))]
for i, e in opens:
    print(f"   line {i}: {e['event']} {e['task']} arms={e.get('arms')}")
# a finished run of T092.do after its lease (T092 is still running at staging time): the shape node.py sends
fake = {"t": 1796156000, "event": "agent_measure", "task": "T092.do", "node": "claude-laptop-3dcff640", "v": 2,
        "run": "000000000092", "seq": 9, "program": "claude", "elapsed_ms": 900000, "ended": True, "status": "success",
        "calls": 40, "child": 0, "failed": 0, "kinds": {"read": 10, "search": 8, "edit": 4, "run": 2, "other": 0,
        "unknown": 0, "mixed": 16}, "contains": {"read": 20, "search": 18, "edit": 6, "run": 4},
        "first_edit_attempt_ms": 200000, "first_edit_ms": 200500, "before_edit": {"calls": 15, "read": 8, "search": 6, "run": 0}}
tail = [fake, {"t": 1796156001, "event": "submitted", "task": "T092.do", "node": "claude-laptop-3dcff640"},
        {"t": 1796156060, "event": "task_completed", "task": "T092"},
        {"t": 1796156060, "event": "seed_scored", "task": "T092", "off": False}]
now = metrics.agents(ws, ev + tail)
r = [x for x in now["runs"] if x["task"] == "T092.do"][0]
print(f"   landed code (metrics.py:88-89 adds arms-less `leased`): T092.do arms = {r['arms']}  (task_open said seed on, map on)")
fixed_ev = [e for e in ev + tail if not (e["event"] == "leased" and not isinstance(e.get("arms"), dict))]
r2 = [x for x in metrics.agents(ws, fixed_ev)["runs"] if x["task"] == "T092.do"][0]
print(f"   with arms-less `leased` ignored: T092.do arms = {r2['arms']}")
print(f"   T084.do (opened before f42b17f, no arms): {[x['arms'] for x in now['runs'] if x['task'] == 'T084.do']}")
print("   all measured runs today (task, program, kind, ended, status, calls, first_edit_ms, outcome):")
for x in metrics.agents(ws, ev)["runs"]:
    print(f"     {x['task']} {x['program']} {x['kind']} ended={x['ended']} calls={x['calls']} fe={x['first_edit_ms']} "
          f"el={x['elapsed_ms']} {x['outcome']}")
raw = {e["run"]: e.get("status") for e in ev if e["event"] == "agent_measure"}
print(f"   agent_measure status by run: {raw}")

print("\n== (2) frozen v2 replay (T080), Claude, split by the descriptor's kind")
rows = [json.loads(l) for l in (F / "in" / "replay-v2.notrace.jsonl").read_text().splitlines() if l.strip()]
size = {}
for line in (F / "landed_diff.txt").read_text().splitlines():
    tid, files, ins, dele, att, st = line.split()
    size[tid] = {"files": int(files), "lines": int(ins) + int(dele), "attempts": int(att)}
table = []
for r in rows:
    item = r["log"].split(".")[0]
    d = desc(item)
    table.append({"log": r["log"], "item": item, "program": r["program"], "kind": d.get("kind"),
                  "difficulty": d.get("difficulty"), "scope": len(d["scope"]) if d.get("scope") else None,
                  "diff_lines": size.get(item, {}).get("lines"), "fe": r.get("first_edit_ms"), "el": r.get("elapsed_ms"),
                  "calls": r["calls"], "read_before": (r.get("before_edit") or {}).get("read"),
                  "attempt_log": r["log"].count(".") > 3})
med = lambda xs: statistics.median(xs) if xs else None
for prog in ("claude", "codex", "agy"):
    mine = [t for t in table if t["program"] == prog]
    do = [t for t in mine if t["kind"] == "do"]
    print(f"   {prog}: {len(mine)} logs, {len(do)} of kind do; other kinds: "
          f"{sorted((t['item'], t['kind']) for t in mine if t['kind'] != 'do')}")
    for name, grp in (("all logs (what metrics.baseline uses)", mine), ("kind do only", do)):
        fe = [t["fe"] for t in grp if t["fe"] is not None]
        print(f"     {name}: first edit median {med(fe)} ms (n={len(fe)}), calls median {med([t['calls'] for t in grp])}, "
              f"elapsed median {med([t['el'] for t in grp if t['el'] is not None])}, reads before edit median "
              f"{med([t['read_before'] for t in grp if t['read_before'] is not None])}")
print("   Claude do logs:")
cl = [t for t in table if t["program"] == "claude" and t["kind"] == "do"]
for t in cl:
    print(f"     {t['log']:<18} {str(t['difficulty']):<7} scope {str(t['scope']):>4} diff {str(t['diff_lines']):>4} "
          f"fe {str(t['fe']):>7} el {str(t['el']):>8} calls {t['calls']:>3} reads<edit {t['read_before']}")


def ranks(xs):
    s = sorted(range(len(xs)), key=lambda i: xs[i])
    out = [0.0] * len(xs)
    i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and xs[s[j + 1]] == xs[s[i]]:
            j += 1
        for k in range(i, j + 1):
            out[s[k]] = (i + j) / 2 + 1
        i = j + 1
    return out


def spearman(a, b):
    ra, rb = ranks(a), ranks(b)
    ma, mb = statistics.mean(ra), statistics.mean(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return num / den if den else None


def perm_rho(a, b, n=5000):
    rng, obs, hits = random.Random(1), abs(spearman(a, b)), 0
    b = list(b)
    for _ in range(n):
        rng.shuffle(b)
        hits += abs(spearman(a, b)) >= obs - 1e-12
    return (hits + 1) / (n + 1)


print("\n== (3) task size against the outcomes (Claude do logs, first log per item; T084 live added)")
first = {}
for t in cl:
    if not t["attempt_log"] and t["item"] not in first:
        first[t["item"]] = t
first["T084"] = {"item": "T084", "difficulty": desc("T084").get("difficulty"), "scope": len(desc("T084").get("scope") or []),
                 "diff_lines": size["T084"]["lines"], "fe": 83400, "el": 382377, "calls": 32, "read_before": 7}
pts = list(first.values())
for y in ("fe", "el", "calls"):
    for x in ("difficulty", "scope", "diff_lines"):
        pp = [p for p in pts if p[y] is not None and p[x] is not None]
        xa = [DIFF[p[x]] if x == "difficulty" else p[x] for p in pp]
        ya = [p[y] for p in pp]
        rho = spearman(xa, ya)
        if rho is None or len(pp) < 4:
            print(f"   {y:<5} ~ {x:<10}: n={len(pp):>2} not computed")
            continue
        print(f"   {y:<5} ~ {x:<10}: n={len(pp):>2} spearman {rho:+.2f}  permutation p={perm_rho(xa, ya):.3f}")
by = {}
for p in pts:
    if p["fe"] is not None:
        by.setdefault(p["difficulty"] or "unlabelled", []).append(p["fe"])
print("   first edit by difficulty: " + ", ".join(f"{k} n={len(v)} median {med(v):.0f} ms" for k, v in sorted(by.items())))

print("\n== (4) power by simulation: Claude-like first edits, 2x2 assignment, seed effect only")
pool = [(math.log(p["fe"]), p["difficulty"] or "medium", math.log(1 + p["diff_lines"]) if p["diff_lines"] else None)
        for p in pts if p["fe"] is not None]
print(f"   pool: {len(pool)} tasks; sd of log first edit {statistics.stdev([q[0] for q in pool]):.2f}")
strata_means = {}
for q in pool:
    strata_means.setdefault(q[1], []).append(q[0])
within = [q[0] - statistics.mean(strata_means[q[1]]) for q in pool]
print(f"   sd within difficulty strata {statistics.stdev(within):.2f} (share of variance left "
      f"{statistics.variance(within) / statistics.variance([q[0] for q in pool]):.2f})")


def p_median(y, g, rng, B):
    on = [a for a, b in zip(y, g) if b]
    off = [a for a, b in zip(y, g) if not b]
    if len(on) < 2 or len(off) < 2:
        return 1.0
    obs = abs(statistics.median(on) - statistics.median(off))
    hits, g = 0, list(g)
    for _ in range(B):
        rng.shuffle(g)
        on = [a for a, b in zip(y, g) if b]
        off = [a for a, b in zip(y, g) if not b]
        hits += abs(statistics.median(on) - statistics.median(off)) >= obs - 1e-12
    return (hits + 1) / (B + 1)


def strat_stat(y, g, s):
    tot, w = 0.0, 0
    for k in set(s):
        on = [a for a, b, c in zip(y, g, s) if c == k and b]
        off = [a for a, b, c in zip(y, g, s) if c == k and not b]
        if on and off:
            n = len(on) + len(off)
            tot += n * (statistics.mean(on) - statistics.mean(off))
            w += n
    return tot / w if w else 0.0


def p_strat(y, g, s, rng, B):
    obs = abs(strat_stat(y, g, s))
    idx = {}
    for i, k in enumerate(s):
        idx.setdefault(k, []).append(i)
    hits = 0
    for _ in range(B):
        h = list(g)
        for k, ii in idx.items():
            vals = [g[i] for i in ii]
            rng.shuffle(vals)
            for i, v in zip(ii, vals):
                h[i] = v
        hits += abs(strat_stat(y, h, s)) >= obs - 1e-12
    return (hits + 1) / (B + 1)


rng = random.Random(97)
SIMS, B, ALPHA = 400, 300, 0.10
print(f"   {SIMS} simulated experiments per cell, {B} permutations per test, two-sided alpha {ALPHA}")
print("   n  effect  | median perm (metrics today) | stratified mean-of-log perm | assignment")
for n in (12, 16, 24):
    for eff in (1.0, 0.67, 0.5):
        for assign in ("bits", "blocked"):
            hit_m = hit_s = 0
            for _ in range(SIMS):
                draw = [rng.choice(pool) for _ in range(n)]
                if assign == "bits":       # board.issue: task number low bit; numbers land at random positions
                    g = [rng.random() < 0.5 for _ in range(n)]
                else:                       # blocked within difficulty: alternate inside each stratum
                    g, seen = [], {}
                    for q in draw:
                        seen[q[1]] = seen.get(q[1], rng.random() < 0.5) ^ True
                        g.append(seen[q[1]])
                y = [q[0] + (math.log(eff) if gi else 0.0) + rng.gauss(0, 0.15) for q, gi in zip(draw, g)]
                s = [q[1] for q in draw]
                hit_m += p_median(y, g, rng, B) <= ALPHA
                hit_s += p_strat(y, g, s, rng, B) <= ALPHA
            print(f"   {n:>2} x{eff:<5} | {hit_m / SIMS:>5.2f}                       | {hit_s / SIMS:>5.2f}                       | {assign}")

print("\n== (5) `ham metrics` text today, Agents part, with the replay as baseline")
mdir = ws.p("measure")
mdir.mkdir(exist_ok=True)
(mdir / "baseline.jsonl").write_text((F / "in" / "replay-v2.notrace.jsonl").read_text())
a = metrics.agents(ws, ev)
a["baseline"] = metrics.baseline(ws, a["by_program"])
lines = metrics.agent_lines(a)
print("\n".join(lines))
j1 = json.dumps(a, sort_keys=True, default=str)
a2 = metrics.agents(ws, ev)
a2["baseline"] = metrics.baseline(ws, a2["by_program"])
print(f"\n   agents+baseline JSON identical on a second computation: {j1 == json.dumps(a2, sort_keys=True, default=str)}")
(mdir / "baseline.jsonl").unlink()

print("\n== (6) prototype estimator (proposed for metrics.py) and an A/A check on the frozen baseline")
import itertools


def assignments(g, s, cap=20000, seed=0):
    """Every relabelling of g that keeps each stratum's count of 'on' (exact), or `cap` seeded draws of them."""
    idx = {}
    for i, k in enumerate(s):
        idx.setdefault(k, []).append(i)
    per = [(ii, sum(g[i] for i in ii)) for ii in idx.values()]
    total = 1
    for ii, k in per:
        total *= math.comb(len(ii), k)
    if total <= cap:
        for combo in itertools.product(*[itertools.combinations(ii, k) for ii, k in per]):
            on = set(itertools.chain.from_iterable(combo))
            yield [i in on for i in range(len(g))]
        return
    rng = random.Random(seed)
    for _ in range(cap):
        on = set()
        for ii, k in per:
            on |= set(rng.sample(ii, k))
        yield [i in on for i in range(len(g))]


def effect(y, g, s, alpha=0.10):
    """Stratified mean difference of y (on minus off, strata weighted by size, strata with both sides only),
    its two-sided randomization p, and a 1-alpha interval by inverting the test over constant shifts."""
    est = strat_stat(y, g, s)
    perms = list(assignments(g, s))

    def p_at(d):
        z = [a - (d if b else 0.0) for a, b in zip(y, g)]
        obs = abs(strat_stat(z, g, s))
        return sum(abs(strat_stat(z, h, s)) >= obs - 1e-12 for h in perms) / len(perms)
    grid = [est + k * 0.02 for k in range(-150, 151)]
    keep = [d for d in grid if p_at(d) > alpha]
    return {"est": est, "ratio": math.exp(est), "p": p_at(0.0), "perms": len(perms),
            "ci_ratio": (math.exp(min(keep)), math.exp(max(keep))) if keep else None}


items = sorted(first.values(), key=lambda p: p["item"])
aa = [p for p in items if p["fe"] is not None and p["item"] != "T084"]
y = [math.log(p["fe"]) for p in aa]
s = [p["difficulty"] or "unlabelled" for p in aa]
for name, bit in (("seed (bit 0 set = would-be off)", 0), ("map (bit 1 set = would-be off)", 1)):
    g = [not ((int(p["item"][1:]) >> bit) & 1) for p in aa]       # True = would-be 'on'
    e = effect(y, g, s)
    print(f"   A/A {name}: on n={sum(g)} off n={len(g) - sum(g)}; first-edit ratio on/off {e['ratio']:.2f}, "
          f"90% CI {e['ci_ratio'][0]:.2f}-{e['ci_ratio'][1]:.2f}, p={e['p']:.3f} ({e['perms']} exact relabellings)")
    print(f"      balance by difficulty (on/off): " + ", ".join(
        f"{k} {sum(1 for a, b in zip(s, g) if a == k and b)}/{sum(1 for a, b in zip(s, g) if a == k and not b)}"
        for k in sorted(set(s))))
print("   A/A means no treatment ran: an interval far from 1 would say the task-number bits track task size.")
