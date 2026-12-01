"""Print old and new rankings for the prose test case, with the lists that feed them."""
import importlib.util, sys
sys.path.insert(0, ".")
from hamstercule import seed as new
spec = importlib.util.spec_from_file_location("hamstercule.seed_old", ".hamstercule/board/T088/files/in/seed_old.py")
old = importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
src = {f"n{i}.py": f'"""Store number {i}."""\n\n\ndef keep_{i}(items):\n'
                   + (f'    return ["remove badge queue dashboard"] * 3 + [items]\n' if i < 4 else
                      '    return sorted(items)\n') for i in range(10)}
src["web.py"] = '"""The dashboard: the badge and the queue panel."""\n' + "".join(
    f'\n\ndef render_part_{i}(html, style, layout):\n    return html + style + "markup grid {i}"\n'
    for i in range(40))
files = {p: new.symbols(p, t) for p, t in src.items()}
earlier = [{"id": "T001", "title": "add a badge to the dashboard", "body": "Show the queue on the page.",
            "changed": ["web.py"], "note": ""}] + \
          [{"id": f"T00{i + 2}", "title": "remove the queue badge from the dashboard store",
            "body": "Remove badge items from the queue.", "changed": [f"n{i}.py"], "note": ""}
           for i in range(3)]
for m in (old, new):
    files = {p: m.symbols(p, t) for p, t in src.items()}
    s = m.rank("Remove the queue badge from the dashboard", "It clutters the view.", files, earlier)
    q = m.words("Remove the queue badge from the dashboard\n" * 2 + "It clutters the view.")
    paths, fb = list(files), m.BM25([[w for s_ in files[f] for w in s_["terms"]] for f in files])
    print(m.__name__, s["ranked"], [(f["path"], f["why"]) for f in s["files"]])
    print(" by_file", sorted(zip(fb.scores(q), paths), reverse=True))
