"""Official normal-user entrypoint; administrator bootstrap is separate and sealed."""
import argparse,contextlib,os,signal,sys,traceback
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
from intel_experiment import read,save,sha,require
from hybrid import session as h
from cdh import cli as common,session
from . import assets,product

def main(argv=None):
    p=argparse.ArgumentParser();ss=p.add_subparsers(dest='action',required=True)
    a=ss.add_parser('build')
    for n in ['output','installation','extension','engine','model']:a.add_argument('--'+n,type=Path,required=True)
    a.add_argument('--parent-campaign',type=Path,required=True);a.add_argument('--failed-campaign',type=Path)
    a=ss.add_parser('installer-repair-build');a.add_argument('--previous-campaign',type=Path,required=True);a.add_argument('--output',type=Path,required=True)
    a=ss.add_parser('repair-build');a.add_argument('--previous-campaign',type=Path,required=True);a.add_argument('--output',type=Path,required=True)
    a=ss.add_parser('prepare');a.add_argument('--stage',type=Path,required=True);a.add_argument('--output',type=Path,required=True)
    a=ss.add_parser('run');a.add_argument('--protocol',type=Path,required=True);a.add_argument('--check',action='store_true');a.add_argument('--resume',action='store_true');a.add_argument('--segment',default='all')
    a=ss.add_parser('analyze');a.add_argument('--protocol',type=Path,required=True)
    a=ss.add_parser('auth');a.add_argument('--configuration',type=Path,required=True);a.add_argument('--output',type=Path,required=True)
    a=ss.add_parser('session-prepare')
    for n in ['configuration','output']:a.add_argument('--'+n,type=Path,required=True)
    a.add_argument('--owner-pid',type=int,required=True);a.add_argument('--token',required=True)
    for n in ['preflight','session-run']:
        a=ss.add_parser(n);a.add_argument('--checkpoint',type=Path,required=True)
    a=p.parse_args(argv);require(os.getuid()!=0,'Never run the research controller as root')
    from . import runner
    if a.action=='installer-repair-build':
        from .installer_entry import repair
        print(repair(a.previous_campaign.resolve(),a.output.resolve())['install_root']);return 0
    if a.action=='repair-build':
        from .repair import prepare
        print(prepare(a.previous_campaign.resolve(),a.output.resolve())['install_root']);return 0
    if a.action=='build':m=assets.compile(a.output.resolve(),a.installation.resolve(),a.extension.resolve(),a.engine.resolve(),a.model.resolve(),a.parent_campaign.resolve(),a.failed_campaign.resolve()if a.failed_campaign else None);print('RESEARCH_BUILD_STATIC_PASS_NOT_LOADED '+m['install_root']);return 0
    if a.action=='prepare':runner.prepare(a.stage.resolve(),a.output.resolve());print('RESEARCH_PREREGISTERED_NO_LOAD');return 0
    if a.action=='run':
        with runner.locks():
            if a.check:runner.check(a.protocol.resolve(),full=True);print('RESEARCH_NONPRIVILEGED_PREFLIGHT_PASS; privileged admission/attach/inference NOT_RUN');return 0
            print(runner.run(a.protocol.resolve(),a.resume,a.segment)['status']);return 0
    if a.action=='analyze':print(runner.analyze_saved(a.protocol.resolve())['status']);return 0
    if a.action=='auth':
        c=read(a.configuration);m=assets.verify(Path(c['research']['stage']));s=product.admission(Path(m['install_root']),a.output,expected_limit=m['limit'])
        require(s['used']==c['research']['admission_index']and s['remaining']>=c['research']['required_remaining_stage'],'Insufficient real admission capacity before entering a visit');return 0
    if a.action=='session-prepare':
        c=read(a.configuration);a.extension=Path(c['extension']);common.session_prepare(a)
        save(a.output/'research.json',c['research']);b=read(a.output/'comparison.json');b['research']=c['research'];b['research_configuration']=str(a.configuration.resolve());b['research_configuration_sha256']=sha(a.configuration)
        # Fresh metadata, not a pre-existing sealed evidence mutation.
        from cdh.campaign import atomic
        atomic(a.output/'comparison.json',b);product.metadata(a.output);return 0
    if a.action=='preflight':h.preflight(a.checkpoint);product.metadata(a.checkpoint);print('RESEARCH_PREFLIGHT_PASS_NO_LOAD');return 0
    if a.action=='session-run':
        previous={s:signal.signal(s,lambda n,f:(_ for _ in ()).throw(InterruptedError('Research signal '+str(n))))for s in [signal.SIGTERM,signal.SIGINT]}
        try:
            with product.bindings():result=session.execute(a.checkpoint)
            print(result['status']);return 0
        finally:
            for s,f in previous.items():signal.signal(s,f)

if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as e:print('RESEARCH_FAILED_NO_AUTOMATIC_RETRY: '+repr(e),file=sys.stderr);traceback.print_exc();raise SystemExit(1)
