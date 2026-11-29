#!/usr/bin/env python3
"""Chief of Staff app. Localhost only. python3 chief_server.py [port]
Security: Host must be loopback, Origin (if sent) must be this origin, POSTs need the per-launch token."""
import json,os,re,secrets,subprocess,sys
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse,parse_qs
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import chief,chief_dispatch as cd,chief_voice as cv,chief_alerts as ca
APPS=cv.APPS; TOKEN=secrets.token_urlsafe(24); PORT=8765; SID=re.compile(r'^local_[A-Za-z0-9-]{1,64}$')
class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def send(self,code,body,ct):
        b=body.encode() if isinstance(body,str) else body
        self.send_response(code);self.send_header('Content-Type',ct);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(b)
    def host_ok(self):
        return self.headers.get('Host','') in (f'127.0.0.1:{PORT}',f'localhost:{PORT}')
    def post_ok(self):
        o=self.headers.get('Origin')
        return self.host_ok() and (o is None or o in (f'http://127.0.0.1:{PORT}',f'http://localhost:{PORT}')) and secrets.compare_digest(self.headers.get('X-Chief-Token',''),TOKEN)
    def do_GET(self):
        if not self.host_ok(): return self.send(403,'forbidden','text/plain')
        u=urlparse(self.path); p=u.path
        if p=='/api/data': d=ca.data(); d=dict(d,budget=cd.stats(),muted=ca.state['muted']); return self.send(200,json.dumps(d),'application/json')
        if p=='/api/alerts':
            try: since=int(parse_qs(u.query).get('since',['0'])[0])
            except ValueError: since=0
            a,seq=ca.alerts(since); return self.send(200,json.dumps(dict(alerts=a,seq=seq)),'application/json')
        if p=='/api/tasks': return self.send(200,json.dumps(cd.load()[-20:][::-1]),'application/json')
        if p=='/': return self.send(200,open(chief.R+'/template.html').read().replace('__TOKEN__',TOKEN),'text/html; charset=utf-8')
        self.send(404,'not found','text/plain')
    def body(self):
        n=min(int(self.headers.get('Content-Length',0) or 0),20000)
        try: return json.loads(self.rfile.read(n) or b'{}')
        except Exception: return {}
    def do_POST(self):
        if not self.post_ok(): return self.send(403,'forbidden','text/plain')
        u=urlparse(self.path); q=parse_qs(u.query)
        if u.path=='/api/open':
            if q.get('agent'): return self.send(200,json.dumps(cv.open_agent(q['agent'][0])),'application/json')
            if q.get('session') and SID.match(q['session'][0]):
                subprocess.run(['open','claude://code/continue?session='+q['session'][0]]); return self.send(200,'{"ok":true}','application/json')
            if q.get('app',[''])[0] in APPS: subprocess.run(['open','-a',q['app'][0]]); return self.send(200,'{"ok":true}','application/json')
        if u.path=='/api/reply': b=self.body(); return self.send(200,json.dumps(cv.stage(str(b.get('sid','')),str(b.get('text','')))),'application/json')
        if u.path=='/api/reply/confirm': return self.send(200,json.dumps(cv.confirm_pending(str(self.body().get('nonce','')))),'application/json')
        if u.path=='/api/voice': return self.send(200,json.dumps(cv.turn(str(self.body().get('text','')))),'application/json')
        if u.path=='/api/mute': ca.state['muted']=bool(self.body().get('muted')); return self.send(200,'{"ok":true}','application/json')
        if u.path=='/api/task': return self.send(200,json.dumps(cd.add(str(self.body().get('text',''))[:1000])),'application/json')
        self.send(400,'bad','text/plain')
if __name__=='__main__':
    PORT=int(sys.argv[1]) if len(sys.argv)>1 else 8765
    ca.start(); print(f'Chief of Staff on http://127.0.0.1:{PORT}'); ThreadingHTTPServer(('127.0.0.1',PORT),H).serve_forever()
