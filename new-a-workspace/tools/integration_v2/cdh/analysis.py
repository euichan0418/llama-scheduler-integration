# SPDX-License-Identifier: GPL-2.0
"""Six complete paired blocks, Student t (df5); no historical observations."""
import csv,math,statistics
from intel_experiment import require,save
METRICS=['request_with_policy_control_ms','http_ms','prefill_ms','decode_ms','prefill_tps','decode_tps']
T5=2.570581835636305

def paired(values,larger_better=False):
    require(len(values)==6 and all(math.isfinite(x)for x in values),'Six finite pairs required')
    avg=statistics.mean(values);sd=statistics.stdev(values);half=T5*sd/math.sqrt(6)
    return dict(n=6,block_differences=values,mean=avg,median=statistics.median(values),sd=sd,ci95=[avg-half,avg+half],wins=sum((x>0 if larger_better else x<0)for x in values),ties=sum(x==0 for x in values),losses=sum((x<0 if larger_better else x>0)for x in values),leave_one_out_means=[statistics.mean(values[:i]+values[i+1:])for i in range(6)])

def analyze(rows,policies="CDH"):
    require(policies in ["CDH","CHN"],"Unreviewed policy set")
    primary=policies[2]+"-"+policies[1]
    require(len(rows)==18 and len({(r['block'],r['policy'])for r in rows})==18,'Exactly18 distinct performance visits required')
    require({(r['block'],r['policy'])for r in rows}=={(b,p)for b in range(1,7)for p in policies},'Missing/extra performance blocks')
    lookup={(r['block'],r['policy']):r for r in rows};comparisons={}
    for a,b in [(policies[2],policies[1]),(policies[2],policies[0]),(policies[1],policies[0])]:
        comparisons[a+'-'+b]={m:paired([lookup[k,a][m]-lookup[k,b][m]for k in range(1,7)],larger_better=m.endswith('_tps'))for m in METRICS}
    p=comparisons[primary][METRICS[0]]
    criteria=dict(six_complete_pairs=p['n']==6,mean_negative=p['mean']<0,median_negative=p['median']<0,at_least_five_wins=p['wins']>=5,ci95_upper_negative=p['ci95'][1]<0,all_leave_one_out_means_negative=all(x<0 for x in p['leave_one_out_means']))
    policy_stats={}
    for policy in policies:
        rr=[lookup[b,policy]for b in range(1,7)];policy_stats[policy]={m:dict(mean=statistics.mean(r[m]for r in rr),median=statistics.median(r[m]for r in rr),by_block=[r[m]for r in rr])for m in METRICS}
    positions={p:{str(pos):{m:dict(mean=statistics.mean(r[m]for r in rows if r['policy']==p and r['position']==pos),n=sum(r['policy']==p and r['position']==pos for r in rows))for m in METRICS}for pos in range(1,4)}for p in policies}
    result=dict(schema=1,status=policies+'_ANALYSIS_COMPLETE',policies=policy_stats,comparisons=comparisons,criteria=criteria,primary_verdict='CRITERIA_MET_IN_THIS_FIXED_WORKLOAD'if all(criteria.values())else'INCONCLUSIVE_CRITERIA_NOT_MET',primary_comparison=primary,primary_metric=METRICS[0],ci_method='paired two-sided Student t df=5',position_results=positions,raw_rows=rows,decode_noninferiority_margin=None,decode_equivalence='NOT_ESTABLISHED',strict_acceptance='FAILED',safety_verdict='FAIL',overhead_review='REQUIRED',historical_samples_included=0,limitations=['Exploratory auxiliary metrics/comparisons; no multiplicity correction','Execution position balance does not remove between-block order/thermal drift','One host/fixed workload; no equivalence claim','FULL Guard and policy probe/control costs not separated'])
    if policies=='CHN':
        primary_stats=comparisons['N-H'];http=primary_stats['http_ms']['mean'];prefill=primary_stats['prefill_ms']['mean']
        result['overall_selection']=dict(status='CANDIDATE_FOR_CONFIRMATION'if all(criteria.values())and http<0 and prefill<0 else'NOT_SELECTED',requires='Primary criteria AND lower mean HTTP AND lower mean Prefill; no Decode equivalence claim',HTTP_mean_regression=http>0,Prefill_mean_improvement=prefill<0)
    return result

def write(out,rows,policies="CDH"):
    result=analyze(rows,policies);save(out/'analysis.json',result)
    with (out/'blocks.csv').open('x',newline='')as f:
        w=csv.DictWriter(f,fieldnames=['block','position','policy',*METRICS]);w.writeheader();w.writerows({k:r[k]for k in w.fieldnames}for r in rows)
    lines=['# 통합 '+ '/'.join(policies)+' 대응 비교','',f"1차 판정: {result['primary_verdict']}",'','과거 표본 미합산. 완전한6블록·18방문만 분석했다.','', '| 정책 | 제어 포함 완료 평균 ms | HTTP 평균 ms | Prefill 평균 ms | Decode 평균 ms | Prefill 평균 tok/s | Decode 평균 tok/s |','|---|---:|---:|---:|---:|---:|---:|']
    for p in policies:lines.append('|'+p+'|'+'|'.join(f"{result['policies'][p][m]['mean']:.6f}"for m in METRICS)+'|')
    for name,values in result['comparisons'].items():
        lines += ['',name+' (앞 정책−뒤 정책; 시간은 음수, tok/s는 양수가 우세)']
        for m,v in values.items():lines.append(f"- {m}: 평균 {v['mean']:.6f}, 중앙값 {v['median']:.6f}, 95% Student t [{v['ci95'][0]:.6f}, {v['ci95'][1]:.6f}], 승/무/패 {v['wins']}/{v['ties']}/{v['losses']}; 블록값 {v['block_differences']}; 한 블록 제외 {v['leave_one_out_means']}")
    if 'overall_selection'in result:lines += ['',str(result['overall_selection'])]
    lines += ['', '위치별 값과 블록별 절대값은 analysis.json/blocks.csv에 있다. 실패·재개 이력은 campaign ledger/events에 보존한다. Process CPU Time·Migration·token IDs·P/E 체류시간은 NOT_AVAILABLE다. Decode 비열등 한도 미설정, 동등성 미입증이다. 보조 비교의 구간만으로 전역 우위를 주장하지 않는다. STRICT_ACCEPTANCE=FAILED/safety_verdict=FAIL/OVERHEAD_REVIEW_REQUIRED를 유지한다.']
    with (out/'analysis.ko.md').open('x')as f:f.write('\n'.join(lines)+'\n')
    return result
