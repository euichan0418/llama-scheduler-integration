"""Actual shared C state and native IPC, with only kernel delivery and LLM doubled."""
import ctypes as C,json,os,random,signal,subprocess,sys,tempfile,time,unittest,mmap,re,shutil,contextlib,concurrent.futures
from pathlib import Path
from unittest.mock import patch
import runtime,scx
from hybrid import build
from cdh import tests as old,backend,campaign,session
from . import runner
from . import assets,client,product
BUILD=None
NATIVE_INCLUDE=None
class CoreTests(unittest.TestCase):
    def setUp(self):
        self.api=C.CDLL(str(BUILD/'api.so'))
        for name,n in [('api_command',5),('api_probe',7),('api_schedule',6)]:
            f=getattr(self.api,name);f.argtypes=[C.POINTER(client.State)]+[C.c_ulong]*n;f.restype=C.c_int
        # Actual signatures count remaining arguments, including event/time/identity.
        self.api.api_command.argtypes=[C.POINTER(client.State)]+[C.c_ulong]*4
        self.api.api_probe.argtypes=[C.POINTER(client.State)]+[C.c_ulong]*6
        self.api.api_schedule.argtypes=[C.POINTER(client.State)]+[C.c_ulong]*5
        self.s=client.State(abi=1,target=100,caller=100)
    def cmd(self,op,g=1,measured=0,now=1):return self.api.api_command(C.byref(self.s),op,g,measured,now)
    def probe(self,event,value=0,now=10,tid=100,cookie=900,context=4096):return self.api.api_probe(C.byref(self.s),event,value,now,tid,cookie,context)
    def sched(self,event,value=0,now=20,tid=100,cookie=900):return self.api.api_schedule(C.byref(self.s),event,value,now,tid,cookie)
    def enter(self):
        self.assertEqual(self.cmd(1),0);self.assertEqual(self.probe(4,1,2),0);self.assertEqual(self.probe(5,0,10),0)
    def test_legal_trace_oracle_and_cross_cpu_delivery(self):
        rng=random.Random(4471)
        for case in range(2000):
            self.s=client.State(abi=1,target=100,caller=100);self.enter();now=10;expected=[0]*6
            for _ in range(rng.randrange(1,12)):
                run=rng.randrange(1,40);now+=run;expected[1]+=run;kind=rng.choice([0,1,2]);self.assertEqual(self.sched(8,kind,now),0)
                if kind==0:
                    asleep=rng.randrange(1,40);now+=asleep;expected[5]+=asleep;self.assertEqual(self.sched(9,0,now),0)
                    wait=rng.randrange(2,40);self.assertEqual(self.sched(9,0,now+1),0);now+=wait;expected[2]+=wait
                else:
                    wait=rng.randrange(1,40);now+=wait;expected[3 if kind==1 else 4]+=wait
                self.assertEqual(self.sched(7,0,now),0)
            now+=3;expected[1]+=3;self.assertEqual(self.probe(6,0,now),0)
            c=self.s.calls[0];self.assertEqual(list(c.ns),expected);self.assertEqual(sum(c.ns),c.end-c.begin);self.assertEqual((c.left_clipped,c.right_clipped),(1,1))
    def test_continuous_prefill_decode_request_generation_and_stop(self):
        now=10
        for gen in range(1,4):
            self.assertEqual(self.cmd(1,gen,int(gen==3),now),0);self.assertEqual(self.probe(4,1,now+1),0)
            for _ in range(2):
                self.assertEqual(self.probe(5,0,now+2),0);self.assertEqual(self.probe(6,0,now+3),0);now+=10
            self.assertEqual(self.probe(4,2,now+1),0)
            for _ in range(127):self.assertEqual(self.probe(5,0,now+2),0);self.assertEqual(self.probe(6,0,now+3),0);now+=10
            self.assertEqual(self.cmd(2,gen,0,now+1),0)
            now+=2
        self.assertEqual(self.cmd(3,3,0,now+2),0);self.assertEqual(self.s.call_count,6);self.assertEqual((self.s.prefill_returns,self.s.decode_returns),(6,381))
    def test_invalid_identity_cookie_reuse_phase_order_and_nested(self):
        cases=[lambda:self.probe(4,0),lambda:self.probe(4,3),lambda:self.probe(5),lambda:self.probe(4,1,tid=101)]
        for f in cases:
            self.s=client.State(abi=1,target=100,caller=100);self.assertEqual(self.cmd(1),0);self.assertLess(f(),0);self.assertTrue(self.s.first_error)
        self.s=client.State(abi=1,target=100,caller=100);self.enter();self.assertLess(self.probe(5),0);self.assertEqual(self.s.first_error,7)
        self.s=client.State(abi=1,target=100,caller=100);self.enter();self.assertLess(self.sched(8,cookie=901),0);self.assertEqual(self.s.first_error,3)
    def test_state_time_contradiction_and_first_error_not_overwritten(self):
        self.enter();self.assertLess(self.sched(7),0);first=self.s.first_error;self.cmd(10);self.assertEqual(self.s.first_error,first);self.assertEqual(self.s.fault.committed,1)
        self.s=client.State(abi=1,target=100,caller=100);self.enter();self.assertLess(self.sched(8,now=9),0);self.assertEqual(self.s.first_error,8)
    def test_wake_of_observed_running_task_is_ambiguous_not_fake_wait(self):
        self.enter();self.assertLess(self.sched(9,now=20),0);self.assertEqual(self.s.first_error,14)
        self.assertEqual(list(self.s.calls[0].ns),[0]*6)
    def test_unknown_and_censored_are_not_complete_measurements(self):
        self.enter();self.s.kind=0;self.assertEqual(self.sched(7,now=20),0);self.assertEqual(self.probe(6,now=30),0)
        self.assertEqual(self.s.calls[0].ns[0],10);self.assertEqual(self.s.calls[0].initial_unknown,1)
        self.s=client.State(abi=1,target=100,caller=100);self.enter();self.assertLess(self.cmd(2),0);self.assertEqual(self.s.calls[0].end,0)
    def test_busy_fault_state_is_not_a_racy_snapshot(self):
        self.enter();self.s.lock=1;self.assertLess(self.sched(8),0);self.assertEqual(self.s.first_error,1);self.assertEqual(self.s.fault.state_valid,0)
    def test_concurrent_first_fault_commit_and_cross_cpu_event_delivery(self):
        self.enter();self.s.lock=1
        with concurrent.futures.ThreadPoolExecutor(max_workers=8)as pool:
            values=list(pool.map(lambda _:self.sched(8),range(32)))
        self.assertTrue(all(v<0 for v in values));self.assertEqual(self.s.errors,32);self.assertEqual(self.s.first_error,1);self.assertEqual(self.s.fault.committed,1);self.assertEqual(self.s.fault.state_valid,0)
        cpus=sorted(os.sched_getaffinity(0))
        if len(cpus)<2:self.skipTest('Two allowed CPUs needed for delivery test')
        self.s=client.State(abi=1,target=100,caller=100);self.enter()
        def delivery(cpu,event,value,now):
            before=os.sched_getaffinity(0)
            try:os.sched_setaffinity(0,{cpu});return self.sched(event,value,now)
            finally:os.sched_setaffinity(0,before)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2)as pool:
            self.assertEqual(pool.submit(delivery,cpus[0],8,0,20).result(),0)
            self.assertEqual(pool.submit(delivery,cpus[-1],9,0,30).result(),0)
            self.assertEqual(pool.submit(delivery,cpus[1],7,0,40).result(),0)
        self.assertEqual(self.probe(6,now=50),0);self.assertEqual(list(self.s.calls[0].ns),[0,20,10,0,0,10])
    def test_invisible_matched_switch_loss_not_claimed_detectable(self):
        # Losing an entire legal OUT/IN pair can leave a consistent RUN trace.
        # This counterexample prevents claiming global event completeness.
        self.enter();self.assertEqual(self.probe(6,now=40),0);self.assertEqual(self.s.calls[0].ns[1],30)

def compile_tests(out,native_header):
    old.BUILD=out;old.compile_fixtures(out)
    inc=Path(native_header)
    require_header=inc/'fixed.h'
    if not require_header.exists():raise RuntimeError('Use the caller native build header for this local verification')
    cc=['cc','-std=gnu11','-O2','-g','-Wall','-Wextra','-Werror','-Wno-unused-function','-Wno-misleading-indentation','-I'+str(inc),'-I'+str(assets.HERE),'-I'+str(build.NATIVE)]
    def run(args):
        r=subprocess.run(cc+args,capture_output=True,text=True)
        if r.returncode:raise RuntimeError(r.stderr)
    run(['-DCPS_TEST',str(assets.HERE/'collector.c'),'-lbpf','-o',str(out/'collector-test')])
    run(['-shared','-fPIC',str(assets.HERE/'test_api.c'),'-o',str(out/'api.so')])
    deps=runtime.SOURCE/'examples/gguf-hash/deps/sha256'
    run(['-I'+str(deps),'-I'+str(deps.parent),str(assets.HERE/'broker.c'),str(deps/'sha256.c'),'-o',str(out/'caller-broker-test')])
    # Same H marker/entry/return C functions deliver both H and observer events.
    callback=(build.HERE/'tests/callback_kernel_double.c').read_text()
    callback=callback.replace('static struct h_state *state;','#include '+json.dumps(str(assets.HERE/'test_api.c'))+'\nstatic struct h_state *state;')
    callback=callback.replace('return h_marker(state,actor(),phase);','observer_event(CE_MARKER,phase,0);return state?h_marker(state,actor(),phase):0;')
    callback=callback.replace('int e=h_enter(state,actor(),context);if(e)return e;return h_return(state,actor(),0);','observer_event(CE_ENTER,0,context);int e=state?h_enter(state,actor(),context):0;if(!e&&state)e=h_return(state,actor(),0);observer_event(CE_RETURN,e,0);return e;')
    (out/'observer-callback.c').write_text(callback);run(['-shared','-fPIC',str(out/'observer-callback.c'),'-o',str(out/'callback-double.so')])
    source=(out/'server.c').read_text().replace("if(getenv(\"CDH_POLICY\")[0]=='H'){","if(1){")
    (out/'server.c').write_text(source);run([str(out/'server.c'),'-L'+str(out),'-l:callback-double.so','-Wl,-rpath,'+str(out),'-o',str(out/'startup-server')])

class Connections(unittest.TestCase):
    def test_actual_C_H_OFF_ON_dispatch_http_ack_cleanup(self):
        for policy in 'CH':
            for mode in ['OFF','ON']:
                fixture=old.ConnectionTests();fixture.setUp();out=fixture.out/policy
                env=dict(os.environ,CPS_TEST_MAP=str(out/'caller-shared-map'))
                class TestSession(product.DiagnosticSession):
                    def start(self):
                        d=read=old.h.read(self.out/'comparison.json');d['caller_state']=dict(mode=mode,installation=str(fixture.out));old.h.save(self.out/'comparison.json',d);super().start()
                    def start_observer(self):
                        command=[str(BUILD/'collector-test'),str(self.pid),str(scx.proc_start(self.pid)),str(os.getpid()),str(scx.proc_start(os.getpid()))]
                        return client.Observer(command,self.out,dict(pid=self.pid),self.deadline,popen=lambda cmd,**kw:old.REAL_POPEN(cmd,**kw,env=env),expected_mock=True)
                def fake_inventory(root,path,name):old.h.save(path/name,dict(mock=True,status='NO_UNRELATED_KERNEL_PROGRAMS'))
                try:
                    with patch.dict(os.environ,env,clear=True),product.bindings(),patch.object(old.session,'ComparisonSession',TestSession),patch.object(assets,'verify',return_value={}),patch.object(product,'inventory',side_effect=fake_inventory),patch.object(old,'Client',product.PolicyClient):
                        actual=fixture.one(policy)
                    summary=old.h.read(actual/'summary.json');self.assertEqual(summary['status'],'CDH_SESSION_PASS')
                    if mode=='ON':
                        complete=old.h.read(actual/'caller-complete.json');self.assertTrue(complete['mock']);self.assertEqual(complete['state']['call_count'],6);self.assertEqual(complete['state']['decode_returns'],381)
                        self.assertTrue(all(c['accounting_complete']for c in complete['state']['calls']));self.assertTrue(all(c['times_ns']['sleep_block']>0 and c['times_ns']['wake_wait']>0 for c in complete['state']['calls']))
                    else:self.assertFalse(list(actual.glob('caller-frame-*.json')))
                    self.assertEqual(fixture.scx.read_text().strip(),'disabled')
                finally:
                    if os.environ.get('CPS_TEST_EVIDENCE'):shutil.copytree(fixture.out,Path(os.environ['CPS_TEST_EVIDENCE'])/('session-'+policy+'-'+mode))
                    fixture.tearDown()

class NativeFailures(unittest.TestCase):
    def test_missing_ack_server_exit_signal_and_export_failure_are_invalid(self):
        for fault in ['missing-ack','target-exit','sigint','deadline','export-fail']:
            with tempfile.TemporaryDirectory()as t:
                out=Path(t);target=old.REAL_POPEN(['/usr/bin/sleep','20'])
                env=dict(os.environ,CPS_TEST_MAP=str(out/'shared'),CPS_TEST_FAULT=fault)
                if fault=='deadline':env['CPS_TEST_DEADLINE_MS']='100'
                cmd=[str(BUILD/'collector-test'),str(target.pid),str(scx.proc_start(target.pid)),str(os.getpid()),str(scx.proc_start(os.getpid()))]
                o=client.Observer(cmd,out,dict(pid=target.pid),time.monotonic()+10,popen=lambda a,**kw:old.REAL_POPEN(a,**kw,env=env),expected_mock=True)
                try:
                    if fault=='missing-ack':
                        with self.assertRaises(TimeoutError):o.begin('warmup-1')
                    elif fault in ['target-exit','sigint','deadline']:
                        if fault=='target-exit':target.terminate();target.wait()
                        elif fault=='sigint':os.kill(o.process.pid,signal.SIGINT)
                        frame=o.receive();self.assertEqual(frame['action'],'ABORT');self.assertNotEqual(frame['status'],0)
                        with self.assertRaises(ValueError):client.validate(frame,True)
                    else:
                        fd=os.open(out/'shared',os.O_RDWR);mapping=mmap.mmap(fd,C.sizeof(client.State));os.close(fd);s=client.State.from_buffer(mapping)
                        api=C.CDLL(str(BUILD/'api.so'));api.api_probe.argtypes=[C.POINTER(client.State)]+[C.c_ulong]*6
                        now=time.monotonic_ns()
                        for gen,role in enumerate(['warmup-1','warmup-2','measured'],1):
                            o.begin(role)
                            def p(event,value=0):
                                nonlocal now
                                now=time.monotonic_ns();self.assertEqual(api.api_probe(C.byref(s),event,value,now,target.pid,900,4096),0)
                            p(4,1)
                            for _ in range(2):p(5);p(6)
                            p(4,2)
                            for _ in range(127):p(5);p(6)
                            o.end()
                        del s;mapping.close()
                    o.failed=fault!='export-fail'
                    with self.assertRaises(RuntimeError):o.close()
                    self.assertIsNotNone(o.process.poll());self.assertEqual(old.h.read(out/'caller-cleanup.json')['status'],'FAIL')
                    self.assertFalse((out/'caller-complete.json').exists())
                finally:
                    if o.process.poll()is None:o.process.stdin.close();o.process.wait(timeout=5)
                    if target.poll()is None:target.terminate();target.wait()
                    if os.environ.get('CPS_TEST_EVIDENCE'):shutil.copytree(out,Path(os.environ['CPS_TEST_EVIDENCE'])/('failure-'+fault))

class AnalysisTests(unittest.TestCase):
    def test_complete_four_pairs_interaction_and_unapproved_gate_hold(self):
        from . import analysis
        rows=[]
        for b,order in enumerate(analysis.ORDERS,1):
            for position,c in enumerate(order,1):
                row=dict(block=b,position=position,condition=c,**{m:100. for m in analysis.METRICS})
                if c.endswith('ON'):row['caller']={m:100 for m in ['runnable_wait_ns','nonexecution_ns','sleep_block_ns','scheduled_residence_ns','wake_wait_ns','preempt_wait_ns','requeue_wait_ns']}
                rows.append(row)
        self.assertIn('HOLD',analysis.analyze(rows)['overhead_gate'])
        self.assertEqual(analysis.analyze(rows,True)['overhead_gate'],'TIME_ONLY_GATE_MET_IN_THIS_SAMPLE')
        with self.assertRaises(RuntimeError):analysis.analyze(rows[:-1],True)
        for r in rows:
            if r['condition']=='H_ON':r['prefill_ms']+=100
        self.assertIn('HOLD',analysis.analyze(rows,True)['overhead_gate'])

class StaticContracts(unittest.TestCase):
    def test_real_broker_argument_parser_rejects_generic_paths_policies_and_arguments(self):
        for args,code in [(['probe'],0),(['programs'],0),(['links'],0),(['observe','H','2','3','4','5'],0),(['observe','C','2','3','4','5'],0),(['observe','N','2','3','4','5'],64),(['observe','H','/tmp/object','3','4','5'],64),(['observe','H','2','3','4','5','EXTRA'],64),(['/bin/sh'],64),(['observe','H','0','0','0','0'],64)]:
            r=subprocess.run([str(BUILD/'caller-broker-test'),'--validate-argv',*args],capture_output=True,text=True)
            self.assertEqual(r.returncode,code)
    def test_generated_ABI_programs_and_final_receipt(self):
        m=old.h.read(NATIVE_INCLUDE.parent/'manifest.json');self.assertEqual(set(m['abi']['programs']),assets.PROGRAMS);self.assertEqual(len(m['abi']['programs']),6)
        self.assertEqual((m['abi']['state_size'],m['abi']['calls_offset'],m['abi']['call_size']),(C.sizeof(client.State),client.State.calls.offset,C.sizeof(client.Call)))
        self.assertEqual((NATIVE_INCLUDE.parent/'FINAL_INPUTS.sha256').read_text(),''.join(m['files'][n]+'\n'for n in ['broker','collector','collector.bpf.o','sudoers']))
        self.assertNotIn('manifest.json',m['files']);self.assertIn(m['files']['collector'].encode(),(NATIVE_INCLUDE.parent/'broker').read_bytes())
        self.assertNotIn('/usr/bin/python',(NATIVE_INCLUDE.parent/'sudoers').read_text());self.assertNotIn('/bin/sh',(NATIVE_INCLUDE.parent/'sudoers').read_text())
    def test_single_never_escalates_comparison_and_proposed_order_balanced(self):
        self.assertEqual(len(runner.schedule(False)),1);self.assertEqual(runner.schedule(False)[0]['condition'],'H_ON')
        plan=runner.schedule(True);self.assertEqual(sum(v['stage']=='FUNCTIONAL'for v in plan),8);self.assertEqual(sum(v['stage']=='PERFORMANCE'for v in plan),16)
        self.assertTrue(all(sum(v['condition']==c and v['position']==p and v['stage']=='PERFORMANCE'for v in plan)==1 for c in ['C_OFF','C_ON','H_OFF','H_ON']for p in range(1,5)))

class SupervisorFlow(unittest.TestCase):
    def test_real_runner_supervisor_cli_H_collector_native_HTTP_and_cleanup(self):
        fixture=old.ConnectionTests();fixture.setUp();base=fixture.out;active={};test=self;real_audit=product.audit
        from cdh.connected_flow import ForkController
        class Child(ForkController):
            def __init__(self,cmd,kw):
                self.returncode=None;sys.stdout.flush();sys.stderr.flush();self.pid=os.fork()
                if self.pid==0:
                    try:
                        if kw.get('start_new_session'):os.setsid()
                        if kw.get('stdout')is not None:os.dup2(kw['stdout'].fileno(),1);os.dup2(1,2)
                        from caller_state.cli import main as cli
                        rc=cli(cmd[cmd.index('cps-session-run'):])
                    except BaseException:
                        import traceback;traceback.print_exc();rc=1
                    sys.stdout.flush();sys.stderr.flush();os._exit(rc)
        class P(product.Product):
            mock=True
            def __init__(self,c):super().__init__(c,require_terminal=False)
            def validate(self,out):
                self.manifest=dict(files={'h.bpf.o':'MOCK_KERNEL_NOT_LOADED'});self.pending_update=False
                cp=out/'checkpoint';cp.mkdir();shutil.copyfile(base/'guard.bin',cp/'guard.bin')
                old.h.save(cp/'checkpoint.json',dict(policy='H',installation=str(base),effective=fixture.e,model='/MOCK_NO_LLM',socket='@cdh-flow-'+self.token,host={}))
                old.h.save(cp/'comparison.json',dict(extension=str(base),token=self.token,policy='H',caller_state=self.c['caller_state'],caller_configuration=self.c['configuration_path'],caller_configuration_sha256=old.h.sha(Path(self.c['configuration_path']))))
            def check_prepared(self,out):test.assertTrue((out/'checkpoint/checkpoint.json').exists())
            def prepare_command(self,*a):return ['/usr/bin/true']
            def preflight_command(self,*a):return ['/usr/bin/true']
            def authentication_command(self,*a):return ['/usr/bin/true']
            def loader_command(self,out):
                cp=out/'checkpoint';cmd=[str(BUILD/'lifecycle-H'),'--phase-uid',str(os.getuid()),'--phase-register-socket','@cdh-flow-'+self.token,'--server-exe',str(fixture.bin/'llama-server'),'--marker-elf',str(BUILD/'callback-double.so'),'--guard-domain',str(base/'guard.bin')]
                return ['/usr/bin/env','H_TEST_SCX='+str(fixture.scx),'H_TEST_MAP='+str(cp/'map'),*cmd]
            def observe_owned(self,*a):pass # only root/kernel PID authority seam
            def orphan_cleanup(self,*a):return []
            def cleanup_audit(self,out,*a):
                test.assertEqual(fixture.scx.read_text(),'disabled');test.assertEqual((out/'checkpoint/loader-exit.txt').read_text().split(),['0','0']);test.assertEqual(old.h.read(out/'checkpoint/cleanup.json')['status'],'PASS');return dict(sched_ext='disabled',mock=True)
        class S(backend.ComparisonSupervisor):
            def __init__(self,p,out):super().__init__(p,out,ready_timeout=3,request_timeout=8,root_limit=10);active['s']=self
            def collect(self):
                if all(n in self.children and self.children[n].poll()is not None for n in ['loader','tee']):
                    cp=self.out/'checkpoint';log=(cp/'loader.log').read_text()
                    if not(cp/'scheduler-stats.json').exists()and'H_TERMINAL_STATE: 'in log:
                        term=json.loads(re.findall(r'^H_TERMINAL_STATE: (.+)$',log,re.M)[0]);old.h.save(cp/'scheduler-stats.json',dict(hybrid_control=term,hybrid_links_errors=0,hybrid_links_attached=2,hybrid_links_closed=2,events_export_error=0,cpus=[dict(mask_violations=0,tracking_failures=0,events_dropped=0)],live_monitor=dict(status='PASS',failures=0),hybrid_choices=[dict(prefill_x_attempts=1,prefill_x_successes=1,decode_x_attempts=0,inactive_x_attempts=0)]))
                super().collect()
        class DS(product.DiagnosticSession):
            def validate(self):pass # immutable root authority doubled
            def verify_libraries(self):return dict(scope='MOCK_LLM_LIBRARY_NOT_FROZEN')
            def monitor(self):self.halt.wait()
            def start_observer(self):
                env=dict(os.environ,CPS_TEST_MAP=str(self.out/'caller-shared-map'))
                cmd=[str(BUILD/'collector-test'),str(self.pid),str(scx.proc_start(self.pid)),str(os.getpid()),str(scx.proc_start(os.getpid()))]
                return client.Observer(cmd,self.out,dict(pid=self.pid),self.deadline,popen=lambda a,**kw:old.REAL_POPEN(a,**kw,env=env),expected_mock=True)
        class HC(product.PolicyClient):
            def __init__(self,*a,**kw):super().__init__(*a,**kw,expected_peer_uid=os.getuid())
        def popen(cmd,**kw):
            if 'cps-session-run'in cmd:return Child(cmd,kw)
            if cmd[0]=='taskset':
                cp=active['s'].out/'checkpoint';cmd=['taskset','-c',','.join(map(str,fixture.e['cpus'])),str(BUILD/'child-double'),'--phase-register-socket',old.h.read(cp/'checkpoint.json')['socket'],'--',str(fixture.bin/'llama-server'),'--port',cmd[cmd.index('--port')+1]]
                kw['env']=kw['env']|dict(H_TEST_SCX=str(fixture.scx),H_TEST_MAP=str(cp/'map'),CDH_POLICY='H',H_TEST_FAULT='none',H_TEST_CONTROLLER=str(os.getpid()),CPS_TEST_MAP=str(cp/'caller-shared-map'))
            return old.REAL_POPEN(cmd,**kw)
        def base_audit(out,cfg):
            summary=old.h.read(out/'checkpoint/summary.json');test.assertEqual(summary['status'],'CDH_SESSION_PASS');rows=[]
            for row,role in zip(summary['rows'],['warmup-1','warmup-2','measured'],strict=True):
                response=row['response'];test.assertEqual((response['tokens_evaluated'],response['tokens_predicted'],response['timings']['cache_n']),(920,128,0));rows.append(dict(role=role,http_ms=row['http_ms'],request_with_policy_control_ms=row['request_with_policy_control_ms'],prefill_ms=1,decode_ms=1,prefill_tps=920000,decode_tps=128000))
            return dict(status='CDH_RAW_REVALIDATED',policy='H',rows=rows)
        def verify(cp,p,m,t):old.h.validate_terminal(old.h.read(cp/'scheduler-stats.json'),t);return dict(mock=True)
        def boundary(path,*a):Path(path).write_text('{"ready":true}\n')
        try:
            old.h.save(base/'manifest.json',dict(install_root=str(base)))
            m=dict(h_installation=str(base),h_receipt='MOCK',engine=str(base),model='/MOCK_NO_LLM',host={'settings':{}},effective=fixture.e,comparison_installation=str(base),install_root=str(base))
            proto=dict(head='MOCK',branch='MOCK',sha256='a'*64);v=dict(id='single-H-ON',condition='H_ON',block=0,position=1,stage='SINGLE')
            with contextlib.ExitStack()as stack:
                changes=[(runner,'conflicts',lambda *a:None),(runner,'auth',lambda *a:None),(old.h,'safe_boundary',lambda: test.assertEqual(fixture.scx.read_text(),'disabled')),(old.h,'host',lambda *a:m['host']),(old.h,'check_host',lambda *a:None),(session,'readiness',boundary),(product,'Product',P),(backend,'ComparisonSupervisor',S),(product,'DiagnosticSession',DS),(product,'PolicyClient',HC),(assets,'verify',lambda *a:{}),(product,'inventory',lambda root,out,name:old.h.save(out/name,dict(mock=True))),(product,'BASE_AUDIT',base_audit),(product,'audit',lambda out,cfg:real_audit(out,cfg,allow_mock=True)),(subprocess,'Popen',popen),(subprocess,'run',lambda cmd,**kw:subprocess.CompletedProcess(cmd,0,'','')),(session,'workers',lambda pid,e:[dict(affinity=sorted(os.sched_getaffinity(pid)),policy=7)]),(runtime,'verify_effective',lambda *a:{}),(session,'verify_loader',verify),(backend,'stats_off',lambda *a:None),(scx,'SCHED_EXT',fixture.scx)]
                for obj,name,value in changes:stack.enter_context(patch.object(obj,name,value))
                actual=runner.run_visit(base,proto,m,v)
                report=old.h.read(actual/'supervisor-result.json');self.assertEqual(report['status'],'H_ONE_TERMINAL_FUNCTIONAL_PASS');self.assertTrue(report['mock']);self.assertFalse(report['cleanup_errors']);self.assertEqual(report['result']['caller_state']['status'],'QUALITY_VALID')
                self.assertEqual(old.h.read(actual/'checkpoint/caller-complete.json')['state']['call_count'],6)
                with self.assertRaisesRegex(RuntimeError,'actual diagnostic'):runner.completed(actual,proto,v)
        finally:
            if os.environ.get('CPS_TEST_EVIDENCE'):shutil.copytree(base,Path(os.environ['CPS_TEST_EVIDENCE'])/'supervisor-flow')
            for child in active.get('s',type('X',(),{'children':{}})()).children.values():
                if child.poll()is None:child.send_signal(signal.SIGTERM);child.wait(timeout=5)
            fixture.tearDown()

class RunnerBoundaries(unittest.TestCase):
    def test_failed_attempt_stops_and_completed_resume_does_not_write_or_install(self):
        # Control-flow test complements the actual native/product flow above.
        # No kernel, root installer, HTTP request, or performance measurement.
        with tempfile.TemporaryDirectory()as t,contextlib.ExitStack()as stack:
            out=Path(t)/'single';out.mkdir();stage=Path(t)/'stage';stage.mkdir()
            manifest='a'*64;head=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
            p=dict(head=head,manifest=manifest,comparison=False,schedule=runner.schedule(False))
            old.h.save(out/'protocol.json',p);old.h.save(out/'protocol.sha256.json',dict(sha256=old.h.sha(out/'protocol.json')))
            old.h.save(out/'ledger.json',dict(successes={},attempts={'single-H-ON':True},used_seconds=0,segments=1,active=False))
            stack.enter_context(patch.object(runner,'check',return_value={}))
            install=stack.enter_context(patch.object(runner,'install',side_effect=AssertionError('Unexpected installer/retry')))
            with self.assertRaisesRegex(RuntimeError,'RESUME_BLOCKED'):runner.execute(stage,out,manifest,resume=True)
            actual=out/'attempts/single-H-ON/execution';actual.mkdir(parents=True)
            old.h.save(out/'ledger.json',dict(successes={'single-H-ON':str(actual)},attempts={'single-H-ON':True},used_seconds=3,segments=1,active=False))
            old.h.save(out/'single-review.json',dict(status='CALLER_SINGLE_DIAGNOSTIC_PASS',manifest=manifest,execution=str(actual),comparison_sample=False))
            completed=stack.enter_context(patch.object(runner,'completed',return_value={}))
            before=runner.tree(out);self.assertEqual(runner.execute(stage,out,manifest,resume=True),0)
            self.assertEqual(runner.tree(out),before);completed.assert_called_once();install.assert_not_called()

def main(output,native_header):
    global BUILD,NATIVE_INCLUDE
    NATIVE_INCLUDE=native_header
    if output.exists():raise RuntimeError('Preserve existing test report')
    def audit_subprocess(event,data):
        if event!='subprocess.Popen':return
        name=Path(str(data[0])).name;args=list(data[1])
        if name=='sudo':raise RuntimeError('TEST_FORBIDS_ACTUAL_SUDO')
        if name=='bpftool'and not(args[1:4]==['btf','dump','file']):raise RuntimeError('TEST_FORBIDS_BPF_LOAD_ATTACH')
    sys.addaudithook(audit_subprocess)
    # native_header is an explicit build input, never a research runtime dependency.
    require_output=output.with_suffix('');require_output.mkdir(parents=True,exist_ok=False);os.environ['CPS_TEST_EVIDENCE']=str(require_output)
    with tempfile.TemporaryDirectory(prefix='caller-state-tests-')as t:
        BUILD=Path(t);compile_tests(BUILD,native_header)
        from . import admin_tests
        admin_tests.STAGE=NATIVE_INCLUDE.parent
        r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c)for c in [CoreTests,Connections,NativeFailures,AnalysisTests,StaticContracts,SupervisorFlow,RunnerBoundaries,admin_tests.AdministratorTests]))
        old.h.save(output,dict(status='PASS'if r.wasSuccessful()else'FAIL',tests=r.testsRun,kernel='DELIVERY_DOUBLE_NOT_VERIFIED',actual_C_core=True,actual_native_IPC=True,actual_product_session=True,sudo='NOT_RUN',attach='NOT_RUN',inference='NOT_RUN'))
        return 0 if r.wasSuccessful()else 1
