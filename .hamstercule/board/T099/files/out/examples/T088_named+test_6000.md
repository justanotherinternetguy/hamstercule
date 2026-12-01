## Code to start from

Cut from ham/main at d6da3dc7 by word match, not checked; line numbers are where the code was then.

`hamstercule/seed.py` `rank` :296-341
```python
def rank(title, body, files, earlier, n_files=5, n_syms=3) -> dict:
    """The seed for one task: `files` from `index`, `earlier` the landed tasks before it, oldest first, each
    {"id", "title", "body", "changed": [paths], "note"}."""
    text = f"{title}\n{title}\n{body}"
    q = words(text)
    paths, file_bm, flat, sym_bm = _indexes(files)
    fs = file_bm.scores(q)
    by_file = [paths[i] for i in sorted(range(len(paths)), key=lambda i: -fs[i]) if fs[i] > 0]
    named, mentioned = mentions(text, files)
    hist, similar = [], []
    if earlier:
        hs = BM25([words(f"{e['title']} {e['title']} {e.get('body') or ''}") for e in earlier]).scores(q)
        agg = defaultdict(float)
        for i in sorted(range(len(earlier)), key=lambda i: -hs[i])[:5]:
            if hs[i] <= 0:
                continue
            similar.append(i)
            for f in dict.fromkeys(earlier[i].get("changed") or []):
                if f in files:
                    agg[f] += hs[i]
        hist = [f for f, _ in sorted(agg.items(), key=lambda x: -x[1])]
    ranked = rrf(mentioned, by_file, hist, weights=WEIGHTS)
    chosen = ranked[:max(0, n_files)]
    want = set(chosen)
    ss = sym_bm.scores(q) if chosen else []
    best = defaultdict(list)
    for i in sorted(range(len(flat)), key=lambda i: -ss[i]):
        f, s = flat[i]
        if ss[i] <= 0:
            break
        if f in want and not s["q"].startswith("<") and len(best[f]) < n_syms:
            best[f].append([s["q"], s["line"]])
    out = []
    for f in chosen:
        why = ("named in the task" if f in named else
               "a name in the task is defined here" if f in mentioned else
               "changed by similar tasks" if f in hist[:5] else "word match")
        out.append({"path": f, "why": why, "syms": best.get(f, [])})
    notes = []
    for i in similar:
        e = earlier[i]
        touched = [f for f in dict.fromkeys(e.get("changed") or []) if f in want]
        if touched and len(notes) < 3:
            notes.append({"task": e["id"], "title": e.get("title") or "", "files": touched[:3],
                          "note": " ".join((e.get("note") or "").split())[:NOTE_CHARS]})
    return {"files": out, "notes": notes, "ranked": ranked, "named": named}
```

`hamstercule/seed.py` `BM25` :62-83
```python
class BM25:
    def __init__(self, docs, k1=1.2, b=0.75):
        self.bags = [Counter(d) for d in docs]
        self.len = [sum(b_.values()) for b_ in self.bags]
        self.avg = (sum(self.len) / len(self.len)) if self.len else 1
        self.df = Counter(w for b_ in self.bags for w in b_)
        self.n, self.k1, self.b = len(docs), k1, b

    def idf(self, w):
        return math.log(1 + (self.n - self.df[w] + 0.5) / (self.df[w] + 0.5))

    def scores(self, query):
        q = [(w, self.idf(w)) for w in set(query) if self.df[w]]
        res = []
        for bag, ln in zip(self.bags, self.len):
            s = 0.0
            for w, idf in q:
                tf = bag.get(w)
                if tf:
                    s += idf * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * ln / (self.avg or 1)))
            res.append(s)
        return res
```

`hamstercule/seed.py` `rrf` :241-247
```python
def rrf(*rankings, k=K, weights=None):
    s = defaultdict(float)
    for i, r in enumerate(rankings):
        w = (weights or [1] * len(rankings))[i]
        for rank_, f in enumerate(r):
            s[f] += w / (k + rank_ + 1)
    return [f for f, _ in sorted(s.items(), key=lambda x: -x[1])]
```

`tests/test_seed.py` `Seed.test_replay` :118-122
```python
    def test_replay(self):
        res = seed.replay(self.repo, self.board)
        self.assertEqual(["T001", "T002"], [r["id"] for r in res["tasks"]])
        self.assertEqual(["c.py"], res["tasks"][0]["gold"])
        self.assertEqual(2, res["n"])
```

`hamstercule/seed.py` `replay` :502-520
```python
def replay(repo, board):
    """Rank every landed task from what was known before it, and score the ranking against what it changed."""
    tasks = landed_tasks(repo, board)
    rows, biggest = [], 0
    for i, t in enumerate(tasks):
        files = index(repo, t["parent"])
        gold = [p for p in t["changed"] if p in files]
        if not gold:
            continue
        seed = rank(t["title"], t["body"], files, tasks[:i])
        seed["head"] = t["parent"]
        biggest = max(biggest, len(text(seed).encode()))
        rows.append({"id": t["id"], "gold": gold, "top5": seed["ranked"][:5], "named": seed["named"],
                     "fused": metrics(seed["ranked"], gold), "baseline": metrics(seed["named"], gold)})
    keys = ("R@5", "hit@5", "P@5", "MRR")
    return {"n": len(rows),
            "fused": {k: _mean([r["fused"] for r in rows], k) for k in keys},
            "named": {k: _mean([r["baseline"] for r in rows], k) for k in keys},
            "max_text_bytes": biggest, "tasks": rows}
```

`tests/test_seed.py` `Seed` :45-122 (signature)
```python
class Seed(unittest.TestCase):
# methods: setUp :46, test_index_lines_and_broken_files :71, test_choose_ranks_named_first_and_brings_history :88, test_nothing_to_give :112, test_replay :118
```

`hamstercule/seed.py` `py_symbols` :92-131 (signature)
```python
def py_symbols(path, text):
    """One symbol per def/class (name x3, docstring x2, body identifiers and strings, path), plus <module>."""
```

`hamstercule/seed.py` `_indexes` :253-262 (signature)
```python
def _indexes(files):
```
