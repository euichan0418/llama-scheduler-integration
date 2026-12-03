"""Finite staged research, using the successful real single-terminal supervisor."""
import argparse,contextlib,fcntl,json,os,shutil,signal,subprocess,sys,time,uuid
from pathlib import Path
from intel_experiment import read,save,sha,require
import runtime
from hybrid import session as h
from cdh import assets as old_assets,campaign,cli as old_cli,session
from . import assets,admin,plan,product,analysis

@contextlib.contextmanager
def locks():
    # Also lock the original workspace so a different worktree cannot interleave.
    common=Path(subprocess.check_output(['git','rev-parse','--git-common-dir'],text=True).strip()).resolve().parent/'new-a-workspace/state'
    paths=sorted(set([runtime.WORKSPACE/'state/.measurement.lock',common/'.measurement.lock',common/'.policy-research.lock']))
    with contextlib.ExitStack()as stack:
        for path in paths:
            path.parent.mkdir(parents=True,exist_ok=True);fd=stack.enter_context(path.open('a'));fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield

def head():return subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
def branch():return subprocess.check_output(['git','branch','--show-current'],text=True).strip()

def prepare(stage,out):
    plan.validate_plan();m=assets.verify(stage);h.safe_boundary();h.check_host(h.host(m['effective']['cpus']),m['host'])
    require(subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],text=True).strip()=='','Commit reviewed research sources before sealing a runnable protocol')
    out.mkdir(parents=True,mode=0o700,exist_ok=False)
    c=dict(schema=1,path=str(out/'protocol.json'),worktree=str(runtime.WORKSPACE.parent),head=head(),branch=branch(),stage=str(stage),manifest_sha256=sha(stage/'manifest.json'),source_identity=assets.sources(),limits=plan.LIMITS,orders=dict(explore=plan.EXPLORE,expand=plan.EXPAND,confirm=plan.CONFIRM),host=m['host'],effective=m['effective'],model=m['model'],engine=m['engine'],boot=m['boot'],measurement=dict(primary='monotonic_ns before real H-family ARM or Linux HTTP operation through validated/persisted HTTP response and real DISARM; excludes subsequent snapshots, STOP, startup, cooling',http='POST until full JSON response, before validation/persistence',phase='server response timings',warmup=2,measured=1,prompt=920,generated=128,cache=0,fixture_sha256=sha(assets.build.HERE/'frozen-request.json'),external_collector='OFF',runtime_statistics='OFF',cpu_cost='NOT_AVAILABLE',migrations='NOT_AVAILABLE'),selection=dict(prefill_exploration=dict(mean_median_negative=True,min_wins=3,all_LOO_negative=True),prefill_expansion=dict(mean_median_negative=True,min_wins=2),exploration_pairs=4,min_wins=3,mean_median_negative=True,all_LOO_negative=True,decode_mean_increase_screen_pct=2,rank='lowest mean candidate-minus-H completion; tie P(slot F) before T(slot R)',expansion_pairs=3,expansion_min_wins=2,confirm_pairs=6,confirm_min_wins=5,confirm_ci95_upper_negative=True,confirm_all_LOO_negative=True,decode_noninferiority_margin=None),historical_samples=0,strict_acceptance='FAILED',safety_verdict='FAIL',overhead_review='REQUIRED')
    c['candidate_definitions']=assets.policies.CANDIDATES;c['study']=m.get('study');c['arm_aliases']=m.get('arm_aliases');c['quota_origin']=m.get('initial_used',0);c['history']=m.get('history',{});c['supersedes']=m.get('preserved_campaign');save(out/'schedules.json',dict(functional=plan.visits('functional'),explore=plan.visits('explore'),**{w:{s:plan.visits(s,w)for s in ['expand','confirm']}for w in 'FR'}));c['schedules_sha256']=sha(out/'schedules.json')
    save(out/'protocol.json',c);save(out/'protocol.sha256.json',dict(sha256=sha(out/'protocol.json')))
    return c

def check(path,full=False):
    c=read(path);require(c['path']==str(path.resolve())and sha(path)==read(path.parent/'protocol.sha256.json')['sha256'],'Protocol seal/path changed')
    require(c['head']==head()and c['branch']==branch()and c['worktree']==str(runtime.WORKSPACE.parent),'Sealed code/branch differs')
    require(subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],text=True).strip()=='','Worktree dirty')
    require(c['limits']==plan.LIMITS and c['source_identity']==assets.sources(),'Code/budget changed')
    require(c['orders']==dict(explore=plan.EXPLORE,expand=plan.EXPAND,confirm=plan.CONFIRM)and sha(path.parent/'schedules.json')==c['schedules_sha256'],'Schedule/order seal differs')
    if c.get('supersedes'):
        prior=c['supersedes']
        for item in [prior,*prior.get('ancestors',[])]:require(campaign.tree(Path(item['path']))==read(Path(item['tree'])) and sha(Path(item['tree']))==item['tree_sha256'],'Preserved failure evidence changed')
    m=assets.verify(Path(c['stage']));require(sha(Path(c['stage'])/'manifest.json')==c['manifest_sha256'],'Stage changed')
    require(c['study']==m['study']and c['arm_aliases']==m['arm_aliases']and c['candidate_definitions']==assets.policies.CANDIDATES,'Study/candidate contract differs')
    require(c['boot']==m['boot'],'Boot binding differs');h.safe_boundary();h.check_host(h.host(c['effective']['cpus']),c['host'])
    require(sha(Path(c['model']))==m['model_sha256'],'Model changed');assets.build.server_contract(Path(c['engine']))
    require(shutil.disk_usage(path.parent).free>=assets.RESERVE+assets.RESULTS+assets.ROOT_RESULTS+assets.INSTALL,'Insufficient run reserve')
    if full:
        d=path.parent/'checks'/uuid.uuid4().hex;d.mkdir(parents=True)
        campaign.observe_background_and_reject_conflicts(d)
        args=argparse.ArgumentParser();runtime.add_configuration(args);args.set_defaults(relaxed_host_checks=False,action='h-prepare')
        a=args.parse_args(['--resources','intel-hybrid-auto','--profile','unified-conservative','--policy','phase-fixed','--pool','roles','--transport','scalar']);a.installation=Path(m['borrowed']['h']['root']);a.model=Path(c['model']);a.owner_pid=os.getpid();a.output=d/'checkpoint'
        with (d/'shared-prepare.log').open('x')as log,contextlib.redirect_stdout(log):h.prepare(a)
        h.preflight(a.output);save(d/'disk.json',assets.disk(Path(c['stage']),path.parent));save(d/'check.json',dict(status='NONPRIVILEGED_PREFLIGHT_PASS',admin='NOT_RUN',admission='NOT_RUN',attach='NOT_RUN',inference='NOT_RUN'))
    return c,m

def install(c,m,out):
    root=Path(m['install_root']);stage=Path(c['stage'])
    if root.exists():
        assets.verify(root,True);require(sha(root/'manifest.json')==c['manifest_sha256'],'Installed contract differs');return
    cmd=['/usr/bin/sudo','/usr/bin/env','-i','PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-c',assets.BOOTSTRAP,str(assets.HERE/'admin.py'),m['installer_sha256'],'--stage',str(stage),'--manifest-sha256',c['manifest_sha256'],'--installer-sha256',m['installer_sha256']]
    print('ADMIN_CHECKPOINT: foreground sudo; finite total='+str(m['limit'])+' carried='+str(m.get('initial_used',0))+' new admissions=51; old counters unchanged.',flush=True)
    r=subprocess.run(cmd);save(out/('admin-'+uuid.uuid4().hex+'.json'),dict(returncode=r.returncode,manifest=c['manifest_sha256']))
    require(r.returncode==0,'Administrator preparation failed; no request started');assets.verify(root,True)

def raw_validate(actual,c,v):
    seal=read(actual/'complete-seal.json');tree=campaign.tree(actual);tree.pop('complete-seal.json',None)
    require(seal['protocol']==sha(Path(c['path']))and seal['visit']==v['id']and seal['files']==tree,'Completed raw seal differs')
    cfg=read(actual/'configuration.json');require(cfg['variant']==v['variant']and cfg['visit_id']==v['id']and cfg['contract_sha256']==sha(Path(c['path'])),'Completed visit/variant contract differs')
    require(actual.resolve().is_relative_to(Path(c['path']).parent/'attempts')and actual.parent.parent.name==v['id'],'Completed slot path differs')
    report=read(actual/'supervisor-result.json');campaign.validate_visit_report(report,dict(id=v['id'],policy=cfg['comparison_policy']),actual)
    require(not report['mock'],'Kernel/LLM double cannot be reused as actual performance')
    return product.audit(actual,cfg)

def configuration(c,m,v,actual,index,remaining):
    old=read(Path(m['borrowed']['cdh']['root'])/'manifest.json');family='C'if v['variant']=='C'else'H'
    cfg=campaign.configuration(dict(c,**{'path':c['path']}),old,dict(policy=family,id=v['id']),actual,Path(m['borrowed']['cdh']['root']))
    cfg.update(candidate_name=plan.ARM_NAMES[v['variant']],variant=v['variant'],head=c['head'],branch=c['branch'],worktree=c['worktree'],research=dict(stage=c['stage'],manifest_sha256=c['manifest_sha256'],variant=v['variant'],admission_index=m.get('initial_used',0)+index,required_remaining_stage=remaining))
    cfg['research'].update(study=m.get('study'),candidate_name=plan.ARM_NAMES[v['variant']])
    return cfg

def execute_visit(c,m,v,state,out,remaining):
    require(v['id']not in state['attempts'],'Failed/unfinished visit exists: preserve and review; no automatic replay')
    campaign.observe_background_and_reject_conflicts(out);h.safe_boundary();h.check_host(h.host(m['effective']['cpus']),c['host'])
    require(len(state['attempts'])<51,'Attempt cap exhausted')
    slot=out/'attempts'/v['id']/uuid.uuid4().hex;slot.mkdir(parents=True,mode=0o700);actual=slot/'execution'
    cfg=configuration(c,m,v,actual,len(state['attempts']),remaining);cfg['configuration_path']=str(slot/'configuration.json');save(slot/'configuration.json',cfg)
    # Confirm actual finite admission, not merely authentication, before slot commit.
    a=product.admission(Path(m['install_root']),slot/'admission.json',expected_limit=m['limit']);require(a['used']==m.get('initial_used',0)+len(state['attempts'])and a['remaining']>=remaining,'Root quota/ledger mismatch or stage capacity insufficient')
    state['attempts'][v['id']]=str(actual);campaign.atomic(out/'ledger.json',state)
    deadline=time.monotonic()+600
    session.readiness(slot/'readiness.jsonl',c['host'],c['effective']['cpus'],False,lambda:deadline-time.monotonic())
    s=product.Supervisor(product.Product(slot/'configuration.json'),actual);s.worker_deadline=deadline;old=s.check_cancel
    def bounded():old();require(time.monotonic()<deadline,'Existing worker600s deadline')
    s.check_cancel=bounded
    print(v['id']+' START; variant='+v['variant']+'; candidate='+plan.ARM_NAMES[v['variant']]+'; no automatic request retry',flush=True)
    report=s.run();campaign.validate_visit_report(report,dict(id=v['id'],policy=cfg['comparison_policy']),actual)
    save(actual/'configuration.json',cfg);raw=product.audit(actual,cfg)
    save(actual/'complete-seal.json',dict(protocol=sha(Path(c['path'])),visit=v['id'],files=campaign.tree(actual)))
    state['successes'][v['id']]=str(actual);campaign.atomic(out/'ledger.json',state)
    print(v['id']+' RAW_COMPLETE_CLEANUP_PASS',flush=True);return raw

def rows_for(c,state,stage,winner=None):
    rows=[];outputs=set();conditions=[]
    for v in plan.visits(stage,winner):
        require(v['id']in state['successes'],'Incomplete stage; no valid aggregation')
        raw=raw_validate(Path(state['successes'][v['id']]),c,v);outputs.update(r['content_sha256']for r in raw['rows']);conditions.append(raw['execution_conditions'])
        rows.append(dict(stage=stage,block=v['block'],position=v['position'],variant=v['variant'],**{k:raw['rows'][-1][k]for k in plan.METRICS}))
    require(len(outputs)==1,'Cross-policy output differs');require(all(v==conditions[0]for v in conditions),'Cross-policy environment/cgroup differs')
    first=plan.visits('functional')[0]
    if first['id']in state['successes']:
        ref=raw_validate(Path(state['successes'][first['id']]),c,first);require(outputs=={r['content_sha256']for r in ref['rows']},'Stage output differs from functional gate');require(conditions[0]==ref['execution_conditions'],'Stage environment/cgroup differs from functional gate')
    return rows

def function_gate(c,state):
    outputs=set()
    for v in plan.visits('functional'):
        require(v['id']in state['successes'],'All eight functional Audit/Clean sessions must pass before performance')
        outputs.update(r['content_sha256']for r in raw_validate(Path(state['successes'][v['id']]),c,v)['rows'])
    require(len(outputs)==1,'Functional cross-policy output mismatch')

def run(path,resume=False,segment='all'):
    setup_start=time.monotonic();c,m=check(path,True);out=path.parent;ledger=out/'ledger.json'
    if ledger.exists():require(resume,'Existing campaign: explicit --resume only');state=read(ledger)
    else:
        require(not resume,'No campaign to resume');state=dict(attempts={},successes={},segments=[],used_seconds=0,active=False,decisions={});state['used_seconds']=c.get('history',{}).get('used_seconds',0);state['segments']=c.get('history',{}).get('segments',[]);state['prior_attempts']=m.get('initial_used',0);save(ledger,state)
    require(not state['active'],'Unclean interruption: explicit safety/identity audit required; no automatic resume')
    # Every completed visit is rechecked before installation/admission or skip.
    catalog=plan.visits('functional')+plan.visits('explore')+[v for w in 'FR' for s in ['expand','confirm'] for v in plan.visits(s,w)]
    for vid,actual in state['successes'].items():
        matches=[v for v in catalog if v['id']==vid];require(len(matches)==1,'Unknown/repeated success slot');raw_validate(Path(actual),c,matches[0])
    require(set(state['attempts'])==set(state['successes']),'Failed/unfinished visit prevents automatic resume; completed results preserved')
    install(c,m,out)
    setup_elapsed=time.monotonic()-setup_start;state['used_seconds']+=setup_elapsed;state.setdefault('setup_history',[]).append(dict(elapsed=setup_elapsed,includes_foreground_auth=True));campaign.atomic(ledger,state)
    require(state['used_seconds']<=32400,'Cumulative budget exhausted during setup; no visit started')
    for stage in ['functional','explore','expand','confirm']:
        if stage!='functional':function_gate(c,state)
        winner=None
        if stage in ['expand','confirm']:
            exploration=rows_for(c,state,'explore');decision=plan.select(exploration)
            if 'selection'in state['decisions']:require(state['decisions']['selection']==decision,'Selection evidence changed')
            else:state['decisions']['selection']=decision;campaign.atomic(ledger,state)
            winner=decision['winner']
            if winner is None:return finish(c,state,'NO_CANDIDATE_PASSED_EXPLORATION_KEEP_H')
        if stage=='confirm':
            expanded=rows_for(c,state,'expand',winner);passed=plan.expand_pass(expanded,winner)
            state['decisions']['expansion']=dict(passed=passed,winner=winner);campaign.atomic(ledger,state)
            if not passed:return finish(c,state,'CANDIDATE_FAILED_EXPANSION_KEEP_H')
        vv=plan.visits(stage,winner)
        # Complete blocks only (functional Audit and Clean each four visits).
        groups=[vv[i:i+(4 if stage in ['functional','explore']else 3)]for i in range(0,len(vv),4 if stage in ['functional','explore']else 3)]
        for group in groups:
            label=stage+'-'+(group[0].get('observation')if stage=='functional'else str(group[0]['block']))
            todo=[v for v in group if v['id']not in state['successes']]
            if not todo:continue
            if segment!='all'and segment!=label:continue
            require(len(state['segments'])<20,'Finite segment budget exhausted')
            require(state['used_seconds']+990*len(todo)<=32400,'Original cumulative32400s reserve exhausted; stop at boundary')
            a=product.admission(Path(m['install_root']),out/('stage-admission-'+uuid.uuid4().hex+'.json'),expected_limit=m.get('limit',51))
            remaining_stage=sum(v['id']not in state['successes']for v in vv)
            require(a['used']==m.get('initial_used',0)+len(state['attempts'])and a['remaining']>=remaining_stage,'Finite stage quota unavailable')
            start=time.monotonic();state['active']=True;campaign.atomic(ledger,state)
            try:
                for i,v in enumerate(todo):
                    require(time.monotonic()-start+990*(len(todo)-i)<=5400,'Original segment5400s reserve exhausted')
                    require(sum(p.stat().st_size for p in out.rglob('*')if p.is_file())<assets.RESULTS and shutil.disk_usage(out).free>=assets.RESERVE,'Raw result budget/reserve exhausted')
                    try:execute_visit(c,m,v,state,out,sum(x['id']not in state['successes']for x in vv))
                    except BaseException as error:
                        actual=Path(state['attempts'].get(v['id'],out/'NO_ATTEMPT_STARTED'));report=read(actual/'supervisor-result.json')if (actual/'supervisor-result.json').exists()else {}
                        detail=dict(visit=v['id'],variant=v['variant'],first_error=report.get('primary_error',repr(error)),product_failure=report.get('product_failure'),cleanup_errors=report.get('cleanup_errors'),exit_codes=report.get('exit_codes'),evidence=str(actual),next_visit='NOT_STARTED_NO_AUTOMATIC_RETRY')
                        save(out/('failure-'+uuid.uuid4().hex+'.json'),detail);print('RESEARCH_FIRST_FAILURE '+json.dumps(detail,ensure_ascii=False),flush=True);raise
            finally:
                elapsed=time.monotonic()-start;state['used_seconds']+=elapsed;state['segments'].append(dict(segment=label,elapsed=elapsed,completed=[v['id']for v in group if v['id']in state['successes']]));state['active']=False;campaign.atomic(ledger,state)
            if segment!='all':return dict(status='RESEARCH_SEGMENT_COMPLETE_EXPLICIT_RESUME_REQUIRED')
        require(all(v['id']in state['successes']for v in vv),'Selected segment does not resolve stage; explicit correct boundary required')
        if stage!='functional':analysis.write(out/('analysis-'+stage+'-'+uuid.uuid4().hex),rows_for(c,state,stage,winner))
    winner=state['decisions']['selection']['winner'];result=plan.confirm(rows_for(c,state,'confirm',winner),winner);state['decisions']['confirmation']=result;campaign.atomic(ledger,state)
    return finish(c,state,'RESEARCH_ALL_STAGES_AUDITED')

def finish(c,state,status):
    h.safe_boundary();out=Path(c['path']).parent
    # Rebuild saved reports, one stage at a time; samples remain independent.
    result=analyze_saved(Path(c['path']));save(out/('final-'+uuid.uuid4().hex+'.json'),dict(status=status,decisions=state['decisions'],sched_ext='disabled',global_fd_inventory='NOT_VERIFIED',analysis=result))
    print(status+'; keep baseline unless independent criteria are satisfied; '+str(out),flush=True);return dict(status=status)

def analyze_saved(path):
    c,m=check(path);state=read(path.parent/'ledger.json');results={}
    for stage in ['explore','expand','confirm']:
        winner=state['decisions'].get('selection',{}).get('winner')
        if stage!='explore'and winner is None:continue
        vv=plan.visits(stage,winner)
        if all(v['id']in state['successes']for v in vv):
            rows=rows_for(c,state,stage,winner);out=path.parent/('saved-analysis-'+stage+'-'+uuid.uuid4().hex);results[stage]=analysis.write(out,rows)
    return dict(status='RESEARCH_SAVED_ANALYSIS_COMPLETE',stages=results)
