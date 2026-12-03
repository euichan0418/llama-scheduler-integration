"""One terminal, explicit seven-visit continuation. Original ledger is read-only."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid
import runtime
from intel_experiment import read,save,sha,require
from caller_state import assets,product,runner,analysis
from cdh import backend,campaign
from hybrid import session as h
from . import prepare,admin


def status(root,out):
    cmd=['/usr/bin/sudo','-k','-n',str(root/'broker'),'status']
    r=subprocess.run(cmd,capture_output=True,text=True,timeout=10)
    save(out,dict(argv=cmd,returncode=r.returncode,stdout=r.stdout,stderr=r.stderr))
    require(r.returncode==0,'Continuation admission failed before request: '+r.stderr)
    frames=re.findall(r'^CGR_ADMISSION: (.+)$',r.stdout,re.M)
    require(len(frames)==1,'Admission receipt missing/duplicate')
    return json.loads(frames[0])


def auth(config,out):
    cfg=read(config);runner.auth(cfg,out.parent/('original-auth-'+uuid.uuid4().hex+'.json'))
    s=status(Path(cfg['continuation']['root']),out)
    require(s['used']==cfg['continuation']['index'] and s['next_policy']==cfg['comparison_policy'] and s['limit']==7,'Quota/next policy differs before request')


class Product(product.Product):
    def validate(self,out):
        super().validate(out)
        self.grant=Path(self.c['continuation']['root'])
        prepare.verify(Path(self.c['continuation']['stage']))
        require(sha(self.grant/'manifest.json')==self.c['continuation']['stage_sha256'],'Installed grant receipt changed')
        admin.receipt(self.grant,'manifest.json',self.c['continuation']['stage_sha256'])
    def loader_command(self,out):
        return ['/usr/bin/sudo','-k','-n',str(self.grant/'broker'),self.policy,self.token,str(os.getpid()),str(h.scx.proc_start(os.getpid()))]
    def controller_command(self,out):
        return [sys.executable,'-B','-m','caller_recovery.controller','--checkpoint',str(out/'checkpoint')]
    def authentication_command(self,out):
        return [sys.executable,'-B','-m','caller_recovery.run','auth','--configuration',self.c['configuration_path'],'--output',str(out/'continuation-authorization.json')]
    def cleanup_audit(self,out,controller_started,loader_started):
        try:return super().cleanup_audit(out,controller_started,loader_started)
        except BaseException as error:
            # Never make a failed visit pass. Preserve partial audit before the
            # existing supervisor records the original strict cleanup exception.
            cp=out/'checkpoint';log=(cp/'loader.log').read_text() if (cp/'loader.log').exists() else ''
            partial=dict(status='PARTIAL',original_cleanup_error=repr(error),controller_started=controller_started,loader_started=loader_started,sched_ext=self.state(out),native_errors=re.findall(r'^CGR_BROKER_ERROR: (.+)$',log,re.M),global_links='NOT_VERIFIED',global_fds='NOT_VERIFIED',root_admission='See installed admission.json; no inference from disabled alone')
            if self.state(out)=='disabled':
                try:
                    r=subprocess.run(['/usr/bin/sudo','-k','-n',str(self.extension/'broker'),'links'],capture_output=True,text=True,timeout=10)
                    save(out/'failure-links-after.json',dict(returncode=r.returncode,stdout=r.stdout,stderr=r.stderr))
                    partial['global_links']='INVENTORY_COLLECTED' if r.returncode==0 else 'NOT_VERIFIED'
                except BaseException as extra:partial['inventory_error']=repr(extra)
            save(out/'cleanup-failure-evidence.json',partial)
            raise


class Supervisor(backend.ComparisonSupervisor):
    def signal_child(self,name,number,group=False):
        if name=='loader' and name in self.children and self.children[name].poll() is None:
            try:
                r=subprocess.run(['/usr/bin/sudo','-k','-n',str(self.b.grant/'broker'),'stop',self.b.token],capture_output=True,text=True,timeout=10)
                self.record('FIXED_CONTINUATION_STOP',returncode=r.returncode,stdout=r.stdout,stderr=r.stderr)
                if r.returncode:self.errors.append(dict(stage='BROKER_STOP',message=r.stderr or 'Continuation stop failed; bounded root deadline remains'))
            except BaseException as e:self.errors.append(dict(stage='BROKER_STOP',message=repr(e)))
            return
        super().signal_child(name,number,group)
    def run(self,**kwargs):
        report=super().run(**kwargs)
        if report['status']=='H_ONE_TERMINAL_FAILED':
            partial=self.out/'cleanup-failure-evidence.json'
            if partial.exists():report['cleanup']=read(partial)
            cp=self.out/'checkpoint/loader.log';log=cp.read_text() if cp.exists() else ''
            report['native_first_errors']=re.findall(r'^CGR_BROKER_ERROR: (.+)$',log,re.M)
            report['direct_owned_reaped']={n:p.poll() is not None for n,p in self.children.items()}
            campaign.atomic(self.out/'supervisor-result.json',report)
            print('CALLER_VISIT_FIRST_FAILURE '+json.dumps(dict(visit=self.b.c['visit_id'],policy=self.b.policy,primary=report['primary_error'],native=report['native_first_errors'],cleanup=report['cleanup_errors'],exit_codes=report['exit_codes'],evidence=str(self.out)),ensure_ascii=False),flush=True)
        return report


def visit(out,p,m,v,grant,index):
    deadline=time.monotonic()+600
    runner.conflicts(out);h.safe_boundary();h.check_host(h.host(m['effective']['cpus']),m['host'])
    slot=out/'attempts'/v['id'];slot.mkdir(parents=True,exist_ok=False)
    config=slot/'configuration.json';cfg=runner.configuration(p,m,v,config)
    cfg['continuation']=dict(root=grant['install_root'],stage=p['stage'],stage_sha256=p['stage_sha256'],index=index)
    save(config,cfg);auth(config,slot/'parent-authorization.json')
    from cdh.session import readiness
    readiness(slot/'readiness.jsonl',m['host'],m['effective']['cpus'],False,lambda:deadline-time.monotonic())
    actual=slot/'execution';s=Supervisor(Product(config),actual);s.worker_deadline=deadline;old=s.check_cancel
    def bounded():old();require(time.monotonic()<deadline,'Existing600s worker deadline')
    s.check_cancel=bounded
    print(v['id']+' CONTINUATION_START; no automatic retry',flush=True)
    report=s.run();campaign.validate_visit_report(report,dict(id=v['id'],policy=v['condition'][0]),actual)
    save(actual/'configuration.json',cfg);product.audit(actual,cfg)
    save(actual/'complete-seal.json',dict(protocol=p['sha256'],visit=v['id'],files=runner.tree(actual)))
    print(v['id']+' RAW_COMPLETE_CLEANUP_PASS',flush=True)
    return actual


def load(preparation):
    a=read(preparation/'amendment.json');require(sha(preparation/'amendment.json')==read(preparation/'amendment.sha256.json')['sha256'],'Amendment changed')
    p,l,good,remaining,_=prepare.parent_audit(Path(a['parent']),read(preparation/'parent-tree.json'))
    require(p['sha256']==a['parent_protocol'] and remaining==a['remaining'] and l['used_seconds']==a['prior_used_seconds'],'Amendment parent binding changed')
    m,cps=prepare.verify(Path(a['stage']));require(sha(Path(a['stage'])/'manifest.json')==a['stage_sha256'],'Grant stage changed')
    require(a['manifest']==sha(Path(m['borrowed']['cps']['root'])/'manifest.json') and a['source_identity']==assets.sources(),'Measurement/controller/collector identity changed')
    return a,p,l,m,cps


def check(preparation,out):
    a,p,l,m,cps=load(preparation)
    require(sha(Path(a['caller_stage'])/'manifest.json')==a['manifest'],'Caller user staging seal differs')
    runner.check(Path(a['caller_stage']),out,a['manifest'])
    require(l['used_seconds']+990*7<=10800 and l['segments']+2<=12 and len(l['attempts'])+7<=42,'Original campaign budget unavailable')
    tracked=set(subprocess.check_output(['git','ls-files'],text=True).splitlines())
    require(all((runtime.WORKSPACE/n).is_file() and 'new-a-workspace/'+n in tracked for n in m['sources']),'Recovery source must be committed/tracked')
    save(out/'resume-check.json',dict(status='NONPRIVILEGED_CHECK_PASS',retained=17,remaining=7,parent_budget_s=l['used_seconds'],max_remaining_visit_reserve_s=6930,attempts_after_success=25,segments_after_success=7,root_quota='NOT_VERIFIED_REQUIRES_INSTALL_ADMISSION',resume='CONDITIONAL_ONLY',attach='NOT_RUN',inference='NOT_RUN'))
    return a,p,l,m,cps


def install(stage,m,out):
    root=Path(m['install_root']);expected=sha(stage/'manifest.json')
    if root.exists():
        admin.receipt(root,'manifest.json',expected)
        proof=read(root/'admission.json')
        require(proof==dict(old_quota=42,failed_token_absent=True,old_active_lease='EXCLUSIVE',kernel_load='NOT_STARTED'),'Missing root admission proof/partial install')
        return
    installer=prepare.HERE/'admin.py';digest=sha(installer)
    require(digest==m['installer_sha256'],'Installer seal differs')
    argv=['/usr/bin/sudo','/usr/bin/env','-i','PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-c',assets.BOOTSTRAP,str(installer),digest,'--stage',str(stage),'--manifest-sha256',expected,'--installer-sha256',digest]
    # sudo owns the controlling terminal; do not capture/forward a password.
    print('CGR_ADMIN_CHECKPOINT: foreground sudo; old quota/failed token must match or STOP',flush=True)
    r=subprocess.run(argv);save(out/('administrator-'+uuid.uuid4().hex+'.json'),dict(returncode=r.returncode,manifest=expected))
    require(r.returncode==0,'Administrator admission/install failed; no request started')
    admin.receipt(root,'manifest.json',expected)


def extract(rows,v,actual,p):
    raw=runner.completed(actual,p,v);r=dict(block=v['block'],condition=v['condition'],position=v['position'],**{k:raw['rows'][-1][k] for k in analysis.METRICS})
    if v['condition'].endswith('ON'):
        calls=[c for c in read(actual/'checkpoint/caller-complete.json')['state']['calls'] if c['measured']]
        r['caller']={k:sum(c[k] for c in calls) for k in ['runnable_wait_ns','nonexecution_ns']}
        r['caller'].update({k+'_ns':sum(c['times_ns'][k] for c in calls) for k in ['sleep_block','scheduled_residence','wake_wait','preempt_wait','requeue_wait']})
    rows.append(r)


def execute(preparation,out,approval,continue_existing=False,check_only=False):
    require(os.getuid()!=0,'Never sudo the whole runner')
    (out/'checks').mkdir(parents=True,exist_ok=True)
    a,parent,prior,grant,m=check(preparation,out/'checks'/uuid.uuid4().hex)
    if check_only:print('CGR_OFFICIAL_PREFLIGHT_PASS_NO_LOAD; root admission NOT_RUN');return 0
    require(sys.stdin.isatty(),'Foreground normal-user terminal required')
    require(approval=='block-3-H_ON','Explicit approval of the reviewed preload failure and block-3 time gap is required')
    proto=out/'protocol.json';statepath=out/'ledger.json'
    if proto.exists():
        require(continue_existing,'Existing continuation requires --resume')
        p=read(proto);require(sha(proto)==read(out/'protocol.sha256.json')['sha256'] and p['amendment_sha256']==sha(preparation/'amendment.json') and p['head']==subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'Continuation identity changed')
        state=read(statepath);require(not state['active'] and all(k in state['successes'] for k in state['attempts']),'Continuation failure/interruption requires new explicit review; no automatic retry')
    else:
        require(not continue_existing,'No continuation to resume')
        p=dict(a,head=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),branch=subprocess.check_output(['git','branch','--show-current'],text=True).strip(),amendment_sha256=sha(preparation/'amendment.json'),schedule=a['remaining'])
        save(proto,p);save(out/'protocol.sha256.json',dict(sha256=sha(proto)))
        state=dict(successes={},attempts={},used_seconds=prior['used_seconds'],segments=prior['segments'],active=False);campaign.atomic(statepath,state)
    p['sha256']=sha(proto)
    for v in p['schedule']:
        if v['id'] in state['successes']:runner.completed(Path(state['successes'][v['id']]),p,v)
    start=time.monotonic()
    try:install(Path(a['stage']),grant,out)
    finally:state['used_seconds']+=time.monotonic()-start;campaign.atomic(statepath,state)
    s=status(Path(grant['install_root']),out/('admission-before-'+uuid.uuid4().hex+'.json'))
    require(s['used']==len(state['successes']),'Root quota and completed new visits differ: no inferred retry')
    for segment in dict.fromkeys(v['segment'] for v in p['schedule']):
        vv=[v for v in p['schedule'] if v['segment']==segment and v['id'] not in state['successes']]
        if not vv:continue
        require(state['segments']<12 and state['used_seconds']+990*len(vv)<=10800,'Unchanged cumulative/segment budget exhausted')
        start=time.monotonic();state['segments']+=1;state['active']=True;campaign.atomic(statepath,state)
        try:
            for v in vv:
                require(time.monotonic()-start+990*(len(vv)-vv.index(v))<=5400,'Existing segment reserve exhausted')
                require(len(prior['attempts'])+len(state['attempts'])<42 and shutil.disk_usage(out).free>=536870912,'Existing attempt/disk limit exhausted')
                require(sum(x.stat().st_size for x in out.rglob('*') if x.is_file())+sum(x.stat().st_size for x in Path(a['parent']).rglob('*') if x.is_file())<67108864,'Original combined64MiB results limit exhausted')
                state['attempts'][v['id']]=True;campaign.atomic(statepath,state)
                try:actual=visit(out,p,m,v,grant,p['schedule'].index(v))
                except BaseException as error:
                    actual=out/'attempts'/v['id']/'execution';report=read(actual/'supervisor-result.json') if (actual/'supervisor-result.json').exists() else {}
                    detail=dict(visit=v['id'],condition=v['condition'],primary=report.get('primary_error',repr(error)),native=report.get('native_first_errors'),product_failure=report.get('product_failure'),cleanup_errors=report.get('cleanup_errors'),exit_codes=report.get('exit_codes'),evidence=str(actual),retry='BLOCKED_EXPLICIT_REVIEW_ONLY')
                    save(out/('failure-'+uuid.uuid4().hex+'.json'),detail);print('CALLER_CONTINUATION_VISIT_FAILED '+json.dumps(detail,ensure_ascii=False),flush=True);raise
                state['successes'][v['id']]=str(actual);campaign.atomic(statepath,state)
        finally:state['active']=False;state['used_seconds']+=time.monotonic()-start;campaign.atomic(statepath,state)
    # Each retained visit keeps its old protocol; new visits use the amendment.
    # Never transplant rows, rewrite old seals, or pretend an unbroken block 3.
    prepare.parent_audit(Path(a['parent']),read(preparation/'parent-tree.json'))
    rows=[]
    for v in parent['schedule']:
        if v['stage']!='PERFORMANCE':continue
        old=v['id'] in prior['successes'];path=Path(prior['successes'][v['id']] if old else state['successes'][v['id']]);extract(rows,v,path,parent if old else p)
    dest=out/('analysis-'+uuid.uuid4().hex);dest.mkdir();r=analysis.write(dest,rows,a['time_gate_approved'])
    save(dest/'continuation-limitations.json',dict(parent_protocol=a['parent_protocol'],amendment=p['sha256'],retained_performance=9,new_performance=7,block3_interrupted=True,causal_verdict='HOLD_CHRONOLOGY_AND_INSTRUMENTATION_REVIEW',prior_failure_preserved=True,strict_acceptance='FAILED',safety_verdict='FAIL',overhead_review='REQUIRED'))
    print('CALLER_CONTINUATION_COMPLETE '+r['status']+' '+r['overhead_gate']+'; cause HOLD; evidence='+str(dest));return 0


def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='action',required=True)
    q=sub.add_parser('prepare');q.add_argument('--parent',type=Path,required=True);q.add_argument('--output',type=Path,required=True);q.add_argument('--caller-stage',type=Path,required=True)
    q=sub.add_parser('auth');q.add_argument('--configuration',type=Path,required=True);q.add_argument('--output',type=Path,required=True)
    q=sub.add_parser('run');q.add_argument('--preparation',type=Path,required=True);q.add_argument('--output',type=Path,required=True);q.add_argument('--approve-preload-resume');q.add_argument('--resume',action='store_true');q.add_argument('--check',action='store_true')
    args=p.parse_args()
    if args.action=='prepare':prepare.prepare(args.parent.resolve(),args.output.resolve(),args.caller_stage.resolve(strict=True));return 0
    if args.action=='auth':auth(args.configuration,args.output);return 0
    state=runtime.WORKSPACE/'state';state.mkdir(exist_ok=True)
    with (state/'.measurement.lock').open('a') as measurement,(state/'.caller-state.lock').open('a') as caller:
        fcntl.flock(measurement,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(caller,fcntl.LOCK_EX|fcntl.LOCK_NB)
        def interrupt(n,f):raise InterruptedError('Caller continuation signal '+str(n))
        previous={n:signal.signal(n,interrupt) for n in [signal.SIGINT,signal.SIGTERM]}
        try:return execute(args.preparation.resolve(),args.output.resolve(),args.approve_preload_resume,args.resume,args.check)
        finally:
            for n,handler in previous.items():signal.signal(n,handler)


if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as e:
        print('CALLER_CONTINUATION_FAILED_NO_RETRY: '+repr(e),file=sys.stderr)
        raise
