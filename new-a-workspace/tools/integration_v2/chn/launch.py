# SPDX-License-Identifier: GPL-2.0
"""One normal-terminal command; sealed design can wait for real preflight resources."""
import argparse,json,os,subprocess,time,traceback,uuid
from pathlib import Path
from intel_experiment import read,save,sha,require
import runtime
from . import assets
from .experiment import bindings
from cdh import campaign,analysis
from cdh.cli import main as official

def execute(plan_path,check=False,resume=False,segment='all'):
    plan=read(plan_path);require(sha(plan_path)==read(plan_path.with_suffix('.sha256.json'))['sha256'],'Launch plan seal changed')
    require(os.getuid()!=0,'Never sudo the whole runner');root=Path(plan['worktree'])
    for argv,expected in [(['rev-parse','HEAD'],plan['head']),(['branch','--show-current'],plan['branch']),(['status','--porcelain','--untracked-files=no'],'')]:
        require(subprocess.check_output(['git','-C',str(root),*argv],text=True).strip()==expected,'Sealed worktree/commit differs')
    require(runtime.WORKSPACE.parent==root and plan['boot_id']==Path('/proc/sys/kernel/random/boot_id').read_text().strip(),'Wrong checkout/boot')
    m=assets.verify(Path(plan['stage']));require(sha(Path(plan['stage'])/'manifest.json')==plan['manifest_sha256'],'Staged manifest differs')
    require(plan['schedule']==campaign.schedule()and plan['limits']==campaign.LIMITS and plan['metrics']==analysis.METRICS,'Sealed design differs')
    output=Path(plan['campaign']);protocol=output/'protocol.json';stage='PREPARE_PROTOCOL';start=time.monotonic()
    try:
        if not protocol.exists():
            require(not resume,'No campaign to resume')
            official(['cdh-prepare','--stage',plan['stage'],'--output',str(output)])
        c=read(protocol)
        require(c['head']==plan['head']and c['schedule']==plan['schedule']and c['primary']==plan['primary']and c['criteria']==plan['criteria']and c['historical_samples']==0,'Prepared protocol differs from sealed launch plan')
        require(c['host']['settings']==plan['host']['settings']and c['effective']==plan['effective'],'Prepared host/resource identity differs')
        require(sha(protocol)==read(output/'protocol.sha256.json')['sha256'],'Prepared protocol seal differs')
        stage='OFFICIAL_PREFLIGHT'
        official(['cdh-campaign','--protocol',str(protocol),'--check'])
        if check:
            result=dict(status='CHN_OPERATOR_PREFLIGHT_PASS_NO_LOAD',privileged_actions=0,new_requests=0)
        else:
            stage='CAMPAIGN'
            official(['cdh-campaign','--protocol',str(protocol),'--segment',segment,*(['--resume']if resume else[])])
            result=dict(status='CHN_OPERATOR_RETURNED_REVIEW_OFFICIAL_CAMPAIGN_MARKER',campaign=str(output))
        save(plan_path.parent/('operator-result-'+uuid.uuid4().hex+'.json'),result|dict(stage=stage,elapsed_seconds=time.monotonic()-start));return 0
    except BaseException as exc:
        result=dict(status='CHN_OPERATOR_BLOCKED_BEFORE_CAMPAIGN'if stage!='CAMPAIGN'else'CHN_OPERATOR_CAMPAIGN_FAILED_NO_RETRY',stage=stage,primary=type(exc).__name__+': '+str(exc),elapsed_seconds=time.monotonic()-start,privileged_actions='NONE_STARTED_BY_OPERATOR'if stage!='CAMPAIGN'else'REVIEW_CAMPAIGN_RAW',evidence=str(output),automatic_retry=False)
        save(plan_path.parent/('operator-result-'+uuid.uuid4().hex+'.json'),result);print(json.dumps(result,ensure_ascii=False),flush=True);raise

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--check',action='store_true');p.add_argument('--resume',action='store_true');p.add_argument('--segment',default='all',choices=['all','functional-audit','functional-clean',*[f'block-{i}'for i in range(1,7)]]);a=p.parse_args(argv)
    with bindings():return execute(a.plan.resolve(),a.check,a.resume,a.segment)
