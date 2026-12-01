import contextlib
import io
import json
import os
from pathlib import Path
import sys
import threading
import time
import unittest

sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / 'tests')]
os.environ.pop('HAM_ROOT', None)
from test_compute_cluster import Cluster, Placement
from hamstercule import cli
from types import SimpleNamespace

case = Cluster()
try:
    t, lines = case.cluster()
    alice = t.nodes['alice']
    assert not alice.cfg['leases']
    def run(folder, words, **extra):
        args = dict(C=str(folder), action='run', task=None, gpu=False, vram=None, heavy=False,
                    arch=None, timeout=20, ram=None, output=[], network=False, out=None, include=[], words=words)
        args.update(extra)
        return cli.cmd_compute(SimpleNamespace(**args))
    assert run(alice.proj, ['python3', '-c', 'print(1)']) == 0
    job = list(t.hub.compute.load()['jobs'].values())[-1]
    assert job['by'] == alice.cfg['node'] if 'node' in alice.cfg else job['by'] == 'alice'
    assert job['task'] is None and job['lease'] is None
    assert job['priority'] == 'speculative' and job['timeout'] == 20
    sub = alice.proj / 'sub'
    sub.mkdir()
    (sub / 'input.txt').write_text('subfolder input')
    (sub / '.gitignore').write_text('ignored.txt\n')
    (sub / 'ignored.txt').write_text('excluded')
    assert run(sub, ['python3', '-c', "from pathlib import Path; assert Path('input.txt').read_text() == 'subfolder input'; assert not Path('ignored.txt').exists(); Path('out.txt').write_text('returned')"], output=['out.txt']) == 0
    job = list(t.hub.compute.load()['jobs'].values())[-1]
    assert (sub / 'compute-out' / job['id'] / 'out.txt').read_text() == 'returned'
    # Keep a job alive long enough to observe the CLI's owner display.
    result = []
    thread = threading.Thread(target=lambda: result.append(run(alice.proj, ['sleep', '3'])))
    thread.start()
    deadline = time.monotonic() + 10
    while not t.hub.compute.status()['queued'] and not any(e['jobs'] for e in t.hub.compute.status()['executors'].values()):
        assert time.monotonic() < deadline
        time.sleep(.05)
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        cli.cmd_compute(SimpleNamespace(C=str(alice.proj), action='status'))
    print(said.getvalue())
    assert 'by alice' in said.getvalue() and 'task none' in said.getvalue()
    thread.join(15)
    assert result == [0]
    code, body = t.hub.on_compute('alice', '/v1/compute/jobs', json.dumps({'task': 'T999.do', 'lease': 'fake'}).encode())
    assert code == 403, body
    print('PASS: no-lease root command, folder via -C, filtered upload, returned output, ownership/status, timeout, lowest priority, invalid task rejected')
finally:
    case.doCleanups()
suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(Placement), Cluster('test_a_job_runs_on_an_executor_for_a_task_its_node_holds_and_its_files_come_back')])
assert unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()
