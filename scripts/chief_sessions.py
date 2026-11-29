#!/usr/bin/env python3
"""Per-session board: state, what it waits on, mode, deep link. Zero model tokens. Read-only on agent state."""
import glob,json,os,re,shutil,sqlite3,tempfile,time
H=os.path.expanduser('~'); CS=H+'/Library/Application Support/Claude/claude-code-sessions'
WINDOW=7*86400; LIVE=120
def clean(s,n=200): return re.sub(r'[\x00-\x1f\x7f]+',' ',str(s or '')).strip()[:n]
def _state(d,now):
    t=(d.get('lastActivityAt') or 0)/1000; edge=(d.get('lastTurnEdgeAt') or 0)/1000; p=d.get('postTurnSummary') or {}
    fresh=bool(p) and d.get('postTurnSummaryFor')==d.get('lastAssistantUuid')
    need=clean(p.get('needs_action')) if fresh else ''; detail=clean(p.get('status_detail')) if fresh else ''
    if d.get('interruptedAwaitingPerson'): return 'waiting',clean(d.get('interruptedAwaitingPerson')) or 'your answer',t
    working=(now-t<300 and (not edge or t-edge>5)) or now-t<LIVE and not fresh
    if working: return 'working','',t
    cat=p.get('status_category') if fresh else None
    if cat=='blocked' or need: return 'waiting',need or detail or 'your input',t
    if cat=='review_ready': return 'review',detail,t
    if cat=='completed': return 'done',detail,t
    return 'idle','',t
def desktop(now):
    rows,titles=[],{}
    for f in glob.glob(CS+'/*/*/local_*.json'):
        try:
            if now-os.path.getmtime(f)>WINDOW: continue
            d=json.load(open(f))
        except Exception: continue
        if d.get('isArchived'): continue
        titles[d.get('sessionId')]=clean(d.get('title'),80)
        st,w,t=_state(d,now)
        if now-t>WINDOW: continue
        sp=d.get('spawnedFrom') or {}
        rows.append(dict(id=d.get('sessionId'),cli_id=d.get('cliSessionId'),agent='claude-desktop',title=clean(d.get('title'),90) or 'Untitled',cwd=d.get('cwd'),
          model=d.get('model'),t=t,state=st,waiting_on=w,mode='proactive' if d.get('scheduledTaskId') else 'reactive',
          delegated_by=sp.get('sessionId'),link='claude://code/continue?session='+str(d.get('sessionId')),
          resume='cd "%s" && claude --resume %s'%(d.get('cwd'),d.get('cliSessionId'))))
    for r in rows:
        if r['delegated_by']: r['delegated_by']=titles.get(r['delegated_by'])
    return rows
def codex(now):
    rows=[]
    try:
        td=tempfile.mkdtemp()
        for x in ('','-wal','-shm'):
            f=H+'/.codex/state_5.sqlite'+x
            if os.path.exists(f): shutil.copy(f,td+'/s.sqlite'+x)
        c=sqlite3.connect(td+'/s.sqlite')
        for i,t,cwd,u,src,m in c.execute("select id,coalesce(nullif(name,''),nullif(title,''),preview),cwd,updated_at,source,model from threads where archived=0 and updated_at>? order by updated_at desc limit 40",(now-WINDOW,)):
            sub=src.startswith('{')
            rows.append(dict(id='codex_'+i,cli_id=i,agent='codex',title=clean((t or '').split('\n')[0],90) or 'Untitled',cwd=cwd,model=m,t=u,
              state='working' if now-u<LIVE else 'idle',waiting_on='',mode='proactive' if src=='exec' else 'reactive',
              delegated_by='another Codex thread' if sub else None,link='',resume='codex resume '+i))
        shutil.rmtree(td,ignore_errors=True)
    except Exception: pass
    return rows
ORDER={'waiting':0,'working':1,'review':2,'done':3,'idle':4}
def collect(now=None):
    now=now or time.time()
    if os.environ.get('CHIEF_DEMO'):
        import demo_data; rows=demo_data.sessions(now)
    else: rows=desktop(now)+codex(now)
    rows.sort(key=lambda r:(ORDER[r['state']],-r['t'])); return rows
if __name__=='__main__':
    for r in collect()[:12]: print(r['state'],r['mode'],r['agent'],r['title'][:40],'|',r['waiting_on'][:60])
