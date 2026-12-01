## Code to start from

Cut from ham/main at a92090f6 by word match, not checked; line numbers are where the code was then.

`hamstercule/stream.py` `replay` :1013-1040
```python
def replay(program, logs, calls=False, out=sys.stdout):
    """Each saved log of `program` read again as the node read it: one JSON line of its call counts and its run's
    measure. The clock is the latest `timestamp` of the events read so far: the times are the log's own, from its
    first timestamped event, and unknown (null) in a log without them."""
    for log in logs:
        try:
            data = Path(log).read_bytes()
        except OSError as e:
            print(json.dumps({"log": Path(log).name, "error": str(e)}), file=out)
            continue
        now = [None]
        act = Activity(trace=[] if calls else None, clock=lambda: now[0])
        s = Stream(program, act, repeats=0)
        for raw in data.split(b"\n"):
            try:
                ts = when(json.loads(raw))
            except ValueError:
                ts = None
            if ts is not None:
                now[0] = ts if now[0] is None else max(now[0], ts)
                if act.t0 is None:
                    act.t0 = ts
            s.feed(raw + b"\n")
        s.close()
        said = {"log": Path(log).name, "program": program, "classifier": CLASSIFIER, **act.counts(), **act.measure()}
        if calls:
            said["trace"] = act.trace
        print(json.dumps(said), file=out)
```

`hamstercule/stream.py` `main` :1043-1053
```python
def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python3 -m hamstercule.stream", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("replay", help="count the calls of saved node logs by kind, and time each run by its "
                                      "events' own timestamps")
    r.add_argument("program", choices=("claude", "agy", "codex"))
    r.add_argument("logs", nargs="+", metavar="LOG")
    r.add_argument("--calls", action="store_true", help="add each call: its line, label and rule")
    a = p.parse_args(argv)
    replay(a.program, a.logs, a.calls)
    return 0
```

`tests/run.py` `main` :35-77
```python
def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("only", nargs="*", help="test modules, classes or tests to run (default: all)")
    ap.add_argument("-j", type=int, default=min(8, os.cpu_count() or 2), help="tests at once")
    ap.add_argument("--slowest", type=int, default=5, help="name this many of the slowest tests")
    ap.add_argument("--timeout", type=float, default=TIMEOUT, help="seconds one test may take (default %(default)s)")
    a = ap.parse_args()
    sys.path.insert(0, str(HERE))
    loader = unittest.defaultTestLoader
    suite = loader.loadTestsFromNames(a.only) if a.only else loader.discover(str(HERE))
    names = sorted(ids(suite), key=lambda n: not n.startswith(SLOW))
    failed, t0 = [], time.time()

    took, guard = {}, threading.Lock()
    # An agent the node starts has HAM_ROOT set to its task's worktree, and `ham` would then work on that run, not on
    # the one a test made: the suite gives the same result under an agent as in a terminal.
    env = {k: v for k, v in os.environ.items() if k != "HAM_ROOT"}

    def one(name):
        t = time.time()
        try:
            p = subprocess.run([sys.executable, "-m", "unittest", name], cwd=HERE, capture_output=True, text=True,
                               timeout=a.timeout, env=env)
            rc, out, err = p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired as e:      # the child is killed; what it printed so far is kept
            said = lambda b: (b.decode(errors="replace") if isinstance(b, bytes) else b or "")
            rc, out, err = -1, said(e.stdout), said(e.stderr) + f"\n(timed out after {a.timeout:.0f}s)"
        with guard:
            took[name] = time.time() - t
        return name, rc, out, err

    with ThreadPoolExecutor(a.j) as pool:
        for name, rc, out, err in pool.map(one, names):
            print("." if rc == 0 else "F", end="", flush=True)
            if rc != 0:
                failed.append((name, out, err))
    print(f"\n{len(names)} tests in {time.time() - t0:.0f}s on {a.j} workers; slowest: "
          + ", ".join(f"{n.split('.')[-1][:50]} {s:.0f}s" for n, s in sorted(took.items(), key=lambda x: -x[1])[:a.slowest]))
    for name, out, err in failed:
        print(f"\n==== FAILED {name}" + (f"\n---- its output\n{out[-4000:]}" if out.strip() else "")
              + f"\n---- its errors\n{err[-4000:]}")
    print("OK" if not failed else f"FAILED ({len(failed)})")
    return 1 if failed else 0
```

`hamstercule/stream.py` `Activity.project_edit` :653-671 (signature)
```python
    def project_edit(self, kind) -> bool:
        """A call that tries to change a file of the project: an edit naming a path inside the root, not under
```

`hamstercule/stream.py` `Stream.on_claude` :836-876 (signature)
```python
    def on_claude(self, e):
```

`hamstercule/stream.py` `shell_kinds` :566-601 (signature)
```python
def shell_kinds(command, depth=0) -> Kind:
    """What kind of work a shell command is, read from its words: never run. `command` a string, or a list of
```

`tests/test_stream.py` `Classify` :181-337 (signature)
```python
class Classify(unittest.TestCase):
    """Each tool call sorted by what it was given, before brief() shortens it."""
# methods: test_every_tool_family_of_the_three_programs :262, test_shell_commands_are_read_not_run :269, assertBalanced :278, test_each_program_counts_every_call_once_by_kind :284, test_replay_prints_one_line_a_log :322
```
