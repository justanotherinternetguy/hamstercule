"""Check the CARGO_JOBS shell line: unset -> set from MemAvailable/2GB capped by nproc; set -> kept."""
import os, subprocess, sys
sys.path.insert(0, ".")
from hamstercule import executor
env = {k: v for k, v in os.environ.items() if k != "CARGO_BUILD_JOBS"}
run = lambda e: subprocess.run(["sh", "-c", executor.CARGO_JOBS + '\nsh -c \'echo "$CARGO_BUILD_JOBS"\''],
                               env=e, capture_output=True, text=True)
got = run(env)
mem = next(int(l.split()[1]) for l in open("/proc/meminfo") if l.startswith("MemAvailable:"))
want = max(1, min(os.cpu_count(), mem // (2 * 1048576)))
print("unset ->", repr(got.stdout.strip()), "want", want, "stderr", repr(got.stderr), "nproc", os.cpu_count(), "mem_kb", mem)
assert got.stdout.strip() == str(want) and not got.stderr
got = run({**env, "CARGO_BUILD_JOBS": "7"})
print("set 7 ->", repr(got.stdout.strip()))
assert got.stdout.strip() == "7"
print("CARGO_JOBS OK")
