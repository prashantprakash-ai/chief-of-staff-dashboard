#!/usr/bin/env python3
"""Voice/chat brain. Order: local code (free) -> Claude Code Haiku (Sonnet on request), limited to Read, Grep and Glob. Opus never used."""
import json,os,re,subprocess,sys,time
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import chief,chief_dispatch as cd,chief_alerts as ca,threading
B=cd.B; D=cd.D; SF=D+'/voice_session.json'; LF=D+'/voice_log.json'
APPS={'ChatGPT','Claude','Visual Studio Code','Terminal'}
OWNER=os.environ.get('CHIEF_OWNER','the user')
ALIAS={'claude-desktop':['claude code','claude desktop','claude app','claude'],'claude-cli':['terminal','cli','command line'],
 'claude-web':['claude web','claude.ai','web claude'],'codex':['codex'],
 'copilot':['copilot','vs code','vscode','visual studio'],'chatgpt':['chatgpt','chat gpt']}
SYS=(f"You are {OWNER}'s chief of staff, speaking aloud. Reply in one to three short, natural spoken sentences. "
     "No markdown, no lists, no code blocks, no emoji. Be warm and direct. You are read-only: never claim to have changed anything. "
     "If a task needs edits or deep work, say it should go to an agent and name which one.")
def reg(): return {a['id']:a for a in json.load(open(D+'/registry.json'))['agents']}
def find_agent(t):
    t=t.lower()
    for i,names in sorted(ALIAS.items(),key=lambda kv:-max(len(n) for n in kv[1])):
        if any(n in t for n in sorted(names,key=len,reverse=True)): return i
def open_agent(i):
    """Returns dict(ok,msg,url). URLs are opened client-side; apps are opened here."""
    a=reg().get(i)
    if not a: return dict(ok=False,msg='I do not know that agent.')
    app=a.get('app'); link=a.get('link') or ''
    if app in APPS:
        subprocess.run(['open','-a',app]); return dict(ok=True,msg=f"Opening {a['name']}.")
    if link.startswith('claude://'):
        subprocess.run(['open','-a','Claude']); return dict(ok=True,msg=f"Opening {a['name']}.")
    if link.startswith('http'): return dict(ok=True,msg=f"Opening {a['name']}.",url=link)
    return dict(ok=False,msg=f"{a['name']} has no app or link I can open. Open it yourself, or tell me how you start it.")
LOCK=threading.RLock()
def _count():
    try:
        with open(LF) as f: return json.load(f)
    except Exception: return {}
def _write(l):
    with LOCK:
        tmp=LF+'.tmp'
        with open(tmp,'w') as f: json.dump(l,f)
        os.replace(tmp,LF)
def _incr(key):
    with LOCK:
        l=_count(); l[key]=l.get(key,0)+1; _write(l); return l[key]
def _bump(): return _incr(time.strftime('%Y-%m-%d'))
def used(): return _count().get(time.strftime('%Y-%m-%d'),0)
def status_line():
    d=chief.collect(); act=[a['name'] for a in d['agents'] if a['status']=='active']; loops=[x for x in d['attention'] if x['kind']=='loop']
    s=(f"{len(act)} of {len(d['agents'])} agents are active"+(f": {', '.join(act)}." if act else "."))
    if loops: s+=f" You have {len(loops)} open loops. First: {loops[0]['text'].split(':')[0][:80]}."
    return s
PENDING={}
MAX_DISPATCH=5
STOP={'the','a','an','session','agent','one','my','to','that','please','and','of','for'}
def _words(x): return {w for w in re.findall(r'[a-z0-9]+',x.lower()) if w not in STOP}
def find_session(q):
    qs=_words(q); best=[]
    for s in ca.data()['sessions']:
        if s['agent']!='claude-desktop': continue
        sc=len(qs&_words(s['title']))
        if sc: best.append((sc,s['t'],s))
    best.sort(key=lambda x:(-x[0],-x[1]))
    if not best: return None,[]
    if len(best)>1 and best[0][0]==best[1][0]: return None,[b[2]['title'] for b in best[:3]]
    return best[0][2],[]
def short(s): return ' '.join([w for w in re.findall(r'[a-z0-9]+',s['title'].lower()) if w not in STOP][:2])
def _dispatch(s,text):
    try:
        if not s.get('cli_id') or not s.get('cwd'): raise ValueError('session has no resume id or folder')
        r=subprocess.run(['claude','-p','--resume',s['cli_id'],'--max-turns','4'],input=text,cwd=s['cwd'],capture_output=True,text=True,timeout=cd.cfg()['budget']['timeout_sec'])
        out=(r.stdout or r.stderr).strip()[:400] or 'no output'; ok=r.returncode==0
    except Exception as e: out=str(e)[:200]; ok=False
    with cd.lock:
        ts=cd.load(); ts.append(dict(id=os.urandom(4).hex(),text='to '+s['title'][:40]+': '+text[:80],tier=1,model=str(s.get('model') or 'session'),cmd='',created=time.strftime('%Y-%m-%dT%H:%M:%S'),status='done' if ok else 'failed',summary=out[:600])); cd.save(ts)
    ca.push('done' if ok else 'failed',s['title'],(f"{s['title']} replied: " if ok else f"{s['title']} could not finish: ")+out[:200],speak=True)
def stage(sid,text):
    """UI path: stage a reply to one session. Nothing is sent until confirm_pending()."""
    text=(text or '').strip()[:800]
    s=next((x for x in ca.data()['sessions'] if x['id']==sid),None)
    if not s or s['agent']!='claude-desktop': return dict(ok=False,reply='That session cannot take replies from here.')
    if not text: return dict(ok=False,reply='Say or type something first.')
    if s['state']=='working': return dict(ok=False,reply=f"{s['title']} is working right now. Wait until it finishes.")
    if 'opus' in str(s.get('model') or '').lower(): return dict(ok=False,reply=f"{s['title']} runs on Opus. Open it and reply yourself.")
    nonce=os.urandom(6).hex()
    with LOCK: PENDING['p']=dict(s=s,text=text,phrase='send to '+short(s),exp=time.time()+120,nonce=nonce)
    return dict(ok=True,reply=f"Send to {s['title']} on {s.get('model') or 'its own model'}? This resumes that session.",title=s['title'],nonce=nonce)
def confirm_pending(nonce=None):
    """UI path. The button must present the nonce stage() returned, so it can only confirm the reply it staged."""
    return _confirm(nonce=nonce) if nonce else dict(reply='Nothing to confirm, or it expired. Nothing was sent.')
def _confirm(phrase=None,nonce=None):
    """Look up, check, pop and count the pending reply under one lock, so it can be sent at most once."""
    key='dispatch_'+time.strftime('%Y-%m-%d')
    with LOCK:
        p=PENDING.get('p')
        ok=p and ((nonce is not None and p.get('nonce')==nonce) or (nonce is None and phrase==p['phrase']))
        if not ok: return dict(reply='Nothing to confirm, or that is not the right phrase. Nothing was sent.',source='code')
        PENDING.pop('p',None); s=p['s']
        cur=next((x for x in ca.data()['sessions'] if x['id']==s['id']),s) if s.get('id') else s
        if cur['state']=='working': return dict(reply=f"{s['title']} started working in the meantime. Nothing was sent.",source='code')
        if _count().get(key,0)>=MAX_DISPATCH: return dict(reply=f'Daily limit of {MAX_DISPATCH} session replies reached. Nothing was sent.',source='code')
        _incr(key)
    threading.Thread(target=_dispatch,args=(s,p['text']),daemon=True).start()
    return dict(reply=f"Sent to {s['title']}. I'll tell you when it answers.",source='code')
def waiting_line():
    w=[s for s in ca.data()['sessions'] if s['state']=='waiting']
    if not w: return 'Nothing is waiting on you right now.'
    return f"{len(w)} waiting on you. "+' '.join(f"{s['title']}: {s['waiting_on']}." for s in w[:4])
def local(t):
    l=t.lower().strip(' .!?')
    if re.search(r'\b(new (chat|conversation)|start over|reset)\b',l):
        try: os.remove(SF)
        except OSError: pass
        return dict(reply='Fresh start. What do you need?',source='code')
    now=time.time()
    with LOCK:
        for k in [k for k,v in list(PENDING.items()) if v['exp']<now]: PENDING.pop(k,None)
    m=re.match(r'^confirm\s+(.+)$',l)
    if m: return _confirm(phrase=m.group(1).strip())
    m=re.match(r'^(?:please )?(?:tell|ask|answer|reply to|message)\s+(.+?)\s+(?:to|that|:)\s+(.+)$',t.strip(),re.I)
    if m:
        if re.match(r'^(me|us|you)\b',m.group(1).strip().lower()): s,amb=None,[]; m=None
    if m:
        s,amb=find_session(m.group(1))
        if not s and not amb: m=None
    if m:
        if not s: return dict(reply=('That matches several sessions: '+'; '.join(amb)+'. Say it again with more of the name.') if amb else 'I could not find a Claude session with that name.',source='code')
        if s['state']=='working': return dict(reply=f"{s['title']} is working right now. Wait until it finishes so two writers don't collide.",source='code')
        if 'opus' in str(s.get('model') or '').lower(): return dict(reply=f"{s['title']} runs on Opus, so I will not send to it from here. Open it and reply yourself.",source='code')
        with LOCK: PENDING['p']=dict(s=s,text=m.group(2).strip()[:800],phrase='send to '+short(s),exp=now+120)
        return dict(reply=f"I will send to {s['title']}, in {os.path.basename(s['cwd'] or '')}: {m.group(2).strip()[:160]}. This resumes that session on {s.get('model') or 'its own model'}. Say: confirm {PENDING['p']['phrase']}.",source='code')
    if re.search(r"\b(waiting|need(s)? (me|my|a)|blocked|who needs|what needs)\b",l): return dict(reply=waiting_line(),source='code')
    m=re.match(r'^(please )?(open|launch|start|go to|show me)\b(.*)$',l)
    if m:
        i=find_agent(m.group(3))
        if i: r=open_agent(i); return dict(reply=r['msg'],source='code',url=r.get('url'))
    if re.search(r"\b(status|what'?s (going on|happening|up)|how are (my )?agents|who'?s (active|working)|brief me|report)\b",l):
        return dict(reply=status_line(),source='code')
    return None
def _claude(text,model,sid):
    cmd=['claude','-p','--model',model,'--tools','Read,Grep,Glob','--allowedTools','Read Grep Glob','--max-turns','3','--output-format','json','--append-system-prompt',SYS]
    if sid: cmd+=['--resume',sid]
    r=subprocess.run(cmd,input=text,cwd=B,capture_output=True,text=True,timeout=cd.cfg()['budget']['timeout_sec'])
    return json.loads(r.stdout)
def turn(text):
    text=(text or '').strip()[:1000]
    if not text: return dict(reply='',source='code')
    r=local(text)
    if r: return r
    cap=cd.cfg()['budget'].get('max_voice_turns_per_day',40)
    if used()>=cap: return dict(reply=f"I've used today's {cap} voice turns. Raise the limit in runbooks.json, or type a task instead.",source='code')
    model='sonnet' if re.search(r'\b(use sonnet|think harder|dig deeper)\b',text.lower()) else 'haiku'
    try:
        with open(SF) as f: sj=json.load(f)
        sid=sj.get('id') if sj.get('n',0)<10 else None
    except Exception: sj={}; sid=None
    first=text if sid else f"Context (live, free): {status_line()}\n\n{OWNER} says: {text}"
    _bump()
    try:
        try: j=_claude(first,model,sid)
        except subprocess.TimeoutExpired: raise
        except Exception:
            if not sid: raise
            sid=None; j=_claude(f"Context: {status_line()}\n\n{OWNER} says: {text}",model,None)
        with open(SF,'w') as f: json.dump({'id':j.get('session_id'),'n':(sj.get('n',0)+1) if sid else 1},f)
        return dict(reply=(j.get('result') or '').strip() or 'I have nothing to add.',source=model,cost=j.get('total_cost_usd'))
    except Exception as e: return dict(reply='I could not reach Claude Code just now.',source='error',error=str(e)[:200])
if __name__=='__main__': print(json.dumps(turn(' '.join(sys.argv[1:])),indent=1))
