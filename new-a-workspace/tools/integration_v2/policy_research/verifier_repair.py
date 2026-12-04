"""Bind a new, finite preparation to the exact preserved pre-server F failure."""
import hashlib,subprocess,json,sys,os
from pathlib import Path
from intel_experiment import read,save,sha,require
from cdh import campaign
from . import policies,object_review

FAILED_OBJECT='d361535ead1746c73a25ab0badaf02ccf959c7ada90ad79fd29a5fdec948c41c'
FAILED_SOURCE='928b4ee4e000cff88437945c85e336476ab2dd826d002001a19145d36684f4c1'

def bind(old,out,m):
    from . import runner
    old=old.resolve();c=read(old/'protocol.json');l=read(old/'ledger.json');stage=Path(c['stage']);previous=read(stage/'manifest.json')
    require(sha(old/'protocol.json')==read(old/'protocol.sha256.json')['sha256']and sha(stage/'manifest.json')==c['manifest_sha256'],'Failed preparation seal differs')
    require(not l['active'] and set(l['successes'])=={'functional-audit-'+p for p in 'CHR'}and set(l['attempts'])=={'functional-audit-'+p for p in 'CHRF'},'Unexpected failed campaign history')
    for name,digest in previous['sources'].items():
        require(hashlib.sha256(subprocess.check_output(['git','show',c['head']+':new-a-workspace/'+name])).hexdigest()==digest,'Failed source provenance differs: '+name)
    require(previous['static']['F']['source_sha256']==FAILED_SOURCE==hashlib.sha256(policies.generate_first_call_reference('F').encode()).hexdigest(),'Failed selector reference differs')
    root=Path(previous['install_root']);require(sha(root/'manifest.json')==c['manifest_sha256'],'Failed installed manifest differs')
    for n,digest in previous['files'].items():require(sha(root/n)==sha(stage/n)==digest,'Failed installed/staged payload differs: '+n)
    require(sha(root/'F.bpf.o')==FAILED_OBJECT,'Failed object differs')
    # Historical validation must run its own sealed controller. The current
    # source gate correctly rejects mixing repaired sources with the old seal.
    oldwt=Path(c['worktree'])
    require(subprocess.check_output(['git','rev-parse','HEAD'],cwd=oldwt,text=True).strip()==c['head'],'Historical validation worktree HEAD differs')
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONPATH=str(oldwt/'new-a-workspace/tools')+':'+str(oldwt/'new-a-workspace/tools/integration_v2'))
    script="""import json,sys
from pathlib import Path
from intel_experiment import read
from policy_research import runner
old=Path(sys.argv[1]);c=read(old/'protocol.json');l=read(old/'ledger.json');result=[]
for p in 'CHR':
 ident='functional-audit-'+p
 raw=runner.raw_validate(Path(l['successes'][ident]),c,dict(id=ident,variant=p))
 assert len(raw['rows'])==3
 result.append(dict(id=ident,rows=3))
print(json.dumps(result))
"""
    success=json.loads(subprocess.check_output([sys.executable,'-B','-c',script,str(old)],env=env,cwd=oldwt,text=True,timeout=90))
    a=Path(l['attempts']['functional-audit-F']);r=read(a/'supervisor-result.json');cp=a/'checkpoint';log=(cp/'loader.log').read_text()
    require(r['primary_error']['stage']=='WAIT_READY'and r['exit_codes']['loader']==1 and r['product_failure']is None and r['result']is None,'Failed lifecycle differs')
    require('processed 1000001 insns (limit 1000000)'in log and "prog 'llama_select_cpu': failed to load: -7"in log,'Not the preserved verifier complexity failure')
    require(not any((cp/n).exists()for n in ['server.log','processes.json','summary.json','warmup-1-response.json','measured-response.json']),'Failed visit may contain a request')
    for pid in r['owned_pids'].values():require(not Path('/proc',str(pid)).exists(),'Saved failure process PID is present; review identity before preparing')
    difference=object_review.changed(root/'F.bpf.o',out/'F.bpf.o',added=('scan_idle_ring',))
    require(set(difference)=={'llama_select_cpu','scan_idle_ring'},'Repair changed state/probe/other callback functions: '+str(difference))
    require(not object_review.changed(root/'R.bpf.o',out/'R.bpf.o'),'T baseline executable changed')
    saved=out/'preserved-tree.json';save(saved,campaign.tree(old))
    m['preserved_campaign']=dict(path=str(old),protocol_sha256=sha(old/'protocol.json'),tree=str(saved),tree_sha256=sha(saved),completed_reused=0,reason='VERIFIER_STRUCTURE_REPAIR_NEW_ASSETS_NO_CROSS_SEAL_REUSE')
    m['history']=dict(used_seconds=l['used_seconds'],segments=l['segments'],prior_attempts=4)
    m['verifier_repair']=dict(failed_object_sha256=FAILED_OBJECT,failed_source_sha256=FAILED_SOURCE,failed_verifier='FAIL_E2BIG_PROCESSED_1000001',preserved_successes=success,performance_samples=0,changed_functions=difference,old_used_before_failure=3,old_used_inferred_after_entry=4,old_remaining_inferred=52,old_live_quota='NOT_VERIFIED_ROOT_PROTECTED',new_grant=56,new_initial_used=0,combined_maximum_admissions_including_old_inferred=60,actual_verifier='NOT_RUN')
