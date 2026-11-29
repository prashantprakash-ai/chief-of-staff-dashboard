"""Made-up data for CHIEF_DEMO=1, so you can see the board without any real sessions."""
H=3600
def sources(now):
    def ts(*hours_ago): return [now-h*H for h in hours_ago]
    t_desk=ts(0.05,0.3,0.9,1.2,2,3,5,6,7,9,12,14,20,26,30,40)
    t_cli=ts(0.5,1.5,1.6,4,8,9,15,22,35)
    t_cx=ts(2.5,2.6,3,10,11,28,29,45)
    t_cp=ts(6,7,8,30)
    D={
     'claude-desktop':([dict(title='Fix flaky checkout test',cwd='/Users/demo/storefront',t=t_desk[0],model='claude-sonnet-5-5',turns=14,resume='claude --resume demo1')],t_desk,len(t_desk)),
     'claude-cli':([dict(title='storefront',t=t_cli[0],resume='claude --resume demo2')],t_cli,len(t_cli)),
     'codex':([dict(title='Review the rate-limit design',cwd='/Users/demo/api',t=t_cx[0],model='gpt-5',tokens=182000,resume='codex resume demo3')],t_cx,len(t_cx)),
     'copilot':([dict(title='Copilot CLI log',t=t_cp[0])],t_cp,len(t_cp)),
    }
    return D,1_240_000
def sessions(now):
    def r(i,title,cwd,model,mins,state,wait='',mode='reactive',agent='claude-desktop',by=None):
        return dict(id=f'local_demo{i}',cli_id=f'demo{i}',agent=agent,title=title,cwd=cwd,model=model,t=now-mins*60,state=state,waiting_on=wait,
                    mode=mode,delegated_by=by,link='claude://code/continue?session=local_demo%d'%i if agent=='claude-desktop' else '',resume='claude --resume demo%d'%i)
    return [
     r(1,'Draft the billing migration plan','/Users/demo/billing','claude-sonnet-5-5',4,'waiting','which cutover window you prefer'),
     r(2,'Approve the schema change','/Users/demo/storefront','claude-sonnet-5-5',26,'waiting','a yes or no on dropping the legacy column'),
     r(3,'Fix flaky checkout test','/Users/demo/storefront','claude-sonnet-5-5',0.5,'working'),
     r(4,'Upgrade the transcript pipeline','/Users/demo/pipeline','claude-haiku-5-5',1,'working',mode='proactive'),
     r(5,'Refactor auth middleware','/Users/demo/api','claude-sonnet-5-5',55,'review','12 files changed, tests pass'),
     r(6,'Weekly metrics report','/Users/demo/reports','claude-haiku-5-5',180,'done','report written to reports/week-47.md',mode='proactive'),
     r(7,'Review the rate-limit design','/Users/demo/api','gpt-5',150,'idle',agent='codex'),
     r(8,'Spike: queue backpressure','/Users/demo/api','claude-sonnet-5-5',1400,'idle',by='Draft the billing migration plan'),
    ]
