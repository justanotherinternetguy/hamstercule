"""Does `ham` start and answer inside the agents' sandbox on this machine? (a smoke check, not a test)"""
import os, subprocess, sys, tempfile
from pathlib import Path
REPO = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(REPO))
from hamstercule import drive
probe = drive.probe_sandbox()
print("probe:", probe)
if not probe.level:
    sys.exit(0)
with tempfile.TemporaryDirectory() as tmp:
    wt = Path(tmp) / "wt"
    wt.mkdir()
    pre = drive.sandbox(wt, [REPO, *drive.installed(sys.executable)], h=drive.harness(cmd="x {prompt}"))
    env = drive.agent_env(drive.harness(cmd="x {prompt}"), wt, True)
    for cmd in ([str(REPO / "bin" / "ham"), "--help"],
                ["sh", "-c", "echo hi > inside.txt && cat inside.txt && (echo x > $HOME/escape.txt; ls -la $HOME)"]):
        p = subprocess.run([*pre, *cmd], capture_output=True, text=True, env=env)
        print("$", " ".join(cmd[-3:]), "->", p.returncode)
        print((p.stdout + p.stderr)[:600])
    print("host escape file exists:", (Path.home() / "escape.txt").exists())
