#!/usr/bin/env python3
"""Chief of staff collector. Zero model tokens. collect() -> dict used by the server."""
import json,glob,os,re,shutil,sqlite3,subprocess,tempfile,time
H=os.path.expanduser('~'); B=os.environ.get('CHIEF_HOME') or os.path.dirname(os.path.dirname(os.path.abspath(__file__))); R=B+'/dashboard'
DEMO=bool(os.environ.get('CHIEF_DEMO'))
def _reg(): return json.load(open(R+'/registry.json'))['agents']
def status(t,now):
    if t is None: return 'unknown'
    a=now-t; return 'active' if a<900 else 'recent' if a<86400 else 'idle'
def bins(ts,now,n=48):
    b=[0]*n
    for t in ts:
        i=int((now-t)//3600)
        if 0<=i<n: b[n-1-i]+=1
    return b
def codex(now):
    items,ts,tok7=[],[],0
    try:
        td=tempfile.mkdtemp()
        for x in ('','-wal','-shm'):
            f=H+'/.codex/state_5.sqlite'+x
            if os.path.exists(f): shutil.copy(f,td+'/s.sqlite'+x)
        c=sqlite3.connect(td+'/s.sqlite')
        for i,t,cwd,u,tok,m in c.execute("select id,coalesce(nullif(name,''),nullif(title,''),preview),cwd,updated_at,tokens_used,model from threads where source not like '{%' and archived=0 order by updated_at desc limit 400"):
            ts.append(u)
            if now-u<7*86400: tok7+=tok or 0
            if len(items)<8: items.append(dict(title=(t or '').strip().split('\n')[0][:90],cwd=cwd,t=u,model=m,tokens=tok,resume='codex resume '+i))
        shutil.rmtree(td,ignore_errors=True)
    except Exception as e: items=[dict(title='read error: '+str(e)[:80],t=now)]
    return items,ts,tok7
def claude(now):
    rows,ts=[],[]
    for f in glob.glob(H+'/Library/Application Support/Claude/claude-code-sessions/*/*/local_*.json'):
        try: d=json.load(open(f))
        except Exception: continue
        if d.get('isArchived'): continue
        t=d.get('lastActivityAt',0)/1000; ts.append(t)
        rows.append(dict(title=d.get('title'),cwd=d.get('cwd'),t=t,model=d.get('model'),turns=d.get('completedTurns'),resume='cd "%s" && claude --resume %s'%(d.get('cwd'),d.get('cliSessionId'))))
    rows.sort(key=lambda r:-r['t']); return rows[:8],ts,len(rows)
def cli(now):
    rows,ts=[],[]
    for f in glob.glob(H+'/.claude/projects/*/*.jsonl'):
        t=os.path.getmtime(f); ts.append(t)
        rows.append(dict(title=re.sub(r'^-Users-[^-]+-','',os.path.basename(os.path.dirname(f))),t=t,resume='claude --resume '+os.path.basename(f)[:-6]))
    rows.sort(key=lambda r:-r['t']); return rows[:8],ts
def loops():
    try: s=open(os.environ.get('CHIEF_LOOPS_FILE') or B+'/loops.md').read()
    except Exception: return []
    m=re.search(r'## Open loops\n(.*?)(\n## |\Z)',s,re.S)
    return [re.sub(r'\[([^\]]+)\]\([^)]*\)',r'\1',l[2:]).replace('**','')[:200] for l in (m.group(1).splitlines() if m else []) if l.startswith('- ')]
def collect():
    now=time.time()
    if DEMO:
        import demo_data; ps=''; D,tok7=demo_data.sources(now)
    else:
        ps=subprocess.run(['ps','-axo','comm'],capture_output=True,text=True).stdout.lower()
        D={}; D['claude-desktop']=claude(now); c=cli(now); D['claude-cli']=(c[0],c[1],len(c[1]))
        cx=codex(now); D['codex']=(cx[0],cx[1],len(cx[1])); tok7=cx[2]
        lg=glob.glob(H+'/.copilot/logs/*.log'); lt=[os.path.getmtime(f) for f in lg]
        D['copilot']=([dict(title='Copilot CLI log',t=max(lt))] if lt else [],lt,len(lt))
    agents=[]; day=time.strftime('%Y-%m-%d')
    for a in _reg():
        items,ts,n=D.get(a['id'],([],[],0)); t=max(ts) if ts else None
        run=a.get('app','').lower() in ps if a.get('app') else None
        st=status(t,now) if t else ('active' if run else 'idle' if a.get('app') else 'unknown')
        today=sum(1 for x in ts if time.strftime('%Y-%m-%d',time.localtime(x))==day)
        agents.append(dict(a,last_ts=t,status=st,running=run,count=n,today=today,spark=bins(ts,now),items=items[:6]))
    attn=[dict(kind='loop',text=l) for l in loops()]
    for a in agents:
        if a['kind']=='auto' and a['status']=='idle': attn.append(dict(kind='idle',text=a['name']+' has been idle over 24h'))
        if a['kind']=='manual': attn.append(dict(kind='blind',text=a['name']+': not observable from this Mac'))
    import chief_sessions
    ss=chief_sessions.collect(now)
    return dict(sessions=ss,generated=now,agents=agents,attention=attn,codex_tokens_7d=tok7,sessions_today=sum(a['today'] for a in agents))
if __name__=='__main__':
    d=collect(); print([(a['id'],a['status'],a['count'],a['today']) for a in d['agents']],len(d['attention']),d['codex_tokens_7d'])
