"""Separate stage samples, correct metric direction, Student t, no equivalence claim."""
import csv,math,statistics as st
from intel_experiment import require,save
from . import plan
T={3:4.302652729749464,4:3.182446305284263,6:2.570581835636305,8:2.3646242515927844}

def paired(values,higher=False):
    n=len(values);require(n in T and all(math.isfinite(x)for x in values),'Expected three/four/six/eight finite pairs')
    mean=st.mean(values);sd=st.stdev(values);half=T[n]*sd/math.sqrt(n)
    return dict(n=n,by_block=values,mean=mean,median=st.median(values),sd=sd,ci95=[mean-half,mean+half],wins=sum((x>0 if higher else x<0)for x in values),ties=values.count(0),losses=sum((x<0 if higher else x>0)for x in values),leave_one_out_means=[st.mean(values[:i]+values[i+1:])for i in range(n)],direction='higher'if higher else'lower')

def analyze(rows):
    require(len({(r['block'],r['variant'])for r in rows})==len(rows),'Duplicate block/arm')
    arms=sorted({r['variant']for r in rows});blocks=sorted({r['block']for r in rows})
    require({(r['block'],r['variant'])for r in rows}=={(b,p)for b in blocks for p in arms},'Incomplete block; do not pool partial data')
    policies={p:{m:dict(mean=st.mean(r[m]for r in rows if r['variant']==p),median=st.median(r[m]for r in rows if r['variant']==p),sd=st.stdev(r[m]for r in rows if r['variant']==p),by_block=[next(r[m]for r in rows if r['variant']==p and r['block']==b)for b in blocks])for m in plan.METRICS}for p in arms}
    comparisons={p+'-'+ref:{m:paired(plan.differences(rows,p,ref,m),m.endswith('_tps'))for m in plan.METRICS}for p in arms if p!='C'for ref in ['H','R','C']if ref in arms and p!=ref}
    positions={p:{str(pos):{m:st.mean(r[m]for r in rows if r['variant']==p and r['position']==pos)for m in plan.METRICS}for pos in sorted({r['position']for r in rows if r['variant']==p})}for p in arms}
    return dict(status='RESEARCH_STAGE_ANALYSIS_COMPLETE',policy_names=plan.ARM_NAMES,policies=policies,comparisons=comparisons,execution_positions=positions,raw_rows=rows,ci='paired Student t two-sided95%',historical_samples=0,cpu_time='NOT_AVAILABLE',migration='NOT_AVAILABLE',decode_noninferiority_margin=None,strict_acceptance='FAILED',safety_verdict='FAIL',overhead_review='REQUIRED',limitations=['One host and fixed workload','FULL Guard and H policy-control cost included, not independently separated','Selection samples never pooled with held-out confirmation','Exploratory multiple secondary metrics; no equivalence claim','Position balance does not remove inter-block carryover'])

def write(out,rows):
    out.mkdir(parents=True,exist_ok=False);a=analyze(rows);save(out/'analysis.json',a)
    with (out/'blocks.csv').open('x')as f:
        w=csv.DictWriter(f,fieldnames=['stage','block','position','variant','arm',*plan.METRICS]);w.writeheader();w.writerows({k:(plan.ARM_NAMES[r['variant']]if k=='arm'else r[k])for k in w.fieldnames}for r in rows)
    text=['# NEW_A 독립 정책 비교 — 저장 증거 분석','', '시간은 작을수록, 처리량은 클수록 유리하다. 이전 캠페인 및 단계 표본은 합산하지 않는다.','', '| Arm | 완료시간 평균 ms | Prefill 평균 ms | Decode 평균 ms | HTTP 생성 tok/s | 제어 포함 생성 tok/s |','|---|---:|---:|---:|---:|---:|']
    text += [f"| {plan.ARM_NAMES[p]} [slot {p}] | {v['request_with_policy_control_ms']['mean']:.6f} | {v['prefill_ms']['mean']:.6f} | {v['decode_ms']['mean']:.6f} | {v['http_generated_tps']['mean']:.6f} | {v['control_generated_tps']['mean']:.6f} |"for p,v in a['policies'].items()]
    text += ['','상세 대응 구간·승패·모든 한 블록 제외 평균·실행 위치별 값: analysis.json. Process CPU Time / Migration = NOT_AVAILABLE. Decode 동등성 또는 유지 보장은 판정하지 않는다.','STRICT_ACCEPTANCE=FAILED / safety_verdict=FAIL / OVERHEAD_REVIEW_REQUIRED']
    (out/'analysis.ko.md').write_text('\n'.join(text)+'\n');return a
