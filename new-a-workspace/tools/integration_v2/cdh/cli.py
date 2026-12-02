#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Official integration_v2.sh cdh-* entrypoints; no privileged work in --check."""
import argparse,contextlib,fcntl,json,os,shutil,signal,sys,traceback,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import runtime
from intel_experiment import require,read,save,sha
from hybrid import session as h,build
from cdh import assets,campaign,session

def session_prepare(args):
    cfg=read(args.configuration);m=assets.verify(args.extension,installed=True)
    require(cfg['extension']==str(args.extension) and cfg['comparison_policy']in m.get('policies','CDH'),'Comparison route differs')
    args.output.mkdir(parents=True,mode=0o700,exist_ok=False)
    options=argparse.ArgumentParser();runtime.add_configuration(options);options.set_defaults(relaxed_host_checks=False,action='h-prepare')
    a=options.parse_args(['--resources','intel-hybrid-auto','--profile','unified-conservative','--policy','phase-fixed','--pool','roles','--transport','scalar'])
    a.installation=Path(m['h_installation']);a.model=Path(cfg['model']);a.owner_pid=args.owner_pid;a.output=args.output/'prepared-inputs'
    # Retain the official product prepare/Guard validation, then bind a fresh comparison checkpoint.
    with (args.output/'shared-prepare.log').open('x')as log,contextlib.redirect_stdout(log):h.prepare(a)
    print('CDH_CHECKPOINT_PREPARED_NO_LOAD; one-terminal fixed route, no Terminal B')
    cp=read(a.output/'checkpoint.json');cp['policy']=cfg['comparison_policy'];cp['socket']='@cdh-'+args.token
    cp['effective']['scheduler']='SCHED_OTHER'if cp['policy']=='C'else'SCHED_EXT'
    for name in cp['hashes']:shutil.copyfile(a.output/name,args.output/name)
    save(args.output/'checkpoint.json',cp)
    save(args.output/'comparison.json',dict(extension=str(args.extension),token=args.token,policy=cp['policy'],contract_sha256=cfg['contract_sha256'],visit_id=cfg['visit_id'],attempt=str(args.output.parent.resolve())))

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);commands=parser.add_subparsers(dest='action',required=True)
    p=commands.add_parser('cdh-build');p.add_argument('--installation',type=Path,required=True);p.add_argument('--engine',type=Path,required=True);p.add_argument('--model',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p=commands.add_parser('cdh-auth-check');p.add_argument('--extension',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p=commands.add_parser('cdh-reseal-controller');p.add_argument('--stage',type=Path,required=True)
    p=commands.add_parser('cdh-analyze');p.add_argument('--protocol',type=Path,required=True)
    p=commands.add_parser('cdh-install');p.add_argument('--stage',type=Path,required=True);p.add_argument('--manifest-sha256',required=True)
    p=commands.add_parser('cdh-prepare');p.add_argument('--supersedes',type=Path);p.add_argument('--stage',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p=commands.add_parser('cdh-campaign');p.add_argument('--protocol',type=Path,required=True);p.add_argument('--check',action='store_true');p.add_argument('--resume',action='store_true');p.add_argument('--approve-failed',help='Explicit approval for an audited pre-load failure only');p.add_argument('--segment',default='all',choices=['all','functional-audit','functional-clean',*[f'block-{b}'for b in range(1,7)]])
    p=commands.add_parser('cdh-session-prepare');p.add_argument('--configuration',type=Path,required=True);p.add_argument('--extension',type=Path,required=True);p.add_argument('--owner-pid',type=int,required=True);p.add_argument('--token',required=True);p.add_argument('--output',type=Path,required=True)
    for name in ['cdh-preflight','cdh-session-run']:
        p=commands.add_parser(name);p.add_argument('--checkpoint',type=Path,required=True)
    p=commands.add_parser('cdh-test');p.add_argument('--output',type=Path)
    args=parser.parse_args(argv)
    if args.action=='cdh-install':
        require(sha(args.stage/'manifest.json')==args.manifest_sha256,'Stage manifest changed before administrator install');print(assets.install(args.stage));return 0
    require(os.getuid()!=0,'Use normal-user terminal; never sudo whole runner')
    if args.action=='cdh-auth-check':assets.verify(args.extension,installed=True);campaign.permissions(args.extension,args.output);print('CDH_FIXED_CONTROLLER_CONTEXT_AUTH_PASS_NO_LOAD');return 0
    if args.action=='cdh-reseal-controller':print(assets.reseal_controller(args.stage.resolve()));return 0
    if args.action=='cdh-analyze':print(campaign.analyze_saved(args.protocol.resolve())['status']);return 0
    if args.action=='cdh-build':print(assets.compile_extension(args.output.resolve(),args.installation.resolve(),args.engine.resolve(),args.model.resolve()));return 0
    if args.action=='cdh-prepare':
        m=assets.verify(args.stage.resolve());c=campaign.prepare(args.output.resolve(),args.stage.resolve(),Path(m['engine']),Path(m['model']),supersedes=args.supersedes);print('CDH_PREREGISTERED_NO_LOAD '+c['path']);return 0
    if args.action=='cdh-session-prepare':session_prepare(args);return 0
    if args.action=='cdh-preflight':
        h.preflight(args.checkpoint);b=read(args.checkpoint/'comparison.json');assets.verify(Path(b['extension']),installed=True);print('CDH_PREFLIGHT_PASS_NO_LOAD');return 0
    if args.action=='cdh-session-run':
        previous={s:signal.signal(s,lambda n,f:(_ for _ in ()).throw(InterruptedError('CDH signal '+str(n))))for s in [signal.SIGINT,signal.SIGTERM]}
        try:print(session.execute(args.checkpoint)['status']);return 0
        finally:
            for s,f in previous.items():signal.signal(s,f)
    if args.action=='cdh-test':
        from cdh.tests import run
        return run(args.output)
    # The comparison children call the shared product functions directly, not the old locking CLI.
    # Hold both leases through the complete campaign so ordinary integration jobs cannot interleave.
    with (runtime.WORKSPACE/'state/.cdh-campaign.lock').open('a')as lock, (runtime.WORKSPACE/'state/.measurement.lock').open('a')as measurement:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(measurement,fcntl.LOCK_EX|fcntl.LOCK_NB)
        path=args.protocol.resolve(strict=True)
        if args.check:
            c,m=campaign.check(path)
            # Full official nonprivileged checkpoint/preflight using existing H root assets only.
            checks=path.parent/'checks'/uuid.uuid4().hex;checks.mkdir(parents=True,mode=0o700)
            options=argparse.ArgumentParser();runtime.add_configuration(options);options.set_defaults(relaxed_host_checks=False,action='h-prepare')
            a=options.parse_args(['--resources','intel-hybrid-auto','--profile','unified-conservative','--policy','phase-fixed','--pool','roles','--transport','scalar']);a.installation=Path(m['h_installation']);a.model=Path(c['model']);a.owner_pid=os.getpid();a.output=checks/'checkpoint'
            with (checks/'shared-prepare.log').open('x')as log,contextlib.redirect_stdout(log):h.prepare(a)
            h.preflight(a.output)
            save(checks/'disk-budget.json',assets.disk_budget(Path(c['stage']),path.parent))
            save(checks/'check.json',dict(status='CDH_PREPARATION_PASS_NO_LOAD',administrator_install='PENDING'if not Path(m['install_root']).exists()else'EXISTS_NOT_AUTHENTICATED',sudo='NOT_RUN',attach='NOT_RUN',inference='NOT_RUN',segment=args.segment))
            print('CDH_PREPARATION_PASS_NO_LOAD; fixed broker install/authorization and actual C/D/H remain NOT_RUN; evidence='+str(checks));return 0
        campaign.run(path,resume=args.resume,segment=args.segment,approve_failed=args.approve_failed);return 0
if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as e:print('CDH_FAILED_NO_AUTOMATIC_RETRY: '+type(e).__name__+': '+str(e),file=sys.stderr);traceback.print_exc();raise SystemExit(1)
