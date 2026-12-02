# SPDX-License-Identifier: GPL-2.0
"""Nonprivileged campaign -> actual supervisor -> official CLI -> C/HTTP integration.

Only root/kernel authority, host sampling time, and LLM computation are doubles.
The generated D Loader includes its real ELF/hash/map/init/identity path. H uses
its actual native lifecycle and Python control client. No sudo command executes.
"""
import contextlib,json,os,re,shutil,signal,subprocess,sys,tempfile,time,unittest,uuid
from pathlib import Path
from unittest.mock import patch
import runtime,scx
from hybrid import session as h,build
from hybrid.client import Client
from . import campaign,backend,session,analysis

class ForkController:
    """A real controller process inheriting explicit kernel-authority seams."""
    def __init__(self,command,kwargs):
        self.returncode=None;sys.stdout.flush();sys.stderr.flush();self.pid=os.fork()
        if self.pid==0:
            try:
                if kwargs.get('start_new_session'):os.setsid()
                if kwargs.get('stdout')is not None:os.dup2(kwargs['stdout'].fileno(),1);os.dup2(1,2)
                from .cli import main
                action=next(x for x in command if x in ['cdh-session-run','chn-session-run']);argv=command[command.index(action):];argv[0]='cdh-session-run';rc=main(argv)
            except BaseException:
                import traceback;traceback.print_exc();rc=1
            sys.stdout.flush();sys.stderr.flush();os._exit(rc)
    def poll(self):
        if self.returncode is None:
            got,s=os.waitpid(self.pid,os.WNOHANG)
            if got:self.returncode=os.waitstatus_to_exitcode(s)
        return self.returncode
    def wait(self,timeout=None):
        end=time.monotonic()+(timeout or 30)
        while self.poll()is None:
            if time.monotonic()>end:raise subprocess.TimeoutExpired('fork controller',timeout)
            time.sleep(.01)
        return self.returncode
    def send_signal(self,n):os.kill(self.pid,n)

class ConnectedCampaignTests(unittest.TestCase):
    def test_actual_campaign_supervisor_loader_cli_six_functional_and_one_block_then_resume(self):
        self.connected()
    def test_actual_campaign_stops_at_d_original_failure_no_h_or_requests(self):
        self.connected(before=True)
    def connected(self,before=False,policies="CDH"):
        from . import tests
        fixture=tests.ConnectionTests();fixture.setUp();base=fixture.out;state=fixture.scx;ROOT=tests.BUILD
        original_popen=tests.REAL_POPEN;active={};calls=[];test=self
        try:
            path=base/'protocol.json';c=dict(path=str(path),worktree=str(runtime.WORKSPACE.parent),head='MOCK',branch='MOCK',stage=str(base),engine=str(base),model='/MOCK_MODEL',host=dict(settings={}),effective=fixture.e,schedule=campaign.schedule(),limits=campaign.LIMITS)
            h.save(path,c);h.save(base/'protocol.sha256.json',dict(sha256=h.sha(path)))
            m=dict(install_root=str(base),h_installation=str(base),h_manifest_sha256='MOCK')
            dsha=h.sha(ROOT/'D.bpf.o');h.save(base/'manifest.json',dict(install_root=str(base),files={'d.bpf.o':dsha,**({'n.bpf.o':h.sha(ROOT/'N.bpf.o')}if policies=='CHN'else{})}))
            class Product(backend.ComparisonProduct):
                mock=True
                def __init__(self,config):super().__init__(config,require_terminal=False)
                def validate(self,out):
                    self.manifest=dict(files={'h.bpf.o':'MOCK_KERNEL_NOT_LOADED'});self.pending_update=False
                    cp=out/'checkpoint';cp.mkdir();self.cp=cp
                    (cp/'scx-path').write_text(str(state));shutil.copyfile(base/'guard.bin',cp/'guard.bin')
                    e=fixture.e|dict(scheduler='SCHED_OTHER'if self.policy=='C'else'SCHED_EXT')
                    h.save(cp/'checkpoint.json',dict(policy=self.policy,installation=str(base),effective=e,model='/MOCK_MODEL',socket='@cdh-connected-'+self.token,host={}))
                    h.save(cp/'comparison.json',dict(extension=str(base),token=self.token,policy=self.policy));calls.append(self.c['visit_id'])
                def check_prepared(self,out):test.assertTrue((out/'checkpoint/checkpoint.json').exists())
                def prepare_command(self,out,owner):return ['/usr/bin/true']  # root trust/checkpoint authority only
                def preflight_command(self,out):return ['/usr/bin/true']
                def authentication_command(self,out):return ['/usr/bin/true']
                def loader_command(self,out):
                    policy=self.policy;cp=out/'checkpoint';env=os.environ.copy();env.update(H_TEST_SCX=str(state),H_TEST_MAP=str(cp/'map'),CDH_POLICY=policy)
                    # The real C broker's /dev/kmsg authority is the sole C root seam.
                    if policy=='C':
                        code="import signal,time;signal.signal(signal.SIGTERM,lambda n,f:exit(0));print('CDH_LINUX_GUARD_READY',flush=True);time.sleep(20)"
                        return [sys.executable,'-c',code]
                    exe='loader-D-before'if before and policy=='D'else'lifecycle-'+policy
                    cmd=[str(ROOT/exe),*(['--topology',str(base/'topology.bin'),'--diagnostics-output',str(cp/'D-diagnostics.json')]if policy in ['D','N']else[]),'--phase-uid',str(os.getuid()),'--phase-register-socket','@cdh-connected-'+self.token,'--server-exe',str(fixture.bin/'llama-server'),'--marker-elf',str(ROOT/'callback-double.so'),'--guard-domain',str(base/'guard.bin')]
                    return ['/usr/bin/env',*[k+'='+v for k,v in env.items()if k in ['H_TEST_SCX','H_TEST_MAP','CDH_POLICY']],*cmd]
                def controller_command(self,out):return ['bash',str(runtime.WORKSPACE/'scripts/integration_v2.sh'),'chn-session-run'if policies=='CHN'else'cdh-session-run','--checkpoint',str(out/'checkpoint')]
                def observe_owned(self,out,pid):pass # virtual SCHED_EXT authority only
                def orphan_cleanup(self,out):return []
                def cleanup_audit(self,out,controller_started,loader_started):
                    test.assertEqual(state.read_text(),'disabled');test.assertEqual((out/'checkpoint/loader-exit.txt').read_text().split(),['0','0'])
                    if controller_started:test.assertEqual(h.read(out/'checkpoint/cleanup.json'),dict(status='PASS',errors=[]))
                    return dict(sched_ext='disabled',mock=True)
            class Supervisor(backend.ComparisonSupervisor):
                def __init__(self,p,out):super().__init__(p,out,ready_timeout=3,request_timeout=6,root_limit=8);active['sup']=self
                def collect(self):
                    if all(n in self.children and self.children[n].poll()is not None for n in ['loader','tee']):
                        cp=self.out/'checkpoint';log=(cp/'loader.log').read_text()
                        if self.b.policy in ['H','N']and not (cp/'scheduler-stats.json').exists()and'H_TERMINAL_STATE: 'in log:
                            term=json.loads(re.findall(r'^H_TERMINAL_STATE: (.+)$',log,re.M)[0]);h.save(cp/'scheduler-stats.json',dict(hybrid_control=term,hybrid_links_errors=0,hybrid_links_attached=2,hybrid_links_closed=2,events_export_error=0,cpus=[dict(mask_violations=0,tracking_failures=0,events_dropped=0)],live_monitor=dict(status='PASS',failures=0),hybrid_choices=[dict(prefill_x_attempts=1,prefill_x_successes=1,decode_x_attempts=0,inactive_x_attempts=0)]))
                    super().collect()
            class Session(session.ComparisonSession):
                def validate(self):pass # virtual root installation/map/policy authority only
                def verify_libraries(self):return dict(kernel_llm='DOUBLE_NOT_VERIFIED')
                def monitor(self):self.halt.wait()
            def popen(cmd,**kw):
                if 'cdh-session-run'in cmd or 'chn-session-run'in cmd:return ForkController(cmd,kw)
                if cmd[0]=='taskset':
                    cp=active['sup'].out/'checkpoint';policy=active['sup'].b.policy
                    prefix=['taskset','-c',','.join(map(str,fixture.e['cpus']))]
                    if policy!='C':prefix += [str(ROOT/'child-double'),'--phase-register-socket',h.read(cp/'checkpoint.json')['socket'],'--']
                    cmd=prefix+[str(fixture.bin/'llama-server'),'--port',cmd[cmd.index('--port')+1]]
                    kw['env']=kw['env']|dict(H_TEST_SCX=str(state),H_TEST_MAP=str(cp/'map'),CDH_POLICY=policy,H_TEST_FAULT='none',H_TEST_CONTROLLER=str(os.getpid()))
                return original_popen(cmd,**kw)
            def fixed_stop(cmd,**kw):
                test.assertEqual(cmd[:3],['/usr/bin/sudo','-k','-n']);sup=active['sup']
                if cmd[-2]=='stop':
                    # Controller child cannot reap parent's loader; kill by pinned Popen PID in inherited authority seam.
                    os.kill(sup.children['loader'].pid,signal.SIGTERM)
                return subprocess.CompletedProcess(cmd,0,'','')
            def verify(cp,p,m,terminal):
                if p in ['H','N']:h.validate_terminal(h.read(cp/'scheduler-stats.json'),terminal)
                return dict(policy=p,kernel='DOUBLE_NOT_VERIFIED')
            def audit(out,cfg):
                s=h.read(out/'checkpoint/summary.json');test.assertEqual(s['status'],'CDH_SESSION_PASS');test.assertEqual(s['policy'],cfg['comparison_policy']);test.assertEqual(h.read(out/'checkpoint/cleanup.json')['status'],'PASS')
                rows=[]
                for r,role in zip(s['rows'],['warmup-1','warmup-2','measured'],strict=True):
                    test.assertEqual(r['response']['timings']['cache_n'],0);test.assertEqual(r['response']['tokens_evaluated'],920);test.assertEqual(r['response']['tokens_predicted'],128)
                    rows.append(dict(role=role,content_sha256='SAME_MOCK_OUTPUT',request_with_policy_control_ms=r['request_with_policy_control_ms'],http_ms=r['http_ms'],prefill_ms=1.,prefill_tps=920000.,decode_ms=1.,decode_tps=128000.))
                return dict(status='CDH_RAW_REVALIDATED',policy=s['policy'],rows=rows)
            def revalidate(out,contract,v):
                seal=h.read(out/'complete-seal.json');actual=campaign.tree(out);actual.pop('complete-seal.json');test.assertEqual(actual,seal['files']);return audit(out,h.read(out/'configuration.json'))
            def boundary(p,*a):Path(p).write_text('{"ready":true}\n')
            def readiness(p,*a):Path(p).write_text('{"ready":true}\n')
            with contextlib.ExitStack()as stack:
                for obj,name,value in [(campaign,'check',lambda p:(c,m)),(campaign,'observe_background_and_reject_conflicts',lambda o:None),(campaign,'install_if_needed',lambda *a:None),(campaign,'permissions_in_both_contexts',lambda *a:None),(h,'safe_boundary',lambda: test.assertEqual(state.read_text(),'disabled')),(h,'host',lambda cpus:c['host']),(h,'check_host',lambda *a:None),(campaign.session,'readiness',readiness),(backend,'ComparisonProduct',Product),(backend,'ComparisonSupervisor',Supervisor),(backend,'audit_visit',audit),(campaign,'revalidate',revalidate),(session,'ComparisonSession',Session),(scx,'SCHED_EXT',state),(subprocess,'Popen',popen),(subprocess,'run',fixed_stop),(session,'workers',lambda pid,e:[dict(affinity=sorted(os.sched_getaffinity(pid)),policy=0 if e['scheduler']=='SCHED_OTHER'else 7)]),(runtime,'verify_effective',lambda *a:{}),(session,'Client',lambda *a,**k:Client(*a,**k,expected_peer_uid=os.getuid())),(session,'verify_loader',verify),(backend,'stats_off',lambda *a:None)]:stack.enter_context(patch.object(obj,name,value))
                if before:
                    with self.assertRaisesRegex(RuntimeError,'functional-D-audit.*WAIT_READY'):campaign.run(path,segment='functional-audit')
                    test.assertEqual(calls,['functional-C-audit','functional-D-audit'])
                    failed=Path(h.read(base/'ledger.json')['attempts']['functional-D-audit'][0]);test.assertFalse((failed/'checkpoint/execution-started.json').exists());test.assertEqual(h.read(failed/'supervisor-result.json')['primary_error']['stage'],'WAIT_READY')
                else:
                    campaign.run(path,segment='functional-audit');campaign.run(path,resume=True,segment='functional-clean');campaign.run(path,resume=True,segment='block-1')
                    test.assertEqual(len(calls),9);test.assertEqual(calls[-3:],['block-1-'+p for p in policies])
                    before_count=len(calls);campaign.run(path,resume=True,segment='block-1');test.assertEqual(len(calls),before_count)
                    test.assertEqual(len(h.read(base/'ledger.json')['successes']),9)
            if os.environ.get('CDH_TEST_EVIDENCE'):shutil.copytree(base,Path(os.environ['CDH_TEST_EVIDENCE'])/('full-campaign-before'if before else'full-campaign-fixed'))
        finally:
            if os.environ.get('CDH_TEST_EVIDENCE'):
                dest=Path(os.environ['CDH_TEST_EVIDENCE'])/('connected-finally-'+uuid.uuid4().hex);shutil.copytree(base,dest)
            sup=active.get('sup')
            if sup:
                for child in sup.children.values():
                    if child.poll()is None:child.send_signal(signal.SIGTERM);child.wait(timeout=5)
            fixture.tearDown()
