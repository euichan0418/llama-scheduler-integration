#!/usr/bin/env python3
"""Saved-evidence-only review. No privileged command, attach, server or inference."""
import argparse,csv,datetime,hashlib,json,statistics,subprocess
from pathlib import Path
import runtime
from intel_experiment import read,save,sha,require
from caller_state import runner,analysis,client
from caller_recovery.run import extract

KEYS=['duration_ns','scheduled_residence','runnable_wait_ns','wake_wait','preempt_wait','requeue_wait','sleep_block','unknown']
LABELS=['호출 길이','scheduled 체류','runnable 대기','wakeup 대기','preempt 대기','기타 runnable','sleep/block','unknown']
NUMERIC=['n','by_block','mean','median','ci95','leave_one_out']


def lines(path):return [json.loads(x) for x in path.read_text().splitlines()]
def blob(head,path):return subprocess.check_output(['git','show',head+':new-a-workspace/'+path])
def digest(value):return hashlib.sha256(value).hexdigest()
def describe(values):return dict(mean=statistics.mean(values),median=statistics.median(values),min=min(values),max=max(values),by_block=values)
def table(headers,rows):return ['| '+' | '.join(headers)+' |','|'+'|'.join(['---']*len(headers))+'|',*['| '+' | '.join(map(str,row))+' |'for row in rows]]
def csv_write(path,rows):
    with path.open('x',newline='')as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def stats_call(c):return dict(duration_ns=c['end']-c['begin'],runnable_wait_ns=c['runnable_wait_ns'],**c['times_ns'])


def audit(ready,saved,out):
    require(not out.exists(),'Fresh review output required; never overwrite analysis/raw')
    protected=[Path(read(ready/'amendment.json')['parent']),ready/'continuation',saved]
    require(not any(out.resolve().is_relative_to(p.resolve())for p in protected),'Review output must be outside raw evidence and saved analysis')
    out.mkdir(parents=True,mode=0o700)
    a=read(ready/'amendment.json');parent=Path(a['parent']);child=ready/'continuation'
    before_parent=runner.tree(parent);before_child=runner.tree(child);before_saved=runner.tree(saved)
    require(before_parent==read(ready/'parent-tree.json'),'Parent evidence changed')
    require(sha(ready/'amendment.json')==read(ready/'amendment.sha256.json')['sha256'],'Amendment seal changed')
    protocols=[];ledgers=[]
    for root in [parent,child]:
        p=read(root/'protocol.json');p['sha256']=sha(root/'protocol.json');l=read(root/'ledger.json')
        require(p['sha256']==read(root/'protocol.sha256.json')['sha256'] and not l['active'],'Protocol/active state mismatch')
        protocols.append(p);ledgers.append(l)
    pp,cp=protocols;pl,cl=ledgers
    limitations=read(saved/'continuation-limitations.json')
    require(limitations['parent_protocol']==pp['sha256'] and limitations['amendment']==cp['sha256'] and limitations['retained_performance']==9 and limitations['new_performance']==7 and limitations['block3_interrupted'] and limitations['prior_failure_preserved'],'Saved lineage limitations differ')
    require(cp['parent_protocol']==pp['sha256']==a['parent_protocol'] and cp['amendment_sha256']==sha(ready/'amendment.json'),'Parent/continuation binding differs')
    require(pp['schedule']==runner.schedule(True) and cp['schedule']==a['remaining'],'Schedule changed')
    require(len(pl['successes'])==17 and len(cl['successes'])==7 and set(pl['successes']).isdisjoint(cl['successes']),'Duplicate or unexpected success count')
    require(set(pl['successes'])|set(cl['successes'])=={v['id']for v in pp['schedule']},'Missing/foreign visit')
    failed=parent/'attempts/block-3-H_ON/execution';failure=read(failed/'supervisor-result.json')
    require(failure['status']=='H_ONE_TERMINAL_FAILED'and failure['exit_codes']['loader']==70 and 'controller'not in failure['owned_pids'],'Original failed preload changed')
    root_receipts={};identity_sources={};visits=[];calls=[];rows=[];mapped=[];host_settings=[];contents=set();model_ids=set();native_ids=set();system_libraries=set();fixture_ids=set();token_cache_fields=set();token_id_lengths=set()
    for v in pp['schedule']:
        old=v['id']in pl['successes'];p=pp if old else cp;l=pl if old else cl;path=Path(l['successes'][v['id']]);raw=runner.completed(path,p,v);cfg=read(path/'configuration.json');ident=read(path/'identity.json');report=read(path/'supervisor-result.json');c=path/'checkpoint';checkpoint=read(c/'checkpoint.json')
        require(report['status']=='H_ONE_TERMINAL_FUNCTIONAL_PASS'and not report['primary_error']and not report['cleanup_errors']and not report['product_failure'],'Supervisor failure included')
        require(cfg['head']==ident['commit']==p['head'],'Visit executed revision differs from its protocol')
        if p['head']not in identity_sources:
            identity_sources[p['head']]={name:digest(blob(p['head'],name)) for name in pp['source_identity']}
            require(identity_sources[p['head']]==pp['source_identity'],'Historical caller package did not match sealed source')
        fixture=json.loads(blob(p['head'],'tools/integration_v2/hybrid/frozen-request.json'));fixture_ids.add(digest(blob(p['head'],'tools/integration_v2/hybrid/frozen-request.json')))
        e=checkpoint['effective'];require((e['threads'],e['batch_threads'],e['threads_http'],checkpoint['parallel'])==(4,8,8,1),'Resource mismatch')
        receipt_specs=[(Path(cfg['installation']),'h-manifest.json',cfg['manifest_sha256']),(Path(cfg['extension']),'manifest.json',None),(Path(cfg['caller_state']['installation']),'manifest.json',pp['manifest'])]
        if not old:receipt_specs.append((Path(cfg['continuation']['root']),'manifest.json',cp['stage_sha256']))
        for root,name,expected in receipt_specs:
            if str(root)in root_receipts:continue
            m=read(root/name);s=sha(root/name)
            for rel,expected_source in m.get('sources',{}).items():require(digest(blob(p['head'],rel))==expected_source,'Historical installed source mismatch: '+rel)
            require(expected is None or s==expected,'Recorded receipt changed')
            for rel,d in m['files'].items():
                f=root/rel;st=f.lstat();require(not f.is_symlink()and st.st_uid==0 and not st.st_mode&0o022 and sha(f)==d,'Installed asset changed: '+rel)
            for alias,target in m.get('symlinks',{}).items():
                f=root/alias;require(f.is_symlink()and f.lstat().st_uid==0 and f.readlink()==Path(target),'Installed alias changed')
            root_receipts[str(root)]=dict(receipt=name,sha256=s,files=m['files'],engine=m.get('engine'),source_checkout=m.get('source_checkout'))
        if not old:
            grant=Path(cfg['continuation']['root']);proof=read(grant/'admission.json');require(proof==dict(old_quota=42,failed_token_absent=True,old_active_lease='EXCLUSIVE',kernel_load='NOT_STARTED'),'Actual root admission differs')
        model_ids.add((ident['model_sha256'],checkpoint['model_sha256'],cfg['model']))
        native_ids.add((ident['files']['h.bpf.o'],ident['files']['loader'],cfg['manifest_sha256']))
        for role,r in zip(['warmup-1','warmup-2','measured'],raw['rows'],strict=True):
            response=read(c/(role+'-response.json'));require(response['prompt']=='<｜begin▁of▁sentence｜>'+fixture['prompt'],'Saved request bytes differ')
            contents.add(r['content_sha256']);token_cache_fields.add(response['tokens_cached']);token_id_lengths.add(len(response['tokens']))
            libs=read(c/(role+'-libraries.json'))['loaded_libraries']
            for lib in libs:
                if lib['sha256']is None:system_libraries.add(lib['path'])
                else:require(sha(Path(lib['path']))==lib['sha256'],'Loaded DSO hash differs')
        mode=v['condition'].split('_')[1]
        if mode=='ON':
            complete=read(c/'caller-complete.json');terminal=read(c/'caller-cleanup.json')['terminal'];state=client.validate(terminal,True)
            require(state==complete['state'],'Decoded terminal and complete differ')
            for call in state['calls']:
                x=stats_call(call);require(sum(call['times_ns'].values())==x['duration_ns'],'Integer ns accounting failure')
                require(call['runnable_wait_ns']==sum(call['times_ns'][k]for k in ['wake_wait','preempt_wait','requeue_wait']),'Runnable double counting')
                require(call['nonexecution_ns']==call['runnable_wait_ns']+call['times_ns']['sleep_block'],'Nonexecution accounting differs')
                require(not call['initial_unknown']and call['accounting_complete']and not x['unknown'],'Unknown/incomplete call')
                calls.append(dict(visit=v['id'],block=v['block'],condition=v['condition'],stage=v['stage'],role='measured'if call['measured']else'warmup-'+str(call['generation']),generation=call['generation'],ordinal=call['ordinal'],tid=state['caller'],caller_cookie=state['caller_cookie'],begin_ns=call['begin'],end_ns=call['end'],**x,nonexecution_ns=call['nonexecution_ns'],ins=call['ins'],outs=call['outs'],wakes=call['wakes'],duplicate_wakes=call['duplicate_wakes'],left_clipped=call['left_clipped'],right_clipped=call['right_clipped'],quality_errors=state['errors']))
            on_progs=len(terminal['program_ids']);require(on_progs==6,'Collector program count differs')
        else:
            require(read(c/'caller-off.json')['collector_process']is None and not list(c.glob('caller-frame-*.json')),'OFF observer existed')
            on_progs=0
        for name in ['caller-programs-before.json','caller-programs-after.json']:
            inv=read(c/name);require(inv['returncode']==0 and not any(r.get('name','').startswith('cps_')for r in json.loads(inv['stdout'])),'Unexpected CPS program outside ON lifetime')
        events=lines(path/'events.jsonl');start=min(x['monotonic_ns']for x in events);end=max(x['monotonic_ns']for x in events)
        controller_wall=read(c/'execution-started.json')['wall_ns'];wall=datetime.datetime.fromtimestamp(controller_wall/1e9,datetime.timezone.utc)
        hosts=lines(c/'host-samples.jsonl');settings=hosts[0]['settings'];host_settings.append(settings)
        require(all(h['settings']==settings for h in hosts),'Settings changed within visit')
        temps=[max(h['temperature_c'].values())for h in hosts];freq=[int(x)for h in hosts for x in h['frequency_khz'].values()]
        td={k:int(hosts[-1]['throttle'][k])-int(hosts[0]['throttle'][k])for k in hosts[0]['throttle']}
        libraries=read(c/'measured-libraries.json');evidence=dict(visit=v['id'],stage=v['stage'],block=v['block'],position=v['position'],condition=v['condition'],origin='original'if old else'continuation',head=cfg['head'],contract=p['sha256'],execution=str(path),complete_seal_sha256=sha(path/'complete-seal.json'),wall_start_utc=wall.isoformat(),wall_start_kst=wall.astimezone(datetime.timezone(datetime.timedelta(hours=9))).isoformat(),start_monotonic_ns=start,end_monotonic_ns=end,cpus=e['cpus'],threads=e['threads'],batch_threads=e['batch_threads'],http_threads=e['threads_http'],parallel=checkpoint['parallel'],profile=e['profile'],runtime_policy=e['policy'],pool=e['pool'],transport=e['transport'],mixed_prefill=e['mixed_prefill'],kernel=ident['kernel'],boot=checkpoint['boot_id'],collector_programs=on_progs,H_control_present=(c/'h-control-complete.json').exists(),requests=3,output_correct=True,cache_used=0,cleanup=report['cleanup'],temperature_max_range_c=[min(temps),max(temps)],frequency_snapshot_range_khz=[min(freq),max(freq)],throttle_deltas=td,host_samples=len(hosts),server_env_keys=read(c/'server-command.json')['env_keys'],server_env_values='NOT_RECORDED',nice='NOT_RECORDED')
        require(evidence['H_control_present']==v['condition'].startswith('H'),'Wrong H control route')
        visits.append(evidence)
        if v['stage']=='PERFORMANCE':
            extract(rows,v,path,p);mapped.append(dict(visit=v['id'],origin=evidence['origin'],head=cfg['head']))
    require(len(contents)==len(model_ids)==len(native_ids)==len(fixture_ids)==1,'Output/model/native/fixture differs')
    require(all(x==host_settings[0]for x in host_settings),'Power baseline differs across visits')
    require(len({v['boot']for v in visits})==1,'Monotonic chronology crosses boot')
    for model,recorded,path in model_ids:require(model==recorded==sha(Path(path)),'Actual model hash differs')
    # Reproduce the complete saved result using historical code, before applying
    # the reporting correction. Never rerun, reseal, or rewrite an experiment.
    oldcode=blob(pp['head'],'tools/integration_v2/caller_state/analysis.py').decode();namespace={};exec(compile(oldcode,'historical-analysis.py','exec'),namespace)
    old=namespace['analyze'](rows,pp['time_gate_approved']);existing=read(saved/'analysis.json');require(old==existing,'Original saved analysis cannot be reproduced from exact linked rows')
    recalc=out/'recalculated';recalc.mkdir();new=analysis.write(recalc,rows,pp['time_gate_approved'])
    comparisons=[]
    groups=[(metric,name,old['effects'][metric][name],new['effects'][metric][name])for metric in analysis.METRICS for name in old['effects'][metric]]
    groups += [('decode_tps_paired_percent',k,old['decode_tps_paired_percent'][k],new['decode_tps_paired_percent'][k])for k in ['C','H']]
    groups += [('caller_ns',k,old['caller_H_minus_C_ON'][k],new['caller_H_minus_C_ON'][k])for k in old['caller_H_minus_C_ON']]
    for metric,name,before,after in groups:
        require(all(before[k]==after[k]for k in NUMERIC),'Numerical statistic changed: '+metric+'/'+name)
        comparisons.append(dict(metric=metric,comparison=name,old_counts=[before[k]for k in ['wins','ties','losses']],new_counts=[after[k]for k in ['wins','ties','losses']],direction=after['direction'],sign_counts=[after[k]for k in ['negative','zero','positive']],numeric_unchanged=True))
    require(old['overhead_gate']==new['overhead_gate']=='HOLD_INFLUENCE_LARGE_OR_UNCERTAIN','Gate changed')
    measured=[c for c in calls if c['stage']=='PERFORMANCE'and c['role']=='measured'];warmup=[c for c in calls if c['stage']=='PERFORMANCE'and c['role'].startswith('warmup')]
    require(len(measured)==16 and len(warmup)==32,'ON calls missing or warmup mixed')
    totals=[];paired_calls=[];diffs=[]
    for block in range(1,5):
        for policy in ['C','H']:
            group=[c for c in measured if c['block']==block and c['condition']==policy+'_ON'];require([c['ordinal']for c in group]==[1,2]and all(c['generation']==3 for c in group),'Call structure not alignable')
            total=dict(block=block,condition=policy+'_ON',calls=2,**{k:sum(c[k]for c in group)for k in KEYS},nonexecution_ns=sum(c['nonexecution_ns']for c in group),ins=sum(c['ins']for c in group),outs=sum(c['outs']for c in group),wakes=sum(c['wakes']for c in group),duplicate_wakes=sum(c['duplicate_wakes']for c in group),boundary_clips=sum(c['left_clipped']+c['right_clipped']for c in group),quality_errors=sum(c['quality_errors']for c in group))
            total['server_prefill_minus_calls_ms']=next(r['prefill_ms']for r in rows if r['block']==block and r['condition']==policy+'_ON')-total['duration_ns']/1e6;totals.append(total)
        c,h=totals[-2:];diffs.append(dict(block=block,**{k:h[k]-c[k]for k in KEYS+['nonexecution_ns']}))
        for ordinal in [1,2]:
            c=next(r for r in measured if r['block']==block and r['condition']=='C_ON'and r['ordinal']==ordinal);h=next(r for r in measured if r['block']==block and r['condition']=='H_ON'and r['ordinal']==ordinal)
            paired_calls.append(dict(block=block,ordinal=ordinal,**{k:h[k]-c[k]for k in KEYS}))
    state_summary={k:dict(C=describe([r[k]/1e6 for r in totals if r['condition']=='C_ON']),H=describe([r[k]/1e6 for r in totals if r['condition']=='H_ON']),H_minus_C=analysis.paired([r[k]/1e6 for r in diffs],None))for k in KEYS+['nonexecution_ns']}
    engine=Path(read(Path(pl['successes']['block-1-C_OFF'])/'configuration.json')['engine']);inputs=read(engine/'inputs.json')
    cps_root=Path(read(Path(pl['successes']['block-1-C_OFF'])/'configuration.json')['caller_state']['installation']);cps_manifest=read(cps_root/'manifest.json');require(sha(engine/'inputs.json')==cps_manifest['provenance']['engine_inputs_sha256'],'Server build inputs differ')
    frozen=Path(cps_manifest['source_checkout']);frozen_source={n:sha(frozen/n)==inputs['source_files'][n]for n in ['tools/server/server-context.cpp','tools/server/server-task.cpp','src/llama-context.cpp','ggml/src/ggml-cpu/ggml-cpu.c']}
    ordinal_summary={str(ordinal):{k:dict(C=describe([c[k]/1e6 for c in measured if c['ordinal']==ordinal and c['condition']=='C_ON']),H=describe([c[k]/1e6 for c in measured if c['ordinal']==ordinal and c['condition']=='H_ON']),H_minus_C=analysis.paired([c[k]/1e6 for c in paired_calls if c['ordinal']==ordinal],None))for k in KEYS}for ordinal in [1,2]}
    chronological=sorted(visits,key=lambda v:v['start_monotonic_ns'])
    for previous,current in zip(chronological,chronological[1:]):current['gap_from_previous_s']=(current['start_monotonic_ns']-previous['end_monotonic_ns'])/1e9
    apps={}
    for label,root in [('original',parent),('continuation',child)]:
        observations=[read(p)for p in root.glob('background-*.json')]
        apps[label]=dict(records=len(observations),nonempty=sum(bool(v['apps'])for v in observations),comm=sorted({p['comm']for v in observations for p in v['apps']}),binding='No saved timestamp/visit ID; do not infer precise visit attribution from UUID/mtime')
    gates=[]
    for metric in ['request_with_policy_control_ms','http_ms','prefill_ms']:
        for name in ['C_ON-OFF','H_ON-OFF','gap_interaction']:
            v=new['effects'][metric][name];gates.append(dict(metric=metric,comparison=name,ci95=v['ci95'],criterion='CI entirely within [-10,+10]ms',pass_gate=-10<=v['ci95'][0]<=v['ci95'][1]<=10))
    for name in ['C_ON-OFF','H_ON-OFF','gap_interaction']:
        values=new['effects']['prefill_ms'][name]['by_block'];gates.append(dict(metric='prefill_ms_each_block',comparison=name,values=values,criterion='every abs <=20ms',pass_gate=all(abs(v)<=20 for v in values)))
    for policy,v in new['decode_tps_paired_percent'].items():gates.append(dict(metric='decode_tps_percent',comparison=policy+' ON-OFF',ci95=v['ci95'],criterion='CI entirely within [-0.25,+0.25]%',pass_gate=-.25<=v['ci95'][0]<=v['ci95'][1]<=.25))
    sensitivity={k:describe([new['effects'][k]['H-C_OFF']['by_block'][i]for i in [0,1,3]])for k in ['request_with_policy_control_ms','prefill_ms','decode_ms']}
    left=lines(Path(next(v['execution']for v in visits if v['visit']=='block-3-H_OFF'))/'checkpoint/host-samples.jsonl')[-1]['throttle']
    right=lines(Path(next(v['execution']for v in visits if v['visit']=='block-3-H_ON'))/'checkpoint/host-samples.jsonl')[0]['throttle']
    gap_throttle={k:int(right[k])-int(left[k])for k in left}
    result=dict(review_source_sha256=sha(Path(__file__)),fixed_analysis_sha256=sha(Path(analysis.__file__)),tokens_cached_field_values=sorted(token_cache_fields),token_id_array_lengths=sorted(token_id_lengths),frozen_relevant_source_matches_build=frozen_source,build_inputs=dict(revision=inputs['revision'],backend=inputs['backend'],flags=inputs['flags']),gap_throttle_deltas=gap_throttle,status='SAVED_EVIDENCE_REVIEW_COMPLETE',protocol_heads=[p['head']for p in protocols],protocol_sha256=[p['sha256']for p in protocols],visits=visits,mapping=mapped,requests=72,performance_visits=16,functional_visits=8,retained_performance=9,continued_performance=7,failed_original_excluded=True,installed_receipts=root_receipts,source_identity_historical_match=True,actual_model_sha256=next(iter(model_ids))[0],fixture_sha256=next(iter(fixture_ids)),system_library_hashes='NOT_RECORDED',system_library_paths=sorted(system_libraries),settings=host_settings[0],background=apps,original_analysis_exactly_reproduced=True,saved_continuation_limitations=limitations,numeric_statistics_unchanged=len(groups),count_changes=comparisons,state_totals=totals,state_differences=diffs,paired_calls=paired_calls,call_ordinal_summary_ms=ordinal_summary,state_summary_ms=state_summary,influence_gates=gates,sensitivity_exclude_block3_posthoc_only=sensitivity,overhead_gate=new['overhead_gate'],source_policy_change=False,collector_change=False,root_or_kernel_execution='NOT_RUN',strict_acceptance='FAILED',safety_verdict='FAIL',overhead_review='REQUIRED',next_choice='C_INSUFFICIENT_EVIDENCE_DEFER_FURTHER_WORK')
    save(out/'audit.json',result);csv_write(out/'all-calls-ns.csv',calls);csv_write(out/'measured-calls-ns.csv',measured);csv_write(out/'warmup-calls-ns.csv',warmup);csv_write(out/'call-pairs-H-minus-C-ns.csv',paired_calls);csv_write(out/'state-totals-ns.csv',totals)
    # Only the dedicated output directory changes. Raw protocols/ledgers/successes,
    # failed attempt and the previous analysis must remain byte-identical.
    require(runner.tree(parent)==before_parent and runner.tree(child)==before_child and runner.tree(saved)==before_saved,'Raw evidence changed during review')
    save(out/'preservation.json',dict(parent_sha256=digest(json.dumps(before_parent,sort_keys=True).encode()),continuation_sha256=digest(json.dumps(before_child,sort_keys=True).encode()),old_analysis_files=before_saved,all_unchanged=True))
    render(out,result,new,measured)
    print('SAVED_EVIDENCE_REVIEW_COMPLETE; '+new['overhead_gate']+'; raw unchanged; '+str(out))
    return result


def render(out,a,r,measured):
    text=['# 호출자 Prefill OFF/ON 완료 증거 감사 및 분석 정정','','실제 sudo·설치·BPF attach·추론·재측정 없음. 기존 분석과 원시는 변경하지 않았다.','',f"기능8 + 성능16(원래9 + 재개7), HTTP72(각 세션 warmup2/measured1). 실행 revision은 {', '.join(a['protocol_heads'])}이며 모든 과거 방문을 최신 revision으로 소급하지 않는다.",'', '## 처리량 승패 정정','', 'H−C 절대차이며 처리량은 양수가 승리, 시간은 음수가 승리다. 영향/interation/상태 차이는 음/0/양 개수로만 기술한다.']
    text+=table(['지표','조건','블록 H−C','평균','중앙값','95% t 구간','승/무/패'],[[metric,mode,', '.join(f'{x:.6f}'for x in r['effects'][metric]['H-C_'+mode]['by_block']),f"{r['effects'][metric]['H-C_'+mode]['mean']:.6f}",f"{r['effects'][metric]['H-C_'+mode]['median']:.6f}",str(r['effects'][metric]['H-C_'+mode]['ci95']),'/'.join(str(r['effects'][metric]['H-C_'+mode][k])for k in ['wins','ties','losses'])]for metric in ['prefill_tps','decode_tps']for mode in ['OFF','ON']])
    text+=['','구 분석 전체 JSON을 역사적 코드로 정확히 재현했고 39개 대응 통계의 표본·평균·중앙값·구간·LOO 및 HOLD 판정은 그대로다. 변경된 count와 중립화는 audit.json/count_changes를 따른다.','', '## 측정 Prefill 합계: 호출자 한 TID, ms','', 'runnable=wake+preempt+requeue; nonexecution=runnable+sleep. duration=RUN+runnable+sleep+unknown이다. 포함된 값을 다시 합산하지 않는다.']
    headers=['블록','정책','호출수','호출합','RUN 체류','runnable','wake','preempt','requeue','sleep/block','unknown']
    text+=table(headers,[[t['block'],t['condition'],t['calls'],*[f'{t[k]/1e6:.6f}'for k in KEYS]]for t in a['state_totals']])
    text+=['','### 같은 블록 H−C 합계 차이(ms)','']+table(['블록',*LABELS],[[t['block'],*[f'{t[k]/1e6:.6f}'for k in KEYS]]for t in a['state_differences']])
    text+=['','### 합계의 블록 통계(ms)','']+table(['항목','C 평균','H 평균','H−C 평균','중앙값','최소~최대','95% t'],[[k,f"{v['C']['mean']:.6f}",f"{v['H']['mean']:.6f}",f"{v['H_minus_C']['mean']:.6f}",f"{v['H_minus_C']['median']:.6f}",f"{min(v['H_minus_C']['by_block']):.6f}~{max(v['H_minus_C']['by_block']):.6f}",str(v['H_minus_C']['ci95'])]for k,v in a['state_summary_ms'].items()])
    text+=['','### 호출별 원시 값(ms)','', '동일 고정 fixture/설정의 generation3 ordinal1/2를 구조적으로 대응시켰다. 호출별 토큰 수는 기록하지 않았으므로 임의의 토큰 수/토큰당 속도를 만들지 않았다.']
    text+=table(['블록','정책','ordinal',*LABELS],[[c['block'],c['condition'],c['ordinal'],*[f'{c[k]/1e6:.6f}'for k in KEYS]]for c in measured])
    text+=['','### 호출별 H−C(ms)','']+table(['블록','ordinal',*LABELS],[[c['block'],c['ordinal'],*[f'{c[k]/1e6:.6f}'for k in KEYS]]for c in a['paired_calls']])
    text+=['','### ordinal별 블록 통계(ms, 각각 n=4; ordinal을 독립 표본8개로 합산하지 않음)','']+table(['ordinal','항목','C 평균','H 평균','H−C 평균','중앙값','차이 최소~최대'],[[ordinal,LABELS[KEYS.index(k)],f"{v['C']['mean']:.6f}",f"{v['H']['mean']:.6f}",f"{v['H_minus_C']['mean']:.6f}",f"{v['H_minus_C']['median']:.6f}",f"{min(v['H_minus_C']['by_block']):.6f}~{max(v['H_minus_C']['by_block']):.6f}"]for ordinal,group in a['call_ordinal_summary_ms'].items()for k,v in group.items()])
    text+=['','측정16호출과 성능 warmup32호출은 별도 CSV다. 기능24호출도 all-calls CSV에 stage로 분리했다. 모든72호출에서 정수 ns 회계·unknown0·오류0·양쪽 clipping1을 검증했다. clipping은 계산 함수 entry/return에서 잘린 경계이지 이벤트 누락 시간의 추정 보정이 아니다. 일관성을 유지하는 OUT/IN 쌍 누락의 부재까지 입증하지 않는다.','', '## 계측 영향 관문','']
    text+=table(['지표','비교','기준','구간/값','통과'],[[g['metric'],g['comparison'],g['criterion'],str(g.get('ci95',g.get('values'))),g['pass_gate']]for g in a['influence_gates']])
    text+=['',r['overhead_gate'],'','## 시간 순서와 환경','', 'UTC/KST는 controller 실행 시작 wall clock이다. 간격은 같은 boot의 supervisor monotonic start/end끼리 계산한다. wall과 monotonic의 다른 기준점을 직접 빼서 요청 시간을 만들지 않았다.']
    text+=table(['방문','revision','시작 KST','이전 종료와 간격(s)','최대센서 범위 °C','throttle 증분 범위'],[[v['visit'],v['head'][:7],v['wall_start_kst'],f"{v.get('gap_from_previous_s',0):.3f}",str(v['temperature_max_range_c']),str([min(v['throttle_deltas'].values()),max(v['throttle_deltas'].values())])]for v in a['visits']])
    text+=['','각 조건은 원래4블록에서 위치1~4를 한 번씩 차지한다. block3 position1과2는 중단/재개로 떨어져 있다. 새 broker/설치 admission과 C 정상 STOP 연결이 바뀌었으며 정책/수집기/요청 측정 코드·자산은 동일하다. 시간 순서 영향을 제거했다고 해석하지 않는다.','', '설정 snapshot은 AC1/powersave/Turbo OFF/EPP performance/profile performance다. snapshot 주파수는 실제 phase별 실행시간 가중 주파수가 아니다. 실제 OMP 환경 값·nice·시스템 DSO 과거 해시는 NOT_RECORDED다. 배경 앱 관측은 시각/visit binding이 없어 UUID/mtime만으로 특정 방문에 귀속시키지 않는다. 추가 환경 요인과 미관측 구간은 인과 원인으로 확정하지 않는다.','', '## 판정','', 'ON에서의 한 caller 상태 관측이다. scheduled residence는 순수 CPU 계산 시간이 아니고 sleep/block을 특정 함수로 귀속하지 않는다. runnable 증가와 총 nonexecution 증가를 구분한다. 전체 워커/P·E 체류/callback CPU 비용을 측정하지 않았고 ON/OFF 영향 관문이 HOLD이므로 OFF 손실의 원인은 확정할 수 없다.','', '다: 현재 자료로 성능 개선 후보를 선정할 근거가 부족하다. 분석을 정정하고 추가 수집기·정책 후보·장기 실험은 보류한다. 코드 비용 경로와 자세한 해석은 공유 기술보고서를 따른다.','', 'STRICT_ACCEPTANCE=FAILED / safety_verdict=FAIL / OVERHEAD_REVIEW_REQUIRED 유지.','', '재계산은 caller_review.py --ready <ready-v3> --saved-analysis <기존 analysis 경로> --output <새 경로>로 수행한다. 이 명령은 저장 자료만 읽고 새 분석을 출력한다.']
    (out/'report.ko.md').write_text('\n'.join(text)+'\n')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--ready',type=Path,required=True);p.add_argument('--saved-analysis',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();audit(a.ready.resolve(),a.saved_analysis.resolve(),a.output.resolve())


if __name__=='__main__':main()
