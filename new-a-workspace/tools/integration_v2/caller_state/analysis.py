"""Four block-paired ON/OFF conditions, with collector influence separated from wait effects."""
import math,statistics
from intel_experiment import require,save
from cdh.analysis import METRICS
T3=3.182446305284263
CONDITIONS=['C_OFF','C_ON','H_OFF','H_ON']
ORDERS=[['C_OFF','C_ON','H_ON','H_OFF'],['C_ON','H_OFF','C_OFF','H_ON'],['H_OFF','H_ON','C_ON','C_OFF'],['H_ON','C_OFF','H_OFF','C_ON']]
def paired(values,direction="lower"):
    require(direction in ["lower","higher",None],"Unknown comparison direction")
    require(len(values)==4 and all(math.isfinite(v)for v in values),'Exactly four finite block pairs required')
    avg=statistics.mean(values);half=T3*statistics.stdev(values)/2
    return dict(n=4,by_block=values,mean=avg,median=statistics.median(values),ci95=[avg-half,avg+half],direction=direction,negative=sum(v<0 for v in values),zero=sum(v==0 for v in values),positive=sum(v>0 for v in values),wins=None if direction is None else sum(v<0 if direction=='lower' else v>0 for v in values),ties=None if direction is None else sum(v==0 for v in values),losses=None if direction is None else sum(v>0 if direction=='lower' else v<0 for v in values),leave_one_out=[statistics.mean(values[:i]+values[i+1:])for i in range(4)])
def analyze(rows,approved=False):
    require(len(rows)==16 and {(r['block'],r['condition'])for r in rows}=={(b,c)for b in range(1,5)for c in CONDITIONS},'Complete fresh four-condition16 visits required')
    lookup={(r['block'],r['condition']):r for r in rows};effects={}
    for metric in METRICS:
        def values(a,b):return [lookup[k,a][metric]-lookup[k,b][metric]for k in range(1,5)]
        c=values('C_ON','C_OFF');h=values('H_ON','H_OFF');on=values('H_ON','C_ON');off=values('H_OFF','C_OFF')
        effects[metric]={name:paired(v,('higher'if metric.endswith('_tps')else'lower')if name in ['H-C_ON','H-C_OFF']else None)for name,v in [('C_ON-OFF',c),('H_ON-OFF',h),('H-C_ON',on),('H-C_OFF',off),('gap_interaction',[a-b for a,b in zip(on,off)])]}
    time_gates=[]
    for metric in ['request_with_policy_control_ms','http_ms','prefill_ms']:
        for name in ['C_ON-OFF','H_ON-OFF','gap_interaction']:
            p=effects[metric][name];time_gates.append(-10<=p['ci95'][0]<=p['ci95'][1]<=10)
    for name in ['C_ON-OFF','H_ON-OFF','gap_interaction']:time_gates.append(all(abs(x)<=20 for x in effects['prefill_ms'][name]['by_block']))
    decode={p:paired([100*(lookup[b,p+'_ON']['decode_tps']/lookup[b,p+'_OFF']['decode_tps']-1)for b in range(1,5)],None)for p in ['C','H']}
    time_gates += [-.25<=v['ci95'][0]<=v['ci95'][1]<=.25 for v in decode.values()]
    waits={}
    for metric in ['runnable_wait_ns','nonexecution_ns','sleep_block_ns','scheduled_residence_ns','wake_wait_ns','preempt_wait_ns','requeue_wait_ns']:
        waits[metric]=paired([lookup[b,'H_ON']['caller'][metric]-lookup[b,'C_ON']['caller'][metric]for b in range(1,5)],None)
    return dict(reporting_schema=2,status='CALLER_ON_OFF_ANALYSIS_COMPLETE',rows=rows,effects=effects,decode_tps_paired_percent=decode,caller_H_minus_C_ON=waits,
        overhead_gate='HOLD_CRITERIA_NOT_APPROVED'if not approved else'TIME_ONLY_GATE_MET_IN_THIS_SAMPLE'if all(time_gates)else'HOLD_INFLUENCE_LARGE_OR_UNCERTAIN',
        legacy_all_metric_gate='NOT_EVALUABLE_PROCESS_CPU_TIME_NOT_AVAILABLE',callback_cost='NOT_MEASURED',all_worker_roles='NOT_MEASURED',process_cpu_time='NOT_AVAILABLE',migration='NOT_AVAILABLE',
        strict_acceptance='FAILED',safety_verdict='FAIL',overhead_review='REQUIRED',historical_samples_included=0,
        limitations=['One computation caller, not whole worker group','Scheduled residence is not pure CPU execution','Sleep/block not attributed to a synchronization function','ON differences do not establish OFF cause','Matched invisible event loss is not globally detectable','No equivalence/noninferiority conclusion'])
def write(out,rows,approved=False):
    result=analyze(rows,approved);save(out/'analysis.json',result)
    lines=['# 호출자 Prefill ON/OFF 진단','',result['overhead_gate'],'','과거 표본 미합산. OFF에는 새 collector probe가 없고 H 자체 probe는 양쪽에서 유지한다.']
    for metric,ef in result['effects'].items():
        lines+=['',metric]
        for name,p in ef.items():
            counts=(f"승/무/패 {p['wins']}/{p['ties']}/{p['losses']} ({p['direction']} is better)"if p['direction']else f"음/0/양 {p['negative']}/{p['zero']}/{p['positive']} (영향 차이, 정책 승패 아님)")
            lines.append(f"- {name}: 평균 {p['mean']:.6f}, 중앙값 {p['median']:.6f}, 95% t {p['ci95']}; 블록 {p['by_block']}; {counts}; LOO {p['leave_one_out']}")
    lines+=['','## 호출자 상태 차이 H−C ON (ns, 기술 통계)']
    for metric,p in result['caller_H_minus_C_ON'].items():lines.append(f"- {metric}: 평균 {p['mean']:.6f}, 중앙값 {p['median']:.6f}, 구간 {p['ci95']}; 블록 {p['by_block']}; 음/0/양 {p['negative']}/{p['zero']}/{p['positive']}")
    lines+=['','호출자 대기는 품질 관문을 통과한 ON 자료에만 적용한다. 대기 증가가 전체 손실을 설명하지 않으며 대기 증가가 없어도 다른 워커 지연을 배제하지 않는다. callback 비용/전체 워커/P·E 체류/Process CPU Time은 측정하지 않았다. legacy 전체 영향 관문 PASS가 아니며 Decode 동등성도 입증하지 않는다.']
    with (out/'analysis.ko.md').open('x')as f:f.write('\n'.join(lines)+'\n')
    return result
