# SPDX-License-Identifier: GPL-2.0
"""Immutable C/D/H protocol, sequential production supervisors and explicit resume."""
import argparse,fcntl,hashlib,json,os,shutil,signal,subprocess,sys,time,uuid
from pathlib import Path
from intel_experiment import require,read,save,sha
import runtime,scx
from hybrid import session as h
from . import assets,backend,analysis,session
POLICIES='CDH'
PRIMARY='H-D'
ORDERS=['CDH','DHC','HCD','HDC','DCH','CHD']
LIMITS=dict(attempts=42,segment_invocations=12,segment_seconds=5400,cumulative_seconds=32400,worker_seconds=600,emergency_cleanup_seconds=390,per_visit_reserve_seconds=990,session_seconds=420,loader_seconds=480)

def schedule():
    rows=[]
    for clean,segment in [('audit','functional-audit'),('clean','functional-clean')]:
        rows += [dict(id=f'functional-{p}-{clean}',stage='FUNCTIONAL',segment=segment,policy=p,block=0,position=i+1,observation=clean)for i,p in enumerate(POLICIES)]
    rows += [dict(id=f'block-{b}-{p}',stage='PERFORMANCE',segment=f'block-{b}',policy=p,block=b,position=i+1,observation='clean')for b,order in enumerate(ORDERS,1)for i,p in enumerate(order)]
    require(all(sum(order[pos]==p for order in ORDERS)==2 for p in POLICIES for pos in range(3)),'Order not position balanced')
    return rows

def atomic(path,value):
    tmp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp');save(tmp,value);os.replace(tmp,path)

def tree(path):return {str(p.relative_to(path)):sha(p)for p in sorted(path.rglob('*'))if p.is_file()}

def prepare(out,stage,engine,model,supersedes=None):
    h.safe_boundary();m=assets.verify(stage);require(sha(model)==m['model_sha256'],'Frozen model differs');h.check_host(h.host(m['effective']['cpus']),m['host'])
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    contract=dict(schema=1,study=POLICIES,id=out.name,path=str((out/'protocol.json').resolve()),worktree=str(runtime.WORKSPACE.parent),head=subprocess.check_output(['git','-C',str(runtime.WORKSPACE.parent),'rev-parse','HEAD'],text=True).strip(),branch=subprocess.check_output(['git','-C',str(runtime.WORKSPACE.parent),'branch','--show-current'],text=True).strip(),stage=str(stage),manifest_sha256=sha(stage/'manifest.json'),engine=str(engine),model=str(model),boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),host=m['host'],effective=m['effective'],limits=LIMITS,schedule=schedule(),workload=dict(prompt_tokens=920,generated_tokens=128,concurrent_requests=1,warmup_requests=2,measured_requests=1,cache_prompt=False,n_cache_reuse=0,fixture_sha256=sha(assets.build.HERE/'frozen-request.json'),compute_threads=4,batch_threads=8,http_threads=8,parallel=1,external_observer='OFF',bpf_runtime_statistics='OFF',expected_H_request_calls=dict(prefill=2,decode=127)),measurement_boundaries=dict(primary=('monotonic_ns before H/N ARM or C HTTP operation; after response validation/persistence and H/N DISARM; excludes subsequent snapshots/STOP/cooldown'if POLICIES=='CHN'else'monotonic_ns before H ARM or C/D HTTP operation; after response validation/persistence and H DISARM; excludes subsequent snapshots/STOP/cooldown'),http='POST HTTPConnection through full body JSON read, before response validation/persistence',phase='server response timings'),primary=PRIMARY+' request_with_policy_control_ms',criteria=dict(valid_pairs=6,mean_negative=True,median_negative=True,min_wins=5,ci95_upper_negative=True,all_leave_one_out_negative=True),ci='paired Student t df5 two-sided95%',historical_samples=0,decode_noninferiority_margin=None,metrics=list(analysis.METRICS),cpu_time='NOT_AVAILABLE',migration='NOT_AVAILABLE',strict_acceptance='FAILED',safety_verdict='FAIL',overhead_review='REQUIRED')
    if POLICIES=='CHN':
        contract.update(candidate=m['candidate'],controlled_policies=['H','N'],parent_policy_sources=m['policy_sources'],core_secondary='prefill_ms',selection='No overall selection from Prefill alone when HTTP mean regresses; Decode noninferiority not established')
    if supersedes:
        contract['supersedes']=replacement_contract(supersedes,contract,m)
    save(out/'protocol.json',contract);save(out/'schedule.json',contract['schedule']);save(out/'protocol.sha256.json',dict(sha256=sha(out/'protocol.json')))
    return contract

def check(path):
    c=read(path);require(c.get('study','CDH')==POLICIES,'Wrong study entrypoint for sealed policy set')
    require(sha(path)==read(path.parent/'protocol.sha256.json')['sha256'],'Protocol seal differs')
    require(c['path']==str(path.resolve()) and Path(c['worktree'])==runtime.WORKSPACE.parent,'Wrong campaign/provenance path binding')
    require(c['schedule']==schedule()and c['limits']==LIMITS,'Schedule or existing budget changed')
    m=assets.verify(Path(c['stage']));require(sha(Path(c['stage'])/'manifest.json')==c['manifest_sha256'],'Stage manifest differs')
    for cmd,want in [(['rev-parse','HEAD'],c['head']),(['branch','--show-current'],c['branch']),(['status','--porcelain','--untracked-files=no'],'')]:require(subprocess.check_output(['git','-C',c['worktree'],*cmd],text=True).strip()==want,'Sealed checkout/commit changed or dirty')
    require(c['boot_id']==Path('/proc/sys/kernel/random/boot_id').read_text().strip(),'Campaign boot changed; new campaign required')
    h.safe_boundary();h.check_host(h.host(c['effective']['cpus']),c['host']);require(sha(Path(c['model']))==m['model_sha256'],'Model differs')
    if c.get('supersedes'):
        old=c['supersedes'];require(tree(Path(old['protocol']).parent)==old['files'],'Superseded evidence changed; preserve it and review before execution')
    require(shutil.disk_usage(path.parent).free>=assets.RESERVE+assets.RESULT_BUDGET+(0 if Path(m['install_root']).exists()else assets.INSTALL_BUDGET),'Insufficient reserve/install/results disk budget')
    return c,m

def permissions(root,logs):
    rows=[];error=None;deadline=time.monotonic()+60
    try:
        for args in [['probe'],*[[p,'0'*32,'0','0']for p in POLICIES],['stop','0'*32],['programs'],['links']]:
            cmd=['/usr/bin/sudo','-k','-n',str(root/'broker'),*args];require(time.monotonic()<deadline,'Fixed authorization60s deadline');r=subprocess.run(cmd,capture_output=True,text=True,timeout=min(10,deadline-time.monotonic()));rows.append(dict(argv=cmd,returncode=r.returncode,stdout=r.stdout,stderr=r.stderr));require(r.returncode==0,'Fixed cache-independent authorization failed before requests')
    except BaseException as exc:error=repr(exc);raise
    finally:save(logs,dict(status='FAIL'if error else'PASS',error=error,commands=rows,cached_credentials_used=False))


def install_if_needed(c,m):
    root=Path(m['install_root'])
    if root.exists():assets.verify(root,installed=True);return
    print('ADMIN_INSTALLATION: foreground sudo receives password; no passwords/logged input or power changes.',flush=True)
    subprocess.run(['/usr/bin/sudo','/usr/bin/env','-i','PATH=/usr/bin:/bin','/usr/bin/python3','-B',str(assets.HERE/'cli.py'),'cdh-install','--stage',c['stage'],'--manifest-sha256',c['manifest_sha256']],check=True)
    assets.verify(root,installed=True)

def revalidate(attempt,c,visit):
    require(attempt.resolve().is_relative_to(Path(c['path']).parent/'attempts')and attempt.parent.parent.name==visit['id'],'Completed attempt path/slot binding differs')
    seal=read(attempt/'complete-seal.json');require(seal['contract_sha256']==sha(Path(c['path']))and seal['visit_id']==visit['id'],'Completed visit binding differs')
    actual=tree(attempt);actual.pop('complete-seal.json',None);require(actual==seal['files'],'Completed raw evidence changed')
    require(sha(attempt.parent/'before-visit-readiness.jsonl')==seal['boundary_sha256'],'Completed readiness evidence changed')
    canonical=read(attempt/'comparison-visit-result.json');require(canonical['status']=='CDH_VISIT_PASS'and canonical['policy']==visit['policy']and not canonical['mock'],'Completed comparison visit not valid')
    cfg=read(attempt/'configuration.json');require(cfg['visit_id']==visit['id']and cfg['comparison_policy']==visit['policy'],'Configuration/visit route changed')
    report=read(attempt/'supervisor-result.json');require(report['status']=='H_ONE_TERMINAL_FUNCTIONAL_PASS'and not report['primary_error']and not report['cleanup_errors']and not report['mock'],'Completed supervisor is not valid')
    return backend.audit_visit(attempt,cfg)

def configuration(c,m,v,attempt,root):
    return dict(worktree=c['worktree'],head=c['head'],branch=c['branch'],bundle=m['h_installation'],installation=m['h_installation'],manifest_sha256=m['h_manifest_sha256'],engine=c['engine'],model=c['model'],settings=c['host']['settings'],previous=None,comparison_policy=v['policy'],extension=str(root),contract_sha256=sha(Path(c['path'])),visit_id=v['id'],configuration_path=str(attempt/'configuration.json'))

def run(path,resume=False,segment="all",approve_failed=None):
    c,m=check(path);out=path.parent;statepath=out/'ledger.json'
    if statepath.exists():require(resume,'Campaign already started; explicit --resume only');state=read(statepath)
    else:
        require(not resume,'No existing campaign to resume');prior=c.get('supersedes',{}).get('budget',{})
        state=dict(successes={},attempts={},segments=[],used_seconds=prior.get('used_seconds',0),segment_invocations=prior.get('segment_invocations',0),active_segment=None,prior_attempts=prior.get('attempts',0))
    # Crash reservation is charged at the existing full segment cap; no silent budget reset.
    if state['active_segment']is not None:
        state['used_seconds']+=LIMITS['segment_seconds'];state['active_segment']=None;atomic(statepath,state)
    if approve_failed:
        require(resume,'Explicit failed-boundary approval requires --resume');approve_failed_boundary(c,state,approve_failed)
    require(not any(v['id']in state['attempts']and v['id']not in state['successes']and state.get('approved_retries',{}).get(v['id'])!=state['attempts'][v['id']][-1]for v in c['schedule']),'Failed/incomplete attempt preserved: RESUME_BLOCKED; no automatic retry; explicit cleanup/identity review and new approved recovery contract required')
    # Completed visits are independently revalidated before skip/admission.
    for v in c['schedule']:
        if v['id']in state['successes']:revalidate(Path(state['successes'][v['id']]),c,v)
    observe_background_and_reject_conflicts(out)
    setup_start=time.monotonic();setup_seconds=0.0
    try:
        install_if_needed(c,m);root=Path(m['install_root']);permissions_in_both_contexts(root,out)
    finally:
        setup_seconds=time.monotonic()-setup_start;state['used_seconds']+=setup_seconds;state.setdefault('setup_seconds',[]).append(setup_seconds);atomic(statepath,state)
    require(setup_seconds<LIMITS['segment_seconds'],'Administrator/preflight setup exceeded existing segment cap; no requests started')
    atomic(statepath,state)
    for segment_name in list(dict.fromkeys(v['segment']for v in c['schedule'])):
        if segment!='all' and segment_name!=segment:continue
        segment_current=segment_name
        vv=[v for v in c['schedule']if v['segment']==segment_current];todo=[v for v in vv if v['id']not in state['successes']]
        if not todo:continue
        prior=c['schedule'][:c['schedule'].index(vv[0])]
        require(all(v['id']in state['successes']for v in prior),'Earlier preregistered segment is incomplete; resume it first')
        require(state['segment_invocations']<LIMITS['segment_invocations'],'Invocation budget exhausted')
        require(state['used_seconds']+990*len(todo)<=LIMITS['cumulative_seconds'],'Cumulative time reserve insufficient')
        start=time.monotonic()-setup_seconds;state['used_seconds']-=setup_seconds;setup_seconds=0.0;state['segment_invocations']+=1;state['active_segment']=segment_current;atomic(statepath,state)
        try:
            if vv[0]['stage']=='PERFORMANCE':
                functional_gate(c,state)
            for v in todo:
                require(time.monotonic()-start+990*(len(todo)-todo.index(v))<=LIMITS['segment_seconds'],'Complete-block segment time reserve exhausted; explicit boundary resume required')
                require(state.get('prior_attempts',0)+sum(len(x)for x in state['attempts'].values())<LIMITS['attempts'],'Attempt budget exhausted')
                require(sum(p.stat().st_size for p in out.rglob('*')if p.is_file())<assets.RESULT_BUDGET,'Sealed64MiB raw-result budget exhausted; preserve evidence and stop')
                require(shutil.disk_usage(out).free>=assets.RESERVE,'512MiB reserve unavailable; preserve evidence and stop')
                observe_background_and_reject_conflicts(out)
                h.safe_boundary();h.check_host(h.host(c['effective']['cpus']),c['host']);permissions_in_both_contexts(root,out)
                require(time.monotonic()-start+990*(len(todo)-todo.index(v))<=LIMITS['segment_seconds'],'Block reserve exhausted during pre-load authorization; explicit boundary resume')
                attempt=out/'attempts'/v['id']/uuid.uuid4().hex;attempt.mkdir(parents=True,mode=0o700)
                actual=attempt/'execution';state.setdefault('approved_retries',{}).pop(v['id'],None);state['attempts'].setdefault(v['id'],[]).append(str(actual));atomic(statepath,state)
                worker_deadline=time.monotonic()+LIMITS['worker_seconds']
                session.readiness(attempt/'before-visit-readiness.jsonl',c['host'],c['effective']['cpus'],False,lambda:worker_deadline-time.monotonic())
                # Supervisor owns exclusive out directory; keep boundary evidence alongside it.
                actual=attempt/'execution';actual.parent.mkdir(exist_ok=True)
                cfg=configuration(c,m,v,actual,root);save(attempt/'configuration.json',cfg);cfg['configuration_path']=str(attempt/'configuration.json')
                # Record the immutable route before any process can start.
                atomic(attempt/'configuration.json',cfg)
                product=backend.ComparisonProduct(attempt/'configuration.json')
                supervisor=backend.ComparisonSupervisor(product,actual);supervisor.worker_deadline=worker_deadline
                # Existing per-worker600s bound, including startup/requests; emergency cleanup remains separate.
                deadline=worker_deadline;old=supervisor.check_cancel
                def bounded():old();require(time.monotonic()<deadline,'Existing600s worker deadline expired')
                supervisor.check_cancel=bounded
                print(v['id']+' START; no automatic retry',flush=True);report=supervisor.run()
                validate_visit_report(report,v,actual)
                # Copy of configuration is evidence, not an executable copied provenance module.
                save(actual/'configuration.json',cfg)
                result=backend.audit_visit(actual,cfg)
                save(actual/'comparison-visit-result.json',dict(status='CDH_VISIT_PASS',policy=v['policy'],visit_id=v['id'],stage=v['stage'],mock=report['mock'],supervisor_status=report['status'],note='Inherited supervisor success label is not the policy identity'))
                save(actual/'complete-seal.json',dict(contract_sha256=sha(path),visit_id=v['id'],files=tree(actual),boundary_sha256=sha(actual.parent/'before-visit-readiness.jsonl')))
                state['successes'][v['id']]=str(actual);atomic(statepath,state);print(v['id']+' RAW_COMPLETE_CLEANUP_PASS',flush=True)
                require(time.monotonic()-start<=LIMITS['segment_seconds'],'Segment budget exhausted after visit')
        finally:
            elapsed=time.monotonic()-start;state['used_seconds']+=elapsed;state['segments'].append(dict(segment=segment_current,elapsed_seconds=elapsed,completed=[v['id']for v in vv if v['id']in state['successes']]));state['active_segment']=None;atomic(statepath,state)
    if len(state['successes'])<24:
        print('CDH_SEGMENT_COMPLETE; explicit --resume continues only revalidated completed boundaries',flush=True);return dict(status='CDH_SEGMENT_COMPLETE')
    h.safe_boundary();save(out/('final-cleanup-'+uuid.uuid4().hex+'.json'),dict(status='OWNED_CLEANUP_VALIDATED_SCHED_EXT_DISABLED',global_fd_inventory='NOT_VERIFIED'))
    return analyze_saved(path)

def analyze_saved(path):
    c=read(path);require(sha(path)==read(path.parent/'protocol.sha256.json')['sha256'],'Protocol seal differs')
    state=read(path.parent/'ledger.json');require(len(state['successes'])==24,'Incomplete campaign; never aggregate as18 completed performance visits')
    rows=[];outputs=set()
    for v in c['schedule']:
        result=revalidate(Path(state['successes'][v['id']]),c,v);outputs.update(r['content_sha256']for r in result['rows'])
        if v['stage']=='PERFORMANCE':rows.append(dict(block=v['block'],position=v['position'],policy=v['policy'],**{k:result['rows'][-1][k]for k in analysis.METRICS}))
    require(len(outputs)==1,'Cross-policy output correctness failed; no performance verdict')
    final=path.parent/('analysis-'+uuid.uuid4().hex);final.mkdir();result=analysis.write(final,rows)
    save(final/'execution-history.json',dict(attempts=state['attempts'],segments=state['segments'],segment_invocations=state['segment_invocations'],used_seconds=state['used_seconds'],failed_attempts=sum(len(v)for v in state['attempts'].values())-24,resume_decisions=[dict(path=str(p),sha256=sha(p))for p in path.parent.glob('attempts/*/*/explicit-resume-approval-*.json')]))
    print(POLICIES+'_CAMPAIGN_AUDITED 6 functional sessions;18 performance visits;6 paired blocks; results='+str(final),flush=True);return result


def functional_gate(c,state):
    outputs=set()
    for v in c['schedule'][:6]:
        require(v['id']in state['successes'],'Functional admission incomplete')
        outputs.update(r['content_sha256']for r in revalidate(Path(state['successes'][v['id']]),c,v)['rows'])
    require(len(outputs)==1,'Functional cross-policy output differs; performance is blocked')

def approve_failed_boundary(c,state,visit_id):
    require(visit_id not in state['successes']and visit_id in state['attempts'],'No failed visit to approve')
    old=Path(state['attempts'][visit_id][-1]);require(old.is_relative_to(Path(c['path']).parent/'attempts'),'Recovery path outside campaign')
    report=read(old/'supervisor-result.json')
    require(not report['mock']and not report['cleanup_errors']and report['cleanup']['sched_ext']=='disabled','Failed attempt cleanup is not verified')
    require('loader'not in report['exit_codes']and 'controller'not in report['exit_codes'],'A loaded/measurement failure requires separate review; automatic replay prohibited')
    require(report['primary_error']['stage']in ['authentication','preflight-before-auth','preflight-after-auth','START_LOADER'],'Only pre-load authorization/preflight/reserve failure is resumable here')
    require(all(not Path('/proc',str(pid)).exists()for pid in report['owned_pids'].values()),'Failed attempt process remains; review PID identity')
    cfg=read(old.parent/'configuration.json');require(cfg['head']==c['head']and cfg['contract_sha256']==sha(Path(c['path'])),'Recovery code/contract changed')
    h.safe_boundary();h.check_host(h.host(c['effective']['cpus']),c['host'])
    decision=old.parent/('explicit-resume-approval-'+uuid.uuid4().hex+'.json')
    save(decision,dict(status='EXPLICIT_PRELOAD_RETRY_APPROVED',visit_id=visit_id,previous_attempt=str(old),previous_files=tree(old),contract_sha256=sha(Path(c['path'])),completed_results_reused=True,measurement_started=False))
    state.setdefault('approved_retries',{})[visit_id]=str(old)

def process_observation(proc=Path('/proc')):
    """Persist PID/comm/class only; command lines are used transiently for conflicts."""
    apps=[];runners=[];targets=[]
    for p in proc.glob('[0-9]*'):
        if int(p.name)==os.getpid():continue
        try:
            name=(p/'comm').read_text().strip().lower()
            if name in ['loader-d','loader-n']:targets.append(dict(pid=int(p.name),comm=name))
            if p.stat().st_uid!=os.getuid():continue
            argv=(p/'cmdline').read_bytes().decode(errors='replace').rstrip('\0').split('\0')
            names={Path(a).name.lower()for a in argv}
            row=dict(pid=int(p.name),comm=name)
            if name in ['firefox','discord','chrome','chromium','codex']or names&{'codex','codex.js'}:apps.append(row)
            if (names&{'campaign.py','controller.py','autotune-bootstrap.sh'}and any(a in argv for a in ['--execute','--auto']))or(names&{'cli.py','integration_v2.sh'}and set(argv)&{'cdh-campaign','chn-campaign','chn-plan-run'}):runners.append(row)
            if name in ['llama-server','llama_scx','llama_scx_child']:targets.append(row)
        except (OSError,ProcessLookupError):pass
    sockets=[]
    try:
        for line in (proc/'net/unix').read_text().splitlines()[1:]:
            fields=line.split()
            if len(fields)==8 and fields[-1].startswith('@cdh-'):sockets.append(fields[-1])
    except FileNotFoundError:pass
    return dict(apps=apps,conflicting_campaigns=runners,targets=targets,control_sockets=sockets,command_lines_saved=False,apps_are_advisory=True)

def observe_background_and_reject_conflicts(out):
    observation=process_observation()
    save(out/('background-observation-'+uuid.uuid4().hex+'.json'),observation)
    print('CDH_BACKGROUND_ADVISORY: ordinary apps do not block; close them before measurement if desired; '+json.dumps(observation['apps']),flush=True)
    require(not observation['conflicting_campaigns'],'Another campaign is active: '+json.dumps(observation['conflicting_campaigns']))
    require(not observation['targets']and not observation['control_sockets'],'Existing target/Loader/control socket conflict: '+json.dumps(dict(targets=observation['targets'],sockets=observation['control_sockets'])))

def validate_visit_report(report,visit,actual):
    """Inherited success label is shared; the audited result must match the CDH policy."""
    good=(report.get('status')=='H_ONE_TERMINAL_FUNCTIONAL_PASS'and not report.get('primary_error')and not report.get('product_failure')and not report.get('cleanup_errors')and (report.get('result') or {}).get('status')=='CDH_RAW_REVALIDATED'and (report.get('result') or {}).get('policy')==visit['policy'])
    if good:return
    cp=actual/'checkpoint';tail=[]
    if (cp/'loader.log').exists():
        tail=[line[:2000]for line in (cp/'loader.log').read_text().splitlines()if any(k in line for k in ['llama_scx:', 'MISMATCH', 'FAILED', 'ERROR', 'error:'])][-12:]
    detail=dict(status='CDH_VISIT_FAILED',visit=visit['id'],policy=visit['policy'],evidence=str(actual),primary_error=report.get('primary_error'),product_failure=report.get('product_failure'),cleanup_errors=report.get('cleanup_errors'),exit_codes=report.get('exit_codes'),reported_status=report.get('status'),reported_result=report.get('result'),loader_error_lines=tail,next_visit='NOT_STARTED_NO_AUTOMATIC_RETRY')
    save(actual/'campaign-failure-summary.json',detail)
    print('CDH_VISIT_FAILED: '+json.dumps(detail,ensure_ascii=False),flush=True)
    raise RuntimeError('CDH visit '+visit['id']+' policy='+visit['policy']+' failed; primary='+json.dumps(detail['primary_error'])+'; evidence='+str(actual))

def permissions_in_both_contexts(root,out):
    permissions(root,out/('permissions-parent-'+uuid.uuid4().hex+'.json'))
    proof=out/('permissions-controller-'+uuid.uuid4().hex+'.json')
    argv=[sys.executable,'-B',str(assets.HERE/'cli.py'),'cdh-auth-check','--extension',str(root),'--output',str(proof)]
    result=subprocess.run(argv,start_new_session=True,capture_output=True,text=True,timeout=60)
    save(out/('controller-auth-scope-'+uuid.uuid4().hex+'.json'),dict(argv=argv,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr,controlling_terminal=False,cached_credentials_used=False))
    require(result.returncode==0 and proof.exists()and read(proof)['status']=='PASS','Fixed authorization in actual controller session scope failed before kernel load; no requests started')

def replacement_contract(previous,current,manifest):
    """A new immutable campaign, never repair a failed ledger or inherit samples.

    Prior time/attempt/invocation consumption is charged against unchanged caps.
    The prior raw tree remains bound and independently readable at its old path.
    """
    previous=Path(previous).resolve(strict=True);old=read(previous);state=read(previous.parent/'ledger.json')
    require(sha(previous)==read(previous.parent/'protocol.sha256.json')['sha256'],'Previous protocol seal differs')
    require(state['active_segment']is None,'Previous campaign did not end at an audited boundary; review cleanup first')
    require(old['schedule']==current['schedule']and old['limits']==current['limits']and old['workload']==current['workload']and old['measurement_boundaries']==current['measurement_boundaries'],'Replacement changes experimental design')
    require(old['host']['settings']==current['host']['settings']and old['effective']['cpus']==current['effective']['cpus']and old['model']==current['model'],'Replacement environment/resources/model differs')
    old_manifest=read(Path(old['stage'])/'manifest.json')
    require(old_manifest['h_manifest_sha256']==manifest['h_manifest_sha256']and old_manifest['policy_sources']==manifest['policy_sources'],'Replacement server/H/D policy source differs')
    for v in old['schedule']:
        if v['id']in state['successes']:revalidate(Path(state['successes'][v['id']]),old,v)
    require(not any(v['stage']=='PERFORMANCE'and v['id']in state['successes']for v in old['schedule']),'Do not silently replace a campaign with valid measured performance; separate review required')
    h.safe_boundary()
    return dict(status='NEW_CAMPAIGN_REQUIRED',protocol=str(previous),files=tree(previous.parent),completed_visits_preserved=list(state['successes']),completed_visits_reused=0,reason='Source/Loader/install receipt changed; old loaded failure is not resumable; no PASS rewrite or sample import',budget=dict(attempts=state.get('prior_attempts',0)+sum(map(len,state['attempts'].values())),segment_invocations=state['segment_invocations'],used_seconds=state['used_seconds']))
