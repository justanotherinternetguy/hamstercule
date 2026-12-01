"""Cluster-only checks and compact statistics for the research census."""
import collections
import json
import statistics
import subprocess
from pathlib import Path

p=Path(__file__).resolve().parent
d=json.loads((p/'baseline.json').read_text())
for r in d['raw_logs']:
    assert sum(r['categories'].values()) == r['calls'], r['log']
for program in ('claude','codex','agy'):
    rows=[r for r in d['raw_logs'] if r['program']==program]
    c=collections.Counter()
    for r in rows:c.update(r['contains'])
    times=[r['results'][-1]['duration_ms']/1000 for r in rows if r['results'] and 'duration_ms' in r['results'][-1]]
    hs=[r['lease_to_submit_seconds'][0] for r in d['hub_rows'] if r['program']==program and len(r['leases'])==len(r['submissions'])==1 and len(r['lease_to_submit_seconds'])==1 and r['lease_to_submit_seconds'][0]>0]
    print(program, 'contains',dict(c),'child calls',sum(r['child_calls'] for r in rows),
          'provider duration n/median',len(times),statistics.median(times) if times else None,
          'single-lease submitted n/median',len(hs),statistics.median(hs) if hs else None)
    print('timestamp keys',sorted({k for r in rows for k in r['timestamp_keys']}))
for name in ('T017.do.1.json','T046.do.1.2.json'):
    for line in (p/'raw'/'claude'/name).read_text().splitlines():
        e=json.loads(line)
        bs=(e.get('message') or {}).get('content',[])
        edits=[b for b in bs if isinstance(b,dict) and b.get('type')=='tool_use' and b.get('name') in ('Edit','Write')]
        if edits:
            print('first native edit',name,e.get('timestamp') or e.get('written_at'),[(b['name'],b['input'].get('file_path')) for b in edits]);break
print('Census invariants: PASS')
try:
    r=subprocess.run(['rsrc','--help'],capture_output=True,text=True,timeout=20)
    print('rsrc help exit',r.returncode, r.stdout[:2000],r.stderr[:500])
except FileNotFoundError:
    print('rsrc: not installed on this compute guest')
