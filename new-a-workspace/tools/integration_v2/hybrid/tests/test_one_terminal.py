import json,os,shutil
from pathlib import Path
import signal,subprocess,sys,tempfile,time,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from one_terminal_support import supervise,read,MockProduct
from hybrid.one_terminal import Supervisor
HERE=Path(__file__).resolve().parent

class ProcessTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='h-one-test-');self.root=Path(self.temp.name);self.out=self.root/'attempt'
    def tearDown(self):
        evidence=os.environ.get('H_ONE_TEST_EVIDENCE')
        if evidence:
            target=Path(evidence)/self._testMethodName
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copytree(self.root,target)
        self.temp.cleanup()
    def run_case(self,case):
        result=supervise(case,self.out)
        self.assertTrue(all(not Path(f'/proc/{pid}').exists() for pid in result['owned_pids'].values()))
        if (self.out/'mock-child.json').exists():
            pid=read(self.out/'mock-child.json')['pid'];self.assertFalse(Path(f'/proc/{pid}').exists())
        self.assertFalse((self.out/'checkpoint/mock.sock').exists())
        self.assertTrue(result['mock'])
        return result
    def test_success_real_pipeline_receipt_owner_generations_and_reap(self):
        r=self.run_case('success');self.assertEqual(r['status'],'H_ONE_TERMINAL_FUNCTIONAL_PASS')
        self.assertEqual((self.out/'checkpoint/loader-exit.txt').read_text(),'0 0\n')
        self.assertTrue(read(self.out/'mock-stop.json')['owner_alive'])
        self.assertEqual(read(self.out/'mock-stop.json')['message'],'STOP')
        self.assertEqual([read(self.out/f'mock-generation-{n}.json')['generation'] for n in [1,2,3]],[1,2,3])
    def test_check_only_has_no_auth_loader_or_requests(self):
        r=self.run_case('check-only');self.assertEqual(r['status'],'ONE_TERMINAL_PREPARATION_PASS_NO_LOAD')
        self.assertNotIn('authentication',r['exit_codes']);self.assertNotIn('loader',r['owned_pids'])
    def test_check_only_pending_receipt_never_authenticates_or_claims_functional_pass(self):
        backend=MockProduct('check-only');backend.pending_update=True
        result=Supervisor(backend,self.out).run(check_only=True)
        self.assertEqual(result['status'],'ONE_TERMINAL_CONTROLLER_UPDATE_REQUIRED_NO_LOAD')
        self.assertIsNone(result['primary_error']);self.assertEqual(result['owned_pids'],{})
    def test_product_resource_factory_uses_actual_resolver_and_strict_host_defaults(self):
        from hybrid.one_terminal import Product
        from unittest.mock import patch
        import runtime
        sys.path.insert(0,str(runtime.TOPOLOGY))
        from test_hybrid import detect
        import profiles
        topology=detect()
        original=Path.read_text
        cpuinfo='\n\n'.join(f'processor: {cpu}\nflags: avx avx2 fma f16c sse4_2'for cpu in topology['portable_plan']['snapshot']['usable_cpus'])
        def text(path,*a,**kw):return cpuinfo if str(path)=='/proc/cpuinfo' else original(path,*a,**kw)
        product=Product.__new__(Product);product.runtime=runtime
        product.manifest=dict(engine=dict(backend='openmp',markers='all',r_route='semantic-prefill-reference'))
        with patch.object(runtime,'detect',return_value=(topology,profiles)),patch.object(Path,'read_text',text):
            effective=product.resource_configuration()
        self.assertEqual((effective['threads'],effective['batch_threads'],effective['threads_http']),(4,8,8))
        self.assertFalse(effective['relaxed_host_checks'])
        self.assertEqual(effective['transport'],'scalar');self.assertEqual(effective['policy'],'phase-fixed')
    def test_preparation_failure_no_child(self):
        r=self.run_case('preparation-failure');self.assertEqual(r['primary_error']['stage'],'PREPARATION');self.assertEqual(r['owned_pids'],{})
    def test_prepare_command_exit_is_preserved(self):
        r=self.run_case('prepare-failure');self.assertEqual(r['exit_codes']['prepare'],11);self.assertNotIn('loader',r['owned_pids'])
    def test_preflight_failure_does_not_authenticate_or_load(self):
        r=self.run_case('preflight-failure');self.assertEqual(r['exit_codes']['preflight-before-auth'],12);self.assertNotIn('authentication',r['owned_pids'])
    def test_authentication_failure_no_load_no_retry(self):
        r=self.run_case('auth-failure');self.assertEqual(r['exit_codes']['authentication'],13);self.assertNotIn('loader',r['owned_pids'])
    def test_postauth_preflight_failure_does_not_load(self):
        r=self.run_case('postauth-failure');self.assertEqual(r['exit_codes']['preflight-after-auth'],12);self.assertNotIn('loader',r['owned_pids'])
    def test_expiry_at_load_does_not_start_requests_or_retry(self):
        r=self.run_case('auth-expired-at-load');self.assertEqual(r['exit_codes']['loader'],18);self.assertNotIn('controller',r['owned_pids'])
        events=[json.loads(line) for line in (self.out/'events.jsonl').read_text().splitlines()]
        self.assertEqual(sum(e['event']=='START' and e['name']=='loader' for e in events),1)
    def test_auth_and_root_children_have_same_parent_session_and_tty_scope(self):
        self.run_case('success');self.assertEqual(read(self.out/'auth-scope.json'),read(self.out/'root-scope.json'))
    def test_real_terminal_scope_is_preserved_across_auth_and_load_children(self):
        import fcntl,pty,termios,select
        master,slave=pty.openpty()
        def controlling_terminal():
            os.setsid();fcntl.ioctl(slave,termios.TIOCSCTTY,0)
        process=subprocess.Popen([sys.executable,'-B',str(HERE/'one_terminal_driver.py'),'success',str(self.out)],
                                 stdin=slave,stdout=slave,stderr=slave,preexec_fn=controlling_terminal)
        os.close(slave)
        try:
            deadline=time.monotonic()+8
            while process.poll() is None and time.monotonic()<deadline:
                if select.select([master],[],[],.02)[0]:
                    try:os.read(master,65536)
                    except OSError:pass
            self.assertEqual(process.wait(timeout=2),0)
            scope=read(self.out/'auth-scope.json')
            self.assertTrue(scope['stdin_isatty']);self.assertNotEqual(scope['tty_nr'],'0')
            self.assertEqual(scope,read(self.out/'root-scope.json'))
        finally:
            if process.poll() is None:process.kill();process.wait()
            os.close(master)
    def test_loader_failure_no_controller(self):
        r=self.run_case('loader-failure');self.assertEqual(r['exit_codes']['loader'],17);self.assertNotIn('controller',r['owned_pids'])
    def test_missing_ready_does_not_start_requests(self):
        r=self.run_case('missing-ready');self.assertIn('readiness timeout',r['primary_error']['message']);self.assertNotIn('controller',r['owned_pids'])
    def test_missing_guard_does_not_start_requests(self):
        r=self.run_case('missing-guard');self.assertEqual(r['primary_error']['stage'],'WAIT_READY');self.assertNotIn('controller',r['owned_pids'])
    def test_wrong_object_identity_fail_closed(self):
        r=self.run_case('wrong-identity');self.assertIn('object differs',r['primary_error']['message']);self.assertNotIn('controller',r['owned_pids'])
    def test_controller_failure_preserves_actual_exit_and_cleanup(self):
        r=self.run_case('request-failure');self.assertEqual(r['exit_codes']['controller'],23);self.assertEqual(read(self.out/'checkpoint/failure.json')['primary'],'PRIMARY_REQUEST_FAILURE');self.assertEqual(r['status'],'H_ONE_TERMINAL_FAILED')
    def test_request_timeout_graceful_interrupt_and_reap(self):
        r=self.run_case('request-timeout');self.assertIn('time limit',r['primary_error']['message']);self.assertEqual(r['exit_codes']['controller'],130)
    def test_first_error_and_subsequent_cleanup_error_both_preserved(self):
        r=self.run_case('cleanup-failure');self.assertIn('PRIMARY_REQUEST_FAILURE',r['primary_error']['message']);self.assertTrue(any('MOCK_LINK_CLEANUP_ERROR' in x['message'] for x in r['cleanup_errors']))
    def test_cache_failure_does_not_become_pass(self):
        r=self.run_case('cache-failure');self.assertEqual(r['primary_error']['stage'],'RAW_AUDIT');self.assertEqual(r['status'],'H_ONE_TERMINAL_FAILED')
    def test_attempt_cannot_be_reused_or_overwritten(self):
        self.run_case('success');before=(self.out/'supervisor-result.json').read_bytes()
        with self.assertRaises(FileExistsError):supervise('success',self.out)
        self.assertEqual((self.out/'supervisor-result.json').read_bytes(),before)
    def spawn_driver(self,case):
        self.log=(self.root/'driver.log').open('w')
        return subprocess.Popen([sys.executable,'-B',str(HERE/'one_terminal_driver.py'),case,str(self.out)],stdout=self.log,stderr=subprocess.STDOUT,start_new_session=True)
    def wait_for(self,name,process):
        deadline=time.monotonic()+5
        while not (self.out/name).exists():
            self.assertIsNone(process.poll(),(self.root/'driver.log').read_text())
            self.assertLess(time.monotonic(),deadline);time.sleep(.01)
    def signal_case(self,number):
        p=self.spawn_driver('ctrl-c' if number==signal.SIGINT else 'sigterm')
        try:
            self.wait_for('controller-started.json',p);os.kill(p.pid,number)
            self.assertEqual(p.wait(timeout=8),1)
            result=read(self.out/'supervisor-result.json');self.assertEqual(result['signal'],number)
            self.assertEqual(result['primary_error']['type'],'Cancelled')
            self.assertTrue(all(not Path(f'/proc/{pid}').exists() for pid in result['owned_pids'].values()))
            self.assertFalse(Path(f"/proc/{read(self.out/'mock-child.json')['pid']}").exists())
        finally:
            if p.poll() is None:p.kill();p.wait()
            self.log.close()
    def test_real_supervisor_sigint_cleans_process_tree(self):self.signal_case(signal.SIGINT)
    def test_real_supervisor_sigterm_cleans_process_tree(self):self.signal_case(signal.SIGTERM)
    def test_sigint_before_ready_does_not_start_controller(self):
        p=self.spawn_driver('delayed-ready')
        try:
            self.wait_for('checkpoint/loader.log',p)
            os.kill(p.pid,signal.SIGINT)
            self.assertEqual(p.wait(timeout=8),1)
            result=read(self.out/'supervisor-result.json')
            self.assertEqual(result['primary_error']['type'],'Cancelled')
            self.assertNotIn('controller',result['owned_pids'])
            self.assertTrue(all(not Path(f'/proc/{pid}').exists() for pid in result['owned_pids'].values()))
        finally:
            if p.poll() is None:p.kill();p.wait()
            self.log.close()
    def test_loader_failure_does_not_interrupt_in_progress_product_cleanup(self):
        p=self.spawn_driver('drain-after-root-failure')
        try:
            self.wait_for('cleanup-in-progress.json',p)
            self.wait_for('checkpoint/loader-exit.txt',p)
            events=[json.loads(line)for line in (self.out/'events.jsonl').read_text().splitlines()]
            self.assertFalse(any(e['event']=='SIGNAL' and e['name']=='controller' for e in events))
            (self.out/'release-cleanup').touch()
            self.assertEqual(p.wait(timeout=8),1)
            result=read(self.out/'supervisor-result.json')
            self.assertIn('PRIMARY_REQUEST_FAILURE',result['primary_error']['message'])
            self.assertEqual(result['exit_codes']['controller'],23)
            self.assertEqual(result['exit_codes']['loader'],19)
            self.assertEqual(read(self.out/'checkpoint/cleanup.json')['status'],'PASS')
        finally:
            if p.poll() is None:p.kill();p.wait()
            self.log.close()
    def test_delayed_readiness_not_fixed_sleep(self):
        p=self.spawn_driver('delayed-ready')
        try:
            self.wait_for('checkpoint/loader.log',p)
            time.sleep(.25)
            self.assertFalse((self.out/'controller-started.json').exists())
            (self.out/'release-ready').touch()
            self.assertEqual(p.wait(timeout=8),0,(self.root/'driver.log').read_text())
        finally:
            if p.poll() is None:p.kill();p.wait()
            self.log.close()

if __name__=='__main__':unittest.main(verbosity=2)
