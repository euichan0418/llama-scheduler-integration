"""Finite staged plan. No data-dependent sample extension or runner-generated policy."""
import statistics as st
from intel_experiment import require
from cdh.analysis import paired

LIMITS=dict(admissions=51,attempts=51,segments=20,segment_seconds=5400,cumulative_seconds=32400,
            worker_seconds=600,emergency_cleanup_seconds=390,reserve_per_visit_seconds=990,
            session_seconds=420,loader_seconds=480)
ARM_NAMES={'C':'Linux','H':'H','F':'P: Prefill Random','R':'T: Prefill Lifetime Hash'}
# Each arm occupies each position once; transition carryover is not balanced.
EXPLORE=['CHFR','HFRC','FRCH','RCHF']
EXPAND=['CHW','HWC','WCH']
CONFIRM=['WHC','HCW','CWH','CHW','HWC','WCH']
METRICS=['request_with_policy_control_ms','http_ms','prefill_ms','decode_ms','prefill_tps','decode_tps','http_generated_tps','control_generated_tps']

def visits(stage,winner=None):
    require(stage in ['functional','explore','expand','confirm'],'Unknown stage')
    if stage=='functional':
        return [dict(id=f'functional-{kind}-{p}',stage=stage,block=0,position=i+1,variant=p,arm=ARM_NAMES[p],observation=kind)
                for kind in ['audit','clean'] for i,p in enumerate('CHFR')]
    orders={'explore':EXPLORE,'expand':EXPAND,'confirm':CONFIRM}[stage]
    if stage!='explore':require(winner in 'FR','Missing selected candidate')
    return [dict(id=f'{stage}-{winner or "all"}-{b}-{p}',stage=stage,block=b,position=i+1,variant=p,arm=ARM_NAMES[p],observation='clean')
            for b,order in enumerate(orders,1)for i,p in enumerate(order.replace('W',winner or 'W'))]

def validate_plan():
    for orders,arms,times in [(EXPLORE,'CHFR',1),(EXPAND,'CHW',1),(CONFIRM,'CHW',2)]:
        require(all(sorted(x)==sorted(arms) for x in orders),'Repeated/missing arm')
        require(all(sum(o[i]==p for o in orders)==times for p in arms for i in range(len(arms))),'Position imbalance')
    require(8+16+9+18==LIMITS['admissions'],'Finite admission plan changed')
    require(4*990<=5400 and 3*990<=5400,'Complete block must fit original segment budget')
    return True

def differences(rows,candidate,reference,metric):
    blocks=sorted({r['block']for r in rows})
    return [next(r[metric]for r in rows if r['block']==b and r['variant']==candidate)-
            next(r[metric]for r in rows if r['block']==b and r['variant']==reference) for b in blocks]

def select(rows):
    require(len(rows)==16 and {(r['block'],r['variant'])for r in rows}=={(b,p)for b in range(1,5)for p in 'CHFR'},'Exploration incomplete')
    decisions={}
    for p in 'FR':
        d=differences(rows,p,'H',METRICS[0]);decode=differences(rows,p,'H','decode_ms')
        baseline=st.mean(r['decode_ms']for r in rows if r['variant']=='H')
        # Exploratory screening, not a noninferiority/equivalence claim.
        prefill=differences(rows,p,'H','prefill_ms')
        prefill_pass=st.mean(prefill)<0 and st.median(prefill)<0 and sum(x<0 for x in prefill)>=3 and all(st.mean(prefill[:i]+prefill[i+1:])<0 for i in range(4))
        eligible=prefill_pass and st.mean(d)<0 and st.median(d)<0 and sum(x<0 for x in d)>=3 and all(st.mean(d[:i]+d[i+1:])<0 for i in range(4)) and st.mean(decode)<=.02*baseline
        decisions[p]=dict(arm=ARM_NAMES[p],prefill_screen_pass=prefill_pass,prefill_differences_ms=prefill,eligible=eligible,differences_ms=d,mean_ms=st.mean(d),decode_mean_delta_ms=st.mean(decode),decode_screen_limit_pct=2,performance_status='UNCONFIRMED_EXPLORATORY')
    good=[p for p in 'FR' if decisions[p]['eligible']]
    winner=min(good,key=lambda p:(decisions[p]['mean_ms'],p=='R')) if good else None
    return dict(winner=winner,candidates=decisions,rule='fixed_four_pair_screen_no_outlier_removal',default='KEEP_H' if winner is None else 'EXPAND_SELECTED_ONLY')

def expand_pass(rows,winner):
    require(len(rows)==9 and {(r['block'],r['variant'])for r in rows}=={(b,p)for b in range(1,4)for p in ['C','H',winner]},'Expansion incomplete')
    d=differences(rows,winner,'H',METRICS[0]);base=st.mean(r['decode_ms']for r in rows if r['variant']=='H')
    prefill=differences(rows,winner,'H','prefill_ms')
    return st.mean(prefill)<0 and st.median(prefill)<0 and sum(x<0 for x in prefill)>=2 and st.mean(d)<0 and st.median(d)<0 and sum(x<0 for x in d)>=2 and st.mean(differences(rows,winner,'H','decode_ms'))<=.02*base

def confirm(rows,winner):
    require(len(rows)==18 and {(r['block'],r['variant'])for r in rows}=={(b,p)for b in range(1,7)for p in ['C','H',winner]},'Independent confirmation incomplete')
    result={}
    for ref in ['H','C']:
        d=differences(rows,winner,ref,METRICS[0]);s=paired(d)
        result[ref]=dict(prefill_secondary=paired(differences(rows,winner,ref,'prefill_ms')),decode_secondary=paired(differences(rows,winner,ref,'decode_ms')),statistics=s,accepted=s['mean']<0 and s['median']<0 and s['wins']>=5 and s['ci95'][1]<0 and all(x<0 for x in s['leave_one_out_means']))
    return dict(primary=result['H'],linux_secondary=result['C'],decode_noninferiority_margin=None,historical_samples=0,shared_policy_auto_replacement=False)
