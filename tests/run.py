"""Run the whole suite in parallel: each test in its own process, several at once.

    python3 tests/run.py            # every test, on min(8, CPUs) workers
    python3 tests/run.py -j 4 test_board test_rounds.Flow

Every test builds its hubs and repositories in a temporary directory and takes ports from the kernel, so tests do
not share anything but the machine. Run one after another, the suite takes about seven and a half minutes; most
of that is processes waiting on git and on each other, which is why it parallelises well."""
import argparse
import os
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SLOW = ("test_team.", "test_board.Board.test_standing")    # started first, so they do not finish last


def ids(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from ids(t)
        else:
            yield t.id()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("only", nargs="*", help="test modules, classes or tests to run (default: all)")
    ap.add_argument("-j", type=int, default=min(8, os.cpu_count() or 2), help="tests at once")
    ap.add_argument("--slowest", type=int, default=5, help="name this many of the slowest tests")
    a = ap.parse_args()
    sys.path.insert(0, str(HERE))
    loader = unittest.defaultTestLoader
    suite = loader.loadTestsFromNames(a.only) if a.only else loader.discover(str(HERE))
    names = sorted(ids(suite), key=lambda n: not n.startswith(SLOW))
    failed, t0 = [], time.time()

    took = {}

    def one(name):
        t = time.time()
        p = subprocess.run([sys.executable, "-m", "unittest", name], cwd=HERE, capture_output=True, text=True)
        took[name] = time.time() - t
        return name, p.returncode, p.stderr

    with ThreadPoolExecutor(a.j) as pool:
        for name, rc, err in pool.map(one, names):
            print("." if rc == 0 else "F", end="", flush=True)
            if rc != 0:
                failed.append((name, err))
    print(f"\n{len(names)} tests in {time.time() - t0:.0f}s on {a.j} workers; slowest: "
          + ", ".join(f"{n.split('.')[-1][:50]} {s:.0f}s" for n, s in sorted(took.items(), key=lambda x: -x[1])[:a.slowest]))
    for name, err in failed:
        print(f"\n==== FAILED {name}\n{err[-4000:]}")
    print("OK" if not failed else f"FAILED ({len(failed)})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
