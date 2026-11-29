import json,os,subprocess,sys,threading,time,unittest,urllib.request,urllib.error
import tempfile
_T=tempfile.mkdtemp(); os.makedirs(_T+'/dashboard',exist_ok=True)
import shutil; shutil.copy(os.path.join(os.path.dirname(__file__),'..','dashboard','registry.json'),_T+'/dashboard/'); shutil.copy(os.path.join(os.path.dirname(__file__),'..','dashboard','runbooks.json'),_T+'/dashboard/'); shutil.copy(os.path.join(os.path.dirname(__file__),'..','dashboard','template.html'),_T+'/dashboard/')
os.environ['CHIEF_HOME']=_T; os.environ.setdefault('CHIEF_DEMO','1')
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..','scripts'))
import chief,chief_dispatch as cd,chief_server,chief_sessions as cs,chief_alerts as ca,chief_voice as cv
from http.server import ThreadingHTTPServer
NOW=1_800_000_000
def sess(**k):
    d=dict(lastActivityAt=(NOW-4000)*1000,lastTurnEdgeAt=(NOW-4000)*1000,lastAssistantUuid='u1',postTurnSummaryFor='u1',postTurnSummary={})
    d.update(k); return d
class T(unittest.TestCase):
    def test_route_tiers(self):
        self.assertEqual(cd.route('git status')[:2],(0,'code'))
        self.assertEqual(cd.route('summarize my notes')[:2],(1,'haiku'))
        self.assertEqual(cd.route('fix the login bug')[:2],(2,'sonnet'))
    def test_never_opus_or_write(self):
        src=open(cd.__file__).read(); self.assertIn("'Read Grep Glob'",src); self.assertIn("'--tools','Read,Grep,Glob'",src); self.assertNotIn('Edit Write',src)
        self.assertIn("'--tools','Read,Grep,Glob'",open(cv.__file__).read())
        self.assertNotIn("model='opus'",open(cv.__file__).read())
    def test_collect_shape(self):
        d=chief.collect(); ids={a['id'] for a in d['agents']}
        self.assertEqual(ids,{a['id'] for a in json.load(open(chief.R+'/registry.json'))['agents']})
        for a in d['agents']: self.assertEqual(len(a['spark']),48); self.assertIn(a['status'],('active','recent','idle','unknown'))
        self.assertIn('sessions',d)
    def test_state_logic(self):
        st=lambda **k:cs._state(sess(**k),NOW)[0]
        self.assertEqual(st(),'idle')
        self.assertEqual(st(postTurnSummary=dict(status_category='blocked',needs_action='pick A or B')),'waiting')
        self.assertEqual(cs._state(sess(postTurnSummary=dict(status_category='blocked',needs_action='pick A or B')),NOW)[1],'pick A or B')
        self.assertEqual(st(postTurnSummary=dict(status_category='review_ready')),'review')
        self.assertEqual(st(postTurnSummary=dict(status_category='completed')),'done')
        self.assertEqual(st(interruptedAwaitingPerson='permission'),'waiting')
        self.assertEqual(st(lastActivityAt=(NOW-10)*1000,lastTurnEdgeAt=(NOW-100)*1000),'working')
        # stale summary must be ignored
        self.assertEqual(st(postTurnSummaryFor='old',postTurnSummary=dict(status_category='blocked',needs_action='x')),'idle')
    def test_clean_strips_control(self):
        self.assertEqual(cs.clean('a\x00b\x1b[0m\nc'),'a b [0m c')
    def test_alert_transitions(self):
        ca.ALERTS.clear(); ca.PREV.clear(); ca.STABLE.clear(); ca.state['muted']=True
        notes=[]; ca.notify=lambda *a,**k:notes.append(a)
        def fake(st):
            return dict(sessions=[dict(id='s1',title='Job',state=st,waiting_on='your pick' if st=='waiting' else '')],attention=[])
        seq=['working','working','waiting','waiting','done','done']
        for s in seq:
            ca.data=lambda s=s:fake(s); ca.tick()
        kinds=[a['kind'] for a in ca.ALERTS]
        self.assertEqual(kinds,['waiting','done'])
        self.assertTrue(ca.ALERTS[0]['speak']); self.assertFalse(ca.ALERTS[1]['speak'])
    def test_working_to_idle_alerts(self):
        ca.ALERTS.clear(); ca.PREV.clear(); ca.STABLE.clear(); ca.notify=lambda *a,**k:None
        for st in ['working','working','idle','idle','done','done']:
            ca.data=lambda st=st:dict(sessions=[dict(id='s2',title='X',state=st,waiting_on='')],attention=[]); ca.tick()
        self.assertEqual([a['kind'] for a in ca.ALERTS],['done'])
    def test_notify_uses_argv(self):
        src=open(ca.__file__).read(); self.assertIn("'on run argv'",src); self.assertNotIn('f"display',src)
    def test_voice_dispatch_flow(self):
        import tempfile; from unittest import mock
        td=tempfile.mkdtemp(); sent=[]
        s=dict(id='local_1',title='Billing migration',state='idle',cwd='/tmp',cli_id='x',agent='claude-desktop',t=1,model='claude-sonnet')
        with mock.patch.object(cv,'LF',td+'/v.json'),mock.patch.object(cv,'_dispatch',lambda s,t:sent.append((s['title'],t))),\
             mock.patch.object(cv,'find_session',lambda q:(s,[])),mock.patch.object(ca,'data',lambda:dict(sessions=[s],attention=[])):
            cv.PENDING.clear()
            r=cv.local('tell billing to draft the rollback plan')
            self.assertIn('confirm send to',r['reply']); self.assertEqual(sent,[])
            r=cv.local('confirm send to wrong'); self.assertIn('Nothing was sent',r['reply']); self.assertEqual(sent,[])
            cv._bump()   # a voice turn must not reset the dispatch cap
            r=cv.local('confirm '+cv.PENDING['p']['phrase']); time.sleep(.2)
            self.assertEqual(sent,[('Billing migration','draft the rollback plan')])
            self.assertEqual(cv._count()['dispatch_'+time.strftime('%Y-%m-%d')],1)
            cv._bump(); self.assertEqual(cv._count()['dispatch_'+time.strftime('%Y-%m-%d')],1)
            s['state']='working'; r=cv.local('tell billing to do x'); self.assertIn('working right now',r['reply']); self.assertNotIn('p',cv.PENDING)
            s['state']='idle'; s['model']='claude-opus-5'; r=cv.local('tell billing to do x'); self.assertIn('Opus',r['reply']); self.assertNotIn('p',cv.PENDING)
            s['model']='sonnet'; cv.local('tell billing to do y'); s['state']='working'
            r=cv.local('confirm '+cv.PENDING['p']['phrase']); self.assertIn('meantime',r['reply'])
            s['state']='idle'; cv.local('tell billing to do z'); cv.PENDING['p']['exp']=0
            r=cv.local('confirm send to billing migration'); self.assertIn('Nothing',r['reply'])
            self.assertIsNone(cv.local('tell me what to do next'))
            cv._write({'dispatch_'+time.strftime('%Y-%m-%d'):5}); cv.local('tell billing to go')
            r=cv.local('confirm '+cv.PENDING['p']['phrase']); self.assertIn('Daily limit',r['reply'])
    def test_ui_reply_stage(self):
        from unittest import mock
        s=dict(id='local_1',title='Billing',state='idle',cwd='/tmp',cli_id='x',agent='claude-desktop',t=1,model='sonnet')
        with mock.patch.object(ca,'data',lambda:dict(sessions=[s],attention=[])),mock.patch.object(cv,'_dispatch',lambda *a:None):
            cv.PENDING.clear()
            self.assertFalse(cv.stage('nope','hi')['ok']); self.assertFalse(cv.stage('local_1','')['ok'])
            s['state']='working'; self.assertFalse(cv.stage('local_1','hi')['ok']); s['state']='idle'
            s['model']='opus'; self.assertFalse(cv.stage('local_1','hi')['ok']); s['model']='sonnet'
            self.assertTrue(cv.stage('local_1','hi')['ok']); self.assertIn('p',cv.PENDING)
            cv.PENDING.clear(); self.assertIn('Nothing',cv.confirm_pending()['reply'])
    def test_confirm_needs_the_staged_nonce_and_sends_once(self):
        from unittest import mock
        sent=[]; a=dict(id='local_a',title='Alpha',state='idle',cwd='/tmp',cli_id='x',agent='claude-desktop',t=1,model='sonnet')
        b=dict(id='local_b',title='Beta',state='idle',cwd='/tmp',cli_id='y',agent='claude-desktop',t=1,model='sonnet')
        td=tempfile.mkdtemp()
        with mock.patch.object(cv,'LF',td+'/v.json'),mock.patch.object(cv,'_dispatch',lambda s,t:sent.append((s['title'],t))),\
             mock.patch.object(ca,'data',lambda:dict(sessions=[a,b],attention=[])),mock.patch.object(cv,'find_session',lambda q:(b,[])):
            cv.PENDING.clear()
            na=cv.stage('local_a','hello a')['nonce']
            cv.local('tell beta to say hi')                       # a spoken request replaces the pending reply
            self.assertIn('Nothing',cv.confirm_pending(na)['reply']); self.assertEqual(sent,[])   # A's button cannot send B's text
            cv.PENDING.clear(); na=cv.stage('local_a','hello a')['nonce']
            self.assertIn('Nothing',cv.confirm_pending('wrong')['reply']); self.assertIn('Nothing',cv.confirm_pending('')['reply'])
            import threading as th; res=[]
            ts=[th.Thread(target=lambda:res.append(cv.confirm_pending(na)['reply'])) for _ in range(8)]
            [x.start() for x in ts]; [x.join() for x in ts]; time.sleep(.2)
            self.assertEqual(sent,[('Alpha','hello a')])           # eight concurrent confirms, one message
            self.assertEqual(cv._count()['dispatch_'+time.strftime('%Y-%m-%d')],1)
    def test_prompts_go_on_stdin_not_argv(self):
        for f in (cd.__file__,cv.__file__):
            src=open(f).read(); self.assertNotIn("'claude','-p',t['text']",src); self.assertNotIn("'claude','-p',text",src)
        self.assertIn("input=text",open(cv.__file__).read()); self.assertIn("input=t['text']",open(cd.__file__).read())
    def test_short(self):
        self.assertEqual(cv.short(dict(title='The billing and migration')),'billing migration')
    def test_server_security(self):
        s=ThreadingHTTPServer(('127.0.0.1',0),chief_server.H); p=s.server_address[1]; chief_server.PORT=p
        threading.Thread(target=s.serve_forever,daemon=True).start()
        base=f'http://127.0.0.1:{p}'
        def req(path,method='GET',hdr=None,body=None):
            r=urllib.request.Request(base+path,method=method,headers=hdr or {},data=body)
            try: return urllib.request.urlopen(r).status,urllib.request.urlopen(r).read().decode()
            except urllib.error.HTTPError as e: return e.code,''
        c,h=req('/'); self.assertEqual(c,200); self.assertIn('Chief of Staff',h); self.assertNotIn('__TOKEN__',h)
        c,d=req('/api/data'); self.assertEqual(c,200); self.assertIn('sessions',json.loads(d))
        self.assertEqual(req('/api/alerts?since=0')[0],200)
        self.assertEqual(req('/api/open?app=Claude','POST')[0],403)                      # no token
        tok=chief_server.TOKEN
        self.assertEqual(req('/api/open?app=Evil','POST',{'X-Chief-Token':tok})[0],400) # not allowlisted
        self.assertEqual(req('/api/mute','POST',{'X-Chief-Token':tok,'Origin':'http://evil.com'},b'{}')[0],403)
        self.assertEqual(req('/api/mute','POST',{'X-Chief-Token':'bad'},b'{}')[0],403)
        self.assertEqual(req('/api/open?session=local_x;rm','POST',{'X-Chief-Token':tok})[0],400)
        self.assertEqual(req('/api/mute','POST',{'X-Chief-Token':tok},b'{"muted":true}')[0],200)
        self.assertTrue(ca.state['muted']); ca.state['muted']=False
        # bad Host
        r=urllib.request.Request(base+'/api/data',headers={'Host':'evil.com'})
        with self.assertRaises(urllib.error.HTTPError) as e: urllib.request.urlopen(r)
        self.assertEqual(e.exception.code,403)
        s.shutdown()
    def test_code_task_runs(self):
        t=cd.add('disk usage',True); time.sleep(.2); self.assertEqual(t['model'],'code'); self.assertEqual([x for x in cd.load() if x['id']==t['id']][0]['status'],'done')
    def test_js_parses(self):
        h=open(chief.R+'/template.html').read(); js=h.split('<script>')[1].split('</script>')[0]
        open(_T+'/_ui.js','w').write('new Function('+json.dumps(js)+')')
        self.assertEqual(subprocess.run(['node',_T+'/_ui.js']).returncode,0)
unittest.main(verbosity=1)
