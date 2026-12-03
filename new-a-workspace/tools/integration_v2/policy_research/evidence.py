"""Read-only audit of preserved baseline evidence; never pools historical samples."""
import argparse,json,os,statistics as st,time
from pathlib import Path
from intel_experiment import read,save,sha,require
from cdh import campaign,analysis
from hybrid import session as h
from . import assets

def audit(baseline,caller,out,stage):
    out.mkdir(parents=True,exist_ok=False);path=baseline/'protocol.json';c=read(path);ledger=read(baseline/'ledger.json');before=campaign.tree(baseline)
    rows=[];outputs=set();durations=[]
    for v in c['schedule']:
        raw=campaign.revalidate(Path(ledger['successes'][v['id']]),c,v);outputs.update(r['content_sha256']for r in raw['rows'])
        report=read(Path(ledger['successes'][v['id']])/'supervisor-result.json')
        # Lifecycle timestamps use a single monotonic coordinate in each report.
        if 'elapsed_seconds'in report:durations.append(report['elapsed_seconds'])
        if v['stage']=='PERFORMANCE':rows.append(dict(block=v['block'],position=v['position'],policy=v['policy'],**{k:raw['rows'][-1][k]for k in analysis.METRICS}))
    require(len(outputs)==1 and len(rows)==18,'Saved baseline incomplete or output mismatch')
    result=analysis.analyze(rows);save(out/'baseline-recalculated.json',result)
    saved=read(baseline/'analysis-4661c9e0b98945f8b126ecf2248ffb3a/analysis.json')
    require(result==saved,'Recomputed official baseline analysis differs')
    review=read(caller/'audit.json');require(review['status']=='SAVED_EVIDENCE_REVIEW_COMPLETE','Caller completed audit unavailable')
    static=read(stage/'manifest.json')['static'];base=Path(read(stage/'manifest.json')['borrowed']['h']['root'])/'h.bpf.o'
    from hybrid.static import elf
    summary={}
    for variant,obj in [('H',base),('F',stage/'F.bpf.o'),('R',stage/'R.bpf.o')]:
        sec,rel=elf(obj);summary[variant]={n:dict(slots=len(v)//8,relocations=rel.get(n,[]))for n,v in sec.items()if n.startswith('struct_ops/')or n in ['uprobe','uretprobe','.text']}
    save(out/'static-slots.json',summary)
    elapsed=ledger['used_seconds'];count=len(ledger['successes']);raw_bytes=sum(p.stat().st_size for p in baseline.rglob('*')if p.is_file());max_visit=max(sum(p.stat().st_size for p in Path(a).rglob('*')if p.is_file())for a in ledger['successes'].values())
    record=dict(status='SAVED_BASELINE_REVALIDATED',visits=count,functional=6,performance=18,protocol_sha256=sha(path),head=c['head'],server_build_id=read(Path(c['engine'])/'manifest.json')['build_id'],server_sha256=sha(Path(c['engine'])/'bin/llama-server'),model_sha256=sha(Path(c['model'])),mean_segment_accounted_s_per_visit=elapsed/count,old_total_seconds=elapsed,old_raw_total_bytes=raw_bytes,max_saved_visit_bytes=max_visit,estimated_24_visit_seconds=elapsed/count*24,estimated_51_visit_seconds=elapsed/count*51,caller_audit_sha256=sha(caller/'audit.json'),caller_overhead_gate='HOLD_INFLUENCE_LARGE_OR_UNCERTAIN',new_samples=0,static=static,actual_current_host=h.host(c['effective']['cpus']))
    require(before==campaign.tree(baseline),'Historical evidence changed during read-only audit')
    save(out/'audit.json',record);return record

def main():
    p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--caller-audit',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--stage',type=Path,required=True);a=p.parse_args()
    print(json.dumps(audit(a.baseline,a.caller_audit,a.output,a.stage),ensure_ascii=False))
if __name__=='__main__':main()
