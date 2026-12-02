# SPDX-License-Identifier: GPL-2.0
"""Real production start + official CLI + C lifecycle; kernel/LLM explicitly doubled."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import uuid

import runtime
from hybrid import session,cli
from hybrid.client import Client
BUILD=Path(os.environ['NEWA_H_TEST_BUILD'])
HERE=Path(__file__).resolve().parent
REAL_POPEN=subprocess.Popen

class StartupLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='h-startup-real-')
        self.out=Path(self.temp.name);self.native=self.tee=None
        self.scx=self.out/'mock-scx';self.scx.write_text('disabled')
        self.address='@startup-real-'+uuid.uuid4().hex
        self.bin=self.out/'engine/bin';self.bin.mkdir(parents=True)
        shutil.copyfile(BUILD/'startup-server',self.bin/'llama-server');(self.bin/'llama-server').chmod(0o700)
        for name in ['callback-double.so','libllama-server-impl.so']:(self.bin/name).symlink_to(BUILD/'callback-double.so')
        allowed=sorted(os.sched_getaffinity(0))
        self.e=dict(cpus=allowed,threads=4,batch_threads=8,threads_http=8,pool='roles',policy='phase-fixed',transport='scalar',mixed_prefill='off',adaptive=None,native_barrier='not-applicable',backend='openmp')
        session.save(self.out/'checkpoint.json',dict(installation=str(self.out),effective=self.e,model='/MOCK_NO_MODEL',socket=self.address))
        possible=runtime.cpu_list(Path('/sys/devices/system/cpu/possible').read_text().strip());online=runtime.cpu_list(Path('/sys/devices/system/cpu/online').read_text().strip())
        guard=struct.pack('<6IQ',0x4e415547,1,max(possible)+1,len(possible),os.getpid(),os.getuid(),session.scx.proc_start(os.getpid()))
        guard+=b''.join(bytes(int(c in group)for c in range(1024))for group in map(set,[possible,online,allowed,allowed]))
        (self.out/'guard.bin').write_bytes(guard);(self.out/'guard.bin').chmod(0o600)
    def tearDown(self):
        for process in [self.native,self.tee]:
            if process and process.poll() is None:process.terminate();process.wait(timeout=6)
        evidence=os.environ.get('NEWA_H_CONNECTION_EVIDENCE')
        if evidence:
            target=Path(evidence)/self._testMethodName
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copytree(self.out,target,symlinks=True)
        self.temp.cleanup()
    def factory(self,base,fault):
        test=self
        class RealStartup(base):
            def validate(self):
                # Root assets/kernel attach are doubles; OS registration below is real.
                if fault=='forever-loading':self.deadline=time.monotonic()+0.5
            def verify_libraries(self):return {'scope':'ELF_AND_CALLBACK_DSO_DOUBLE_NO_LLAMA'}
            def verify_loader(self,terminal):return {'scope':'KERNEL_OBJECT_AND_PROBES_NOT_RUN'}
            def monitor(self):self.halt.wait() # No sysfs instrumentation in this connection test.
            def cleanup(self):
                errors=super().cleanup()
                test.native.wait(timeout=6);test.tee.wait(timeout=3)
                log=(test.out/'loader.log').read_text()
                terminal=json.loads(re.findall(r'^H_TERMINAL_STATE: (.+)$',log,re.M)[0])
                closed=json.loads(re.findall(r'^TEST_LIFECYCLE_CLEANUP: (.+)$',log,re.M)[0])
                if closed['fd_before']!=closed['fd_after'] or closed['mapped'] or closed['control_fd']!=-1 or closed['decode_fd']!=-1:
                    errors.append('Actual userspace Loader FD/mapping cleanup failed: '+repr(closed))
                (test.out/'loader-exit.txt').write_text(f'{test.native.returncode} {test.tee.returncode}\n')
                session.save(test.out/'scheduler-stats.json',dict(mock_attachment_only=True,hybrid_control=terminal,
                    hybrid_links_errors=closed['call_links_errors'],hybrid_links_attached=closed['call_links_attached'],hybrid_links_closed=closed['call_links_closed'],events_export_error=0,
                    cpus=[dict(mask_violations=0,tracking_failures=0,events_dropped=0)],live_monitor=dict(status='PASS',failures=0),
                    hybrid_choices=[dict(decode_x_attempts=0,inactive_x_attempts=0,prefill_x_attempts=1,prefill_x_successes=0)]))
                return errors
        def popen(command,**kwargs):
            if command[0]=='taskset':
                port=command[command.index('--port')+1]
                command=['taskset','-c',','.join(map(str,test.e['cpus'])),str(BUILD/'child-authority-double'),
                         '--phase-register-socket',test.address,'--',str(test.bin/'llama-server'),'--port',port]
                kwargs['env']=kwargs['env']|dict(H_TEST_MAP=str(test.out/'map'),H_TEST_FAULT=fault,H_TEST_SCX=str(test.scx),H_TEST_CONTROLLER=str(os.getpid()))
            return REAL_POPEN(command,**kwargs)
        return RealStartup,popen
    def execute(self,base=None,fault='none'):
        env=os.environ|dict(H_TEST_MAP=str(self.out/'map'),H_TEST_SCX=str(self.scx))
        command=[str(BUILD/'lifecycle-double'),'--phase-uid',str(os.getuid()),'--phase-register-socket',self.address,
                 '--server-exe',str(self.bin/'llama-server'),'--marker-elf',str(BUILD/'callback-double.so'),'--guard-domain',str(self.out/'guard.bin')]
        self.native=REAL_POPEN(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=env)
        (self.out/'loader.log').touch(exist_ok=False)
        self.tee=REAL_POPEN(['tee','-a',str(self.out/'loader.log')],stdin=self.native.stdout,stdout=subprocess.DEVNULL);self.native.stdout.close()
        deadline=time.monotonic()+3
        while 'waiting for selected child' not in (self.out/'loader.log').read_text():
            self.assertIsNone(self.native.poll(),(self.out/'loader.log').read_text());self.assertLess(time.monotonic(),deadline);time.sleep(.01)
        target,popen=self.factory(base or session.SequentialSession,fault)
        real_execute=cli.execute_owned
        def control(*args,**kwargs):
            c=Client(*args,**kwargs,expected_peer_uid=os.getuid())
            if fault=='protocol':
                def bad_arm(role):
                    c.generation+=1
                    c.exchange('ARM',c.generation,'H2 ARM 1')
                c.arm=bad_arm
            return c
        with patch.object(runtime,'WORKSPACE',self.out),patch.object(runtime,'STATE',self.out/'state'),\
             patch.object(session.scx,'SCHED_EXT',self.scx),patch.object(session.subprocess,'Popen',side_effect=popen),\
             patch.object(session.os,'sched_getscheduler',return_value=7),patch.object(runtime,'verify_effective',return_value={}),\
             patch.object(session,'Client',side_effect=control),\
             patch.object(cli,'execute_owned',side_effect=lambda cp:real_execute(cp,session_factory=target)):
            # Actual official H CLI dispatcher -> execute_owned -> unchanged start/request/Client/cleanup.
            cli.main(['h-run','--checkpoint',str(self.out)])
    def terminal(self):return json.loads(re.findall(r'^H_TERMINAL_STATE: (.+)$',(self.out/'loader.log').read_text(),re.M)[0])
    def test_original_43fa_start_fails_503_then_loader_stop16_before_arm(self):
        import types
        original=subprocess.check_output(['git','-C',str(runtime.WORKSPACE),'show',
            '43fa7e4f2c9ddb40b50e86537b3f896ae5f380e1:new-a-workspace/tools/integration_v2/hybrid/session.py'],text=True)
        module=types.ModuleType('hybrid.original_session');exec(compile(original,'43fa7e4/session.py','exec'),module.__dict__)
        # Patch old module's Client/global kernel state only; its actual start/http implementation is retained.
        with patch.object(module,'Client',side_effect=lambda *a,**k:Client(*a,**k,expected_peer_uid=os.getuid())):
            with self.assertRaisesRegex(RuntimeError,'H HTTP 503'):self.execute(module.SequentialSession)
        state=self.terminal();self.assertEqual((state['abi'],state['first_error'],state['fault_event'],state['arms'],state['process_cookie']),(1,16,7,0,0))
        self.assertEqual(state['gate'],1<<63);self.assertEqual(state['prefill_enters'],0)
    def test_fixed_actual_start_registration_health_client_three_requests_and_stop(self):
        self.execute();state=self.terminal()
        self.assertEqual((state['arms'],state['disarms'],state['stops'],state['first_error']),(3,3,1,0))
        self.assertEqual(state['prefill_enters'],6);self.assertEqual(state['decode_enters'],3)
        records=[json.loads(line)for line in (self.out/'startup-health.jsonl').read_text().splitlines()]
        self.assertEqual([r['status']for r in records],[503,200])
        self.assertLess(records[-1]['monotonic_ns'],session.read(self.out/'h-control-001-arm.json')['before_monotonic_ns'])
        self.assertEqual(session.read(self.out/'summary.json')['status'],'H_CONTROLLED_SINGLE_REQUEST_PASS')
    def test_registered_inactive_callback_before_arm_is_not_error(self):
        self.execute(fault='inactive');state=self.terminal();self.assertEqual(state['first_error'],0)
        self.assertEqual((state['inactive_enters'],state['inactive_returns']),(1,1))
    def test_other_503_is_fatal_not_a_readiness_state(self):
        with self.assertRaisesRegex(session.HTTPStatusError,'Other failure'):self.execute(fault='health503other')
        self.assertEqual(self.terminal()['arms'],0)
    def test_500_is_fatal(self):
        with self.assertRaisesRegex(session.HTTPStatusError,'HTTP 500'):self.execute(fault='health500')
    def test_completion_503_is_fatal_never_retried(self):
        with self.assertRaisesRegex(session.HTTPStatusError,'POST /completion'):self.execute(fault='post503')
        self.assertEqual(self.terminal()['arms'],1)
    def test_changed_cookie_is_rejected(self):
        with self.assertRaises(Exception):self.execute(fault='cookie')
        self.assertEqual(self.terminal()['first_error'],7)
    def test_server_early_exit_keeps_primary_error_and_no_arm(self):
        with self.assertRaises(Exception):self.execute(fault='early-exit')
        self.assertEqual(self.terminal()['arms'],0)

    def test_wrong_protocol_version_rejected_by_actual_c_service(self):
        with self.assertRaises(ValueError):self.execute(fault='protocol')
        state=self.terminal();self.assertEqual((state['first_error'],state['fault_event'],state['arms']),(15,8,0))
    def test_corrupt_abi_rejected_by_actual_first_arm(self):
        with self.assertRaises(ValueError):self.execute(fault='abi')
        state=self.terminal();self.assertEqual((state['first_error'],state['fault_event'],state['arms']),(3,2,0))
    def test_loading_cannot_extend_original_deadline(self):
        with self.assertRaisesRegex(RuntimeError,'deadline expired'):self.execute(fault='forever-loading')
        self.assertEqual(self.terminal()['arms'],0)
    def test_sigint_during_start_uses_real_product_cleanup(self):
        with self.assertRaisesRegex(InterruptedError,'signal 2'):self.execute(fault='cancel-before-ready')
        self.assertEqual(self.terminal()['arms'],0)
    def test_sigterm_during_start_uses_real_product_cleanup(self):
        with self.assertRaisesRegex(InterruptedError,'signal 15'):self.execute(fault='term-before-ready')
        self.assertEqual(self.terminal()['arms'],0)
