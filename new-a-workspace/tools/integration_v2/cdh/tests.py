# SPDX-License-Identifier: GPL-2.0
"""Nonprivileged real HTTP/C lifecycle/control tests. No sudo/BPF/LLM execution."""
import contextlib,hashlib,json,os,re,shutil,signal,socket,struct,subprocess,sys,tempfile,time,unittest,uuid
from pathlib import Path
from unittest.mock import patch
import runtime,scx
from hybrid import session as h,build
from hybrid.client import Client
from . import assets,analysis,campaign,d_loader,session,backend
HERE=Path(__file__).resolve().parent
REAL_POPEN=subprocess.Popen
BUILD=None

def compile_fixtures(out):
    inc=runtime.WORKSPACE/'scheduler/include';ht=build.HERE/'tests';native=build.NATIVE;code=scx.CODE
    common=['cc','-O2','-g','-Wall','-Wextra','-Werror','-Wno-unused-function','-Wno-misleading-indentation','-std=gnu11',*['-I'+str(p)for p in [out,native,inc,code]]]
    def cc(args):subprocess.run([*common,*args],check=True,capture_output=True,text=True)
    cc(['-shared','-fPIC',str(ht/'callback_kernel_double.c'),'-o',str(out/'callback-double.so')])
    identity=json.dumps(dict(policy='H',object_sha256='MOCK_KERNEL_NOT_LOADED',programs=[dict(symbol='mock'+str(i),id=i+1,btf_id=7)for i in range(12)]))
    hs=(ht/'lifecycle_kernel_double.c').read_text().replace('test_state("enabled");', 'fputs('+json.dumps('TOPOLOGY_DIRECT_OBJECT_IDENTITY: '+identity+'\n')+',stderr);test_state("enabled");')
    (out/'h-lifecycle.c').write_text(hs)
    cc(['-DH_DECODE_ELF='+json.dumps(str(out/'callback-double.so')),str(out/'h-lifecycle.c'),'-o',str(out/'lifecycle-H'),'-lbpf'])
    # Compile the *whole* generated loader for the actual D ELF, including the
    # formerly skipped new_a_object_load -> runtime_identity_loaded branch.
    for name,text in d_loader.sources().items():(out/name).write_text(text)
    with (out/'vmlinux.h').open('x')as f:subprocess.run(['bpftool','btf','dump','file',str(scx.BTF),'format','c'],stdout=f,check=True)
    subprocess.run(['clang','-target','bpf','-D__TARGET_ARCH_x86','-DNEW_A_DIAGNOSTICS','-g','-O2','-Wall','-Werror','-I'+str(out),'-I'+str(code),'-I'+str(scx.SCHEDULER_HEADERS),'-I/usr/include/'+subprocess.check_output(['cc','-dumpmachine'],text=True).strip(),'-c',str(HERE/'d.bpf.c'),'-o',str(out/'D.bpf.o')],check=True,capture_output=True,text=True)
    (out/'monitor.h').write_text("static unsigned long long test_monitor_samples;\nstatic int analysis_kernel_open(void){return 0;}\nstatic int analysis_monitor(void){test_monitor_samples++;return ug_current();}\nstatic void analysis_monitor_export(FILE*f){fprintf(f,"+json.dumps(',"live_monitor":{"status":"PASS","failures":0,"samples":%llu,"kernel_opened":true}')+",test_monitor_samples);}\nstatic void analysis_monitor_close(void){}\n")
    deps=runtime.SOURCE/'examples/gguf-hash/deps/sha256'
    wrapped=['bpf_object__load','bpf_map__fd','bpf_map_update_elem','bpf_map_lookup_elem','bpf_program__fd','bpf_prog_get_info_by_fd','bpf_map__attach_struct_ops','bpf_program__attach_uprobe_opts','bpf_link__destroy']
    args=['-DNEW_A_DIAGNOSTICS','-DBPF_OBJECT_PATH='+json.dumps(str(out/'D.bpf.o')),'-DRUNTIME_OBJECT_SHA256='+json.dumps(h.sha(out/'D.bpf.o')),'-DRUNTIME_POLICY="D_PID_DIRECT"','-I'+str(deps),'-I'+str(deps.parent),str(HERE/'test_d_loader.c'),str(deps/'sha256.c'),'-lbpf',*['-Wl,--wrap='+n for n in wrapped]]
    cc([*args,'-o',str(out/'lifecycle-D')])
    # Reproduce the old ten-vs-twelve failure with the same code/ELF/arguments.
    (out/'d_object_identity.h').write_text((native/'object_identity.h').read_text())
    cc([*args,'-o',str(out/'loader-D-before')])
    (out/'monitor.h').rename(out/'monitor-kernel-double.h')
    (out/'d_object_identity.h').write_text(d_loader.sources()['d_object_identity.h'])
    cc([str(ht/'mock_target.c'),'-o',str(out/'mock-idle-target')])
    cc([str(ht/'child_authority_double.c'),'-o',str(out/'child-double')])
    s=(ht/'startup_server.c').read_text()
    s=s.replace('if(!port||test_open(getenv("H_TEST_MAP")))return 60;','if(!port||((getenv("CDH_POLICY")[0]==\'H\'||getenv("CDH_POLICY")[0]==\'N\')&&test_open(getenv("H_TEST_MAP"))))return 60;')
    a=s.index('    if(llama_scx_phase_v1(1))return 64;');b=s.index('    body=',a)
    s=s[:a]+'''    if(getenv("CDH_POLICY")[0]=='H'||getenv("CDH_POLICY")[0]=='N'){
    if(llama_scx_phase_v1(1))return 64;
    if(!strcmp(fault,"cookie"))test_bad_cookie();
    if(llama_decode_with_options(4096)||llama_decode_with_options(4096)||llama_scx_phase_v1(2))return 65;
    for(int i=0;i<127;i++)if(llama_decode_with_options(4096))return 65;
    }
'''+s[b:]
    old='{\\"content\\":\\"MOCK_NO_INFERENCE\\",\\"tokens_predicted\\":128,\\"stop_type\\":\\"limit\\",\\"truncated\\":false,\\"timings\\":{\\"prompt_n\\":920,\\"cache_n\\":0}}'
    response=dict(prompt='<｜begin▁of▁sentence｜>'+h.read(build.HERE/'frozen-request.json')['prompt'],content='MOCK_NO_INFERENCE',tokens_evaluated=920,tokens_predicted=128,stop_type='limit',truncated=False,generation_settings=dict(seed=424242,temperature=0,n_predict=128,ignore_eos=True,stream=False),timings=dict(prompt_n=920,predicted_n=128,cache_n=0,prompt_ms=1,prompt_per_second=920000,predicted_ms=1,predicted_per_second=128000))
    new=json.dumps(json.dumps(response))[1:-1];assert old in s;s=s.replace(old,new)
    (out/'fixed.h').write_text('#define CDH_ROOT \"/NON_ROOT\"\n#define CDH_RULE \"/NON_RULE\"\n#define CDH_D_LOADER \"/NON_D\"\n#define CDH_H_LOADER \"/NON_H\"\n#define CDH_BPFTOOL \"/DO_NOT_EXECUTE\"\n#define CDH_KERNEL \"MOCK\"\n#define CDH_BOOT_ID \"MOCK\"\n#define CDH_UID 1\n#define CDH_HOUSEKEEPING 0\nstatic const unsigned char cdh_selected[1024]={0};\nstatic const unsigned char cdh_allowed[1024]={0};\n')
    (out/'engine-seal.h').write_text('#define H_SERVER_ELF \"/NON_SERVER\"\n#define H_MARKER_ELF \"/NON_MARKER\"\nstatic const struct {const char *path,*sha256;} h_engine_assets[]={{\"/NON_ASSET\",\"\"}};\n')
    deps=runtime.SOURCE/'examples/gguf-hash/deps/sha256'
    cc(['-I'+str(deps),'-I'+str(deps.parent),str(HERE/'broker.c'),str(deps/'sha256.c'),'-o',str(out/'fixed-broker-test')])
    (out/'server.c').write_text(s);cc([str(out/'server.c'),'-L'+str(out),'-l:callback-double.so','-Wl,-rpath,'+str(out),'-o',str(out/'startup-server')])

class ConnectionTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory(prefix='cdh-real-connection-');self.out=Path(self.t.name);self.procs=[];self.scx=self.out/'scx';self.scx.write_text('disabled');self.address='@cdh-test-'+uuid.uuid4().hex
        self.bin=self.out/'engine/bin';self.bin.mkdir(parents=True);shutil.copyfile(BUILD/'startup-server',self.bin/'llama-server');(self.bin/'llama-server').chmod(0o700)
        allowed=sorted(os.sched_getaffinity(0));self.e=dict(cpus=allowed,threads=4,batch_threads=8,threads_http=8,pool='roles',policy='phase-fixed',transport='scalar',mixed_prefill='off',adaptive=None,native_barrier='not-applicable',backend='openmp',scheduler='SCHED_EXT')
        possible=runtime.cpu_list(Path('/sys/devices/system/cpu/possible').read_text());online=runtime.cpu_list(Path('/sys/devices/system/cpu/online').read_text())
        guard=struct.pack('<6IQ',0x4e415547,1,max(possible)+1,len(possible),os.getpid(),os.getuid(),scx.proc_start(os.getpid()))+b''.join(bytes(int(c in group)for c in range(1024))for group in map(set,[possible,online,allowed,allowed]));(self.out/'guard.bin').write_bytes(guard);(self.out/'guard.bin').chmod(0o600)
        (self.out/'topology.bin').write_bytes(struct.pack('<5I3072I',0x4e455741,1,len(allowed),0,0,*allowed,*([0]*(3072-len(allowed)))))
    def tearDown(self):
        for p in self.procs:
            if p.poll()is None:p.terminate();p.wait(timeout=5)
        self.t.cleanup()
    def one(self,policy,fault='none'):
        out=self.out/policy;out.mkdir();e=self.e|dict(scheduler='SCHED_OTHER'if policy=='C'else'SCHED_EXT')
        h.save(out/'checkpoint.json',dict(policy=policy,installation=str(self.out),effective=e,model='/MOCK_NO_MODEL',socket=self.address,host={}))
        h.save(out/'comparison.json',dict(extension=str(self.out),token='a'*32,policy=policy))
        h.save(self.out/'manifest.json',dict(install_root=str(self.out)))
        native=None;tee=None;env=os.environ|dict(H_TEST_SCX=str(self.scx),H_TEST_MAP=str(out/'map'),CDH_POLICY=policy)
        if policy!='C':
            native=REAL_POPEN([str(BUILD/('lifecycle-'+policy)),*(['--topology',str(self.out/'topology.bin'),'--diagnostics-output',str(out/'D-diagnostics.json')]if policy in ['D','N']else[]),'--phase-uid',str(os.getuid()),'--phase-register-socket',self.address,'--server-exe',str(self.bin/'llama-server'),'--marker-elf',str(BUILD/'callback-double.so'),'--guard-domain',str(self.out/'guard.bin')],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=env);self.procs.append(native)
            tee=REAL_POPEN(['tee',str(out/'loader.log')],stdin=native.stdout,stdout=subprocess.DEVNULL);native.stdout.close();self.procs.append(tee)
            end=time.monotonic()+5
            while not (out/'loader.log').exists()or'waiting for selected child'not in (out/'loader.log').read_text():
                self.assertIsNone(native.poll());self.assertLess(time.monotonic(),end);time.sleep(.01)
        else:(out/'loader.log').write_text('CDH_LINUX_GUARD_READY\n')
        test=self
        class RealSession(session.ComparisonSession):
            def validate(self):
                # Root asset trust/kernel status authority and actual LLM mapping are explicit seams.
                if fault=='forever-loading':self.deadline=time.monotonic()+.3
            def verify_libraries(self):return dict(scope='MOCK_LLM_DSO_NO_FROZEN_MODEL')
            def monitor(self):self.halt.wait()
            def cleanup(self):
                # Stop method is production H cleanup; C fixed privilege operation is doubled below.
                errors=super().cleanup()
                if native:
                    native.wait(timeout=5);tee.wait(timeout=3);log=(out/'loader.log').read_text()
                    if policy in ['H','N']:
                        term=json.loads(re.findall(r'^H_TERMINAL_STATE: (.+)$',log,re.M)[0]);fds=json.loads(re.findall(r'^TEST_LIFECYCLE_CLEANUP: (.+)$',log,re.M)[0]);test.assertEqual(fds['fd_before'],fds['fd_after']);test.assertFalse(fds['mapped'])
                        test.assertEqual((fds['control_fd'],fds['decode_fd']),(-1,-1));stats=dict(hybrid_control=term,hybrid_links_errors=0,hybrid_links_attached=2,hybrid_links_closed=2,events_export_error=0,cpus=[dict(mask_violations=0,tracking_failures=0,events_dropped=0)],live_monitor=dict(status='PASS',failures=0),hybrid_choices=[dict(prefill_x_attempts=1,prefill_x_successes=1,decode_x_attempts=0,inactive_x_attempts=0)])
                        h.save(out/'scheduler-stats.json',stats)
                    else:
                        fd=re.findall(r'^D_TEST_FDS: (\d+) (\d+)$',log,re.M);test.assertEqual(fd[0][0],fd[0][1]);test.assertIn('D_TEST_MARKER_ONLY_NO_DECODE_PROBES',log)
                    (out/'loader-exit.txt').write_text(f'{native.returncode} {tee.returncode}\n')
                else:(out/'loader-exit.txt').write_text('0 0\n')
                return errors
        def popen(command,**kwargs):
            if command[0]=='taskset':
                port=command[command.index('--port')+1];prefix=['taskset','-c',','.join(map(str,e['cpus']))]
                if policy!='C':prefix += [str(BUILD/'child-double'),'--phase-register-socket',self.address,'--']
                command=prefix+[str(self.bin/'llama-server'),'--port',port];kwargs['env']=kwargs['env']|env|dict(H_TEST_FAULT=fault,H_TEST_CONTROLLER=str(os.getpid()))
            return REAL_POPEN(command,**kwargs)
        def clean_stop(command,**kw):
            # Only the kernel/privilege operation; never invoke real sudo.
            self.assertEqual(command[:4],['/usr/bin/sudo','-k','-n',str(self.out/'broker')]);return subprocess.CompletedProcess(command,0,'','')
        def ready(*args):
            path=Path(args[0]);path.write_text(json.dumps(dict(ready=True))+'\n')
        def verify(outpath,p,m,terminal):
            if p=='H':h.validate_terminal(h.read(outpath/'scheduler-stats.json'),terminal)
            return dict(kernel='DOUBLE_NOT_VERIFIED',policy=p)
        def scheduler(tid):return 0 if policy=='C'else 7
        with patch.object(session,'ComparisonSession',RealSession),patch.object(h.scx,'SCHED_EXT',self.scx),patch.object(h.subprocess,'Popen',side_effect=popen),patch.object(session,'workers',side_effect=lambda pid,e:[dict(affinity=sorted(os.sched_getaffinity(pid)),policy=scheduler(pid))]),patch.object(runtime,'verify_effective',return_value={}),patch.object(session,'Client',side_effect=lambda *a,**k:Client(*a,**k,expected_peer_uid=os.getuid())),patch.object(session,'readiness',side_effect=ready),patch.object(session,'verify_loader',side_effect=verify),patch.object(session.subprocess,'run',side_effect=clean_stop),patch.object(backend,'stats_off',return_value=None):
            # Official dispatcher -> real common start/health/HTTP/request/control/cleanup.
            from cdh.cli import main
            self.assertEqual(main(['cdh-session-run','--checkpoint',str(out)]),0)
        return out
    def test_original_d_failure_before_readiness_is_reproduced(self):
        log=self.out/'before.log'
        env=os.environ|dict(H_TEST_SCX=str(self.scx))
        command=[str(BUILD/'loader-D-before'),'--topology',str(self.out/'topology.bin'),'--diagnostics-output',str(self.out/'before-diagnostics.json'),'--phase-uid',str(os.getuid()),'--phase-register-socket',self.address,'--server-exe',str(self.bin/'llama-server'),'--marker-elf',str(BUILD/'callback-double.so'),'--guard-domain',str(self.out/'guard.bin')]
        r=subprocess.run(command,env=env,capture_output=True,text=True,timeout=5);log.write_text(r.stdout+r.stderr)
        self.assertEqual(r.returncode,1);self.assertIn('programs=10',r.stderr);self.assertIn('Structure needs cleaning',r.stderr)
        self.assertNotIn('waiting for selected child',r.stderr);self.assertNotIn('registered tgid=',r.stderr)
        ids=json.loads(re.findall(r'^TOPOLOGY_DIRECT_OBJECT_IDENTITY: (.+)$',r.stderr,re.M)[0]);self.assertEqual(len(ids['programs']),10)
        self.assertEqual(self.scx.read_text(),'disabled')
        if os.environ.get('CDH_TEST_EVIDENCE'):
            dest=Path(os.environ['CDH_TEST_EVIDENCE']);dest.mkdir(exist_ok=True,parents=True)
            (dest/'D-before.log').write_text(log.read_text());h.save(dest/'D-before-result.json',dict(returncode=r.returncode,stage='BEFORE_READINESS_NO_SERVER',program_count=10,kernel='DOUBLE_NOT_VERIFIED'))

    def test_c_d_h_continuous_real_startup_requests_control_cleanup(self):
        for policy in 'CDH':
            out=self.one(policy);s=h.read(out/'summary.json');self.assertEqual(len(s['rows']),3)
            health=[json.loads(l)for l in (out/'startup-health.jsonl').read_text().splitlines()];self.assertEqual([r['status']for r in health if'status'in r],[503,200])
            if policy in ['H','N']:
                state=h.read(out/'h-control-complete.json')['terminal'];self.assertEqual((state['arms'],state['disarms'],state['stops'],state['prefill_enters'],state['decode_enters']),(3,3,1,6,381))
            else:self.assertFalse(list(out.glob('h-control-*.json')))
            self.assertEqual(self.scx.read_text().strip(),'disabled')
            if os.environ.get('CDH_TEST_EVIDENCE'):
                dest=Path(os.environ['CDH_TEST_EVIDENCE'])/('connected-'+policy);shutil.copytree(out,dest)
    def test_completion_error_is_not_retried_and_primary_preserved(self):
        with self.assertRaises(h.HTTPStatusError):self.one('H','post503')
        out=self.out/'H';state=h.read(out/'h-control-complete.json')['terminal']if (out/'h-control-complete.json').exists()else None
        failure=h.read(out/'failure.json');self.assertIn('POST /completion',failure['primary']);self.assertTrue((out/'cleanup.json').exists())
    def test_non_loading_503_is_fatal(self):
        with self.assertRaises(h.HTTPStatusError):self.one('D','health503other')
        self.assertFalse((self.out/'D/warmup-1-response.json').exists())
    def test_deadline_does_not_expand(self):
        with self.assertRaisesRegex(RuntimeError,'deadline'):self.one('C','forever-loading')

class ContractTests(unittest.TestCase):
    def test_balance_and_existing_segment_budget(self):
        ss=campaign.schedule();self.assertEqual(len(ss),24)
        for seg in {v['segment']for v in ss}:self.assertEqual(sum(v['segment']==seg for v in ss),3)
        self.assertLess(3*990,5400);self.assertGreater(6*990,5400);self.assertEqual(campaign.LIMITS['cumulative_seconds'],32400)
    def test_six_pair_analysis_schema_and_selection(self):
        rows=[dict(block=b,position=campaign.ORDERS[b-1].index(p)+1,policy=p,**{m:100+int(p=='D')-int(p=='H') for m in analysis.METRICS})for b in range(1,7)for p in 'CDH']
        r=analysis.analyze(rows);self.assertEqual(r['status'],'CDH_ANALYSIS_COMPLETE');self.assertTrue(all(r['criteria'].values()));self.assertEqual(r['comparisons']['H-D']['request_with_policy_control_ms']['wins'],6)
        with self.assertRaises(RuntimeError):analysis.analyze(rows[:-1])
        r=analysis.paired([1,-1,0,0,0,0]);self.assertEqual((r['wins'],r['ties'],r['losses']),(1,4,1));self.assertLess(r['ci95'][0],0);self.assertGreater(r['ci95'][1],0)
    def test_functional_evidence_gate_is_fail_closed(self):
        c={'schedule':campaign.schedule()};state={'successes':{}}
        with self.assertRaisesRegex(RuntimeError,'Functional'):campaign.functional_gate(c,state)
        state['successes']={v['id']:'/unused'for v in c['schedule'][:6]}
        with patch.object(campaign,'revalidate',side_effect=[dict(rows=[dict(content_sha256=str(i%2))])for i in range(6)]):
            with self.assertRaisesRegex(RuntimeError,'cross-policy'):campaign.functional_gate(c,state)
    def test_sudo_expiry_noninteractive_blocks_before_requests(self):
        with tempfile.TemporaryDirectory()as t,patch.object(subprocess,'run',return_value=subprocess.CompletedProcess([],1,'','sudo: a password is required'))as run:
            with self.assertRaisesRegex(RuntimeError,'authorization'):campaign.permissions(Path('/FIXED_ROOT'),Path(t)/'proof.json')
            self.assertEqual(run.call_count,1);self.assertEqual(run.call_args.args[0][:3],['/usr/bin/sudo','-k','-n'])
    def test_d_has_no_h_registration_gate_or_call_probes(self):
        d=d_loader.sources();self.assertNotIn('h_live',d['neutral_lifecycle.c']);self.assertNotIn('h_decode_enter',d['neutral_lifecycle.c']);self.assertIn('h_engine_guard',d['neutral_lifecycle.c']);self.assertIn('ug_load(guard_path)',d['neutral_lifecycle.c']);self.assertIn('analysis_monitor()',d['neutral_lifecycle.c'])

def run(output=None):
    global BUILD
    require=os.getuid()!=0
    assert require
    def audit(event,args):
        if event=='subprocess.Popen'and Path(str(args[0])).name in ['sudo','bpftool','llama-server','loader']:
            if list(args[1])==['bpftool','btf','dump','file',str(scx.BTF),'format','c']:return  # read-only BTF, never load/attach
            raise RuntimeError('FORBIDDEN_PRIVILEGED_OR_LLM_EXECUTION')
    sys.addaudithook(audit)
    with tempfile.TemporaryDirectory(prefix='cdh-native-tests-')as t:
        BUILD=Path(t)
        try:compile_fixtures(BUILD)
        except subprocess.CalledProcessError as e:print(e.stderr,file=sys.stderr);raise
        result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
        report=dict(status='PASS'if result.wasSuccessful()else'FAIL',mock=True,tests=result.testsRun,real_production_c_lifecycle=True,actual_common_http_client=True,actual_h_ack_protocol=True,kernel='DOUBLE_NOT_VERIFIED',sudo='NOT_RUN',attach='NOT_RUN',llm='NOT_RUN')
        if output:
            with Path(output).open('x')as f:json.dump(report,f,indent=2);f.write('\n')
        print(json.dumps(report));return 0 if result.wasSuccessful()else 1

class CampaignFlowTests(unittest.TestCase):
    def test_controller_all_segments_resume_skips_revalidated_visits_and_analysis(self):
        self.controller_flow()
    def controller_flow(self,policies="CDH"):
        # Controller/ledger/segment/analysis are real. Only the completed kernel/LLM worker is a fixture.
        with tempfile.TemporaryDirectory(prefix='cdh-controller-mock-')as t:
            out=Path(t);path=out/'protocol.json';c=dict(path=str(path),worktree=str(runtime.WORKSPACE.parent),head='MOCK_SOURCE',branch='MOCK',stage='/MOCK_STAGE',engine='/MOCK_ENGINE',model='/MOCK_MODEL',host=dict(settings={}),effective=dict(cpus=sorted(os.sched_getaffinity(0))),schedule=campaign.schedule(),limits=campaign.LIMITS)
            h.save(path,c);h.save(out/'protocol.sha256.json',dict(sha256=h.sha(path)));m=dict(install_root=str(out/'root'),h_installation='/MOCK_H_ROOT',h_manifest_sha256='MOCK');(out/'root').mkdir();calls=[]
            class Product:
                mock=True
                def __init__(self,config):self.cfg=h.read(config)
            class Worker:
                def __init__(self,p,actual):self.p=p;self.actual=actual
                def check_cancel(self):pass
                def run(self):
                    self.actual.mkdir();cfg=self.p.cfg;calls.append(cfg['visit_id']);h.save(self.actual/'worker-scope.json',dict(mock=True,kernel='NOT_RUN',llm='NOT_RUN'))
                    report=dict(status='H_ONE_TERMINAL_FUNCTIONAL_PASS',primary_error=None,cleanup_errors=[],mock=True,result=dict(status='CDH_RAW_REVALIDATED',policy=cfg['comparison_policy']));h.save(self.actual/'supervisor-result.json',report);return report
            def audit(actual,cfg):
                p=cfg['comparison_policy'];base={'C':100.,'D':101.,'H':99.,'N':98.}[p]
                return dict(rows=[dict(role=r,content_sha256='MOCK_SAME',**{metric:base for metric in analysis.METRICS})for r in ['warmup-1','warmup-2','measured']])
            def revalidate(actual,contract,v):
                seal=h.read(actual/'complete-seal.json');files=campaign.tree(actual);files.pop('complete-seal.json');self.assertEqual(files,seal['files']);self.assertEqual(seal['visit_id'],v['id']);return audit(actual,h.read(actual/'configuration.json'))
            def readiness(p,*a):Path(p).write_text('{"ready":true}\n')
            with patch.object(campaign,'observe_background_and_reject_conflicts'),patch.object(campaign,'check',return_value=(c,m)),patch.object(campaign,'install_if_needed'),patch.object(campaign,'permissions_in_both_contexts'),patch.object(campaign.h,'safe_boundary'),patch.object(campaign.h,'host',return_value=c['host']),patch.object(campaign.h,'check_host'),patch.object(campaign.session,'readiness',side_effect=readiness),patch.object(backend,'ComparisonProduct',Product),patch.object(backend,'ComparisonSupervisor',Worker),patch.object(backend,'audit_visit',side_effect=audit),patch.object(campaign,'revalidate',side_effect=revalidate):
                first=campaign.run(path,segment='functional-audit');self.assertEqual(first['status'],'CDH_SEGMENT_COMPLETE');self.assertEqual(len(calls),3)
                final=campaign.run(path,resume=True);self.assertEqual(final['status'],policies+'_ANALYSIS_COMPLETE');self.assertEqual(len(calls),24);self.assertEqual(len(set(calls)),24)
                ledger=h.read(out/'ledger.json');self.assertEqual(ledger['segment_invocations'],8);self.assertEqual(len(ledger['successes']),24)
                self.assertEqual(final['historical_samples_included'],0)
    def test_preload_recovery_requires_explicit_approval_and_verified_cleanup(self):
        with tempfile.TemporaryDirectory(prefix='cdh-recovery-fixture-')as t:
            out=Path(t);path=out/'protocol.json';path.write_text('{}');old=out/'attempts/functional-C-audit/token/execution';old.mkdir(parents=True)
            c=dict(path=str(path),head='SAME',effective=dict(cpus=[]),host={});cfg=dict(head='SAME',contract_sha256=h.sha(path));h.save(old.parent/'configuration.json',cfg)
            report=dict(mock=False,cleanup_errors=[],cleanup=dict(sched_ext='disabled'),exit_codes=dict(authentication=1),primary_error=dict(stage='authentication'),owned_pids={});h.save(old/'supervisor-result.json',report)
            state=dict(successes={},attempts={'functional-C-audit':[str(old)]})
            with patch.object(campaign.h,'safe_boundary'),patch.object(campaign.h,'host',return_value={}),patch.object(campaign.h,'check_host'):
                campaign.approve_failed_boundary(c,state,'functional-C-audit');self.assertEqual(state['approved_retries']['functional-C-audit'],str(old))
                report['exit_codes']['loader']=1;(old/'supervisor-result.json').write_text(json.dumps(report))
                with self.assertRaisesRegex(RuntimeError,'loaded/measurement'):campaign.approve_failed_boundary(c,state,'functional-C-audit')


def supervise_fixture(scenario,out):
    sys.path.insert(0,str(build.HERE/'tests'));from one_terminal_support import MockProduct
    p=MockProduct(scenario);p.policy='H';p.extension=Path('/MOCK_FIXED_ROOT');p.token='a'*32
    sup=backend.ComparisonSupervisor(p,out,ready_timeout=.3,request_timeout=.4 if scenario=='request-timeout'else 4,request_grace=1,root_limit=3)
    def fixed_stop(cmd,**kwargs):
        assert cmd[:3]==['/usr/bin/sudo','-k','-n'] and cmd[-2:]==['stop',p.token]
        root=sup.children.get('loader')
        if root and root.poll()is None:root.send_signal(signal.SIGTERM)
        return subprocess.CompletedProcess(cmd,0,'','')
    with patch.object(backend.subprocess,'run',side_effect=fixed_stop):return sup.run()

class SupervisorProcessTests(unittest.TestCase):
    def test_real_supervisor_normal_timeout_loader_auth_failure_and_drain(self):
        for scenario in ['normal','auth-failure','loader-failure','request-timeout','cleanup-failure']:
            with tempfile.TemporaryDirectory(prefix='cdh-supervisor-')as t:
                out=Path(t)/'attempt';r=supervise_fixture(scenario,out)
                self.assertEqual(r['status']=='H_ONE_TERMINAL_FUNCTIONAL_PASS',scenario=='normal')
                if scenario=='auth-failure':self.assertNotIn('loader',r['exit_codes'])
                if scenario=='cleanup-failure':self.assertTrue(r['cleanup_errors']);self.assertIsNotNone(r['product_failure'])
    def test_actual_ctrl_c_cleans_owned_mock_processes(self):
        with tempfile.TemporaryDirectory(prefix='cdh-signal-')as t:
            out=Path(t)/'attempt';code="import sys;sys.path.insert(0,sys.argv[1]);import runtime;from cdh.tests import supervise_fixture;supervise_fixture('ctrl-c',sys.argv[2])"
            p=REAL_POPEN([sys.executable,'-B','-c',code,str(build.HERE.parent),str(out)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                end=time.monotonic()+8
                while not (out/'controller-started.json').exists():self.assertIsNone(p.poll());self.assertLess(time.monotonic(),end);time.sleep(.01)
                p.send_signal(signal.SIGINT);p.wait(timeout=10);r=h.read(out/'supervisor-result.json');self.assertEqual(r['signal'],signal.SIGINT);self.assertNotEqual(r['status'],'H_ONE_TERMINAL_FUNCTIONAL_PASS');self.assertEqual((out/'mock-state').read_text(),'disabled')
            finally:
                if p.poll()is None:p.terminate();p.wait(timeout=5)

class NativeBrokerTests(unittest.TestCase):
    def test_actual_native_parser_rejects_shell_paths_and_bad_identity(self):
        binary=BUILD/'fixed-broker-test'
        for args in [['probe'],['programs'],['links'],['stop','0'*32],['H','a'*32,'123','456'],['D','0'*32,'0','0']]:
            p=subprocess.run([str(binary),'--validate-argv',*args],capture_output=True,text=True);self.assertEqual(p.returncode,0,p.stderr);self.assertIn('NO_EXECUTION',p.stdout)
        for args in [['sh','-c','id'],['/usr/bin/python3'],['H','a'*32,'1','0'],['D','a'*31+'/','123','456'],['H','a'*32,'99999999999999999999999999','456'],['C','b'*32,'0','0'],['probe','extra']]:
            self.assertEqual(subprocess.run([str(binary),'--validate-argv',*args],capture_output=True).returncode,64)
        self.assertNotEqual(subprocess.run([str(binary),'probe'],capture_output=True).returncode,0)
    def test_final_receipt_has_no_self_reference_and_sudoers_is_narrow(self):
        root=Path('/usr/local/libexec/llama-scheduler/cdh-'+'a'*32);rule=assets.rule_text(root,Path('/unused'),os.getuid())
        self.assertIn('^[CDH] [0-9a-f]{32} [0-9]+ [0-9]+$',rule);self.assertNotIn('/usr/bin/python',rule);self.assertNotIn('/bin/sh',rule);self.assertNotIn(' ALL\n',rule)
        source=(HERE/'broker.c').read_text();self.assertIn('FINAL_INPUTS.sha256',source);self.assertIn('h_digest_matches(CDH_ROOT "/broker",a)',source)

class RoutingAndCliTests(unittest.TestCase):
    def test_actual_product_ready_and_fixed_loader_routes(self):
        with tempfile.TemporaryDirectory(prefix='cdh-ready-')as t:
            out=Path(t);(out/'checkpoint').mkdir();state=out/'scx';ext=out/'extension';ext.mkdir();h.save(ext/'manifest.json',dict(files={'d.bpf.o':'d'*64}))
            p=backend.ComparisonProduct.__new__(backend.ComparisonProduct);p.extension=ext;p.manifest=dict(files={'h.bpf.o':'f'*64});p.mock=True
            for policy in 'CDH':
                p.policy=policy;state.write_text('disabled'if policy=='C'else'enabled')
                ids=dict(policy='H'if policy=='H'else'D_PID_DIRECT',object_sha256=('f'if policy=='H'else'd')*64,programs=[dict(id=i+1,btf_id=i+1)for i in range(12 if policy=='H'else 10)])
                log='CDH_LINUX_GUARD_READY\n'if policy=='C'else'TOPOLOGY_DIRECT_OBJECT_IDENTITY: '+json.dumps(ids)+'\nFULL_GUARD_MONITOR_READY\nwaiting for selected child\n'
                (out/'checkpoint/loader.log').write_text(log)
                with patch.object(h.scx,'SCHED_EXT',state),patch.object(backend,'stats_off'):
                    self.assertTrue(p.ready(out));(out/'loader-ready.json').unlink()
                    state.write_text('enabled'if policy=='C'else'disabled')
                    with self.assertRaises(RuntimeError):p.ready(out)
                p.token='a'*32;argv=p.loader_command(out);self.assertEqual(argv[:3],['/usr/bin/sudo','-k','-n']);self.assertEqual(argv[4],policy);self.assertEqual(int(argv[6]),os.getpid())
    def test_segment_default_all_and_check_cannot_install_or_measure(self):
        from cdh.cli import main
        with tempfile.TemporaryDirectory(prefix='cdh-cli-')as t:
            out=Path(t);path=out/'protocol.json';path.write_text('{}');c=dict(model='/MOCK_MODEL');m=dict(h_installation='/MOCK_H',install_root=str(out/'not-installed'))
            with patch.object(campaign,'run',return_value={'status':'MOCK'})as run:
                main(['cdh-campaign','--protocol',str(path)]);self.assertEqual(run.call_args.kwargs['segment'],'all')
            def prepare(a):a.output.mkdir();h.save(a.output/'checkpoint.json',dict(mock=True))
            with patch.object(assets,'disk_budget',return_value=dict(scope='MOCK_DISK')),patch.object(campaign,'check',return_value=(c|dict(stage='/MOCK_STAGE'),m)),patch.object(h,'prepare',side_effect=prepare),patch.object(h,'preflight'),patch.object(campaign,'run')as forbidden,patch.object(campaign,'install_if_needed')as install:
                self.assertEqual(main(['cdh-campaign','--protocol',str(path),'--check']),0);self.assertFalse(forbidden.called);self.assertFalse(install.called)

class EarlyServerCleanupTests(unittest.TestCase):
    def test_real_early_owned_process_cleanup_and_identity_reuse_refusal(self):
        with tempfile.TemporaryDirectory(prefix='cdh-early-cleanup-')as t:
            out=Path(t);root=out/'installation';(root/'engine/bin').mkdir(parents=True);target=root/'engine/bin/llama-server';shutil.copyfile(BUILD/'mock-idle-target',target);target.chmod(0o700)
            (out/'checkpoint').mkdir();cmd=['taskset','-c',str(min(os.sched_getaffinity(0))),str(target)]
            p=REAL_POPEN(cmd,start_new_session=True)
            try:
                end=time.monotonic()+3
                while Path(f'/proc/{p.pid}/exe').resolve()!=target:self.assertLess(time.monotonic(),end);time.sleep(.01)
                product=backend.ComparisonProduct.__new__(backend.ComparisonProduct);product.policy='C';product.session=h;product.c={'installation':str(root)}
                proof=dict(pid=p.pid,starttime=scx.proc_start(p.pid),exe=str(target));h.save(out/'checkpoint/linux-startup-process.json',proof)
                errors=product.orphan_cleanup(out);self.assertTrue(errors);p.wait(timeout=3)
            finally:
                if p.poll()is None:p.terminate();p.wait(timeout=3)
            p=REAL_POPEN(cmd,start_new_session=True)
            try:
                proof=dict(pid=p.pid,starttime=scx.proc_start(p.pid)+1,exe=str(target));(out/'checkpoint/linux-startup-process.json').write_text(json.dumps(proof))
                self.assertEqual(product.orphan_cleanup(out),[]);self.assertIsNone(p.poll())
            finally:
                if p.poll()is None:p.terminate();p.wait(timeout=3)

class RootMonitorFailureTests(unittest.TestCase):
    def test_linux_disabled_does_not_hide_dead_root_guard(self):
        with tempfile.TemporaryDirectory(prefix='cdh-root-watch-failure-')as t:
            out=Path(t);h.save(out/'checkpoint.json',dict(policy='C',installation='/MOCK',effective={},model='/MOCK'));h.save(out/'comparison.json',dict(extension='/MOCK'))
            s=session.ComparisonSession(out);(out/'loader-exit.txt').write_text('70 0\n')
            with self.assertRaisesRegex(RuntimeError,'Guard/Loader'):s.remaining()
            self.assertEqual((out/'loader-exit.txt').read_text(),'70 0\n')

class RepairContractTests(unittest.TestCase):
    def test_background_apps_advisory_conflict_still_blocked_no_sensitive_arguments(self):
        with tempfile.TemporaryDirectory()as t:
            out=Path(t);proc=out/'proc';proc.mkdir();item=proc/'999999';item.mkdir();(item/'comm').write_text('firefox\n');(item/'cmdline').write_bytes(b'firefox\0--private-secret\0')
            obs=campaign.process_observation(proc);self.assertTrue(obs['apps']);self.assertFalse(obs['conflicting_campaigns']);self.assertNotIn('private-secret',json.dumps(obs))
            with patch.object(campaign,'process_observation',return_value=obs):campaign.observe_background_and_reject_conflicts(out)
            (item/'comm').write_text('python3\n');(item/'cmdline').write_bytes(b'python3\0controller.py\0--execute\0')
            obs=campaign.process_observation(proc)
            with patch.object(campaign,'process_observation',return_value=obs),self.assertRaisesRegex(RuntimeError,'Another campaign'):campaign.observe_background_and_reject_conflicts(out)
    def test_replacement_preserves_raw_and_charges_previous_budget(self):
        with tempfile.TemporaryDirectory()as t:
            out=Path(t);p=out/'protocol.json';stage=out/'stage';stage.mkdir()
            old=dict(schedule=campaign.schedule(),limits=campaign.LIMITS,workload={'same':True},measurement_boundaries={'same':True},host={'settings':{'AC':1}},effective={'cpus':[0]},model='SAME',stage=str(stage))
            h.save(p,old);h.save(out/'protocol.sha256.json',dict(sha256=h.sha(p)));h.save(stage/'manifest.json',dict(h_manifest_sha256='SAME',policy_sources={'D':'D','H':'H'}));h.save(out/'ledger.json',dict(active_segment=None,successes={},attempts={'functional-D-audit':['PRESERVED']},used_seconds=189,segment_invocations=1))
            before=campaign.tree(out)
            with patch.object(h,'safe_boundary'):
                result=campaign.replacement_contract(p,old,h.read(stage/'manifest.json'))
            self.assertEqual(result['budget'],dict(attempts=1,used_seconds=189,segment_invocations=1));self.assertEqual(result['completed_visits_reused'],0);self.assertEqual(before,campaign.tree(out))
            changed=old|dict(workload={'same':False})
            with self.assertRaisesRegex(RuntimeError,'design'):campaign.replacement_contract(p,changed,h.read(stage/'manifest.json'))

    def test_policy_specific_report_and_full_failure_summary(self):
        with tempfile.TemporaryDirectory()as t:
            out=Path(t)
            for p in 'CDH':
                v=dict(id='test-'+p,policy=p);r=dict(status='H_ONE_TERMINAL_FUNCTIONAL_PASS',primary_error=None,cleanup_errors=[],product_failure=None,result=dict(status='CDH_RAW_REVALIDATED',policy=p))
                campaign.validate_visit_report(r,v,out)
                r['result']['policy']='WRONG'
                with self.assertRaisesRegex(RuntimeError,'policy='+p):campaign.validate_visit_report(r,v,out)
                (out/'campaign-failure-summary.json').unlink()
            r=dict(status='H_ONE_TERMINAL_FAILED',primary_error=dict(stage='WAIT_READY',message='Loader exited before readiness: 1'),product_failure=None,cleanup_errors=[dict(stage='CLEANUP_AUDIT',message='root exit1')],exit_codes=dict(loader=1,tee=0))
            with self.assertRaisesRegex(RuntimeError,'WAIT_READY'):campaign.validate_visit_report(r,dict(id='functional-D-audit',policy='D'),out)
            s=h.read(out/'campaign-failure-summary.json');self.assertEqual(s['primary_error'],r['primary_error']);self.assertEqual(s['cleanup_errors'],r['cleanup_errors']);self.assertEqual(s['exit_codes']['loader'],1)

from .connected_flow import ConnectedCampaignTests
