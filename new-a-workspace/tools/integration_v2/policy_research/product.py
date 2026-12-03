"""Variant bindings around the actual production CDH/H process and IPC flow.

H is always the installed, successful H object. F/R retain H's control ABI and
native policy-family label H; the variant is independently bound to its sealed
object SHA256. These views change expected object identity, never any Guard,
state/ACK, registered process, output, lifecycle or cleanup validation.
"""
import contextlib,json,os,subprocess,sys,time,uuid
from pathlib import Path
from intel_experiment import read,save,sha,require
from hybrid import session as h
from hybrid.client import run_request
from cdh import backend,session,campaign
from . import assets,admin,plan
BASE_VERIFY=session.verify_loader
BASE_H_VERIFY=h.SequentialSession.verify_loader
BASE_AUDIT=backend.audit_visit
BASE_SESSION=session.ComparisonSession


def metadata(checkpoint):
    b=read(checkpoint/'research.json');binding=read(checkpoint/'comparison.json')
    require(sha(Path(binding['research_configuration']))==binding['research_configuration_sha256'],'Prepared controller configuration changed')
    require(read(Path(binding['research_configuration']))['research']==b,'Controller/checkpoint research binding differs')
    m=assets.verify(Path(b['stage']))
    require(sha(Path(b['stage'])/'manifest.json')==b['manifest_sha256'] and b['variant']in 'CHFR','Research checkpoint binding differs')
    if m.get('study'):require(b.get('study')==m['study']and b.get('candidate_name')==plan.ARM_NAMES[b['variant']],'Study/candidate name differs from sealed slot binding')
    root=Path(m['install_root']);admin.receipt(root,'manifest.json',b['manifest_sha256'])
    require(read(checkpoint/'comparison.json')['research']==b,'Prepared research metadata differs')
    return b,m

def expected(m,variant):
    return (read(Path(m['borrowed']['h']['root'])/'h-manifest.json')['files']['h.bpf.o'] if variant in 'CH' else m['files'][variant+'.bpf.o'])

def h_view(manifest,m,variant):
    return dict(manifest,files=dict(manifest['files'],**{'h.bpf.o':expected(m,variant)}))

def verify_loader(out,policy,manifest,terminal=None):
    b,m=metadata(out)
    if policy=='H':
        require(b['variant']in 'HFR','H control family routed to wrong arm')
        borrowed=dict(manifest['borrowed']);borrowed[manifest['h_installation']+'/h.bpf.o']=expected(m,b['variant']);manifest=dict(manifest,borrowed=borrowed)
    else:require(b['variant']=='C','Linux arm variant differs')
    result=BASE_VERIFY(out,policy,manifest,terminal)
    return result

def verify_h(self,terminal):
    b,m=metadata(self.out);original=self.manifest
    try:self.manifest=h_view(original,m,b['variant']);return BASE_H_VERIFY(self,terminal)
    finally:self.manifest=original


def admission(root,out=None,expected_limit=51):
    cmd=['/usr/bin/sudo','-k','-n',str(root/'broker'),'status']
    p=subprocess.run(cmd,capture_output=True,text=True,timeout=10)
    if out:save(out,dict(argv=cmd,returncode=p.returncode,stdout=p.stdout,stderr=p.stderr))
    require(p.returncode==0,'Finite admission unavailable before visit entry: '+p.stderr)
    rows=[json.loads(l.split(': ',1)[1])for l in p.stdout.splitlines()if l.startswith('RESEARCH_ADMISSION: ')]
    require(len(rows)==1 and rows[0]['limit']==expected_limit and rows[0]['remaining']==expected_limit-rows[0]['used'],'Invalid admission response')
    return rows[0]


def observer_off(root,out):
    p=subprocess.run(['/usr/bin/sudo','-k','-n',str(root/'broker'),'programs'],capture_output=True,text=True,timeout=10)
    save(out/'research-observer-off.json',dict(returncode=p.returncode,stdout=p.stdout,stderr=p.stderr))
    require(p.returncode==0 and not any(r.get('name','').startswith('cps_')for r in json.loads(p.stdout)),'External collector is attached; OFF contract fails')


def owned_visit(root,checkpoint,phase):
    cp=read(checkpoint/'checkpoint.json');binding=read(checkpoint/'comparison.json');b,m=metadata(checkpoint)
    reservation=b['admission_index']+1
    cmd=['/usr/bin/sudo','-k','-n',str(root/'broker'),'visit',b['variant'],binding['token'],str(cp['owner_pid']),str(cp['owner_start']),str(reservation)]
    p=subprocess.run(cmd,capture_output=True,text=True,timeout=10)
    save(checkpoint/('research-owned-'+phase+'.json'),dict(argv=cmd,returncode=p.returncode,stdout=p.stdout,stderr=p.stderr))
    require(p.returncode==0,'Owned visit validation failed (no new admission): '+p.stderr)
    frames=[json.loads(l.split(': ',1)[1])for l in p.stdout.splitlines()if l.startswith('RESEARCH_OWNED_VISIT: ')]
    require(len(frames)==1,'Owned visit receipt missing/duplicate');v=frames[0]
    require(v['policy']==b['variant']and v['token']==binding['token']and v['owner_pid']==cp['owner_pid']and v['owner_start']==int(cp['owner_start'])and v['reservation']==v['used']==reservation and v['state']=='RUNNING'and v['lock_owner_verified']is True and v['broker_pid']>1 and v['broker_start']>0,'Owned visit binding differs')
    return v

class Session(BASE_SESSION):
    def validate(self):
        b,m=metadata(self.out);owned_visit(Path(m['install_root']),self.out,'session')
        # Common root assets, PID/owner, power, scheduler and authorization
        # validation remains; this is not a second admission request.
        super().validate()
    def start(self):
        super().start()
        # No new collector: a stale old collector is a real conflict, not an app.
        observer_off(Path(self.comparison['extension']),self.out)
        self.record_conditions('start')
    def record_conditions(self,role):
        import runtime
        options=type('Options',(),{'state_log':False,'worker_log':False})()
        env=runtime.environment(options,self.effective,self.root/'engine')
        selected={k:v for k,v in env.items()if k.startswith(('OMP_','GGML_','NEWA_','KMP_','GOMP_'))or k=='LD_LIBRARY_PATH'}
        rows=[]
        for t in Path(f'/proc/{self.pid}/task').glob('[0-9]*'):
            try:
                tid=int(t.name);rows.append(dict(tid=tid,starttime=session.scx.proc_start(tid),nice=os.getpriority(os.PRIO_PROCESS,tid),policy=os.sched_getscheduler(tid),affinity=sorted(os.sched_getaffinity(tid))))
            except (ProcessLookupError,FileNotFoundError):continue
        require(rows and all(r['nice']==0 for r in rows),'Common nice=0 contract differs; do not compare FIFO across weight changes')
        save(self.out/('research-conditions-'+role+'.json'),dict(workers=rows,cgroup=Path(f'/proc/{self.pid}/cgroup').read_text(),environment=selected,recorded_outside_request_clock=True))
    def request(self,role):
        require(self.monitor_error is None,'CDH host monitor failed')
        if role=='measured':session.readiness(self.out/'after-warmup-cooldown.jsonl',self.cp['host'],self.effective['cpus'],True,self.remaining)
        self.remaining()  # Recheck Guard failure after cooldown, before the next request.
        b,m=metadata(self.out);owned_visit(Path(m['install_root']),self.out,'before-'+role)
        payload=read(h.HERE/'frozen-request.json');before=time.monotonic_ns()
        def operation():
            start=time.monotonic_ns();r=self.http('POST','/completion',payload);wall=(time.monotonic_ns()-start)/1e6
            require(r['prompt']=='<｜begin▁of▁sentence｜>'+payload['prompt'],'CDH input fixture differs')
            require(r['tokens_evaluated']==r['timings']['prompt_n']==920 and r['tokens_predicted']==r['timings']['predicted_n']==128 and r['timings']['cache_n']==0 and r['stop_type']=='limit' and not r.get('truncated'),'CDH output/token/cache contract differs')
            save(self.out/(role+'-response.json'),r);return dict(http_ms=wall,response=r)
        result=run_request(self.client,role,operation)if self.policy=='H'else operation()
        result['request_with_policy_control_ms']=(time.monotonic_ns()-before)/1e6
        save(self.out/(role+'-workers.json'),session.workers(self.pid,self.effective));save(self.out/(role+'-libraries.json'),self.verify_libraries())
        require(self.monitor_error is None,'CDH host monitor failed');self.record_conditions(role);return result
    def cleanup(self):
        original=self.comparison
        if self.policy=='C':
            b,m=metadata(self.out);self.comparison=dict(original,extension=m['install_root'])
        try:return super().cleanup()
        finally:self.comparison=original


@contextlib.contextmanager
def bindings():
    entries=[(session,'ComparisonSession',Session),(session,'verify_loader',verify_loader),(h.SequentialSession,'verify_loader',verify_h)]
    old=[(m,k,getattr(m,k))for m,k,v in entries]
    try:
        for m,k,v in entries:setattr(m,k,v)
        yield
    finally:
        for m,k,v in old:setattr(m,k,v)


def audit(out,cfg):
    with bindings():result=BASE_AUDIT(out,cfg)
    b,m=metadata(out/'checkpoint')
    require(b==cfg['research']and b['variant']==cfg['variant'],'Variant/contract mismatch')
    if b['variant']!='C':
        identity=read(out/'checkpoint/loaded-object-identity.json')
        require(identity['object_sha256']==expected(m,b['variant']),'Candidate object changed')
    cp=read(out/'checkpoint/checkpoint.json');binding=read(out/'checkpoint/comparison.json');receipts=[]
    for phase in ['session','before-warmup-1','before-warmup-2','before-measured']:
        r=read(out/'checkpoint'/('research-owned-'+phase+'.json'))
        argv=['/usr/bin/sudo','-k','-n',str(Path(m['install_root'])/'broker'),'visit',b['variant'],binding['token'],str(cp['owner_pid']),str(cp['owner_start']),str(b['admission_index']+1)]
        require(r['argv']==argv and r['returncode']==0,'Saved active visit check failed/different')
        frames=[json.loads(line.split(': ',1)[1])for line in r['stdout'].splitlines()if line.startswith('RESEARCH_OWNED_VISIT: ')]
        require(len(frames)==1,'Saved active visit receipt missing/duplicate');v=frames[0]
        require(v['policy']==b['variant']and v['token']==binding['token']and v['owner_pid']==cp['owner_pid']and v['owner_start']==int(cp['owner_start'])and v['reservation']==v['used']==b['admission_index']+1 and v['lock_owner_verified']is True and v['state']=='RUNNING'and v['broker_pid']>1 and v['broker_start']>0,'Saved active visit identity/reservation differs')
        receipts.append(v)
    require(all(v==receipts[0]for v in receipts),'Active broker identity/reservation changed within visit')
    conditions=read(out/'checkpoint/research-conditions-start.json')
    for role in ['start','warmup-1','warmup-2','measured']:
        c=read(out/'checkpoint'/('research-conditions-'+role+'.json'))
        require(c['environment']==conditions['environment']and c['cgroup']==conditions['cgroup'],'Execution environment/cgroup changed within visit')
        require(c['workers']and all(r['nice']==0 and r['affinity']==m['effective']['cpus']and r['policy']==(0 if b['variant']=='C'else 7)for r in c['workers']),'Saved nice/affinity/policy differs')
    for row in result['rows']:
        row['http_generated_tps']=128000/row['http_ms'];row['control_generated_tps']=128000/row['request_with_policy_control_ms']
    result['execution_conditions']={k:conditions[k]for k in ['environment','cgroup']}
    result['variant']=b['variant'];return result


class Product(backend.ComparisonProduct):
    def __init__(self,configuration,require_terminal=True):
        super().__init__(configuration,require_terminal);self.variant=self.c['variant'];self.research=self.c['research'];self.grant=Path(read(Path(self.research['stage'])/'manifest.json')['install_root'])
    def validate(self,out):
        super().validate(out);m=assets.verify(Path(self.research['stage']))
        admin.receipt(self.grant,'manifest.json',self.research['manifest_sha256'])
        require(m['borrowed']['h']['root']==self.c['installation']and m['borrowed']['cdh']['root']==str(self.extension),'Research engine binding differs')
        save(out/'research-identity.json',dict(candidate_name=plan.ARM_NAMES[self.variant],study=m.get('study'),variant=self.variant,control_family=self.policy,object_sha256=expected(m,self.variant),manifest_sha256=self.research['manifest_sha256']))
    def cmd(self,action,*args):return [sys.executable,'-B','-m','policy_research.cli',action,*map(str,args)]
    def prepare_command(self,out,owner):return self.cmd('session-prepare','--configuration',self.c['configuration_path'],'--owner-pid',owner,'--token',self.token,'--output',out/'checkpoint')
    def preflight_command(self,out):return self.cmd('preflight','--checkpoint',out/'checkpoint')
    def controller_command(self,out):return self.cmd('session-run','--checkpoint',out/'checkpoint')
    def authentication_command(self,out):return self.cmd('auth','--configuration',self.c['configuration_path'],'--output',out/('research-auth-'+uuid.uuid4().hex+'.json'))
    def loader_command(self,out):return ['/usr/bin/sudo','-k','-n',str(self.grant/'broker'),self.variant,self.token,str(os.getpid()),str(h.scx.proc_start(os.getpid()))]
    def ready(self,out):
        b,m=metadata(out/'checkpoint');original=self.manifest
        try:
            self.manifest=h_view(original,m,self.variant)
            result=super().ready(out)
            if result:save(out/'variant-ready.json',dict(candidate_name=plan.ARM_NAMES[self.variant],study=m.get('study'),variant=self.variant,object_sha256=expected(m,self.variant),family=self.policy))
            return result
        finally:self.manifest=original
    def result_audit(self,out):return audit(out,self.c)
    def cleanup_audit(self,out,controller_started,loader_started):
        try:
            with bindings():return super().cleanup_audit(out,controller_started,loader_started)
        except BaseException as error:
            save(out/'research-cleanup-partial.json',dict(error=repr(error),sched_ext=self.state(out),global_links='NOT_VERIFIED',global_fds='NOT_VERIFIED'));raise


class Supervisor(backend.ComparisonSupervisor):
    def signal_child(self,name,number,group=False):
        if name=='loader'and self.children[name].poll()is None:
            try:
                p=subprocess.run(['/usr/bin/sudo','-k','-n',str(self.b.grant/'broker'),'stop',self.b.token],capture_output=True,text=True,timeout=10)
                self.record('RESEARCH_OWNED_STOP',returncode=p.returncode,stdout=p.stdout,stderr=p.stderr)
                if p.returncode:self.errors.append(dict(stage='RESEARCH_STOP',message=p.stderr or 'Owned stop failed; bounded root deadline remains'))
            except BaseException as e:self.errors.append(dict(stage='RESEARCH_STOP',message=repr(e)))
            return
        super().signal_child(name,number,group)
