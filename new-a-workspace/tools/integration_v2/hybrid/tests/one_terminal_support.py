import json,os
from pathlib import Path
import sys
from hybrid.one_terminal import Product,Supervisor,read,require,save

class MockProduct(Product):
    mock=True
    def __init__(self,scenario):
        self.scenario=scenario
        self.pending_update=False
        self.w=Path(__file__).resolve().parent
        self.manifest=dict(files={'h.bpf.o':'f'*64})
        self.c={}
    def validate(self,out):
        if self.scenario=='preparation-failure':raise RuntimeError('PREPARATION_FAILURE')
        save(out/'identity.json',dict(mock=True))
    def command(self,role,out):
        return [sys.executable,'-B',str(self.w/'one_terminal_fixture.py'),role,self.scenario,str(out),str(os.getpid())]
    def prepare_command(self,out,owner):return self.command('prepare',out)
    def check_prepared(self,out):require(read(out/'checkpoint/checkpoint.json')['owner_pid']==os.getpid(),'Owner mismatch')
    def preflight_command(self,out):return self.command('preflight',out)
    def authentication_command(self,out):return self.command('auth',out)
    def loader_command(self,out):return self.command('root',out)
    def state(self,out):return (out/'mock-state').read_text() if (out/'mock-state').exists() else 'disabled'
    def controller_command(self,out):return self.command('controller',out)
    def observe_owned(self,out,pid):pass
    def orphan_cleanup(self,out):return []
    def cleanup_audit(self,out,controller_started,loader_started):
        require(self.state(out)=='disabled','Mock state not restored')
        if controller_started:require(read(out/'checkpoint/cleanup.json')['status']=='PASS','Mock controller cleanup failed')
        if loader_started:require(read(out/'checkpoint/scheduler-stats.json')['hybrid_links_errors']==0,'MOCK_LINK_CLEANUP_ERROR')
        return dict(mock=True,sched_ext='MOCK_DISABLED_NO_KERNEL_CHANGE')
    def result_audit(self,out):
        require(read(out/'checkpoint/summary.json')['status']=='MOCK_REQUESTS_PASS_NO_INFERENCE','Mock requests incomplete')
        require(all(read(out/'checkpoint'/f'{role}-response.json')['timings']['cache_n']==0 for role in ['warmup-1','warmup-2','measured']),'Mock input cache used')
        return dict(mock=True,status='MOCK_ONLY')

def supervise(scenario,out):
    return Supervisor(MockProduct(scenario),out,ready_timeout=.6,request_timeout=.9 if scenario=='request-timeout' else 5,
                      request_grace=1,root_limit=3).run(check_only=scenario=='check-only')
