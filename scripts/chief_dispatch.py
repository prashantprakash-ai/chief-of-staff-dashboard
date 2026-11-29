#!/usr/bin/env python3
"""Cost-ordered router: code (free) -> haiku -> sonnet. Opus never auto-picked. Model agents get only Read, Grep and Glob."""
import json,os,re,subprocess,sys,threading,time,uuid
B=os.environ.get('CHIEF_HOME') or os.path.dirname(os.path.dirname(os.path.abspath(__file__))); D=B+'/dashboard'; Q=D+'/tasks.json'; L=D+'/logs'; os.makedirs(L,exist_ok=True)
lock=threading.Lock()
def load():
    try:
        with open(Q) as f: return json.load(f)
    except Exception: return []
def save(t):
    with open(Q+'.tmp','w') as f: json.dump(t,f,indent=1)
    os.replace(Q+'.tmp',Q)
def cfg(): return json.load(open(D+'/runbooks.json'))
def route(text):
    t=text.lower()
    for r in cfg()['runbooks']:
        if any(m in t for m in r['match']): return 0,'code',r['cmd']
    if re.search(r'\b(build|implement|fix|debug|refactor|research|analy[sz]e|design|review)\b',t): return 2,'sonnet',None
    return 1,'haiku',None
def used():
    day=time.strftime('%Y-%m-%d'); ts=[x for x in load() if x['tier']>0 and x['created'][:10]==day and x['status']!='blocked']
    return len(ts),sum(1 for x in ts if x['tier']==2)
def _upd(i,**k):
    with lock:
        ts=load()
        for x in ts:
            if x['id']==i: x.update(k)
        save(ts)
def _run(t):
    _upd(t['id'],status='running'); log=f"{L}/{t['id']}.log"
    try:
        cmd=['bash','-lc',t['cmd']] if t['tier']==0 else ['claude','-p','--model',t['model'],'--tools','Read,Grep,Glob','--allowedTools','Read Grep Glob','--no-session-persistence','--output-format','json']
        r=subprocess.run(cmd,cwd=B,input=t['text'] if t['tier']>0 else None,capture_output=True,text=True,timeout=cfg()['budget']['timeout_sec']); out=r.stdout
        if t['tier']>0:
            try: j=json.loads(out); out=j.get('result',out); _upd(t['id'],cost_usd=j.get('total_cost_usd'))
            except Exception: pass
        open(log,'w').write(out+r.stderr)
        _upd(t['id'],status='done' if r.returncode==0 else 'failed',summary=out.strip()[:600],finished=time.strftime('%H:%M:%S'))
    except Exception as e: _upd(t['id'],status='failed',summary=str(e)[:200])
def add(text,wait=False):
    tier,model,cmd=route(text); n,s=used(); b=cfg()['budget']
    t=dict(id=uuid.uuid4().hex[:8],text=text,tier=tier,model=model,cmd=cmd,created=time.strftime('%Y-%m-%dT%H:%M:%S'),status='queued')
    if tier>0 and (n>=b['max_model_runs_per_day'] or (tier==2 and s>=b['max_sonnet_per_day'])):
        t['status']='blocked'; t['summary']=f'Daily cap reached ({n} model runs, {s} sonnet). Raise it in dashboard/runbooks.json.'
    with lock: ts=load(); ts.append(t); save(ts)
    if t['status']=='queued':
        th=threading.Thread(target=_run,args=(t,),daemon=not wait); th.start()
        if wait: th.join()
    return t
def stats():
    n,s=used(); b=cfg()['budget']; return dict(runs=n,sonnet=s,max_runs=b['max_model_runs_per_day'],max_sonnet=b['max_sonnet_per_day'])
if __name__=='__main__':
    t=add(' '.join(sys.argv[1:]),True); print(t['id'],t['model'],t['status'])
