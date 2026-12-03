"""Real generated broker processes + real Supervisor + official CLI + actual H Loader.

Only root ownership/privileged kmsg/BPF APIs and the LLM are doubled. Never
replace admission/owned-visit/flock, request validation, IPC or lifecycle methods.
"""
import ast,inspect,textwrap,argparse,contextlib,hashlib,json,os,re,shutil,signal,subprocess,sys,tempfile,time,unittest,uuid
from pathlib import Path
from unittest.mock import patch
from intel_experiment import read,save,sha,require
import runtime,scx
from hybrid import build,session as h
from hybrid.client import Client
from cdh import tests as oldtests,backend,session
from cdh.connected_flow import ForkController
from . import assets,admin,native,product,tests as policy_tests
REAL_RUN=subprocess.run
REAL_POPEN=subprocess.Popen
STAGE=OUT=BUILD=None
HISTORICAL_STAGE=None


def real_engine_header(inc,base,buildroot,server,marker):
    # Only protected root-destination ownership is mapped to private UID-owned
    # temp roots. Actual SHA256, held-file reads and h_engine_guard stay real.
    source=(build.NATIVE/'engine_guard.h').read_text().replace('static int h_root_chain(', 'static int h_original_root_chain(')
    wrapper=r"""
static int h_root_chain(const char *path){
 const char* roots[]={ROOT_A,ROOT_B};struct stat st;char copy[PATH_MAX];
 for(unsigned i=0;i<2;i++){
  size_t n=strlen(roots[i]);if(strncmp(path,roots[i],n)||path[n]!='/')continue;
  if(strlen(path)>=sizeof copy)return -1;strcpy(copy,path);
  for(char*p=copy+n;;p++){if(*p!='/'&&*p)continue;char c=*p;*p=0;
   if(lstat(copy,&st)||st.st_uid!=RESEARCH_ROOT_UID||(st.st_mode&0022)||(c?!S_ISDIR(st.st_mode):!S_ISREG(st.st_mode)))return -1;
   *p=c;if(!c)return 0;
  }
 }return h_original_root_chain(path);
}
""".replace('ROOT_A',json.dumps(str(base))).replace('ROOT_B',json.dumps(str(buildroot)))
    source=source.replace('static int h_digest_matches(',wrapper+'\nstatic int h_digest_matches(')
    (inc/'engine_guard.h').write_text(source)
    (inc/'engine-seal.h').write_text('#define H_SERVER_ELF '+json.dumps(str(server))+'\n#define H_MARKER_ELF '+json.dumps(str(marker))+'\nstatic const struct {const char*path,*sha256;} h_engine_assets[]={'+','.join('{'+json.dumps(str(p))+','+json.dumps(sha(p))+'}'for p in [server,marker])+'};\n')

def broker_fixture(root,variant_old=False,cap=51,initial=0,compile_only=False,overrides=None,historical_native=False):
    root.mkdir()
    if not compile_only:(root/'run').mkdir(mode=0o700)
    for n,value in [('active.lock',''),('quota',str(initial)+'\n')]:
        if not compile_only:(root/'run'/n).write_text(value);(root/'run'/n).chmod(0o600)
    shutil.copyfile(root.parent/'topology.bin',root/'topology.bin')
    inc=root/'include';inc.mkdir();(inc/'lease.h').write_bytes((assets.HERE/'lease.h').read_bytes());(inc/'install_checks.h').write_bytes((assets.HERE/'install_checks.h').read_bytes())
    server=root.parent/'engine/bin/llama-server';state=root.parent/'scx'
    defs=dict(CDH_ROOT=str(root),CDH_RULE=str(root/'sudoers'),CDH_H_LOADER=str(BUILD/'full-loader-H'),RESEARCH_F_LOADER=str(BUILD/'full-loader-F'),RESEARCH_R_LOADER=str(BUILD/'full-loader-R'),CDH_D_LOADER='/NOT_RUN',CDH_BPFTOOL='/NOT_RUN',CDH_KERNEL=os.uname().release,CDH_BOOT_ID=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),H_SERVER_ELF=str(server),H_MARKER_ELF=str(BUILD/'callback-double.so'),TEST_SCX_FILE=str(state))
    if overrides:defs.update(overrides)
    selected=sorted(os.sched_getaffinity(0));parent=Path(defs.pop('COMPARISON_PARENT',str(root.parent/'parent')));(parent/'run').mkdir(parents=True,exist_ok=True);(parent/'run/active.lock').touch()
    (inc/'fixed.h').write_text('#pragma once\n'+'\n'.join('#define '+k+' '+json.dumps(v)for k,v in defs.items())+f'\n#define CDH_UID {os.getuid()}\n#define CDH_HOUSEKEEPING {selected[-1]}\n#define RESEARCH_LIMIT {cap}\nstatic const unsigned char cdh_selected[1024]={{'+','.join(str(int(i in selected))for i in range(1024))+'};\nstatic const unsigned char cdh_allowed[1024]={'+','.join(str(int(i in selected))for i in range(1024))+'};\n')
    real_engine_header(inc,root.parent,BUILD,Path(defs['H_SERVER_ELF']),Path(defs['H_MARKER_ELF']))
    header=(inc/'fixed.h').read_text();(inc/'fixed.h').write_text(native.rebind_header(header,root,defs['CDH_RULE'],cap,initial))
    if variant_old:
        history=HISTORICAL_STAGE or STAGE
        source=(history/'broker.c').read_text().replace('st.st_uid||st.st_mode&0022','st.st_uid!=RESEARCH_ROOT_UID||st.st_mode&0022')
        # Same source/condition at old line84, only fixed root path changes.
        original=read(history/'manifest.json')['borrowed']['cdh']['root'];source=source.replace(original,str(parent))
    elif historical_native:
        import types
        module=types.ModuleType('policy_research.historical_native');module.__package__='policy_research'
        text=REAL_RUN(['git','show','f689641:new-a-workspace/tools/integration_v2/policy_research/native.py'],capture_output=True,text=True,check=True).stdout;exec(compile(text,'<historical-native>','exec'),module.__dict__)
        source=module.generate((assets.cdh.HERE/'broker.c').read_text(),str(parent))
    else:source=native.generate((assets.cdh.HERE/'broker.c').read_text(),str(parent))
    (root/'broker.c').write_text('#define _GNU_SOURCE\n#include "fixed.h"\n#include "'+str(assets.HERE/'test_broker_kernel.h')+'"\n#line 1 "sealed-broker.c"\n'+source.replace('#define _GNU_SOURCE\n','\n'))
    deps=runtime.SOURCE/'examples/gguf-hash/deps/sha256'
    cmd=['cc','-std=gnu11','-O2','-g','-Wall','-Wextra','-Werror','-Wno-misleading-indentation','-DRESEARCH_ROOT_UID='+str(os.getuid()),*['-I'+str(p)for p in [inc,build.NATIVE,scx.CODE,scx.SCHEDULER_HEADERS,deps,deps.parent]],str(root/'broker.c'),str(deps/'sha256.c'),'-o',str(root/'broker')]
    r=REAL_RUN(cmd,capture_output=True,text=True);require(r.returncode==0,r.stderr)
    if compile_only:return root
    (root/'sudoers').write_text('TEST_NO_SUDO_RULE_INSTALLED\n');(root/'sudoers').chmod(0o600);(root/'FINAL_INPUTS.sha256').write_text(sha(root/'broker')+'\n'+sha(root/'sudoers')+'\n');(root/'FINAL_INPUTS.sha256').chmod(0o600)
    hm=read(Path(read(STAGE/'manifest.json')['borrowed']['h']['root'])/'h-manifest.json');hr=read(STAGE/'manifest.json')['borrowed']['h']['root']
    save(root/'manifest.json',dict(install_root=str(root),h_installation=hr,files=read(STAGE/'manifest.json')['files'],borrowed={hr+'/h.bpf.o':hm['files']['h.bpf.o']}))
    return root


def call(root,*args):
    return REAL_RUN([str(root/'broker'),*map(str,args)],env=os.environ|{'SUDO_UID':str(os.getuid())},capture_output=True,text=True,timeout=10)

class RealBrokerLifecycle(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='real-broker-lifecycle-');self.base=Path(self.temp.name);self.fixture=oldtests.ConnectionTests();self.fixture.setUp();self.base=self.fixture.out
        self.broker=broker_fixture(self.base/'grant');self.started=[]
    def tearDown(self):
        for p in self.started:
            if p.poll()is None:p.terminate();p.wait(timeout=6)
        self.fixture.tearDown();self.temp.cleanup()
    def enter(self,variant='C',token=None,root=None):
        root=root or self.broker;token=token or uuid.uuid4().hex
        p=REAL_POPEN([str(root/'broker'),variant,token,str(os.getpid()),str(scx.proc_start(os.getpid()))],env=os.environ|{'SUDO_UID':str(os.getuid()),'H_TEST_SCX':str(self.fixture.scx)},stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        self.started.append(p);return p,token
    def wait_ready(self,p):
        import select
        lines=[];end=time.monotonic()+5
        while time.monotonic()<end:
            if select.select([p.stdout],[],[],.1)[0]:
                line=p.stdout.readline();lines.append(line)
                if 'CDH_LINUX_GUARD_READY'in line:return ''.join(lines)
            require(p.poll()is None,'Broker exited: '+''.join(lines))
        raise RuntimeError('Broker fixture readiness deadline')
    def test_old_real_code_reproduces_status_failure_while_own_guard_holds_lock(self):
        root=broker_fixture(self.base/'old-grant',True);p,token=self.enter(root=root);ready=self.wait_ready(p)
        r=call(root,'status');self.assertEqual(r.returncode,70);self.assertIn('ACTIVE_OR_PARTIAL_INSTALL',r.stderr);self.assertIn('"errno":11',r.stderr)
        self.assertEqual((root/'run/quota').read_text(),'1\n');self.assertEqual(call(root,'stop',token).returncode,0);self.assertEqual(p.wait(timeout=5),0)
        save(OUT/'before-real-broker.json',dict(ready=ready,returncode=r.returncode,stderr=r.stderr,quota=1,guard_exit=p.returncode,server_started=False))
    def test_owned_checks_do_not_consume_quota_and_external_admission_stays_blocked(self):
        for i in [1,2]:
            p,token=self.enter();self.wait_ready(p)
            for n in range(4):
                r=call(self.broker,'visit','C',token,os.getpid(),scx.proc_start(os.getpid()),i);self.assertEqual(r.returncode,0,r.stderr);self.assertTrue(json.loads(r.stdout.split(': ',1)[1])['lock_owner_verified'])
            self.assertEqual(call(self.broker,'probe').returncode,0)
            self.assertIn('ADMISSION_BUSY',call(self.broker,'status').stderr)
            self.assertNotEqual(call(self.broker,'C',uuid.uuid4().hex,os.getpid(),scx.proc_start(os.getpid())).returncode,0)
            for args in [('visit','C',token,os.getpid(),scx.proc_start(os.getpid())+1,i),('visit','C','a'*32,os.getpid(),scx.proc_start(os.getpid()),i),('visit','C',token,os.getpid(),scx.proc_start(os.getpid()),i+1)]:self.assertNotEqual(call(self.broker,*args).returncode,0)
            self.assertEqual((self.broker/'run/quota').read_text(),str(i)+'\n');self.assertEqual(call(self.broker,'stop',token).returncode,0);self.assertEqual(p.wait(timeout=5),0)
            self.assertEqual(call(self.broker,'status').returncode,0);self.assertTrue((self.broker/'run'/token/'ended').exists());self.assertNotEqual(call(self.broker,'visit','C',token,os.getpid(),scx.proc_start(os.getpid()),i).returncode,0)
    def test_partial_install_exhaustion_and_bad_owner(self):
        before=(self.broker/'run/quota').read_text();r=call(self.broker,'C',uuid.uuid4().hex,os.getpid(),scx.proc_start(os.getpid())+1);self.assertNotEqual(r.returncode,0);self.assertEqual((self.broker/'run/quota').read_text(),before)
        (self.broker/'run/quota').write_text('51\n');r=call(self.broker,'C',uuid.uuid4().hex,os.getpid(),scx.proc_start(os.getpid()));self.assertIn('QUOTA_EXHAUSTED',r.stderr);self.assertEqual((self.broker/'run/quota').read_text(),'51\n')
        (self.broker/'run/quota').unlink();self.assertIn('PARTIAL_INSTALL',call(self.broker,'status').stderr)

class ClockContract(unittest.TestCase):
    def test_request_clock_and_HTTP_contract_match_parent(self):
        parent=ast.parse(textwrap.dedent(inspect.getsource(product.BASE_SESSION.request)))
        child=ast.parse(textwrap.dedent(inspect.getsource(product.Session.request)))
        class Strip(ast.NodeTransformer):
            def visit_Assign(self,node):
                if isinstance(node.value,ast.Call)and isinstance(node.value.func,ast.Name)and node.value.func.id=='metadata':return None
                return self.generic_visit(node)
            def visit_Expr(self,node):
                if isinstance(node.value,ast.Call):
                    f=node.value.func
                    if isinstance(f,ast.Name)and f.id=='owned_visit':return None
                    if isinstance(f,ast.Attribute)and f.attr=='record_conditions':return None
                return self.generic_visit(node)
            def visit_Attribute(self,node):
                if isinstance(node.value,ast.Name)and node.value.id=='session'and node.attr in ['readiness','workers']:return ast.Name(id=node.attr,ctx=ast.Load())
                return self.generic_visit(node)
        self.assertEqual(ast.dump(parent),ast.dump(Strip().visit(child)))

class ReplacedNamespace(RealBrokerLifecycle):
    def test_migration_requires_real_free_lock_exact_quota_and_dead_identity(self):
        p,token=self.enter();self.wait_ready(p)
        item=dict(root=str(self.broker),token=token,broker_pid=p.pid,broker_start=scx.proc_start(p.pid),expected_used=1)
        held=admin.held
        def protected(path):
            s=path.lstat();self.assertFalse(path.is_symlink());self.assertEqual(s.st_uid,os.getuid());self.assertFalse(s.st_mode&0o022)
        with patch.object(admin,'protected',protected),patch.object(admin,'held',lambda path,uid,*args:held(path,os.getuid(),*args)):
            with self.assertRaises(BlockingIOError):admin.check_replaced(dict(replacement=item))
            self.assertEqual(call(self.broker,'stop',token).returncode,0);self.assertEqual(p.wait(timeout=5),0)
            admin.check_replaced(dict(replacement=item));self.assertEqual((self.broker/'run/quota').read_text(),'1\n')
            (self.broker/'run/quota').write_text('2\n')
            with self.assertRaisesRegex(RuntimeError,'quota changed'):admin.check_replaced(dict(replacement=item))
            (self.broker/'run/quota').write_text('1\n');item['broker_start']+=1
            with self.assertRaisesRegex(RuntimeError,'identity changed'):admin.check_replaced(dict(replacement=item))
    def test_carried_one_starts_new_visit_at_reservation_two(self):
        root=broker_fixture(self.base/'carried-grant',cap=52,initial=1)
        p,token=self.enter(root=root);self.wait_ready(p)
        for _ in range(4):
            r=call(root,'visit','C',token,os.getpid(),scx.proc_start(os.getpid()),2);self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual((root/'run/quota').read_text(),'2\n');self.assertEqual(call(root,'stop',token).returncode,0);self.assertEqual(p.wait(timeout=5),0)
        self.assertEqual(json.loads(call(root,'status').stdout.split(': ',1)[1]),dict(used=2,limit=52,remaining=50))
        self.assertEqual((self.broker/'run/quota').read_text(),'0\n')
    def test_terminal_publication_failure_remains_nonzero(self):
        p,token=self.enter();self.wait_ready(p);(self.broker/'run'/token/'ended').write_text('INJECTED_EXISTING_END_RECORD\n')
        self.assertEqual(call(self.broker,'stop',token).returncode,0);output=p.communicate(timeout=6)[0]
        self.assertEqual(p.returncode,70);self.assertIn('RESEARCH_LEASE_END_RECORD_FAILED',output)
        self.assertEqual(call(self.broker,'status').returncode,0);self.assertEqual((self.broker/'run/quota').read_text(),'1\n')


def main():
    global STAGE,OUT,BUILD,HISTORICAL_STAGE
    p=argparse.ArgumentParser();p.add_argument('--old-stage',type=Path,required=True);p.add_argument('--stage',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args();HISTORICAL_STAGE=a.old_stage.resolve();STAGE=(a.stage or a.old_stage).resolve();OUT=a.output.resolve();OUT.mkdir(parents=True,exist_ok=False)
    require(os.getuid()!=0,'Nonprivileged tests only');os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix='lease-native-build-')as t:
        BUILD=Path(t);policy_tests.STAGE=STAGE;policy_tests.compile_fixtures(BUILD);compile_context_loaders(BUILD);oldtests.BUILD=BUILD
        server=BUILD/'server.c';source=server.read_text().replace('if(!strcmp(fault,"post503"))','if(!strcmp(fault,"hang-http"))sleep(3);\n   if(!strcmp(fault,"post503"))');server.write_text(source)
        REAL_RUN(['cc','-O2',str(server),'-L'+str(BUILD),'-l:callback-double.so','-Wl,-rpath,'+str(BUILD),'-o',str(BUILD/'startup-server')],check=True,capture_output=True,text=True)
        suite=unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]);result=unittest.TextTestRunner(verbosity=2).run(suite)
        save(OUT/'tests.json',dict(status='PASS'if result.wasSuccessful()else'FAIL',tests=result.testsRun,real_broker=True,real_flock=True,actual_privilege='NOT_RUN',kernel='DOUBLE_NOT_VERIFIED',inference='NOT_RUN'))
        return int(not result.wasSuccessful())


class Controller(ForkController):
    def __init__(self,command,kwargs):
        self.returncode=None;sys.stdout.flush();sys.stderr.flush();self.pid=os.fork()
        if self.pid==0:
            try:
                if kwargs.get('start_new_session'):os.setsid()
                if kwargs.get('stdout')is not None:os.dup2(kwargs['stdout'].fileno(),1);os.dup2(1,2)
                from .cli import main
                rc=main(command[command.index('policy_research.cli')+1:])
            except BaseException:
                import traceback;traceback.print_exc();rc=1
            sys.stdout.flush();sys.stderr.flush();os._exit(rc)


class ConnectedBroker(RealBrokerLifecycle):
    def connected(self,variant,old=False,fault='none',cancel=False,cleanup_error=False,loader_fail=False):
        test=self;root=self.broker
        if old:root=broker_fixture(self.base/'old-grant',True)
        if loader_fail:(root/'topology.bin').write_bytes(b'INVALID_TOPOLOGY_TEST_ONLY')
        used=int((root/'run/quota').read_text());out=self.base/('connected-'+variant+'-'+uuid.uuid4().hex);config=out.with_suffix('.json')
        active={};m=read(STAGE/'manifest.json')|dict(install_root=str(root),effective=self.fixture.e)
        installed=read(root/'manifest.json');run_root=Path(installed.get('fixture_runtime',str(test.base)));comparison=installed.get('fixture_comparison',str(root));run_bin=run_root/'engine/bin'
        m['limit']=installed.get('limit',51)
        cfg=dict(worktree=str(runtime.WORKSPACE.parent),comparison_policy='C'if variant=='C'else'H',variant=variant,extension=comparison,research=dict(stage=str(STAGE),manifest_sha256=sha(STAGE/'manifest.json'),variant=variant,admission_index=used,required_remaining_stage=1))
        if m.get('study'):cfg['research'].update(study=m['study'],candidate_name=product.plan.ARM_NAMES[variant])
        cfg['configuration_path']=str(config);save(config,cfg)
        hroot=Path(m['borrowed']['h']['root']);hmanifest=read(hroot/'h-manifest.json')
        class P(product.Product):
            mock=True
            def __init__(self,c):super().__init__(c,require_terminal=False);self.grant=root
            def validate(self,out):
                # Only root install + LLM executable trust are seams. Real
                # admission/status and owned visit checks run in official CLI.
                self.manifest=hmanifest;self.pending_update=False;cp=out/'checkpoint';cp.mkdir()
                shutil.copyfile(test.base/'guard.bin',cp/'guard-domain.bin');shutil.copyfile(test.base/'guard.bin',cp/'guard.bin')
                e=test.fixture.e|dict(scheduler='SCHED_OTHER'if self.policy=='C'else'SCHED_EXT')
                save(cp/'checkpoint.json',dict(policy=self.policy,installation=str(run_root),effective=e,model='/NO_LLM',socket='@cdh-'+self.token,owner_pid=os.getpid(),owner_start=scx.proc_start(os.getpid()),uid=os.getuid(),host={}))
                save(cp/'research.json',self.c['research']);save(cp/'comparison.json',dict(extension=comparison,token=self.token,policy=self.policy,research=self.c['research']))
            def check_prepared(self,out):test.assertTrue((out/'checkpoint/checkpoint.json').exists())
            def prepare_command(self,*a):return ['/usr/bin/true']
            def preflight_command(self,*a):return ['/usr/bin/true']
            def observe_owned(self,*a):pass # SCHED_EXT kernel authority seam
            def orphan_cleanup(self,*a):return []
            def result_audit(self,out):
                summary=read(out/'checkpoint/summary.json');test.assertEqual(summary['status'],'CDH_SESSION_PASS');test.assertEqual(read(out/'checkpoint/cleanup.json')['status'],'PASS')
                for row in summary['rows']:test.assertEqual((row['response']['tokens_evaluated'],row['response']['tokens_predicted'],row['response']['timings']['cache_n']),(920,128,0))
                return dict(status='CDH_RAW_REVALIDATED',policy=self.policy,variant=self.variant,rows=summary['rows'],mock=True)
            def cleanup_audit(self,out,controller_started,loader_started):
                test.assertEqual(test.fixture.scx.read_text().strip(),'disabled')
                if loader_started:test.assertEqual((out/'checkpoint/loader-exit.txt').read_text().split(),['0','0'])
                if controller_started:test.assertEqual(read(out/'checkpoint/cleanup.json')['status'],'PASS')
                self_result=call(root,'status');test.assertEqual(self_result.returncode,0,self_result.stderr)
                if cleanup_error:raise RuntimeError('INJECTED_CLEANUP_ERROR_AFTER_REAL_REAP')
                return dict(sched_ext='disabled',mock=True,lock_released=True)
        class S(product.Supervisor):
            def __init__(self,p,out):super().__init__(p,out,ready_timeout=5,request_timeout=3 if cancel else 8,request_grace=1,root_limit=10);active['s']=self
        class Session(product.Session):
            # DO NOT override validate(), admission() or owned_visit(). That
            # omission in prior tests allowed this lifecycle defect to escape.
            def verify_libraries(self):return dict(scope='LLM_DOUBLE')
            def monitor(self):self.halt.wait()
        if old:
            # Execute the sealed historical Python function, not a synthetic
            # approximation. Its admission() invokes the real old C binary.
            source=REAL_RUN(['git','show','36e5ae74ca40e7a1a700a68ad908f390ae64ad42:new-a-workspace/tools/integration_v2/policy_research/product.py'],capture_output=True,text=True,check=True).stdout
            tree=ast.parse(source);cls=next(n for n in tree.body if isinstance(n,ast.ClassDef)and n.name=='Session');fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef)and n.name=='validate')
            namespace=dict(product.__dict__);exec(compile(ast.Module(body=[fn],type_ignores=[]),'<sealed-historical-validate>','exec'),namespace)
            def old_validate(self):
                namespace['metadata']=metadata
                return namespace['validate'](self)
            Session.validate=old_validate
        def metadata(cp):return read(cp/'research.json'),m
        def privileged_run(cmd,**kw):
            if cmd[:3]==['/usr/bin/sudo','-k','-n']:
                if cmd[-1]in ['programs','links']:
                    log=(active['s'].out/'checkpoint/loader.log').read_text()if active else''
                    ids=re.findall(r'^TOPOLOGY_DIRECT_OBJECT_IDENTITY: (.+)$',log,re.M)
                    values=[dict(id=v['id'],run_cnt=0,run_time_ns=0)for v in json.loads(ids[-1])['programs']]if ids and cmd[-1]=='programs'else[]
                    return subprocess.CompletedProcess(cmd,0,json.dumps(values),'')
                # Actual binary/process/arguments, returncode, stdout and stderr.
                return REAL_RUN(cmd[3:],**(kw|{'env':os.environ|{'SUDO_UID':str(os.getuid())}}))
            return REAL_RUN(cmd,**kw)
        def popen(cmd,**kw):
            if 'policy_research.cli'in cmd:return Controller(cmd,kw)
            if cmd[:3]==['/usr/bin/sudo','-k','-n']:
                cmd=cmd[3:];kw['env']=os.environ|{'SUDO_UID':str(os.getuid())}
            if cmd[0]=='taskset':
                cp=active['s'].out/'checkpoint';token=active['s'].b.token
                prefix=['taskset','-c',','.join(map(str,test.fixture.e['cpus']))]
                if variant!='C':prefix += [str(BUILD/'child-double'),'--phase-register-socket','@cdh-'+token,'--']
                cmd=prefix+[str(run_bin/'llama-server'),'--port',cmd[cmd.index('--port')+1]]
                kw['env']=kw['env']|dict(H_TEST_SCX=str(test.fixture.scx),H_TEST_MAP=str(root/'run'/token/'h-map'),CDH_POLICY='C'if variant=='C'else'H',H_TEST_FAULT='hang-http'if cancel else fault,H_TEST_CONTROLLER=str(os.getpid()),FIRST_PREFILL_KERNEL_DOUBLE='1'if variant=='F'else'0')
            return REAL_POPEN(cmd,**kw)
        kernel_scheduler=os.sched_getscheduler
        def scheduler(tid):
            # Only the registered mock server's kernel SCHED_EXT property is
            # doubled; owner/Guard C code still checks real SCHED_OTHER.
            try:
                if variant!='C'and Path('/proc',str(tid),'exe').resolve()==run_bin/'llama-server':return 7
            except FileNotFoundError:pass
            return kernel_scheduler(tid)
        def sampler(path,*args):Path(path).write_text('{"ready":true}\n') # time/host seam only
        try:
            with contextlib.ExitStack()as stack:
                changes=[(os,'sched_getscheduler',scheduler),(product,'Session',Session),(product,'metadata',metadata),(assets,'verify',lambda *a,**k:m),(product.BASE_SESSION,'validate',lambda self:setattr(self,'manifest',hmanifest)),(subprocess,'run',privileged_run),(subprocess,'Popen',popen),(session,'readiness',sampler),(session,'Client',lambda *a,**k:Client(*a,**k,expected_peer_uid=os.getuid())),(runtime,'verify_effective',lambda *a:{}),(scx,'SCHED_EXT',self.fixture.scx)]
                for obj,key,value in changes:stack.enter_context(patch.object(obj,key,value))
                sup=S(P(config),out)
                if cancel:
                    import threading
                    timer=threading.Timer(.7,lambda:os.kill(os.getpid(),signal.SIGINT));timer.start()
                try:report=sup.run()
                finally:
                    if cancel:timer.cancel()
            shutil.copytree(out,OUT/out.name)
            if old:
                self.assertEqual(report['primary_error']['stage'],'PRODUCT_REQUEST');self.assertIn('ACTIVE_OR_PARTIAL_INSTALL',report['primary_error']['message']);self.assertFalse((out/'checkpoint/server.log').exists())
                self.assertTrue(report['cleanup_errors']if cleanup_error else report['exit_codes']['loader']==0)
            elif cancel or fault!='none'or loader_fail:self.assertEqual(report['status'],'H_ONE_TERMINAL_FAILED')
            else:
                self.assertEqual(report['status'],'H_ONE_TERMINAL_FUNCTIONAL_PASS',report);self.assertEqual(report['result']['variant'],variant)
                records=[read(p)for p in (out/'checkpoint').glob('research-owned-*.json')];self.assertEqual(len(records),4)
                self.assertTrue(all(r['returncode']==0 for r in records));self.assertEqual(int((root/'run/quota').read_text()),used+1)
                self.assertEqual(len(read(out/'checkpoint/summary.json')['rows']),3)
                if variant!='C':
                    seen=[tuple(map(int,x))for x in re.findall(r'FIRST_CALL_GATE_DOUBLE: gen=(\d+) ordinal=(\d+) gate=(\d+) first=(\d+)',(out/'checkpoint/server.log').read_text())]
                    tag=1<<62;self.assertEqual(seen,[(g,n,(g<<1)|1|(tag if variant=='F'and n==1 else 0),int(variant=='F'and n==1))for g in [1,2,3]for n in [1,2]])
            return report
        finally:
            for child in active.get('s',type('X',(),{'children':{}})()).children.values():
                if child.poll()is None:child.send_signal(signal.SIGTERM);child.wait(timeout=6)
    def test_actual_old_broker_supervisor_CLI_failure_and_new_C_H_F_R_two_visits(self):
        self.connected('C',old=True,cleanup_error=True)
        for v in ['C','H','F','R','C','H','F','R']:self.connected(v)
    def test_server_failure_and_ctrl_c_reap_owned_broker(self):
        r=self.connected('F',fault='post503');self.assertIn('POST /completion',r['primary_error']['message'])
        self.connected('C',cancel=True)
        self.connected('F',cancel=True)
    def test_actual_loader_failure_blocks_server_and_releases_admission(self):
        r=self.connected('R',loader_fail=True)
        self.assertEqual(r['primary_error']['stage'],'WAIT_READY');self.assertNotEqual(r['exit_codes']['loader'],0)
        self.assertEqual(call(self.broker,'status').returncode,0);self.assertEqual((self.broker/'run/quota').read_text(),'1\n')



def compile_context_loaders(out):
    # Preserve the real broker's clearenv(). Only kernel-double map/state paths
    # are derived from the real diagnostics argv, without passing test env to root.
    inc=out/'full';source=inc/'test.c';s=source.read_text()
    helper=r'''
static char *fixture_env(const char *name){
 static char map[4096],state[4096];char args[16384];int fd=open("/proc/self/cmdline",O_RDONLY);if(fd<0)return NULL;ssize_t n=read(fd,args,sizeof args-1);close(fd);if(n<=0)return NULL;args[n]=0;
 char *path=NULL;for(ssize_t i=0;i<n;){char*p=args+i;size_t z=strlen(p);i+=(ssize_t)z+1;if(!strcmp(p,"--diagnostics-output")&&i<n){path=args+i;break;}}
 if(!path)return NULL;char *last=strrchr(path,'/');if(!last)return NULL;*last=0;
 if(!strcmp(name,"H_TEST_MAP")){if(strlen(path)+7>=sizeof map)return NULL;strcpy(map,path);strcat(map,"/h-map");return map;}
 if(!strcmp(name,"H_TEST_SCX")){char *run=strstr(path,"/run/");if(!run)return NULL;*run=0;last=strrchr(path,'/');if(!last)return NULL;*last=0;if(strlen(path)+5>=sizeof state)return NULL;strcpy(state,path);strcat(state,"/scx");return state;}
 return getenv(name);
}
#define getenv fixture_env
'''
    s=s.replace('#include "loader.c"',helper+'\n#include "loader.c"')
    # These messages represent the doubled kernel attach/detach event only.
    s=s.replace('set_state("enabled");return(void*)3;', 'set_state("enabled");fprintf(stderr,"sched_ext enabled (partial) KERNEL_DOUBLE\\n");return(void*)3;')
    s=s.replace('if(p==(void*)3)set_state("disabled");','if(p==(void*)3){set_state("disabled");fprintf(stderr,"sched_ext disabled (unregistered from user space) KERNEL_DOUBLE\\n");}')
    source.write_text(s)
    deps=runtime.SOURCE/'examples/gguf-hash/deps/sha256';wrapped=['bpf_object__load','bpf_map__fd','bpf_map_update_elem','bpf_map_lookup_elem','bpf_program__fd','bpf_prog_get_info_by_fd','bpf_map__attach_struct_ops','bpf_program__attach_uprobe_opts','bpf_link__destroy']
    for variant in 'HFR':
        obj=Path(read(STAGE/'manifest.json')['borrowed']['h']['root'])/'h.bpf.o'if variant=='H'else STAGE/(variant+'.bpf.o')
        cmd=['cc','-std=gnu11','-O2','-g','-Wall','-Wextra','-Werror','-Wno-unused-function','-Wno-misleading-indentation',*['-I'+str(p)for p in [inc,build.NATIVE,runtime.WORKSPACE/'scheduler/include',scx.CODE,deps,deps.parent]],'-DNEW_A_DIAGNOSTICS','-DBPF_OBJECT_PATH='+json.dumps(str(obj)),'-DRUNTIME_OBJECT_SHA256='+json.dumps(sha(obj)),'-DRUNTIME_POLICY="H"','-DH_DECODE_ELF='+json.dumps(str(out/'callback-double.so')),str(source),str(deps/'sha256.c'),'-lbpf','-lelf','-lz',*['-Wl,--wrap='+n for n in wrapped],'-o',str(out/('full-loader-'+variant))]
        r=REAL_RUN(cmd,capture_output=True,text=True);require(r.returncode==0,r.stderr)

if __name__=='__main__':raise SystemExit(main())
