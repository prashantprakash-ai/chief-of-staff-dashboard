#!/usr/bin/env python3
"""Cached collector + server-side transition alerts. Zero model tokens. Speaks only when a session newly waits on you."""
import subprocess,threading,time
import chief
lock=threading.Lock(); _c={'t':0,'d':None}; ALERTS=[]; _seq=[0]; PREV={}; STABLE={}; state={'muted':False}
TTL=8
def data():
    with lock:
        if _c['d'] is None or time.time()-_c['t']>TTL:
            d=chief.collect()
            w=[dict(kind='waiting',sid=s['id'],text=f"{s['title']}: waiting on {s['waiting_on']}") for s in d['sessions'] if s['state']=='waiting']
            d['attention']=w+d['attention']; _c['d']=d; _c['t']=time.time()
        return _c['d']
def push(kind,title,text,speak=False):
    with lock:
        _seq[0]+=1; ALERTS.append(dict(id=_seq[0],kind=kind,title=title,text=text,speak=speak,t=time.time())); del ALERTS[:-50]
def alerts(since):
    with lock: return [a for a in ALERTS if a['id']>since],_seq[0]
def notify(title,text,sound):
    """AppleScript gets values through argv, never string interpolation."""
    body='display notification (item 1 of argv) with title (item 2 of argv)'+(' sound name "Glass"' if sound else '')
    try: subprocess.run(['osascript','-e','on run argv','-e',body,'-e','end run',text[:200],title[:80]],timeout=10,capture_output=True)
    except Exception: pass
LABEL={'waiting':'is waiting on you','done':'finished','review':'is ready for review'}
def tick():
    d=data(); seen=set()
    for s in d['sessions']:
        i=s['id']; seen.add(i); st=s['state']
        if PREV.get(i)==st: STABLE[i]=0; continue
        STABLE[i]=STABLE.get(i,0)+1
        if STABLE[i]<2 and i in PREV: continue          # debounce flapping
        old=PREV.get(i); PREV[i]=st; STABLE[i]=0
        if old is None or st not in LABEL and not (old=='working' and st=='idle'): continue   # baseline stays silent
        if old=='idle': continue                                      # cold sessions stay silent
        if st=='idle': push('done',s['title'],f"{s['title']} stopped working",speak=False); continue
        txt=s['waiting_on'] if st=='waiting' else s['waiting_on'] or ''
        push(st,s['title'],(f"{s['title']} {LABEL[st]}"+(f": {txt}" if txt else '')),speak=(st=='waiting'))
        notify(s['title'],f"{LABEL[st]}"+(f": {txt}" if txt else ''),sound=(st=='waiting' and not state['muted']))
def loop():
    while True:
        try: tick()
        except Exception: pass
        time.sleep(20)
def start(): threading.Thread(target=loop,daemon=True).start()
