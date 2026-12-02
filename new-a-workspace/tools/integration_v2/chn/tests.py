# SPDX-License-Identifier: GPL-2.0
"""N semantic differentials and actual CHN process connections; no privilege/LLM."""
import argparse,contextlib,json,os,re,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import runtime,scx
from intel_experiment import require,read,save,sha
from hybrid import build
from cdh import tests as old,analysis,campaign,backend
from . import differential,selection,experiment,assets
from .policy import HERE,validate_source

def compile_n(out):
    inc=[out,build.NATIVE,scx.SCHEDULER_HEADERS,scx.CODE]
    subprocess.run(['clang','-target','bpf','-D__TARGET_ARCH_x86','-DNEW_A_DIAGNOSTICS','-g','-O2','-Wall','-Werror',*['-I'+str(p)for p in inc],'-I/usr/include/'+subprocess.check_output(['cc','-dumpmachine'],text=True).strip(),'-c',str(HERE/'n.bpf.c'),'-o',str(out/'N.bpf.o')],check=True,capture_output=True,text=True)
    # Original H product C files, with kernel/privilege calls wrapped at link time.
    (out/'loader.c').write_text((build.NATIVE/'loader.c').read_text());(out/'neutral_lifecycle.c').write_text((build.NATIVE/'neutral_lifecycle.c').read_text())
    shutil.copyfile(out/'monitor-kernel-double.h',out/'monitor.h')
    (out/'h_mock.h').write_text('static int h_mock_main(int argc,char**argv){(void)argc;(void)argv;return 64;}\n')
    deps=runtime.SOURCE/'examples/gguf-hash/deps/sha256';wrapped=['bpf_object__load','bpf_map__fd','bpf_map_update_elem','bpf_map_lookup_elem','bpf_program__fd','bpf_prog_get_info_by_fd','bpf_map__attach_struct_ops','bpf_program__attach_uprobe_opts','bpf_link__destroy']
    subprocess.run(['cc','-std=gnu11','-O2','-g','-Wall','-Wextra','-Werror','-Wno-unused-function','-Wno-misleading-indentation',*['-I'+str(p)for p in inc],'-I'+str(deps),'-I'+str(deps.parent),'-DNEW_A_DIAGNOSTICS','-DH_DECODE_ELF='+json.dumps(str(out/'callback-double.so')),'-DBPF_OBJECT_PATH='+json.dumps(str(out/'N.bpf.o')),'-DRUNTIME_OBJECT_SHA256='+json.dumps(sha(out/'N.bpf.o')),'-DRUNTIME_POLICY="N"',str(HERE/'test_n_loader.c'),str(deps/'sha256.c'),'-lbpf',*['-Wl,--wrap='+n for n in wrapped],'-o',str(out/'lifecycle-N')],check=True,capture_output=True,text=True)
    (out/'monitor.h').unlink() # only this generated authority-double header, not evidence or user data

class StudyTests(unittest.TestCase):
    def test_chn_full_logical_segments_analyze_cli_schema(self):
        with experiment.bindings():old.CampaignFlowTests().controller_flow(policies='CHN')

    def test_source_is_one_delta_and_default_cdh_restored(self):
        self.assertEqual(set(validate_source()),{'H','N'});before=campaign.schedule()
        with experiment.bindings():
            s=campaign.schedule();self.assertEqual([r['policy']for r in s[:3]],list('CHN'));self.assertEqual([r['policy']for r in s[6:9]],list('CHN'));self.assertEqual(campaign.PRIMARY,'N-H')
            self.assertEqual(campaign.LIMITS['attempts'],42)
        self.assertEqual(before,campaign.schedule())
    def test_complete_chn_analysis_and_no_decode_equivalence(self):
        rows=[dict(block=b,position=experiment.ORDERS[b-1].index(p)+1,policy=p,**{m:100+int(p=='H')-int(p=='N') for m in analysis.METRICS})for b in range(1,7)for p in 'CHN']
        with tempfile.TemporaryDirectory()as t:
            r=analysis.write(Path(t),rows,policies='CHN');self.assertEqual(r['primary_comparison'],'N-H');self.assertEqual(r['status'],'CHN_ANALYSIS_COMPLETE');self.assertEqual(set(r['policies']),set('CHN'));self.assertEqual(r['decode_equivalence'],'NOT_ESTABLISHED')
            self.assertEqual(read(Path(t)/'analysis.json')['status'],r['status']);self.assertIn('N-H',(Path(t)/'analysis.ko.md').read_text())
        with self.assertRaises(RuntimeError):analysis.analyze(rows[:-1],policies='CHN')
        for r in rows:
            if r['policy']=='N':r['http_ms']=102
        self.assertEqual(analysis.analyze(rows,policies='CHN')['overall_selection']['status'],'NOT_SELECTED')
    def test_fixed_permission_rule_rejects_d_and_unbounded_commands(self):
        p=assets.rule_text(Path('/usr/local/libexec/llama-scheduler/chn-'+'a'*32),Path('/UNUSED'),os.getuid());self.assertIn('^[CHN] ',p);self.assertNotIn('^[CDH]',p);self.assertNotIn('/bin/sh',p);self.assertNotIn('/usr/bin/python',p)
    def test_variant_object_ready_rejects_wrong_count_and_policy(self):
        with tempfile.TemporaryDirectory()as t:
            out=Path(t);(out/'checkpoint').mkdir();state=out/'scx';state.write_text('enabled');save(out/'manifest.json',dict(files={'n.bpf.o':'n'*64}));p=experiment.Product.__new__(experiment.Product);p.policy='N';p.extension=out;p.manifest={};p.mock=True
            identity=dict(policy='N',object_sha256='n'*64,programs=[dict(id=i+1,btf_id=7,symbol=str(i))for i in range(12)])
            for count,name,ok in [(12,'N',True),(10,'N',False),(12,'H',False),(13,'N',False)]:
                proof=identity|dict(policy=name,programs=[dict(id=i+1,btf_id=7,symbol=str(i))for i in range(count)])
                (out/'checkpoint/loader.log').write_text('TOPOLOGY_DIRECT_OBJECT_IDENTITY: '+json.dumps(proof)+'\nFULL_GUARD_MONITOR_READY\nwaiting for selected child\n')
                with patch.object(scx,'SCHED_EXT',state),patch.object(backend,'stats_off'):
                    if ok:self.assertTrue(p.ready(out))
                    else:
                        with self.assertRaises(RuntimeError):p.ready(out)

class OperatorTests(unittest.TestCase):
    def test_official_cross_worktree_campaign_conflict_not_app_block(self):
        with tempfile.TemporaryDirectory()as t:
            root=Path(t);p=root/'999999';p.mkdir();(p/'comm').write_text('python3');(p/'cmdline').write_bytes(b'python3\0/other/worktree/cli.py\0chn-plan-run\0--plan\0SECRET_ARGUMENT\0')
            result=campaign.process_observation(root);self.assertTrue(result['conflicting_campaigns']);self.assertNotIn('SECRET_ARGUMENT',json.dumps(result))
            (p/'comm').write_text('Firefox');(p/'cmdline').write_bytes(b'firefox\0SECRET_ARGUMENT\0');result=campaign.process_observation(root);self.assertTrue(result['apps']);self.assertFalse(result['conflicting_campaigns'])

    def test_plan_uses_official_prepare_check_then_campaign_or_check_only(self):
        from chn import launch as operator
        with tempfile.TemporaryDirectory()as t,experiment.bindings():
            root=Path(t);plan=root/'launch.json';stage=root/'native';stage.mkdir();(stage/'manifest.json').write_text('{}');ready=root/'ready'
            value=dict(worktree=str(runtime.WORKSPACE.parent),head='HEAD',branch='BRANCH',boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),stage=str(stage),manifest_sha256=sha(stage/'manifest.json'),schedule=campaign.schedule(),limits=campaign.LIMITS,metrics=analysis.METRICS,campaign=str(ready),primary='N-H request_with_policy_control_ms',criteria={},host={'settings':{}},effective={})
            save(plan,value);save(plan.with_suffix('.sha256.json'),dict(sha256=sha(plan)));calls=[]
            def official(args):
                calls.append(args)
                if args[0]=='cdh-prepare':
                    ready.mkdir();c={k:value[k]for k in ['head','schedule','criteria','host','effective','primary']};c['historical_samples']=0;save(ready/'protocol.json',c);save(ready/'protocol.sha256.json',dict(sha256=sha(ready/'protocol.json')))
                return 0
            for check in [True,False]:
                with patch.object(operator.subprocess,'check_output',side_effect=['HEAD\n','BRANCH\n','']),patch.object(operator.assets,'verify',return_value={}),patch.object(operator,'official',side_effect=official):self.assertEqual(operator.execute(plan,check=check),0)
            self.assertEqual([x[0]for x in calls],['cdh-prepare','cdh-campaign','cdh-campaign','cdh-campaign']);self.assertIn('--check',calls[1]);self.assertIn('--check',calls[2]);self.assertEqual(calls[3][-2:],['--segment','all']);self.assertNotIn('--resume',calls[3])
    def test_preflight_failure_stops_before_campaign_and_preserves_plan(self):
        from chn import launch as operator
        with tempfile.TemporaryDirectory()as t:
            root=Path(t);plan=root/'launch.json';stage=root/'native';stage.mkdir();(stage/'manifest.json').write_text('{}')
            with experiment.bindings():
                value=dict(worktree=str(runtime.WORKSPACE.parent),head='HEAD',branch='BRANCH',boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),stage=str(stage),manifest_sha256=sha(stage/'manifest.json'),schedule=campaign.schedule(),limits=campaign.LIMITS,metrics=analysis.METRICS,campaign=str(root/'ready'),primary='N-H request_with_policy_control_ms',criteria={},host={'settings':{}},effective={})
                save(plan,value);save(plan.with_suffix('.sha256.json'),dict(sha256=sha(plan)))
                calls=[]
                def official(args):calls.append(args);raise RuntimeError('H requires 512 MiB disk reserve')
                with patch.object(operator.subprocess,'check_output',side_effect=['HEAD\n','BRANCH\n','']),patch.object(operator.assets,'verify',return_value={}),patch.object(operator,'official',side_effect=official):
                    with self.assertRaisesRegex(RuntimeError,'512 MiB'):operator.execute(plan)
                self.assertEqual(len(calls),1);self.assertEqual(calls[0][0],'cdh-prepare');self.assertEqual(sha(plan),read(plan.with_suffix('.sha256.json'))['sha256']);self.assertFalse((root/'ready').exists())
                saved=read(next(root.glob('operator-result-*.json')));self.assertEqual(saved['status'],'CHN_OPERATOR_BLOCKED_BEFORE_CAMPAIGN');self.assertFalse(saved['automatic_retry'])

class NativeConnections(unittest.TestCase):
    def test_full_chn_campaign_six_functional_one_block_resume(self):
        with experiment.bindings():old.ConnectedCampaignTests().connected(policies='CHN')
    def test_n_actual_loader_client_ack_stop_and_http_error(self):
        for fault in ['none','post503','cookie']:
            f=old.ConnectionTests();f.setUp()
            try:
                with experiment.bindings():
                    if fault=='none':
                        out=f.one('N');s=read(out/'h-control-complete.json')['terminal'];self.assertEqual((s['arms'],s['disarms'],s['stops']),(3,3,1));self.assertEqual(s['error_count'],0)
                    elif fault=='post503':
                        with self.assertRaises(old.h.HTTPStatusError):f.one('N',fault)
                        self.assertIn('POST /completion',read(f.out/'N/failure.json')['primary'])
                    else:
                        with self.assertRaises(Exception):f.one('N',fault)
                        failure=read(f.out/'N/failure.json');self.assertTrue(failure['primary']);self.assertFalse((f.out/'N/measured-response.json').exists());terminal=json.loads(re.findall(r'^H_TERMINAL_STATE: (.+)$',(f.out/'N/loader.log').read_text(),re.M)[0]);self.assertEqual(terminal['first_error'],7);self.assertEqual(terminal['generation'],1);self.assertEqual(terminal['fault_event'],3)
            finally:f.tearDown()

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);args=p.parse_args(argv);require(not args.output.exists(),'Preserve earlier test output')
    def guard(event,data):
        if event=='subprocess.Popen'and Path(str(data[0])).name=='bpftool':
            require(list(data[1])==['bpftool','btf','dump','file',str(scx.BTF),'format','c'],'Only read-only BTF dump in fixtures')
        if event=='subprocess.Popen'and Path(str(data[0])).name in ['sudo','llama-server','loader','broker']:
            raise RuntimeError('FORBIDDEN_PRIVILEGE_OR_LLM')
    sys.addaudithook(guard)
    with tempfile.TemporaryDirectory(prefix='chn-native-tests-')as t:
        root=Path(t);old.BUILD=root
        try:
            old.compile_fixtures(root);compile_n(root)
            (root/'differential').mkdir();(root/'selection').mkdir();d=differential.check(root/'differential');s=selection.check(root/'selection')
            suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c)for c in [StudyTests,OperatorTests,NativeConnections])
            result=unittest.TextTestRunner(verbosity=2).run(suite)
        except subprocess.CalledProcessError as exc:print(exc.stderr,file=sys.stderr);raise
        save(args.output,dict(status='PASS'if result.wasSuccessful()else'FAIL',mock=True,tests=result.testsRun,callback_differential=d,selection_differential=s,actual_N_outer_loader_C_initialization=True,actual_H_state_and_ACK_client=True,actual_shared_campaign_supervisor_and_HTTP=True,kernel='DOUBLE_NOT_VERIFIED',sudo='NOT_RUN',attach='NOT_RUN',inference='NOT_RUN',performance='NOT_RUN'))
        return 0 if result.wasSuccessful()else 1
