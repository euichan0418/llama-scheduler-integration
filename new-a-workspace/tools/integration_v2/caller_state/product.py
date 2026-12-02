"""Diagnostic adapter around the actual successful CDH Product/Session/Supervisor."""
import contextlib,json,os,subprocess,sys,time
from pathlib import Path
from intel_experiment import read,save,require
from hybrid.client import Client,run_request,save_preserving
from cdh import backend,session
from . import assets
from .client import Observer,validate
BASE_SESSION=session.ComparisonSession
BASE_PRODUCT=backend.ComparisonProduct
BASE_AUDIT=backend.audit_visit
class PolicyClient(Client):
    def stop(self):
        state=self.exchange('STOP',self.generation)
        require(state['stopped']and not state['armed']and not state['call_depth']and not state['gate'],'H STOP ACK incomplete')
        self.stopped=True
        mode=read(self.path/'comparison.json')['caller_state']['mode']
        save(self.path/'h-control-complete.json',dict(status='PASS',roles=self.roles,server=self.server,control_peer=self.peer,terminal=state,external_observer='CALLER_STATE_ON'if mode=='ON'else'OFF',control_probe_cost='PART_OF_H_POLICY_NOT_MEASURED_SEPARATELY'))
def inventory(root,out,name):
    p=subprocess.run(['/usr/bin/sudo','-k','-n',str(root/'broker'),'programs'],capture_output=True,text=True,timeout=10)
    save(out/name,dict(argv=['fixed-caller-broker','programs'],returncode=p.returncode,stdout=p.stdout,stderr=p.stderr))
    require(p.returncode==0,'Caller global program inventory failed')
    values=json.loads(p.stdout);require(not any(v.get('name','').startswith('cps_')for v in values),'Existing caller collector conflicts; OFF must have no collector probes')
def observer_command(root,policy,server):
    from scx import proc_start
    return ['/usr/bin/sudo','-k','-n',str(root/'broker'),'observe',policy,str(server),str(proc_start(server)),str(os.getpid()),str(proc_start(os.getpid()))]
class DiagnosticSession(BASE_SESSION):
    observer=None
    def start_observer(self):
        return Observer(observer_command(self.diag_root,self.policy,self.pid),self.out,dict(pid=self.pid,starttime=session.scx.proc_start(self.pid)),self.deadline)
    def start(self):
        self.diag=read(self.out/'comparison.json')['caller_state'];self.diag_root=Path(self.diag['installation']);assets.verify(self.diag_root,True)
        require(self.diag['mode']in ['ON','OFF']and self.policy in ['C','H'],'Unsupported diagnostic condition')
        super().start()
        inventory(self.diag_root,self.out,'caller-programs-before.json')
        if self.diag['mode']=='ON':self.observer=self.start_observer()
        else:save(self.out/'caller-off.json',dict(status='OFF_NO_OBSERVER_STARTED',mode='OFF',collector_process=None))
        original_stop=self.client.stop
        def stop_both():
            primary=None
            try:
                if self.observer:self.observer.close()
            except BaseException as error:primary=error
            try:original_stop()
            except BaseException as error:
                if primary is None:raise
                save_preserving(self.out/'caller-H-stop-error.json',dict(primary=repr(primary),cleanup=repr(error)),primary)
            if primary:raise primary
        self.client.stop=stop_both
    def remaining(self):
        if self.observer and not self.observer.closed and not self.observer.closing:
            require(self.observer.process.poll()is None,'Caller collector exited during active session')
        return super().remaining()
    def request(self,role):
        # Same original common client and timing boundaries. New diagnostic BEGIN/END
        # are inside policy-control completion, outside pure HTTP, for ON only.
        require(self.monitor_error is None,'Host monitor failed')
        if role=='measured':session.readiness(self.out/'after-warmup-cooldown.jsonl',self.cp['host'],self.effective['cpus'],True,self.remaining)
        self.remaining();payload=read(session.h.HERE/'frozen-request.json');before=time.monotonic_ns()
        def operation():
            start=time.monotonic_ns();r=self.http('POST','/completion',payload);wall=(time.monotonic_ns()-start)/1e6
            require(r['prompt']=='<｜begin▁of▁sentence｜>'+payload['prompt'],'Input fixture differs')
            require(r['tokens_evaluated']==r['timings']['prompt_n']==920 and r['tokens_predicted']==r['timings']['predicted_n']==128 and r['timings']['cache_n']==0 and r['stop_type']=='limit'and not r.get('truncated'),'Tokens/output/cache differs')
            save(self.out/(role+'-response.json'),r);return dict(http_ms=wall,response=r)
        primary=None
        try:
            if self.observer:self.observer.begin(role)
            result=run_request(self.client,role,operation)if self.policy=='H'else operation()
        except BaseException as error:primary=error;raise
        finally:
            if self.observer and not self.observer.ended:
                try:self.observer.end()
                except BaseException as error:
                    self.observer.failed=True
                    save_preserving(self.out/f'caller-request-{self.observer.generation}-errors.json',dict(primary=repr(primary),cleanup=repr(error)),primary or error)
                    if primary is None:raise
        result['request_with_policy_control_ms']=(time.monotonic_ns()-before)/1e6
        save(self.out/(role+'-workers.json'),session.workers(self.pid,self.effective));save(self.out/(role+'-libraries.json'),self.verify_libraries());require(self.monitor_error is None,'Host monitor failed');return result
    def cleanup(self):
        errors=[]
        try:
            if self.observer and not self.observer.closed:self.observer.failed=True;self.observer.close()
        except BaseException as error:errors.append('caller cleanup: '+repr(error))
        try:errors+=super().cleanup()
        except BaseException as error:errors.append('product cleanup: '+repr(error))
        try:
            if hasattr(self,'diag_root'):inventory(self.diag_root,self.out,'caller-programs-after.json')
        except BaseException as error:errors.append('caller absence: '+repr(error))
        return errors
def audit(out,cfg,*,allow_mock=False):
    result=BASE_AUDIT(out,cfg);cp=out/'checkpoint';d=read(cp/'comparison.json')['caller_state']
    require(d==cfg['caller_state'],'Caller configuration/provenance differs')
    if d['mode']=='ON':
        c=read(cp/'caller-complete.json');require(c['status']=='CALLER_STATE_COMPLETE'and c['mock']==allow_mock,'Missing actual caller diagnostic completion');validate(read(cp/'caller-cleanup.json')['terminal'],True)
        if cfg['comparison_policy']=='H':
            original=read(cp/'h-control-complete.json')['terminal']
            for observer_key,h_key in [('target','target_tgid'),('caller','owner_tid'),('process_cookie','process_cookie'),('caller_cookie','owner_cookie'),('context','context'),('generation','generation')]:require(c['state'][observer_key]==original[h_key],'Observer/H registered caller identity or generation differs: '+observer_key)
    else:require(read(cp/'caller-off.json')['mode']=='OFF'and not list(cp.glob('caller-frame-*.json')),'OFF collector was active')
    result['caller_state']=dict(mode=d['mode'],status='QUALITY_VALID'if d['mode']=='ON'else'OFF_NO_PROBES')
    return result
class Product(BASE_PRODUCT):
    def validate(self,out):
        super().validate(out);m=assets.verify(Path(self.c['caller_state']['installation']),True)
        require(m['comparison_installation']==str(self.extension)and self.policy in ['C','H'],'Wrong diagnostic routing')
    def commands(self,argv):return [sys.executable,'-B',str(assets.HERE/'cli.py'),*[('cps-'+v[4:]if v.startswith('cdh-')else v)for v in argv[2:]]]
    def prepare_command(self,*a):return self.commands(super().prepare_command(*a))
    def preflight_command(self,*a):return self.commands(super().preflight_command(*a))
    def controller_command(self,*a):return self.commands(super().controller_command(*a))
    def authentication_command(self,out):return [sys.executable,'-B',str(assets.HERE/'cli.py'),'cps-auth-check','--configuration',self.c['configuration_path'],'--output',str(out/'caller-authorization.json')]
    def result_audit(self,out):return audit(out,self.c)
@contextlib.contextmanager
def bindings():
    settings=[(session,'ComparisonSession',DiagnosticSession),(session,'Client',PolicyClient)]
    previous=[(m,k,getattr(m,k))for m,k,v in settings]
    try:
        for m,k,v in settings:setattr(m,k,v)
        yield
    finally:
        for m,k,v in previous:setattr(m,k,v)
