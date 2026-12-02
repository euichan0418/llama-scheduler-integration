"""Replay the actual C admission failure through the real supervisor + tee.

Only privileged ownership and read-only sudo inventories are doubled. No kernel
operation or LLM request occurs. Existing caller-state tests cover real Loader
IPC, H control, startup HTTP, collector state and request cleanup separately.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import runtime,scx
from hybrid import build
from intel_experiment import read,save,sha
from caller_state import assets
from . import admin,native,prepare,run
STAGE=None
EVIDENCE=None
CALLER_NATIVE_INCLUDE=None


class NativeAdmission(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.inc=self.root/'include';self.inc.mkdir()
        self.new=self.root/'new';self.old=self.root/'old'
        for p in [self.new,self.old]:
            (p/'run').mkdir(parents=True);(p/'run/active.lock').touch()
        for n in ['fixed.h','engine-seal.h']:
            text=(STAGE/'include'/n).read_text()
            if n=='fixed.h':
                import re
                text=re.sub(r'#define CDH_ROOT .*', '#define CDH_ROOT '+json.dumps(str(self.new)),text)
            (self.inc/n).write_text(text)
        source=(runtime.WORKSPACE/'tools/integration_v2/cdh/broker.c').read_text()
        self.before=self.compile(source,'before')
        self.after=self.compile(native.generate(source,str(self.old),'HCCHCHC'),'after')
    def tearDown(self):self.temp.cleanup()
    def compile(self,source,name):
        # Ownership is the only privileged property substituted here. The real
        # quota file, flock, parser, policy-order branch and stderr are exercised.
        text='''#define _GNU_SOURCE
#include <sys/stat.h>
static int owned_fstat(int fd,struct stat *s){int r=fstat(fd,s);if(!r)s->st_uid=0;return r;}
#define fstat owned_fstat
#define main broker_original_main
'''+source+'''
#undef main
int main(int argc,char**argv){if(argc!=2)return 64;return execute(argv[1][0],"123456789abcdef0123456789abcdef01",getpid(),1);}
'''
        if name=='before':text=text.replace('static int owned_fstat','static int __attribute__((unused)) owned_fstat')
        c=self.root/(name+'.c');c.write_text(text);deps=runtime.SOURCE/'examples/gguf-hash/deps/sha256'
        cmd=['cc','-std=gnu11','-O2','-Wall','-Wextra','-Werror','-Wno-misleading-indentation',*['-I'+str(p) for p in [self.inc,build.NATIVE,scx.CODE,scx.SCHEDULER_HEADERS,deps,deps.parent]],str(c),str(deps/'sha256.c'),'-o',str(self.root/name)]
        r=subprocess.run(cmd,capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
        return self.root/name
    def invoke(self,binary,quota,policy='H'):
        (self.new/'run/quota').write_bytes(quota);(self.new/'run/quota').chmod(0o600)
        r=subprocess.run([str(binary),policy],capture_output=True,text=True)
        self.assertEqual(r.returncode,70);self.assertEqual((self.new/'run/quota').read_bytes(),quota)
        self.assertEqual(sorted(p.name for p in (self.new/'run').iterdir()),['active.lock','quota'])
        return r
    def test_original_real_42_branch_is_silent_and_precedes_guard_and_fork(self):
        r=self.invoke(self.before,b'42\n');self.assertEqual((r.stdout,r.stderr),('',''))
        save(EVIDENCE/'original-42-reproduction.json',dict(exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr,guard_created=False,loader_forked=False,ownership_only='MOCKED'))
    def test_new_real_branch_records_reason_errno_and_actual_70(self):
        r=self.invoke(self.after,b'7\n');frame=json.loads(r.stderr.split('CGR_BROKER_ERROR: ')[1]);self.assertEqual(frame['reason'],'QUOTA_EXHAUSTED_BEFORE_GUARD_OR_FORK');self.assertEqual(frame['exit_code'],70)
        save(EVIDENCE/'finite-quota-reproduction.json',dict(exit_code=r.returncode,stderr=r.stderr,quota_unchanged=True))
    def test_invalid_or_missing_quota_and_wrong_policy_do_not_consume(self):
        for q,policy,reason in [(b'', 'H','INVALID_QUOTA'),(b'42\n','H','INVALID_QUOTA'),(b'0\n','C','FIXED_POLICY_ORDER_MISMATCH'),(b'-1\n','H','INVALID_QUOTA')]:
            self.assertIn(reason,self.invoke(self.after,q,policy).stderr)
    def test_supervisor_real_native_exit_tee_first_error_and_partial_cleanup(self):
        (self.new/'run/quota').write_bytes(b'7\n');(self.new/'run/quota').chmod(0o600);test=self
        class Product(run.Product):
            mock=True
            def __init__(self):self.w=runtime.WORKSPACE.parent;self.c=dict(visit_id='replayed-H_ON');self.policy='H';self.grant=test.new;self.extension=test.old;self.token='123456789abcdef0123456789abcdef01'
            def validate(self,out):pass
            def needs_update(self):return False
            def prepare_command(self,out,owner):return [sys.executable,'-c','from pathlib import Path;Path('+repr(str(out/'checkpoint'))+').mkdir()']
            def check_prepared(self,out):pass
            def preflight_command(self,out):return ['/usr/bin/true']
            def authentication_command(self,out):return ['/usr/bin/true']
            def loader_command(self,out):return [str(test.after),'H']
            def ready(self,out):return False
            def orphan_cleanup(self,out):return []
            def state(self,out):return 'disabled'
            def controller_command(self,out):raise AssertionError('No controller allowed after failed readiness')
        real=subprocess.run
        def privileges_only(argv,**kw):
            if argv[:3]==['/usr/bin/sudo','-k','-n']:return subprocess.CompletedProcess(argv,0,'[]','')
            return real(argv,**kw)
        with patch.object(run.subprocess,'run',side_effect=privileges_only):
            r=run.Supervisor(Product(),EVIDENCE/'supervisor-native-70',ready_timeout=2).run()
        self.assertEqual(r['status'],'H_ONE_TERMINAL_FAILED');self.assertEqual(r['primary_error']['stage'],'WAIT_READY');self.assertEqual(r['exit_codes']['loader'],70);self.assertEqual(r['exit_codes']['tee'],0)
        self.assertNotIn('controller',r['owned_pids']);self.assertIn('QUOTA_EXHAUSTED',r['native_first_errors'][0]);self.assertEqual(r['cleanup']['status'],'PARTIAL');self.assertTrue(r['cleanup_errors']);self.assertTrue(all(r['direct_owned_reaped'].values()))
        self.assertIn('QUOTA_EXHAUSTED',(EVIDENCE/'supervisor-native-70/checkpoint/loader.log').read_text())

    def test_cancel_uses_new_fixed_stop_and_reaps_real_pipeline(self):
        from types import SimpleNamespace
        from hybrid.one_terminal import Cancelled
        out=EVIDENCE/'cancel-pipeline';out.mkdir();(out/'checkpoint').mkdir()
        p=SimpleNamespace(w=self.root,grant=self.new,extension=self.old,token='a'*32,policy='H',loader_command=lambda out:['/usr/bin/sleep','30'],orphan_cleanup=lambda out:[])
        s=run.Supervisor(p,out,root_limit=1);s.start_loader();root=s.children['loader'];actual=subprocess.run;commands=[]
        def fixed_stop(argv,**kw):
            if argv[:3]==['/usr/bin/sudo','-k','-n']:
                commands.append(argv);self.assertEqual(argv[3],str(self.new/'broker'));self.assertEqual(argv[4:6],['stop','a'*32]);root.terminate();return subprocess.CompletedProcess(argv,0,'','')
            return actual(argv,**kw)
        s.fail('REQUESTS',RuntimeError('FIRST_REQUEST_ERROR'))
        s.interrupted(2,None)
        with self.assertRaises(Cancelled):s.check_cancel()
        with patch.object(run.subprocess,'run',side_effect=fixed_stop):s.finish_children()
        self.assertTrue(all(p.poll() is not None for p in s.children.values()));self.assertEqual(len(commands),1);self.assertEqual(s.primary['message'],'FIRST_REQUEST_ERROR');self.assertEqual(s.codes['tee'],0)
        save(out/'cancel-result.json',dict(owned_reaped=True,actual_codes=s.codes,primary=s.primary,stop='NEW_FIXED_GRANT_BROKER',kernel='NOT_RUN'))


class RootAdmission(unittest.TestCase):
    def test_exact_old_quota_no_failed_token_and_exclusive_lease_are_required(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'run').mkdir();(root/'run/active.lock').touch();q=root/'run/quota';q.write_bytes(b'42\n');q.chmod(0o600)
            m=dict(borrowed={'cdh':dict(root=str(root))},failed_token='a'*32)
            original=admin.held
            def owned(path,uid,maximum=134217728):return original(path,os.getuid(),maximum)
            # Only root ownership is doubled; actual files, exclusive flock,
            # token existence, strict quota bytes and FD closing are exercised.
            with patch.object(admin,'protected'),patch.object(admin,'held',side_effect=owned):
                fd,proof=admin.admission(m);self.assertEqual(proof['old_quota'],42)
                with self.assertRaises(BlockingIOError):admin.admission(m)
                os.close(fd)
                q.write_bytes(b'41\n')
                with self.assertRaisesRegex(RuntimeError,'OLD_QUOTA_NOT_42'):admin.admission(m)
                q.write_bytes(b'42\n');(root/'run'/('a'*32)).mkdir()
                with self.assertRaisesRegex(RuntimeError,'FAILED_TOKEN_CREATED'):admin.admission(m)
    def test_real_git_free_admin_validation_held_hashes_and_payload_tamper(self):
        # Real installed root receipts are read, no protected file is written.
        m=read(STAGE/'manifest.json');h=sha(STAGE/'manifest.json')
        original=subprocess.run
        def reject_git(argv,**kw):
            if 'git' in argv:raise AssertionError('Administrator must never read user Git')
            return original(argv,**kw)
        with patch.object(subprocess,'run',side_effect=reject_git):
            a,raw,data=admin.validate(STAGE,h,m['installer_sha256']);self.assertEqual(a,m)
        with tempfile.TemporaryDirectory() as td:
            tmp=Path(td);shutil.copytree(STAGE,tmp/'stage');s=tmp/'stage';(s/'broker').write_bytes((s/'broker').read_bytes()+b'tamper')
            with self.assertRaisesRegex(RuntimeError,'Held payload changed'):admin.validate(s,h,m['installer_sha256'])
        self.assertNotIn('git', (prepare.HERE/'admin.py').read_text().lower().split('import argparse',1)[1])
    def test_partial_install_and_old_policy_sources_never_resealed(self):
        a=assets.verify(Path(read(STAGE/'manifest.json')['borrowed']['cps']['root']),True)
        self.assertEqual(a['sources'],assets.sources())
        for k,v in read(STAGE/'manifest.json')['borrowed'].items():self.assertEqual(sha(Path(v['root'])/v['receipt']),v['sha256'])
        self.assertEqual(set(read(STAGE/'manifest.json')['files']),{'broker','sudoers','FINAL_INPUTS.sha256'})
        self.assertNotIn('/usr/bin/python',(STAGE/'sudoers').read_text());self.assertNotIn('/bin/sh',(STAGE/'sudoers').read_text())


class ConnectedController(unittest.TestCase):
    def test_actual_C_H_OFF_ON_requests_cleanup_use_owned_grant_stop(self):
        from caller_state import tests as original
        from cdh import tests as cdh_tests
        from . import controller
        from caller_state import product as caller_product
        base_fixture=cdh_tests.ConnectionTests
        with tempfile.TemporaryDirectory() as td:
            build_path=Path(td);previous_build=original.BUILD
            original.BUILD=build_path;original.compile_tests(build_path,CALLER_NATIVE_INCLUDE)
            class GrantFixture(base_fixture):
                def setUp(self):
                    super().setUp();self.grant=self.out/'grant';self.grant.mkdir()
                    save(self.grant/'manifest.json',dict(install_root=str(self.grant)))
                    controller.Session.continuation_root=self.grant
                def assertEqual(self,a,b,*args,**kwargs):
                    # Adapt only the privilege-operation seam's expected broker.
                    # HTTP, native H/CPS, token, C STOP and cleanup remain real.
                    if isinstance(b,list) and b==['/usr/bin/sudo','-k','-n',str(self.out/'broker')]:b=['/usr/bin/sudo','-k','-n',str(self.grant/'broker')]
                    return super().assertEqual(a,b,*args,**kwargs)
                def tearDown(self):
                    cp=self.out/'C/linux-guard-stop.json'
                    if cp.exists():self.assertEqual(read(cp)['argv'][3],str(self.grant/'broker'))
                    super().tearDown()
            dest=EVIDENCE/'actual-controller-connections';dest.mkdir()
            try:
                with patch.dict(os.environ,{'CPS_TEST_EVIDENCE':str(dest)}),patch.object(cdh_tests,'ConnectionTests',GrantFixture),patch.object(caller_product,'DiagnosticSession',controller.Session):
                    original.Connections().test_actual_C_H_OFF_ON_dispatch_http_ack_cleanup()
                self.assertEqual(len(list(dest.glob('session-*'))),4)
                for mode in ['OFF','ON']:
                    row=read(dest/('session-C-'+mode)/'C/linux-guard-stop.json');self.assertTrue(row['argv'][3].endswith('/grant/broker'));self.assertEqual(row['returncode'],0)
            finally:
                original.BUILD=previous_build;controller.Session.continuation_root=None


class Continuation(unittest.TestCase):
    def test_parent_revalidation_preserves_every_byte_and_retains_seventeen(self):
        prep=STAGE.parent;a=read(prep/'amendment.json');before=read(prep/'parent-tree.json')
        p,l,good,remaining,after=prepare.parent_audit(Path(a['parent']),before)
        self.assertEqual(after,before);self.assertEqual(len(good),17);self.assertEqual(sum(v['stage']=='FUNCTIONAL' for v in good),8)
        self.assertEqual(len(remaining),7);self.assertEqual(''.join(v['condition'][0] for v in remaining),'HCCHCHC')
        self.assertLessEqual(len(l['attempts'])+len(remaining),42);self.assertLess(l['used_seconds']+990*7,10800)
    def test_approval_failure_and_incomplete_comparison_do_not_start_requests(self):
        # The real execute entrypoint must refuse without explicit failure review.
        args=run.load(STAGE.parent)
        with tempfile.TemporaryDirectory() as td,patch.object(run,'check',return_value=args),patch.object(sys.stdin,'isatty',return_value=True),patch.object(run,'install',side_effect=AssertionError('No admin/install expected')):
            with self.assertRaisesRegex(RuntimeError,'Explicit approval'):run.execute(STAGE.parent,Path(td)/'run',None)
        from caller_state import analysis
        with self.assertRaises(RuntimeError):analysis.analyze([],True)
    def test_real_continuation_loop_skips_retained_and_revalidates_new_resume(self):
        # Only root/LLM visit execution is doubled. Real amendment load, state,
        # segment/attempt budgets, ordering, seals and analysis dispatch execute.
        a,parent,prior,grant,m=run.load(STAGE.parent)
        calls=[];raw={};actual_completed=run.runner.completed
        def completed(path,protocol,v):
            if str(path).startswith(a['parent']+'/'):return actual_completed(path,protocol,v)
            return dict(status='MOCK_COMPLETED_NOT_A_SAMPLE',rows=[dict(role='measured',**{k:100. for k in run.analysis.METRICS})])
        def visit(out,p,m,v,g,index):
            calls.append(v['id']);actual=out/'attempts'/v['id']/'execution';actual.mkdir(parents=True)
            return actual
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/'continuation'
            with patch.object(run,'check',return_value=(a,parent,prior,grant,m)),patch.object(sys.stdin,'isatty',return_value=True),patch.object(run,'install'),patch.object(run,'status',side_effect=lambda *x:dict(used=len(calls))),patch.object(run,'visit',side_effect=visit),patch.object(run.runner,'completed',side_effect=completed):
                # Caller times are read by extract only in ON; substitute this
                # metric extraction seam, never any production raw validator.
                def extract(rows,v,actual,p):
                    row=dict(block=v['block'],condition=v['condition'],position=v['position'],**{k:100. for k in run.analysis.METRICS})
                    if v['condition'].endswith('ON'):row['caller']={k:1 for k in ['runnable_wait_ns','nonexecution_ns','sleep_block_ns','scheduled_residence_ns','wake_wait_ns','preempt_wait_ns','requeue_wait_ns']}
                    rows.append(row)
                with patch.object(run,'extract',side_effect=extract):
                    self.assertEqual(run.execute(STAGE.parent,out,'block-3-H_ON'),0)
                    self.assertEqual(calls,[v['id'] for v in a['remaining']]);self.assertEqual(len(calls),7)
                    self.assertEqual(run.execute(STAGE.parent,out,'block-3-H_ON',True),0);self.assertEqual(len(calls),7)
            state=read(out/'ledger.json');self.assertFalse(state['active']);self.assertEqual(len(state['successes']),7);self.assertEqual(state['segments'],7)
        # A failure is preserved, and a subsequent --resume cannot rerun it.
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/'continuation'
            with patch.object(run,'check',return_value=(a,parent,prior,grant,m)),patch.object(sys.stdin,'isatty',return_value=True),patch.object(run,'install'),patch.object(run,'status',return_value=dict(used=0)),patch.object(run,'visit',side_effect=RuntimeError('TEST_PRELOAD_FAILURE')) as invoke:
                with self.assertRaisesRegex(RuntimeError,'TEST_PRELOAD_FAILURE'):run.execute(STAGE.parent,out,'block-3-H_ON')
                self.assertEqual(invoke.call_count,1)
                with self.assertRaisesRegex(RuntimeError,'no automatic retry'):run.execute(STAGE.parent,out,'block-3-H_ON',True)
                self.assertEqual(invoke.call_count,1)
                self.assertTrue(list(out.glob('failure-*.json')))
    def test_official_check_receives_user_stage_not_root_installation(self):
        a,parent,prior,grant,m=run.load(STAGE.parent)
        with tempfile.TemporaryDirectory() as td,patch.object(run.runner,'check') as official:
            run.check(STAGE.parent,Path(td)/'check')
            stage=official.call_args.args[0]
            self.assertEqual(stage,Path(a['caller_stage']))
            self.assertEqual(stage.stat().st_uid,os.getuid())
            self.assertNotEqual(str(stage),grant['borrowed']['cps']['root'])
            self.assertEqual(sha(stage/'manifest.json'),a['manifest'])

    def test_no_policy_or_measurement_source_changes(self):
        a=read(STAGE.parent/'amendment.json');self.assertEqual(a['source_identity'],assets.sources());self.assertFalse(a['measurement_change']);self.assertEqual(a['strict_acceptance'],'FAILED');self.assertEqual(a['safety_verdict'],'FAIL')


def main():
    import argparse
    global STAGE,EVIDENCE,CALLER_NATIVE_INCLUDE
    p=argparse.ArgumentParser();p.add_argument('--stage',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--caller-native-include',type=Path,required=True);a=p.parse_args();CALLER_NATIVE_INCLUDE=a.caller_native_include.resolve();STAGE=a.stage.resolve();EVIDENCE=a.output.resolve();EVIDENCE.mkdir(mode=0o700,exist_ok=False)
    suite=unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]);r=unittest.TextTestRunner(verbosity=2).run(suite)
    save(EVIDENCE/'tests.json',dict(status='PASS' if r.wasSuccessful() else 'FAIL',run=r.testsRun,failures=len(r.failures),errors=len(r.errors),kernel='NOT_RUN',sudo='NOT_RUN',inference='NOT_RUN'))
    return 0 if r.wasSuccessful() else 1


if __name__=='__main__':raise SystemExit(main())
