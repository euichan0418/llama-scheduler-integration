# SPDX-License-Identifier: GPL-2.0
"""Read-only saved CDH revalidation and pre-verifier H/D/N instruction inventory."""
import argparse,gzip,json,struct,subprocess
from pathlib import Path
from intel_experiment import read,save,sha,require
from hybrid.build import NATIVE
from hybrid.static import elf
from cdh import campaign,analysis

def inventory(path):
    payload,reloc=elf(path);rows={}
    for name,code in payload.items():
        if not(name.startswith(('struct_ops/','struct_ops.s/'))or name in ['uprobe','uretprobe']):continue
        ins=[code[i:i+8]for i in range(0,len(code),8)]
        calls={}
        for x in ins:
            if x[0]==0x85 and x[1]==0:
                key=str(struct.unpack_from('<i',x,4)[0]);calls[key]=calls.get(key,0)+1
        rows[name]=dict(slots=len(ins),branch_sites=sum(x[0]&7 in [5,6]and x[0]not in [0x85,0x95]for x in ins),helper_sites=calls,kfunc_sites=[dict(byte_offset=o,name=n)for o,k,n in reloc.get(name,[])if k==10],scope='PRE_VERIFIER_STATIC_SITES_NOT_DYNAMIC_COST')
    return dict(sha256=sha(path),sections=rows)

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('--baseline-protocol',type=Path,required=True);p.add_argument('--baseline-analysis',type=Path,required=True);p.add_argument('--candidate-object',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args(argv)
    a.output.mkdir(parents=True,exist_ok=False);c=read(a.baseline_protocol);require(sha(a.baseline_protocol)==read(a.baseline_protocol.parent/'protocol.sha256.json')['sha256'],'Baseline seal differs');state=read(a.baseline_protocol.parent/'ledger.json');require(len(state['successes'])==24,'Baseline incomplete')
    save(a.output/'baseline-raw-seal.json',campaign.tree(a.baseline_protocol.parent));rows=[];counts=[]
    for v in c['schedule']:
        old=Path(state['successes'][v['id']]);r=campaign.revalidate(old,c,v)
        if v['stage']=='PERFORMANCE':
            rows.append(dict(block=v['block'],position=v['position'],policy=v['policy'],**{m:r['rows'][-1][m]for m in analysis.METRICS}))
            if v['policy']!='C':
                s=read(old/'checkpoint/scheduler-stats.json');counts.append(dict(block=v['block'],policy=v['policy'],**{k:sum(row[k]for row in s['cpus'])for k in ['running','stopping','events_attempted','events_dropped','tracking_failures','mask_violations']}))
    recalculated=analysis.analyze(rows);require(recalculated==read(a.baseline_analysis),'Saved/recalculated analysis differs')
    m=read(Path(c['stage'])/'manifest.json');h=Path(m['h_installation'])/'h.bpf.o';d=Path(c['stage'])/'d.bpf.o'
    static={p:inventory(f)for p,f in [('D',d),('H',h),('N',a.candidate_object)]}
    for label,f in [('H',h),('N',a.candidate_object)]:
        output=subprocess.check_output(['llvm-objdump','-dr',str(f)],text=True)
        with gzip.open(a.output/(label+'-pre-verifier-objdump.txt.gz'),'xt')as stream:stream.write(output)
    save(a.output/'audit.json',dict(status='SAVED_BASELINE_AUDIT_AND_STATIC_INVENTORY_PASS',baseline_commit=c['head'],baseline_protocol_sha256=sha(a.baseline_protocol),baseline_analysis=recalculated,callback_counts=counts,callback_scope='Loader lifetime including startup and warmups; no Prefill-only frequency/time or callback cycles',static=static,parent_source_sha256=sha(NATIVE/'h.bpf.c'),new_requests=0,privileged_actions=0,jit='NOT_VERIFIED',performance='NOT_RUN'))
    print('CHN_AUDIT_PASS_NO_NEW_MEASUREMENT '+str(a.output/'audit.json'));return 0
