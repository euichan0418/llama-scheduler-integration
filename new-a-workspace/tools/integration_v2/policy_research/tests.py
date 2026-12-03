"""Nonprivileged real callback and connected production-path verification."""
import argparse,contextlib,ctypes as C,importlib.util,json,os,random,re,shutil,signal,subprocess,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from intel_experiment import read,save,sha,require
import runtime,scx
from hybrid import build,session as h
from cdh import tests as original,session,campaign,backend
from . import policies,plan,analysis,product,native,admin,assets,runner
BUILD=EVIDENCE=STAGE=None
REAL_RUN=subprocess.run
REAL_POPEN=subprocess.Popen

class Policies(unittest.TestCase):
    def test_actual_callbacks_queue_slice_weight_and_sleep_credit(self):
        for p in 'HFR':
            out=BUILD/('callbacks-'+p);out.mkdir()
            src=policies.generate(p);body=src[src.index('void BPF_STRUCT_OPS(llama_enqueue'):src.index('s32 BPF_STRUCT_OPS_SLEEPABLE(llama_init)')]
            (out/'callbacks.inc').write_text(body)
            cmd=['cc','-O2','-Wall','-Wextra','-Werror','-Wno-unused-function','-Wno-unused-parameter','-DQUANTUM=20000000ULL','-DQUEUE_MODE='+('1'if p=='F'else'2'),'-I'+str(out),str(assets.HERE/'test_callbacks.c'),'-o',str(out/'test')]
            REAL_RUN(cmd,check=True,capture_output=True,text=True);r=REAL_RUN([str(out/'test')],check=True,capture_output=True,text=True);(out/'result.txt').write_text(r.stdout)
    def test_actual_selectors_masks_claim_failures_empty_tiers_and_gate(self):
        sys.path.insert(0,str(build.HERE/'tests'));from native_policy import compile_and_check
        # Real selector bodies; both active candidates retain the parent's20ms slice.
        # below. CPU masks, atomic claims and fallbacks use the actual policy functions.
        for variant in 'FR':
            here=BUILD/('select-'+variant);(here/'native').mkdir(parents=True);(here/'tests/reference').mkdir(parents=True)
            for f in build.NATIVE.glob('*'):
                if f.name!='h.bpf.c':(here/'native'/f.name).symlink_to(f)
            (here/'native/h.bpf.c').write_text(policies.generate(variant))
            for p in ['d.bpf.c','x.bpf.c']:(here/'tests/reference'/p).symlink_to(build.HERE/'tests/reference'/p)
            template=(build.HERE/'tests/selection_harness.c').read_text()
            template='static unsigned int research_pid,research_value,research_override,research_length,research_trace[8192];\n'+template
            template=template.replace('policy = *topology;', 'research_pid=tid;research_length=0;policy = *topology;')
            template=template.replace('if (cpu == previous)', 'if(research_length<8192)research_trace[research_length++]=(unsigned int)cpu;\n\tif (cpu == previous)')
            template=template.replace('/* Generated directly', 'static unsigned int __attribute__((unused)) bpf_get_prandom_u32(void){return research_override?research_value:research_pid;}\n/* Generated directly')
            template+='\nvoid research_random(unsigned int on,unsigned int value){research_override=on;research_value=value;}\nunsigned int research_claims(unsigned int *out){memcpy(out,research_trace,research_length*sizeof(*out));return research_length;}\n'
            (here/'tests/selection_harness.c').write_text(template)
            out=here/'results';out.mkdir();self.assertEqual(compile_and_check(here,out,runtime.WORKSPACE/'scheduler/include'),48000)
            class Topology(C.Structure):
                _fields_=[('magic',C.c_uint),('enabled',C.c_uint),('count',C.c_uint*3),('cpus',(C.c_uint*1024)*3)]
            class Result(C.Structure):
                _fields_=[('cpu',C.c_int)]+[(n,C.c_uint)for n in ['tier','claims','fallback','inserts','gets','puts','prev_attempts']]+[('fallback_prev',C.c_int),('fallback_flags',C.c_ulonglong)]
            libraries={k:C.CDLL(str(out/('selector-'+k)/'select.so'))for k in ['D','X','H']}
            for lib in libraries.values():
                lib.run_select.restype=Result
                lib.run_select.argtypes=[C.POINTER(Topology),*[C.POINTER(C.c_uint)]*3,*[C.c_uint]*3,C.c_int,*[C.c_uint]*3,C.c_int,C.c_uint,C.c_ulonglong]
                lib.set_gate.argtypes=[C.c_ulonglong]
            for lib in libraries.values():lib.set_claim_failure(0)
            for absent in range(8):
                t=Topology();t.magic=0x4e455741;t.enabled=1
                for tier,values in enumerate([[0,2],[8,9],[1,3]]):
                    if not absent&(1<<tier):
                        t.count[tier]=len(values)
                        for i,cpu in enumerate(values):t.cpus[tier][i]=cpu
                mask=(C.c_uint*6)(0,2,8,9,1,3)
                for gate,ref in [(0,'D'),(3,'X'),((1<<63)|3,'D')]:
                    libraries['H'].set_gate(gate)
                    args=[C.byref(t),mask,mask,mask,6,6,6,8,42,0,0,0,1,123]
                    a=libraries['H'].run_select(*args);b=libraries[ref].run_select(*args)
                    self.assertEqual([getattr(a,f)for f,_ in Result._fields_],[getattr(b,f)for f,_ in Result._fields_])
            if variant=='R':
                # Arbitrary random starts compared to the unchanged parent loop
                # with the same starting scalar. Actual kernel idle helper is a
                # double; every attempted CPU, not only success, is compared.
                for seed in [0,1,2,7,8,31,0xffffffff]:
                    t=Topology();t.magic=0x4e455741;t.enabled=1
                    for tier,values in enumerate([[0,2],[8,9],[1,3]]):
                        t.count[tier]=len(values)
                        for i,cpu in enumerate(values):t.cpus[tier][i]=cpu
                    allowed=(C.c_uint*6)(0,2,8,9,1,3);no_idle=(C.c_uint*0)()
                    for gate,ref in [(0,'D'),(3,'X')]:
                        libraries['H'].set_gate(gate);libraries['H'].research_random(1,C.c_uint(seed))
                        a=libraries['H'].run_select(C.byref(t),allowed,allowed,no_idle,6,6,0,8,42,0,0,0,0,123)
                        b=libraries[ref].run_select(C.byref(t),allowed,allowed,no_idle,6,6,0,8,seed,0,0,0,0,123)
                        self.assertEqual([getattr(a,f)for f,_ in Result._fields_],[getattr(b,f)for f,_ in Result._fields_])
                        left=(C.c_uint*8192)();right=(C.c_uint*8192)();ln=libraries['H'].research_claims(left);rn=libraries[ref].research_claims(right)
                        self.assertEqual(list(left)[:ln],list(right)[:rn])


    def test_exact_independent_delta_and_static_sections(self):
        parent=policies.generate('H');f=policies.generate('F');s=policies.generate('R')
        self.assertEqual(f.replace('scx_bpf_dsq_insert(p, SHARED_DSQ, SCX_SLICE_DFL, enq_flags);','scx_bpf_dsq_insert_vtime(p, SHARED_DSQ, SCX_SLICE_DFL, vtime, enq_flags);'),parent)
        self.assertEqual(s.replace('start = bpf_get_prandom_u32() % count;','start = (u32)p->pid % count;'),parent)
        self.assertIn('BLOCKED_KERNEL_REFILL_CONTRACT',policies.ARCHIVED['S']['status'])
        with self.assertRaisesRegex(RuntimeError,'blocked'):policies.generate('S')
        self.assertEqual(policies.generate_archived_slice().count('5000000ULL'),3)
        m=read(STAGE/'manifest.json')
        self.assertEqual(m['static']['F']['changed_sections'],['struct_ops/llama_enqueue'])
        self.assertEqual(set(m['static']['R']['changed_sections']),{'struct_ops/llama_select_cpu'})
        for v in 'FR':self.assertEqual(m['static'][v]['programs'],12)

class Planning(unittest.TestCase):
    def test_root_rule_and_finite_origin_rebind_independently(self):
        # A full install-root substring is absent from the sudoers path. The
        # old replacement left the rule behind; exercise the real generator.
        source='#define CDH_ROOT "/usr/local/libexec/llama-scheduler/npr-old"\n#define CDH_RULE "/etc/sudoers.d/llama-npr-old"\n#define RESEARCH_LIMIT 51\n'
        for initial,limit in [(0,51),(1,52)]:
            value=native.rebind_header(source,Path('/usr/local/libexec/llama-scheduler/npr-new'),Path('/etc/sudoers.d/llama-npr-new'),limit,initial)
            self.assertIn('#define CDH_RULE "/etc/sudoers.d/llama-npr-new"',value);self.assertNotIn('npr-old',value)
            self.assertIn('#define RESEARCH_LIMIT '+str(limit)+'\n',value);self.assertIn('#define RESEARCH_INITIAL_USED '+str(initial)+'\n',value)
        with self.assertRaisesRegex(RuntimeError,'missing/duplicate'):native.rebind_header(source.replace('#define CDH_RULE','#define MISSING'),Path('/new'),Path('/new-rule'),52,1)
    @staticmethod
    def rows(n=4,arms='CHFR',change=None):
        return [dict(stage='explore',block=b,position=i+1,variant=p,**{m:1000+(change or {}).get(p,0)+b for m in plan.METRICS})for b in range(1,n+1)for i,p in enumerate(arms)]
    def test_balanced_plan_finite_cost_and_no_duplicate_resume_slots(self):
        self.assertTrue(plan.validate_plan());catalog=plan.visits('functional')+plan.visits('explore')+[v for w in 'FR'for s in ['expand','confirm']for v in plan.visits(s,w)]
        self.assertEqual(len(catalog),len({v['id']for v in catalog}));self.assertEqual(51,8+16+9+18)
    def test_selection_rejects_mixed_uncertain_decode_regression_and_no_cherry_pick(self):
        self.assertIsNone(plan.select(self.rows())['winner'])
        self.assertEqual(plan.select(self.rows(change={'F':-10,'R':-20}))['winner'],'R')
        self.assertEqual(plan.select(self.rows(change={'F':-10,'R':-10}))['winner'],'R')
        r=self.rows(change={'F':-10});r[2]['request_with_policy_control_ms']+=100
        self.assertIsNone(plan.select(r)['winner'])
        r=self.rows(change={'F':-10})
        for v in r:
            if v['variant']=='F':v['decode_ms']+=100
        self.assertIsNone(plan.select(r)['winner'])
    def test_time_throughput_direction_ci_and_no_equivalence(self):
        for values in [[-1,-2,-3,-4],[1,2,3,4],[0,0,0,0]]:
            lo=analysis.paired(values);hi=analysis.paired(values,True)
            self.assertEqual(lo['ci95'],hi['ci95']);self.assertEqual(lo['wins'],hi['losses']);self.assertEqual(lo['ties'],hi['ties'])
        with self.assertRaises(RuntimeError):analysis.analyze(self.rows()[:-1])
        self.assertEqual(plan.confirm(self.rows(6,'CHF',{'F':-20}), 'F')['primary']['accepted'],True)
    def test_analysis_save_and_cli_schema(self):
        out=BUILD/'analysis';r=analysis.write(out,self.rows());self.assertEqual(read(out/'analysis.json'),r);self.assertEqual(r['status'],'RESEARCH_STAGE_ANALYSIS_COMPLETE');self.assertTrue((out/'blocks.csv').exists())

class Admission(unittest.TestCase):
    def test_real_fixed_broker_parser_and_receipt_order(self):
        for args,rc in [(['probe'],0),(['status'],0),(['F','a'*32,'2','4'],0),(['R','a'*32,'2','4'],0),(['S','a'*32,'2','4'],64),(['D','a'*32,'2','4'],64),(['/bin/sh'],64),(['H','a'*32,'2','4','EXTRA'],64),(['F','/tmp/object','2','4'],64),(['stop','bad'],64)]:
            p=REAL_RUN([str(STAGE/'broker'),'--validate-argv',*args],capture_output=True,text=True);self.assertEqual(p.returncode,rc,args)
        m=read(STAGE/'manifest.json');self.assertNotIn('manifest.json',m['files']);self.assertEqual((STAGE/'FINAL_INPUTS.sha256').read_text(),m['files']['broker']+'\n'+m['files']['sudoers']+'\n')
        self.assertIn(m['files']['F.bpf.o'].encode(),(STAGE/'loader-F').read_bytes());self.assertIn(m['files']['loader-F'].encode(),(STAGE/'broker').read_bytes())
        self.assertNotIn('/usr/bin/python',(STAGE/'sudoers').read_text());self.assertNotIn('/bin/sh',(STAGE/'sudoers').read_text())
    def test_root_installer_is_git_free_held_bytes_no_user_success_flag(self):
        src=(assets.HERE/'admin.py').read_text();self.assertNotIn('git ',src);self.assertNotIn('safe.directory',src)
        with tempfile.TemporaryDirectory()as t:
            p=Path(t)/'payload';p.write_bytes(b'original');p.chmod(0o600);data=admin.held(p,os.getuid());p.write_bytes(b'changed');self.assertEqual(data,b'original')
            p.chmod(0o666)
            with self.assertRaises(RuntimeError):admin.held(p,os.getuid())
    def test_capacity_checked_not_probe_only(self):
        with patch.object(product.subprocess,'run',return_value=subprocess.CompletedProcess([],0,'RESEARCH_ADMISSION: {"used":51,"limit":51,"remaining":0}\n','')):
            self.assertEqual(product.admission(Path('/FIXED'))['remaining'],0)
        src=native.generate((assets.cdh.HERE/'broker.c').read_text(),'/OLD_FIXED')
        self.assertIn('QUOTA_EXHAUSTED_BEFORE_GUARD_OR_FORK',src);self.assertIn('O_RDWR|O_NOFOLLOW|O_CLOEXEC);if(quota<0)',src)
        self.assertNotIn('O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);if(quota',src)
    def test_apps_are_advisory_and_actual_targets_still_block(self):
        out=BUILD/'background';out.mkdir()
        with patch.object(campaign,'process_observation',return_value=dict(apps=[dict(pid=123,comm='firefox')],conflicting_campaigns=[],targets=[],control_sockets=[])):
            campaign.observe_background_and_reject_conflicts(out)
        with patch.object(campaign,'process_observation',return_value=dict(apps=[],conflicting_campaigns=[],targets=[dict(pid=123,comm='llama-server')],control_sockets=[])):
            with self.assertRaises(RuntimeError):campaign.observe_background_and_reject_conflicts(out)

class Connected(unittest.TestCase):
    def connected(self,variant,fault='none'):
        # Full actual Loader for H/F/R, production Python start/health/request/
        # H Client/STOP. Only kernel authority, immutable-root trust and LLM are
        # seams. The compiled object is real and libbpf enumerates its programs.
        fixture=original.ConnectionTests();fixture.setUp();base=fixture.out;old_session=session.ComparisonSession;old_build=original.BUILD
        grant=base/'grant';grant.mkdir();save(grant/'manifest.json',dict(install_root=str(grant)))
        m=dict(install_root=str(grant),effective=fixture.e,files=read(STAGE/'manifest.json')['files'])
        b=dict(variant=variant)
        class RealSession(product.Session):
            def validate(self):pass # root trust/Guard kernel attachment seam only
            def verify_libraries(self):return dict(scope='LLM_DOUBLE')
            def monitor(self):self.halt.wait()
        saved_popen=original.REAL_POPEN
        def native_popen(cmd,**kw):
            if cmd[0]==str(BUILD/'lifecycle-H'):
                cp=base/'H';cmd=[str(BUILD/('full-loader-'+variant)),'--topology',str(base/'topology.bin'),'--diagnostics-output',str(cp/'full-diagnostics.json'),*cmd[1:]]
            return saved_popen(cmd,**kw)
        # Existing fixture checks expected stop broker; route to this visit's
        # grant, not the exhausted original CDH namespace.
        original_equal=fixture.assertEqual
        def eq(a,b,*args,**kw):
            if a==['/usr/bin/sudo','-k','-n',str(grant/'broker')]and b==['/usr/bin/sudo','-k','-n',str(base/'broker')]:b=['/usr/bin/sudo','-k','-n',str(grant/'broker')]
            return original_equal(a,b,*args,**kw)
        fixture.assertEqual=eq
        from cdh import cli as common_cli
        from . import cli as research_cli
        def official_dispatch(argv):
            self.assertEqual(argv[0],'cdh-session-run')
            # Retain the existing fixture's explicit root/kernel trust seams,
            # but execute the new official dispatcher and binding context.
            with patch.object(product,'Session',session.ComparisonSession),patch.object(product,'verify_loader',session.verify_loader):
                return research_cli.main(['session-run',*argv[1:]])
        # Existing fixture expects its lifecycle FD receipt; actual whole Loader
        # destructor emits the same facts (rather than fabricated successful FDs).
        try:
            with patch.object(original,'BUILD',BUILD),patch.object(original,'REAL_POPEN',side_effect=native_popen),patch.object(session,'ComparisonSession',RealSession),patch.object(common_cli,'main',side_effect=official_dispatch),patch.object(product,'metadata',return_value=(b,m)),patch.object(product,'owned_visit',return_value={'disconnected_fixture_only':True}),patch.object(product,'observer_off',side_effect=lambda root,out:save(out/'research-observer-off.json',dict(returncode=0,stdout='[]',stderr='',kernel_double=True))):
                out=fixture.one('C'if variant=='C'else'H',fault)
            summary=read(out/'summary.json');self.assertEqual(summary['status'],'CDH_SESSION_PASS');self.assertEqual(len(summary['rows']),3)
            if variant!='C':
                log=(out/'loader.log').read_text();ids=json.loads(re.findall(r'^TOPOLOGY_DIRECT_OBJECT_IDENTITY: (.+)$',log,re.M)[0]);self.assertEqual(ids['object_sha256'],sha(STAGE/(variant+'.bpf.o')) if variant!='H'else sha((Path(read(STAGE/'manifest.json')['borrowed']['h']['root'])/'h.bpf.o')))
                self.assertEqual(len(ids['programs']),12);self.assertEqual(len({p['symbol']for p in ids['programs']}),12)
                state=read(out/'h-control-complete.json')['terminal'];self.assertEqual((state['arms'],state['disarms'],state['stops']),(3,3,1));self.assertEqual(state['first_error'],0)
                h.validate_terminal(read(out/'full-diagnostics.json'),state)
                counters=re.findall(r'^RESEARCH_TEST_FDS: (\d+) (\d+)$',log,re.M);self.assertEqual(counters[0][0],counters[0][1])
            shutil.copytree(out,EVIDENCE/('connected-'+variant))
        finally:original.BUILD=old_build;fixture.tearDown()
    def test_C_H_F_R_real_loader_HTTP_ACK_STOP_sequence(self):
        for variant in 'CHFR':self.connected(variant)
    def test_post_error_no_retry_and_first_error_preserved(self):
        with self.assertRaises(h.HTTPStatusError):self.connected('F','post503')


def compile_fixtures(out):
    original.compile_fixtures(out)
    deps=runtime.SOURCE/'examples/gguf-hash/deps/sha256';inc=out/'full';inc.mkdir()
    (inc/'monitor.h').write_text((out/'monitor-kernel-double.h').read_text())
    # Include production loader from native, not generated D loader in out.
    (inc/'loader.c').symlink_to(build.NATIVE/'loader.c')
    # Preserve both the wrapper-level FD check and existing fixture's cleanup
    # receipt; FD values themselves are measured by the compiled destructor.
    receipt=r'''fprintf(stderr,"TEST_LIFECYCLE_CLEANUP: {\"fd_before\":%d,\"fd_after\":%d,\"mapped\":%s,\"control_fd\":%d,\"decode_fd\":%d}\n",fd_before,fds(),h_live?"true":"false",h_control_fd,h_decode_fd);'''
    text=(assets.HERE/'test_loader.c').read_text().replace('fprintf(stderr,"RESEARCH_TEST_FDS:',receipt+'\n fprintf(stderr,"RESEARCH_TEST_FDS:')
    (inc/'test.c').write_text(text)
    wrapped=['bpf_object__load','bpf_map__fd','bpf_map_update_elem','bpf_map_lookup_elem','bpf_program__fd','bpf_prog_get_info_by_fd','bpf_map__attach_struct_ops','bpf_program__attach_uprobe_opts','bpf_link__destroy']
    for variant in 'HFR':
        obj=(Path(read(STAGE/'manifest.json')['borrowed']['h']['root'])/'h.bpf.o') if variant=='H'else STAGE/(variant+'.bpf.o')
        cmd=['cc','-std=gnu11','-O2','-g','-Wall','-Wextra','-Werror','-Wno-unused-function','-Wno-misleading-indentation',*['-I'+str(p)for p in [inc,build.NATIVE,runtime.WORKSPACE/'scheduler/include',scx.CODE,deps,deps.parent]],'-DNEW_A_DIAGNOSTICS','-DBPF_OBJECT_PATH='+json.dumps(str(obj)),'-DRUNTIME_OBJECT_SHA256='+json.dumps(sha(obj)),'-DRUNTIME_POLICY="H"','-DH_DECODE_ELF='+json.dumps(str(out/'callback-double.so')),str(inc/'test.c'),str(deps/'sha256.c'),'-lbpf','-lelf','-lz',*['-Wl,--wrap='+n for n in wrapped],'-o',str(out/('full-loader-'+variant))]
        REAL_RUN(cmd,check=True,capture_output=True,text=True)


def main():
    global BUILD,EVIDENCE,STAGE
    p=argparse.ArgumentParser();p.add_argument('--stage',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();STAGE=a.stage.resolve();EVIDENCE=a.output.resolve();EVIDENCE.mkdir(parents=True,exist_ok=False)
    require(os.getuid()!=0,'No privileged tests')
    def audit(event,args):
        if event!='subprocess.Popen':return
        executable,argv=args[:2];name=Path(str(executable)).name
        if name in ['sudo','llama-server','loader']:raise RuntimeError('FORBIDDEN_PRIVILEGED_OR_LLM_EXECUTION')
        if name=='broker' and '--validate-argv'not in argv:raise RuntimeError('BROKER_EXECUTION_NOT_ALLOWED_IN_TESTS')
        if name=='bpftool' and not (len(argv)>3 and argv[1:3]==['btf','dump']):raise RuntimeError('BPF_LOAD_NOT_ALLOWED')
    sys.addaudithook(audit)
    with tempfile.TemporaryDirectory(prefix='policy-research-tests-')as t:
        BUILD=Path(t);compile_fixtures(BUILD);original.BUILD=BUILD
        suite=unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]);result=unittest.TextTestRunner(verbosity=2).run(suite)
        save(EVIDENCE/'tests.json',dict(status='PASS'if result.wasSuccessful()else'FAIL',tests=result.testsRun,actual_full_loader=True,kernel='DOUBLE_NOT_VERIFIED',attach='NOT_RUN',inference='NOT_RUN',sudo='NOT_RUN'))
        return int(not result.wasSuccessful())



class CampaignFlow(unittest.TestCase):
    def test_functional_gate_selection_resume_and_failure_stop(self):
        # Full run() control flow with boundary/visit authority seam. Real native
        # Loader/HTTP connections are tested separately above; synthetic values
        # here are never exported as performance evidence.
        with tempfile.TemporaryDirectory()as t,contextlib.ExitStack()as stack:
            out=Path(t);path=out/'protocol.json';path.write_text('{}')
            c=dict(path=str(path),stage='MOCK',host={},effective={'cpus':[]},limits=plan.LIMITS);m={'install_root':'/NOT_INSTALLED'};calls=[]
            def visit(c,m,v,state,out,remaining):
                calls.append(v['id']);state['attempts'][v['id']]='DOUBLE';state['successes'][v['id']]='DOUBLE';campaign.atomic(out/'ledger.json',state)
                return {}
            def rows(c,state,stage,winner=None):
                return [dict(stage=stage,block=v['block'],position=v['position'],variant=v['variant'],**{metric:1000+v['block']+(-30 if v['variant']=='F'else 0)for metric in plan.METRICS})for v in plan.visits(stage,winner)]
            def gate(c,state):require(all(v['id']in state['successes']for v in plan.visits('functional')),'Functional barrier missing')
            for obj,key,value in [(runner,'check',lambda *a,**k:(c,m)),(runner,'install',lambda *a:None),(runner.product,'admission',lambda *a,**k:dict(used=len(read(out/'ledger.json')['attempts']),limit=51,remaining=51-len(read(out/'ledger.json')['attempts']))),(runner,'execute_visit',visit),(runner,'function_gate',gate),(runner,'rows_for',rows),(runner,'finish',lambda c,s,status:dict(status=status)),(runner,'raw_validate',lambda *a:None)]:stack.enter_context(patch.object(obj,key,value))
            result=runner.run(path);self.assertEqual(result['status'],'RESEARCH_ALL_STAGES_AUDITED');self.assertEqual(len(calls),51)
            saved=list(calls);runner.run(path,resume=True);self.assertEqual(calls,saved)
            state=read(out/'ledger.json');state['attempts']['failed-visit']='PRESERVED';campaign.atomic(out/'ledger.json',state)
            with self.assertRaisesRegex(RuntimeError,'Failed/unfinished'):runner.run(path,resume=True)
            self.assertEqual(calls,saved)
    def test_functional_failure_never_starts_performance(self):
        with tempfile.TemporaryDirectory()as t,contextlib.ExitStack()as stack:
            out=Path(t);path=out/'protocol.json';path.write_text('{}');c=dict(path=str(path));m={'install_root':'/NOT_INSTALLED'};calls=[]
            def fail(c,m,v,state,out,remaining):calls.append(v['id']);raise RuntimeError('FIRST_CONCRETE_FAILURE; cleanup retained')
            for obj,key,value in [(runner,'check',lambda *a,**k:(c,m)),(runner,'install',lambda *a:None),(runner.product,'admission',lambda *a,**k:dict(used=0,limit=51,remaining=51)),(runner,'execute_visit',fail)]:stack.enter_context(patch.object(obj,key,value))
            with self.assertRaisesRegex(RuntimeError,'FIRST_CONCRETE_FAILURE'):runner.run(path)
            self.assertEqual(calls,['functional-audit-C']);self.assertEqual(read(out/'ledger.json')['segments'][0]['completed'],[])
    def test_actual_supervisor_timeouts_first_error_and_ctrl_c(self):
        # Reuse production supervisor process suite; only privileged stop is a
        # process double. These are actual child exit/EOF/signal races.
        suite=unittest.defaultTestLoader.loadTestsFromTestCase(original.SupervisorProcessTests)
        result=unittest.TestResult();suite.run(result)
        self.assertEqual(result.errors,[]);self.assertEqual(result.failures,[])

class AdministratorEnvironment(unittest.TestCase):
    def test_actual_isolated_env_validates_payload_without_git_or_user_packages(self):
        # Same env -i / Python -I boundary and validator. No root writes/install.
        # Development builds predate later controller additions but installer
        # input seal and native payload are unchanged; source-current verification
        # is performed in official --check against the final fresh build.
        installer=assets.HERE/'admin.py';code="""import hashlib,sys
p,h,stage,manifest=sys.argv[1:]
b=open(p,'rb').read()
assert hashlib.sha256(b).hexdigest()==h
scope={'__name__':'isolated_validation_only','__file__':p}
exec(compile(b,p,'exec'),scope)
m,raw,payload=scope['validate'](scope['Path'](stage),manifest,h)
assert m['limit']==51+m.get('initial_used',0) and len(payload)==8
print('ISOLATED_HELD_PAYLOAD_ADMIN_VALIDATION_PASS_NO_INSTALL')
"""
        r=REAL_RUN(['/usr/bin/env','-i','PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-c',code,str(installer),sha(installer),str(STAGE),sha(STAGE/'manifest.json')],capture_output=True,text=True,timeout=30)
        self.assertEqual(r.returncode,0,r.stderr);(EVIDENCE/'administrator-clean-environment.txt').write_text(r.stdout)



class ReadyRouting(unittest.TestCase):
    def test_actual_Product_ready_routes_bound_object_and_rejects_parent_substitution(self):
        m=read(STAGE/'manifest.json');hmanifest=read(Path(m['borrowed']['h']['root'])/'h-manifest.json')
        for variant in 'CHFR':
            with tempfile.TemporaryDirectory()as t:
                out=Path(t);cp=out/'checkpoint';shutil.copytree(EVIDENCE/('connected-'+variant),cp)
                state=out/'state';state.write_text('disabled'if variant=='C'else'enabled')
                p=product.Product.__new__(product.Product);p.variant=variant;p.policy='C'if variant=='C'else'H';p.manifest=hmanifest;p.extension=Path(m['borrowed']['cdh']['root']);p.grant=Path(m['install_root']);p.mock=True;p.token='a'*32
                with patch.object(product,'metadata',return_value=(dict(variant=variant),m)),patch.object(h.scx,'SCHED_EXT',state),patch.object(backend,'stats_off'):
                    self.assertTrue(p.ready(out));self.assertEqual(read(out/'variant-ready.json')['variant'],variant)
                    cmd=p.loader_command(out);self.assertEqual(cmd[4],variant);self.assertEqual(cmd[:3],['/usr/bin/sudo','-k','-n'])
                    if variant in 'FR':
                        wrong=(cp/'loader.log').read_text().replace(m['files'][variant+'.bpf.o'],hmanifest['files']['h.bpf.o'])
                        (cp/'loader.log').write_text(wrong)
                        with self.assertRaisesRegex(RuntimeError,'Wrong policy/object'):p.ready(out)

if __name__=='__main__':raise SystemExit(main())
