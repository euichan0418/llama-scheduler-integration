#!/usr/bin/env python3
"""Official caller-state diagnostic entrypoint. No automatic comparison escalation."""
import argparse,fcntl,json,os,signal,subprocess,sys,traceback,uuid
from pathlib import Path
if os.geteuid()==0:
    raise SystemExit('Use the sealed isolated administrator bootstrap; the product CLI is normal-user only')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import runtime
from intel_experiment import read,save,sha,require
from cdh import cli as common
from caller_state import assets,product,runner
def main(argv=None):
    argv=list(sys.argv[1:]if argv is None else argv)
    # Script execution uses the absolute package import shim below.
    action=argv[0]if argv else''
    if action in ['cps-session-prepare','cps-preflight','cps-session-run']:
        if action=='cps-session-prepare':
            path=Path(argv[argv.index('--configuration')+1]);cfg=read(path);m=assets.verify(Path(cfg['caller_state']['installation']),True)
        else:
            cp=Path(argv[argv.index('--checkpoint')+1]);b=read(cp/'comparison.json');m=assets.verify(Path(b['caller_state']['installation']),True)
            require(sha(Path(b['caller_configuration']))==b['caller_configuration_sha256'],'Caller prepared configuration changed')
        with product.bindings():
            result=common.main(['cdh-'+action[4:],*argv[1:]])
        if action=='cps-session-prepare':
            cp=Path(argv[argv.index('--output')+1]);b=read(cp/'comparison.json');b.update(caller_state=cfg['caller_state'],caller_configuration=str(path),caller_configuration_sha256=sha(path));save(cp/'comparison.json',b)
        return result
    p=argparse.ArgumentParser(description=__doc__);subs=p.add_subparsers(dest='action',required=True)
    q=subs.add_parser('cps-build')
    for name in ['installation','comparison','engine','model','source-checkout','output']:q.add_argument('--'+name,type=Path,required=True)
    q=subs.add_parser('cps-install');q.add_argument('--stage',type=Path,required=True);q.add_argument('--manifest-sha256',required=True)
    q=subs.add_parser('cps-auth-check');q.add_argument('--configuration',type=Path,required=True);q.add_argument('--output',type=Path,required=True)
    q=subs.add_parser('cps-test');q.add_argument('--output',type=Path,required=True);q.add_argument('--native-include',type=Path,required=True)
    for name in ['cps-single','cps-compare']:
        q=subs.add_parser(name);q.add_argument('--stage',type=Path,required=True);q.add_argument('--output',type=Path,required=True);q.add_argument('--manifest-sha256',required=True);q.add_argument('--expected-head',required=True);q.add_argument('--check',action='store_true');q.add_argument('--resume',action='store_true')
        if name=='cps-compare':q.add_argument('--review-single',type=Path,required=True);q.add_argument('--approve-time-only-gate',action='store_true')
    a=p.parse_args(argv)
    if a.action=='cps-install':
        print(assets.install(a.stage.resolve(),a.manifest_sha256));return 0
    require(os.getuid()!=0,'Use a normal-user terminal; never sudo the whole runner')
    if a.action=='cps-build':
        runtime.SOURCE=a.source_checkout.resolve(strict=True);m=assets.build_stage(a.output.resolve(),a.installation.resolve(),a.comparison.resolve(),a.engine.resolve(),a.model.resolve());print('CALLER_BUILT_NOT_LOADED '+m['install_root']);return 0
    if a.action=='cps-test':
        from caller_state.tests import main as tests
        return tests(a.output.resolve(),a.native_include.resolve())
    if a.action=='cps-auth-check':
        c=read(a.configuration);assets.verify(Path(c['caller_state']['installation']),True);runner.auth(c,a.output);return 0
    require(subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()==a.expected_head,'Requested execution commit differs')
    lockroot=runtime.WORKSPACE/'state';lockroot.mkdir(exist_ok=True)
    with (lockroot/'.measurement.lock').open('a')as lock,(lockroot/'.caller-state.lock').open('a')as caller:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(caller,fcntl.LOCK_EX|fcntl.LOCK_NB)
        previous={s:signal.signal(s,lambda n,f:(_ for _ in()).throw(InterruptedError('Caller signal '+str(n))))for s in [signal.SIGINT,signal.SIGTERM]}
        try:return runner.execute(a.stage.resolve(),a.output.resolve(),a.manifest_sha256,comparison=a.action=='cps-compare',review=getattr(a,'review_single',None),check_only=a.check,resume=a.resume,approve_gate=getattr(a,'approve_time_only_gate',False))
        finally:
            for s,h in previous.items():signal.signal(s,h)
if __name__=='__main__':
    try:raise SystemExit(main())
    except BaseException as e:
        if isinstance(e,SystemExit):raise
        print('CALLER_DIAGNOSTIC_FAILED_NO_RETRY: '+type(e).__name__+': '+str(e),file=sys.stderr);traceback.print_exc();raise SystemExit(1)
