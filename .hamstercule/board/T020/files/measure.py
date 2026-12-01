"""Build three board prompts in a throwaway run and print their sizes: a `do` task with a check, a `do` task
without one, and a `research` task. The run uses this run's own cluster.json and problem.md (passed as
arguments), and T020's own task text as every task's body. Run from the repository root:
    python3 measure.py <cluster.json> <problem.md> <outdir>"""
import json, os, re, shutil, sys, tempfile
from pathlib import Path

os.environ.pop("HAM_ROOT", None)
sys.path[:0] = ["tests", "."]
from test_board import BoardTeam  # noqa: E402


def bare(text):
    """The text with the machine's paths taken out: the ham command as `ham`, a task's worktree as `<root>`."""
    return re.sub(r"\S*/\.ham-node/wt/T\d+\.do", "<root>", re.sub(r"[^\s`'(]*/bin/ham\b", "ham", text))


if sys.argv[1] == "--sizes":            # sizes of prompts written earlier: measure.py --sizes FILE...
    for f in sys.argv[2:]:
        text = Path(f).read_text()
        print(f"{f}: {len(text.encode())} bytes; {len(bare(text).encode())} without the machine's paths")
    sys.exit()
cluster, problem, outdir = sys.argv[1:4]
BODY = Path(__file__).with_name("task_body.txt").read_text() if Path(__file__).with_name("task_body.txt").exists() \
    else "x" * 1500
with tempfile.TemporaryDirectory() as tmp:
    t = BoardTeam(tmp, names=("alice", "bob", "carol"))
    shutil.copy(problem, t.ws.p("problem.md"))
    t.ws.freeze()                                   # the run's own problem statement, as if it had been there
    t.ws.write_json(t.ws.p("cluster.json"), json.loads(Path(cluster).read_text()))
    ids = {"do-with-check": t.post("do with a check", body=BODY, check="tests"),
           "do-without-check": t.post("do without a check", body=BODY),
           "research": t.post("a research question", kind="research", body=BODY)}
    t.hub.cycle(now=t.clock)
    got = {}
    for n in t.nodes.values():
        for task in n.next(1)["tasks"]:
            got[task["id"]] = Path(task["prompt_file"]).read_text()
    assert len(got) == 3, (sorted(got), t.ws.state().get("status"), {k: v["state"] for k, v in t.board()["items"].items()})
    Path(outdir).mkdir(parents=True, exist_ok=True)
    for name, i in ids.items():
        text = got[f"{i}.do"]
        Path(outdir, f"{name}.md").write_text(text)
        heads = re.split(r"(?m)^(?=## )", text)
        print(f"{name}: {len(text.encode())} bytes; {len(bare(text).encode())} without the machine's paths")
        for h in heads:
            print(f"    {len(h.encode()):6d}  {h.splitlines()[0][:60]}")
