"""Research-only conservative log census; run on cluster, not a production parser.

Input: files/raw/{claude,codex,agy}/*.json plus events.jsonl and team.json.
Output omits raw commands, file contents, credentials and model messages.
Categories describe attempts, not filesystem effects. Mixed is retained.
"""
import collections
import hashlib
import json
import re
import shlex
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
READ = {'read', 'read_file', 'view_file', 'read_many_files', 'read_resource', 'read_url_content'}
SEARCH = {'grep', 'glob', 'grep_search', 'find_by_name', 'list_dir', 'search_web', 'web_search'}
EDIT = {'edit', 'write', 'multiedit', 'notebookedit', 'write_file', 'edit_file', 'write_to_file',
        'replace_file_content', 'multi_replace_file_content', 'apply_patch', 'file_change'}
SHELL = {'bash', 'shell', 'run_command', 'command_execution', 'exec_command'}
OTHER = {'todowrite', 'task', 'agent', 'update_steps', 'update_plan', 'command_status',
         'send_command_input', 'taskoutput', 'taskstop', 'wait', 'finish', 'manage_task'}

def shell(command, depth=0):
    if not isinstance(command, str) or depth > 4:
        return {'unknown'}
    try:
        ts = shlex.split(command)
    except ValueError:
        return {'unknown'}
    if len(ts) >= 3 and Path(ts[0]).name in {'sh', 'bash', 'zsh'} and ts[1] in {'-c', '-lc'}:
        return shell(ts[2], depth + 1)
    # Refuse constructs this small census cannot parse accurately.
    if any(x in command for x in ('<<', '$(', '`')) or re.search(r'\b(for|while|if|case)\b', command):
        return {'unknown'}
    lex = shlex.shlex(command, posix=True, punctuation_chars=';&|<>\n')
    lex.whitespace_split = True
    lex.commenters = '#'
    try:
        tokens = list(lex)
    except ValueError:
        return {'unknown'}
    groups, cur = [], []
    for t in tokens:
        if t in {';', '&&', '||', '|', '&'}:
            if cur: groups.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur: groups.append(cur)
    out = set()
    for ts in groups:
        while ts and (re.match(r'^\w+=', ts[0]) or ts[0] in {'env', 'command', 'nohup'}):
            ts.pop(0)
        if not ts: continue
        name = Path(ts[0]).name
        if name == 'cd': continue
        if any(t in {'>', '>>', '>&', '&>'} for t in ts):
            out.add('unknown'); continue
        if name in {'cat', 'head', 'tail', 'less', 'more', 'nl', 'wc', 'pwd', 'stat'}:
            out.add('read')
        elif name == 'sed':
            out.add('edit' if any(t == '--in-place' or t.startswith('-i') for t in ts[1:]) else 'read')
        elif name in {'grep', 'rg', 'ag', 'find', 'fd', 'ls', 'tree'}:
            out.add('search')
        elif name in {'sort', 'uniq', 'cut', 'tr', 'echo', 'printf', 'true'}:
            continue
        elif name == 'git':
            out.add('read' if len(ts) > 1 and ts[1] in {'status', 'diff', 'show', 'log', 'ls-files', 'rev-parse'} else 'other')
        elif name in {'apply_patch', 'patch', 'touch', 'mkdir', 'cp', 'mv', 'rm'}:
            out.add('edit')
        elif name in {'python', 'python3', 'node', 'perl', 'ruby', 'awk'}:
            # Arbitrary inline code could read/write/run: do not pretend to know.
            out.add('unknown' if any(x in ts for x in ('-c', '-e', '-')) or name == 'awk' else 'run')
        elif name in {'pytest', 'make', 'npm', 'pnpm', 'cargo', 'go', 'docker', 'pip', 'uv', 'pve-run'}:
            out.add('run')
        elif name == 'ham':
            if 'compute' in ts and 'run' in ts: out.add('run')
            elif len(ts)>1 and ts[1] in {'search','recall'}: out.add('search')
            elif len(ts)>1 and ts[1] in {'read','fetch','notes','status'}: out.add('read')
            else: out.add('other')
        else:
            out.add('unknown')
    return out or {'other'}

def classify(name, args):
    n = name.lower()
    if n in READ: return {'read'}
    if n in SEARCH: return {'search'}
    if n in EDIT: return {'edit'}
    if n in OTHER: return {'other'}
    if n in SHELL:
        return shell(next((args[k] for k in ('command','cmd','CommandLine') if k in args), None))
    return {'unknown'}

def read_jsonl(path):
    out = []
    for line in path.read_text(errors='replace').splitlines():
        try: e = json.loads(line)
        except ValueError: continue
        if isinstance(e, dict): out.append(e)
    return out

rows, tools, scalars, manifests = [], collections.defaultdict(collections.Counter), {}, []
for program in ('claude', 'codex', 'agy'):
    for p in sorted((ROOT/'raw'/program).glob('T*.json')):
        if int(p.name[1:4]) >= 50: continue
        events = read_jsonl(p)
        calls, seen, stamps, results = [], set(), set(), []
        observed_times, edit_times = [], []
        for e in events:
            stamps.update(k for k in e if k in ('timestamp','time','t','created_at','written_at'))
            stamp = e.get('timestamp') or e.get('written_at')
            try: epoch = datetime.fromisoformat(stamp.replace('Z','+00:00')).timestamp() if stamp else None
            except (ValueError, AttributeError): epoch = None
            if epoch is not None: observed_times.append(epoch)
            e = {**e, **e.get(e.get('event'), {})} if isinstance(e.get(e.get('event')), dict) else e
            t = e.get('type') or e.get('event')
            if t == 'result': results.append({k:v for k,v in e.items() if isinstance(v,(int,float,bool)) or k in ('status','subtype')})
            new = []
            if program == 'claude' and t == 'assistant':
                for b in (e.get('message') or {}).get('content', []):
                    if isinstance(b,dict) and b.get('type') == 'tool_use':
                        new.append((b.get('id'),b.get('name','?'),b.get('input') or {}, bool(e.get('parent_tool_use_id'))))
            elif program == 'agy' and t == 'step_update' and e.get('step_type') == 'tool':
                info=e.get('tool_info') or {}
                new.append((e.get('step_index'),info.get('name') or e.get('tool_name','?'),info.get('parameters') or {},False))
            elif program == 'codex' and t in ('item.started','item.completed'):
                item=e.get('item') or {}; k=item.get('type')
                if k in ('command_execution','file_change','web_search','mcp_tool_call'):
                    name = (str(item.get('server'))+'.'+str(item.get('tool'))) if k=='mcp_tool_call' else k
                    new.append((item.get('id'),name,item.get('arguments') or item,False))
            for key,name,args,child in new:
                if key in seen: continue
                seen.add(key)
                cats=classify(name,args if isinstance(args,dict) else {})
                calls.append((name,cats,child))
                if 'edit' in cats and epoch is not None: edit_times.append(epoch)
                tools[program][name]+=1
        cats=collections.Counter(next(iter(c)) if len(c)==1 else 'mixed' for _,c,_ in calls)
        includes=collections.Counter(k for _,c,_ in calls for k in c)
        rows.append({'program':program,'log':p.name,'calls':len(calls),'categories':dict(cats),
                     'contains':dict(includes),'child_calls':sum(c for _,_,c in calls),
                     'first_edit_call_ordinal':next((i+1 for i,(_,c,_) in enumerate(calls) if 'edit' in c),None),
                     'first_event_epoch':min(observed_times) if observed_times else None,
                     'first_recognized_edit_since_first_event_s':round(min(edit_times)-min(observed_times),3) if edit_times else None,
                     'timestamp_keys':sorted(stamps),'results':results})
        manifests.append({'program':program,'log':p.name,'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})

ev=read_jsonl(ROOT/'events.jsonl')
team=json.loads((ROOT/'team.json').read_text())['members']
hub={}; submits=[]; back=[]
for e in ev:
    tid=e.get('task') or ''; node=e.get('node') or ''
    if e['event']=='task_sent_back': back.append(e)
    if not re.match(r'^T\d+\.do$',tid) or int(tid[1:4])>=50: continue
    key=(tid,node)
    r=hub.setdefault(key,{'task':tid,'node':node,'program':team.get(node,{}).get('agent','unknown'),
                         'leases':[],'submissions':[],'calls':0,'recent_samples':0,'first_files_beat':None})
    if e['event']=='leased':r['leases'].append(e['t'])
    if e['event']=='submitted':r['submissions'].append(e['t'])
    if e['event']=='agent_activity':
        r['calls']+=e.get('calls',0);r['recent_samples']+=len(e.get('recent',[]))
        if e.get('files') and r['first_files_beat'] is None:r['first_files_beat']=e['t']
hub=[r for r in hub.values() if r['leases'] or r['calls'] or r['submissions']]
for r in hub:
    r['lease_to_submit_seconds']=[t-max(x for x in r['leases'] if x<=t) for t in r['submissions'] if any(x<=t for x in r['leases'])]
    r['first_files_beat_since_latest_lease']=r['first_files_beat']-max((t for t in r['leases'] if t<=r['first_files_beat']),default=r['first_files_beat']) if r['first_files_beat'] else None
totals={}
for program in ('claude','codex','agy'):
    rs=[r for r in rows if r['program']==program]; c=collections.Counter()
    for r in rs:c.update(r['categories'])
    totals[program]={'logs':len(rs),'distinct_tasks':len({r['log'].split('.')[0] for r in rs}),
                     'calls':sum(r['calls'] for r in rs),'categories':dict(c),
                     'hub_calls':sum(r['calls'] for r in hub if r['program']==program),
                     'hub_recent_samples':sum(r['recent_samples'] for r in hub if r['program']==program)}
out={'method':'conservative-v1; attempts; mixed retained; timestamps never synthesized','totals':totals,
     'raw_logs':rows,'hub_rows':hub,'sent_back_events':back,'tools':dict(tools),'manifest':manifests,
     'events_sha256':hashlib.sha256((ROOT/'events.jsonl').read_bytes()).hexdigest()}
(ROOT/'baseline.json').write_text(json.dumps(out,indent=2)+'\n')
lines=['# Baseline detail','', 'Observed attempts, not confirmed filesystem effects. First edit is the first recognized edit relative to first timestamped log event; n/a means unavailable. Runtime is provider result duration_ms, not lease-to-submit. R/S/E/X/O/U/M are mutually exclusive read/search/edit/run/other/unknown/mixed categories.','',
       '| Program | Log | Calls | R | S | E | X | O | U | M | First edit s | Provider runtime s |',
       '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
for r in rows:
    cs=r['categories']; ds=[x['duration_ms']/1000 for x in r['results'] if 'duration_ms' in x]
    lines.append('| '+' | '.join(map(str,[r['program'],r['log'],r['calls'],*[cs.get(k,0) for k in ('read','search','edit','run','other','unknown','mixed')],r['first_recognized_edit_since_first_event_s'] if r['first_recognized_edit_since_first_event_s'] is not None else 'n/a',ds[-1] if ds else 'n/a']))+' |')
lines+=['','## Hub lease windows','', 'First-file delay is heartbeat receipt minus lease time. It may include a failed edit or a temporary file. Repeated leases and cross-node takeovers are separate rows; no zero is substituted for missing calls.','',
        '| Task | Program / node | Lease epoch | Submitted after s | Observed calls | First files after s |',
        '|---|---|---:|---:|---:|---:|']
for r in hub:
    for i,start in enumerate(r['leases']):
        end=r['leases'][i+1] if i+1<len(r['leases']) else float('inf')
        acts=[e for e in ev if e['event']=='agent_activity' and e.get('task')==r['task'] and e.get('node')==r['node'] and start<=e['t']<end]
        subs=[t-start for t in r['submissions'] if start<=t<end]
        fs=[e['t']-start for e in acts if e.get('files')]
        if not acts and not subs: continue
        lines.append('| '+' | '.join(map(str,[r['task'],r['program']+' / '+r['node'],start,subs[-1] if subs else 'n/a',sum(e.get('calls',0) for e in acts) if acts else 'n/a',fs[0] if fs else 'n/a']))+' |')
lines+=['','## Sent back attribution','', '| Task | Last submitted program / node before return | Reason |','|---|---|---|']
for e in back:
    prior=[x for x in ev if x['event']=='submitted' and x.get('task')==e['task']+'.do' and x['t']<=e['t']]
    who=prior[-1].get('node') if prior else None
    reason='conflict' if 'conflicts in' in ' '.join(e.get('why',[])) else 'check' if 'the check' in ' '.join(e.get('why',[])) else 'other'
    lines.append(f"| {e['task']} | {team.get(who,{}).get('agent','unknown')} / {who} | {reason} |")
(ROOT/'baseline-tables.md').write_text('\n'.join(lines)+'\n')
print(json.dumps(totals,indent=2))
print('TOOLS',json.dumps(dict(tools)))
print('EXAMPLES',json.dumps([r for r in hub if r['task'] in ('T017.do','T046.do')]))
