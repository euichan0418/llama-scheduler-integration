"""Single-terminal, single diagnostic by default. Comparison is a separate action."""
import argparse,fcntl,json,os,shutil,signal,subprocess,sys,time,uuid
from pathlib import Path
import runtime,scx
from intel_experiment import read,save,sha,require
from hybrid import session as h
from cdh import campaign,backend
from . import assets,analysis,product
def tree(path):return campaign.tree(path)
def conflicts(out):
    observation=campaign.process_observation();save(out/('background-'+uuid.uuid4().hex+'.json'),observation)
    require(not observation['targets']and not observation['control_sockets']and not observation['conflicting_campaigns'],'Existing server/Loader/socket/campaign conflict')
    others=[]
    for p in Path('/proc').glob('[0-9]*'):
        if int(p.name)==os.getpid():continue
        try:
            args=(p/'cmdline').read_bytes().decode(errors='replace').split('\0')
            if Path(args[0]).name in ['python3','python3.12','python']and any(a in args for a in ['cps-single','cps-compare','chn-campaign','chn-plan-run','cdh-campaign']):others.append(int(p.name))
        except OSError:pass
    require(not others,'Another formal campaign process: '+str(others))
    print('CALLER_BACKGROUND_ADVISORY: apps do not block; PID/comm only recorded',flush=True)
def check(stage,out,head):
    require(os.getuid()!=0,'Never sudo the whole runner');m=assets.verify(stage)
    require(sha(stage/'manifest.json')==head,'Stage manifest seal differs')
    require(not subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],text=True).strip(),'Clean committed diagnostic worktree required')
    tracked=set(subprocess.check_output(['git','ls-files'],text=True).splitlines())
    require(all('new-a-workspace/'+name in tracked for name in m['sources']),'Every diagnostic source must be committed/tracked, not an untracked runtime')
    h.safe_boundary();h.check_host(h.host(m['effective']['cpus']),m['host'])
    require(shutil.disk_usage(out.parent).free>=assets.REQUIRED_FREE,'592MiB reserve/install/results budget required')
    out.mkdir(parents=True,mode=0o700,exist_ok=True);conflicts(out)
    checks=out/'checks'/uuid.uuid4().hex;checks.mkdir(parents=True)
    p=argparse.ArgumentParser();runtime.add_configuration(p);p.set_defaults(relaxed_host_checks=False,action='h-prepare')
    args=p.parse_args(['--resources','intel-hybrid-auto','--profile','unified-conservative','--policy','phase-fixed','--pool','roles','--transport','scalar']);args.installation=Path(m['h_installation']);args.model=Path(m['model']);args.owner_pid=os.getpid();args.output=checks/'checkpoint'
    import contextlib
    with (checks/'official-prepare.log').open('x')as log,contextlib.redirect_stdout(log):h.prepare(args);h.preflight(args.output)
    cp=read(args.output/'checkpoint.json')
    for k in ['threads','batch_threads','threads_http','cpus','profile','policy','pool','transport','mixed_prefill']:require(cp['effective'][k]==m['effective'][k],'Resolved resource differs: '+k)
    save(checks/'check.json',dict(status='CALLER_OFFICIAL_PREFLIGHT_PASS_NO_LOAD',sudo='NOT_RUN',attach='NOT_RUN',inference='NOT_RUN'))
    return m
def install(stage,m,manifest_hash):
    if Path(m['install_root']).exists():
        assets.verify(Path(m['install_root']),True);require(sha(Path(m['install_root'])/'manifest.json')==manifest_hash,'Installed manifest differs');return
    print('CALLER_ADMIN_CHECKPOINT: foreground sudo receives password; fixed observer assets only',flush=True)
    subprocess.run(['/usr/bin/sudo',*assets.administrator_command(stage,m,manifest_hash)],check=True)
    assets.verify(Path(m['install_root']),True)
    require(sha(Path(m['install_root'])/'manifest.json')==manifest_hash,'Installed manifest differs')
def auth(cfg,out):
    rows=[];error=None
    try:
        for root,expected in [(cfg['extension'],'CDH_FIXED_BROKER_READY'),(cfg['caller_state']['installation'],'CPS_FIXED_BROKER_READY')]:
            cmd=['/usr/bin/sudo','-k','-n',str(Path(root)/'broker'),'probe'];r=subprocess.run(cmd,capture_output=True,text=True,timeout=10);rows.append(dict(argv=cmd,returncode=r.returncode,stdout=r.stdout,stderr=r.stderr));require(r.returncode==0 and r.stdout.strip()==expected,'Fixed cache-independent authorization failed before request')
        product.inventory(Path(cfg['caller_state']['installation']),out.parent,'caller-before-load-'+uuid.uuid4().hex+'.json')
    except BaseException as exc:error=repr(exc);raise
    finally:save(out,dict(status='FAIL'if error else'PASS',error=error,commands=rows,cached_credentials_used=False))
def configuration(protocol,m,v,config):
    root=runtime.WORKSPACE.parent
    return dict(worktree=str(root),head=protocol['head'],branch=protocol['branch'],bundle=m['h_installation'],installation=m['h_installation'],manifest_sha256=m['h_receipt'],engine=m['engine'],model=m['model'],settings=m['host']['settings'],previous=None,comparison_policy=v['condition'][0],extension=m['comparison_installation'],contract_sha256=protocol['sha256'],visit_id=v['id'],configuration_path=str(config),caller_state=dict(mode=v['condition'].split('_')[1],installation=m['install_root'],condition=v['condition'],contract_sha256=protocol['sha256']))
def completed(path,protocol,v):
    seal=read(path/'complete-seal.json');actual=tree(path);actual.pop('complete-seal.json',None)
    require(actual==seal['files']and seal['protocol']==protocol['sha256']and seal['visit']==v['id'],'Completed evidence seal/binding changed')
    cfg=read(path/'configuration.json');require(cfg['visit_id']==v['id']and cfg['caller_state']['condition']==v['condition']and not read(path/'supervisor-result.json')['mock'],'Not a valid actual diagnostic visit')
    require(Path(cfg['configuration_path']).resolve()==(path.parent/'configuration.json').resolve()and sha(Path(cfg['configuration_path']))==sha(path/'configuration.json'),'Completed parent configuration binding differs')
    return product.audit(path,cfg)
def run_visit(out,protocol,m,v):
    deadline=time.monotonic()+600
    conflicts(out);h.safe_boundary();h.check_host(h.host(m['effective']['cpus']),m['host'])
    slot=out/'attempts'/v['id'];slot.mkdir(parents=True,exist_ok=False)
    cp=slot/'configuration.json';cfg=configuration(protocol,m,v,cp);save(cp,cfg);auth(cfg,slot/'parent-authorization.json')
    remaining=lambda:deadline-time.monotonic()
    from cdh.session import readiness
    readiness(slot/'readiness.jsonl',m['host'],m['effective']['cpus'],False,remaining)
    actual=slot/'execution';p=product.Product(cp);s=backend.ComparisonSupervisor(p,actual);s.worker_deadline=deadline
    old=s.check_cancel
    def bounded():old();require(time.monotonic()<s.worker_deadline,'Existing600s worker deadline')
    s.check_cancel=bounded
    print(v['id']+' START; no automatic retry',flush=True);report=s.run()
    campaign.validate_visit_report(report,dict(id=v['id'],policy=v['condition'][0]),actual)
    save(actual/'configuration.json',cfg);product.audit(actual,cfg)
    save(actual/'complete-seal.json',dict(protocol=protocol['sha256'],visit=v['id'],files=tree(actual)))
    print(v['id']+' RAW_COMPLETE_CLEANUP_PASS',flush=True);return actual
def schedule(comparison):
    if not comparison:return [dict(id='single-H-ON',condition='H_ON',block=0,position=1,stage='SINGLE',segment='single')]
    rows=[dict(id=f'functional-{c}-{mode}',condition=c,block=0,position=i+1,stage='FUNCTIONAL',segment='functional-'+mode)for mode in ['audit','clean']for i,c in enumerate(analysis.CONDITIONS)]
    rows += [dict(id=f'block-{b}-{c}',condition=c,block=b,position=i+1,stage='PERFORMANCE',segment=f'block-{b}')for b,order in enumerate(analysis.ORDERS,1)for i,c in enumerate(order)]
    require(all(sum(order[i]==c for order in analysis.ORDERS)==1 for i in range(4)for c in analysis.CONDITIONS),'ON/OFF position balance differs')
    return rows
def execute(stage,out,manifest_hash,*,comparison=False,review=None,check_only=False,resume=False,approve_gate=False):
    m=check(stage,out,manifest_hash)
    if comparison:
        require(review is not None,'Separate reviewed single diagnostic proof required; single never starts comparison')
        single=read(review/'single-review.json');require(single['status']=='CALLER_SINGLE_DIAGNOSTIC_PASS'and single['manifest']==manifest_hash,'Different/unvalidated single evidence')
        protocol=read(review/'protocol.json');protocol['sha256']=sha(review/'protocol.json');completed(Path(single['execution']),protocol,schedule(False)[0])
        require(approve_gate,'HOLD: time-only influence criteria require explicit pre-run approval; legacy CPU gate is unavailable')
    if check_only:print('CALLER_OFFICIAL_PREFLIGHT_PASS_NO_LOAD');return 0
    proto_path=out/'protocol.json'
    if proto_path.exists():
        require(resume,'Existing campaign requires explicit --resume');protocol=read(proto_path);require(sha(proto_path)==read(out/'protocol.sha256.json')['sha256'],'Protocol seal changed')
        require(protocol['head']==subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()and protocol['manifest']==manifest_hash and protocol['comparison']==comparison,'Resume identity differs')
    else:
        require(not resume,'No campaign to resume')
        protocol=dict(schema=1,head=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),branch=subprocess.check_output(['git','branch','--show-current'],text=True).strip(),worktree=str(runtime.WORKSPACE.parent),path=str(out/'protocol.json'),manifest=manifest_hash,comparison=comparison,schedule=schedule(comparison),limits=campaign.LIMITS,diagnostic_wall_limit_s=10800 if comparison else 5400,time_gate_approved=approve_gate,source_identity=m['sources'],strict_acceptance='FAILED',safety_verdict='FAIL',overhead_review='REQUIRED',historical_samples=0)
        save(proto_path,protocol);save(out/'schedule.json',protocol['schedule']);save(out/'protocol.sha256.json',dict(sha256=sha(proto_path)))
    protocol['sha256']=sha(proto_path)
    statepath=out/'ledger.json';state=read(statepath)if statepath.exists()else dict(successes={},attempts={},used_seconds=0,segments=0,active=False)
    require(not state['active'],'Interrupted active segment requires cleanup/identity review; no automatic retry')
    require(all(k in state['successes']for k in state['attempts']),'Failed/incomplete attempt preserved; RESUME_BLOCKED')
    for v in protocol['schedule']:
        if v['id']in state['successes']:completed(Path(state['successes'][v['id']]),protocol,v)
    if not comparison and 'single-H-ON'in state['successes'] and (out/'single-review.json').exists():
        review=read(out/'single-review.json')
        require(review==dict(status='CALLER_SINGLE_DIAGNOSTIC_PASS',manifest=manifest_hash,execution=state['successes']['single-H-ON'],comparison_sample=False),'Existing single review differs; preserve it')
        print('CALLER_SINGLE_DIAGNOSTIC_PASS; revalidated existing result; comparison NOT_STARTED; evidence='+str(out));return 0
    setup=time.monotonic()
    try:install(stage,m,manifest_hash)
    finally:
        state['used_seconds']+=time.monotonic()-setup
        state.setdefault('setup_seconds',[]).append(time.monotonic()-setup);campaign.atomic(statepath,state)
    for segment in dict.fromkeys(v['segment']for v in protocol['schedule']):
        vv=[v for v in protocol['schedule']if v['segment']==segment and v['id']not in state['successes']]
        if not vv:continue
        if vv[0]['stage']=='PERFORMANCE':require(all(v['id']in state['successes']for v in protocol['schedule']if v['stage']=='FUNCTIONAL'),'Eight fresh Audit/Clean proofs required')
        require(state['segments']<12 and state['used_seconds']+990*len(vv)<=min(32400,10800 if comparison else 5400),'Unchanged cumulative diagnostic budget unavailable')
        start=time.monotonic();state['segments']+=1;state['active']=True;campaign.atomic(statepath,state)
        try:
            for v in vv:
                require(time.monotonic()-start+990*(len(vv)-vv.index(v))<=5400,'Complete-block reserve exhausted')
                require(len(state['attempts'])<42 and shutil.disk_usage(out).free>=536870912,'Attempt/disk reserve exhausted')
                require(sum(p.stat().st_size for p in out.rglob('*')if p.is_file())<67108864,'64MiB result budget exhausted')
                state['attempts'][v['id']]=True;campaign.atomic(statepath,state)
                try:actual=run_visit(out,protocol,m,v)
                except BaseException as error:
                    slot=out/'attempts'/v['id'];actual=slot/'execution';report=read(actual/'supervisor-result.json')if(actual/'supervisor-result.json').exists()else{}
                    log=actual/'checkpoint/caller-collector.stderr.log';native=[]
                    if log.exists():native=[s[:2000]for s in log.read_text().splitlines()if any(k in s for k in ['libbpf:','CPS_TERMINAL','CPS_NATIVE_ERROR','CPS_EXIT'])][:16]
                    detail=dict(visit=v['id'],condition=v['condition'],primary=report.get('primary_error',repr(error)),product_failure=report.get('product_failure'),cleanup_errors=report.get('cleanup_errors'),exit_codes=report.get('exit_codes'),native_first_lines=native,evidence=str(slot),retry='BLOCKED_EXPLICIT_REVIEW_ONLY')
                    save(out/('failure-'+uuid.uuid4().hex+'.json'),detail);print('CALLER_VISIT_FAILED '+json.dumps(detail,ensure_ascii=False),flush=True);raise
                state['successes'][v['id']]=str(actual);campaign.atomic(statepath,state)
        finally:state['active']=False;state['used_seconds']+=time.monotonic()-start;campaign.atomic(statepath,state)
    if not comparison:
        path=Path(state['successes']['single-H-ON']);save(out/'single-review.json',dict(status='CALLER_SINGLE_DIAGNOSTIC_PASS',manifest=manifest_hash,execution=str(path),comparison_sample=False));print('CALLER_SINGLE_DIAGNOSTIC_PASS; comparison NOT_STARTED; evidence='+str(out));return 0
    rows=[]
    for v in protocol['schedule']:
        if v['stage']!='PERFORMANCE':continue
        actual=Path(state['successes'][v['id']]);raw=completed(actual,protocol,v);r=dict(block=v['block'],condition=v['condition'],position=v['position'],**{k:raw['rows'][-1][k]for k in analysis.METRICS})
        if v['condition'].endswith('ON'):
            calls=read(actual/'checkpoint/caller-complete.json')['state']['calls'];calls=[c for c in calls if c['measured']];r['caller']={k:sum(c[k]for c in calls)for k in ['runnable_wait_ns','nonexecution_ns']}
            r['caller'].update({k+'_ns':sum(c['times_ns'][k]for c in calls)for k in ['sleep_block','scheduled_residence','wake_wait','preempt_wait','requeue_wait']})
        rows.append(r)
    dest=out/('analysis-'+uuid.uuid4().hex);dest.mkdir();result=analysis.write(dest,rows,protocol['time_gate_approved']);print(result['status']+' '+result['overhead_gate']+' evidence='+str(dest));return 0
