"""First-call hash: fixed exploration and disjoint eight-block confirmation."""
import statistics as st
from intel_experiment import require

LIMITS=dict(admissions=56,attempts=56,segments=20,segment_seconds=5400,cumulative_seconds=32400,
            worker_seconds=600,emergency_cleanup_seconds=390,reserve_per_visit_seconds=990,
            session_seconds=420,loader_seconds=480)
ARM_NAMES={'C':'Linux 기본 스케줄러','H':'E코어 우선 혼합본 (기존 H)',
           'R':'Prefill 고정 해시 분산 (기존 T)','F':'첫 호출 한정 Prefill 고정 해시 분산'}
EXPLORE=['CHFR','HRCF','RFHC','FCRH']
CONFIRM=['RFHC','CHFR','FCRH','HRCF','HCRF','FRCH','CFHR','RHFC']
EXPAND=[]  # No redundant intermediate selection with just one new candidate.
METRICS=['request_with_policy_control_ms','http_ms','prefill_ms','decode_ms','prefill_tps','decode_tps','http_generated_tps','control_generated_tps']
SELECTION=dict(explore_pairs=4,min_wins=3,mean_median_negative=True,all_LOO_negative=True,
 checks=['F-H completion','F-R completion','F-R Decode','F-H Prefill'],
 confirm_pairs=8,confirm_min_wins=7,confirm_ci95_upper_negative=True,confirm_all_LOO_negative=True,
 decode_noninferiority_margin=None,extra_samples=0)

def visits(stage,winner=None):
    require(stage in ['functional','explore','confirm'],'Unknown first-call study stage')
    if stage=='functional':
        return [dict(id=f'functional-{kind}-{p}',stage=stage,block=0,position=i+1,variant=p,arm=ARM_NAMES[p],observation=kind)
                for kind in ['audit','clean']for i,p in enumerate('FCHR'if kind=='audit'else'CHRF')]
    orders={'explore':EXPLORE,'confirm':CONFIRM}[stage]
    return [dict(id=f'{stage}-first-call-{b}-{p}',stage=stage,block=b,position=i+1,variant=p,arm=ARM_NAMES[p],observation='clean')
            for b,order in enumerate(orders,1)for i,p in enumerate(order)]

def validate_plan():
    for orders,repetitions in [(EXPLORE,1),(CONFIRM,2)]:
        require(all(sorted(x)==sorted('CHRF')for x in orders),'Missing/repeated arm')
        require(all(sum(o[i]==p for o in orders)==repetitions for p in 'CHRF'for i in range(4)),'Position imbalance')
        require(all(sum(sum(o[i:i+2]==a+b for i in range(3))for o in orders)==repetitions for a in 'CHRF'for b in 'CHRF'if a!=b),'Within-block transition imbalance')
    require(8+16+32==LIMITS['admissions']==56,'Finite grant mismatch')
    require(4*LIMITS['reserve_per_visit_seconds']<=LIMITS['segment_seconds'],'Block exceeds unchanged limit')
    return True

def differences(rows,candidate,reference,metric):
    blocks=sorted({r['block']for r in rows})
    require(len({(r['block'],r['variant'])for r in rows})==len(rows),'Duplicate block/arm')
    return [next(r[metric]for r in rows if r['block']==b and r['variant']==candidate)-next(r[metric]for r in rows if r['block']==b and r['variant']==reference)for b in blocks]

def complete(rows,n):
    require(len(rows)==4*n and {(r['block'],r['variant'])for r in rows}=={(b,p)for b in range(1,n+1)for p in 'CHRF'},'Incomplete first-call comparison')

def select(rows):
    complete(rows,4)
    measures=[('completion_vs_h','H',METRICS[0]),('completion_vs_t','R',METRICS[0]),('decode_vs_t','R','decode_ms'),('prefill_vs_h','H','prefill_ms')]
    screens={}
    for key,ref,metric in measures:
        d=differences(rows,'F',ref,metric)
        screens[key]=dict(differences_ms=d,mean=st.mean(d),median=st.median(d),wins=sum(x<0 for x in d),leave_one_out_means=[st.mean(d[:i]+d[i+1:])for i in range(4)])
        v=screens[key];v['passed']=v['mean']<0 and v['median']<0 and v['wins']>=3 and all(x<0 for x in v['leave_one_out_means'])
    eligible=all(v['passed']for v in screens.values())
    return dict(winner='F'if eligible else None,candidates={'F':dict(arm=ARM_NAMES['F'],eligible=eligible,screens=screens)},
                rule=SELECTION,default='CONFIRM_FIRST_CALL_ONLY'if eligible else'KEEP_H_AND_T_UNCHANGED')

def confirm(rows,winner='F'):
    from .analysis import paired
    complete(rows,8);require(winner=='F','Only independently defined first-call candidate may be confirmed')
    comparisons={ref:{metric:paired(differences(rows,'F',ref,metric),metric.endswith('_tps'))for metric in METRICS}for ref in ['H','R','C']}
    def strong(s):return s['mean']<0 and s['median']<0 and s['wins']>=7 and s['ci95'][1]<0 and all(x<0 for x in s['leave_one_out_means'])
    primary_h=strong(comparisons['H'][METRICS[0]]);primary_t=strong(comparisons['R'][METRICS[0]])
    phase_checks=dict(prefill_advantage_vs_h=strong(comparisons['H']['prefill_ms']),decode_reduction_vs_t=strong(comparisons['R']['decode_ms']))
    return dict(primary_comparison='first-call-minus-H completion, then first-call-minus-T completion',
        completion_criteria_met=primary_h and primary_t,phase_objectives=phase_checks,
        joint_research_objective_met=primary_h and primary_t and all(phase_checks.values()),
        comparisons=comparisons,linux_secondary_only=True,historical_samples=0,decode_noninferiority_margin=None,
        shared_policy_auto_replacement=False)
