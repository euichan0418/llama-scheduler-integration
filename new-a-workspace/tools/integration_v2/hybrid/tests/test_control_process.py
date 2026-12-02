# SPDX-License-Identifier: GPL-2.0
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time
import threading
import unittest
import uuid

BUILD=Path(os.environ['NEWA_H_TEST_BUILD'])
from hybrid.client import Client,run_request


class ControlProcessTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='h-native-test-')
        self.path=Path(self.temp.name)
        self.address='@h-test-'+uuid.uuid4().hex
        self.target=subprocess.Popen([str(BUILD/'mock-target')],stdout=subprocess.DEVNULL)
        self.native=None
        self.client=None

    def start(self,fault=None,expected=None,register_pid=None):
        args=[str(BUILD/'loader-mock'),'--mock',self.address,str(expected or BUILD/'mock-target')]
        if fault:args.append(fault)
        self.native=subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        self.assertEqual(self.native.stdout.readline().strip(),'H_MOCK_READY_NO_BPF')
        s=socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET);s.settimeout(2)
        s.connect('\0'+self.address[1:]);pid=register_pid or self.target.pid
        s.sendall(f'REGISTER 1 {pid}'.encode());ack=s.recv(128).decode();s.close()
        return ack

    def connect(self):
        self.client=Client(self.address,dict(pid=self.target.pid),self.path,time.monotonic()+5,expected_peer_uid=os.getuid())
        return self.client

    def event(self,kind,arg,tid=None,cookie=123,process=456):
        c=self.client
        return c.exchange('MOCK',c.generation,
            f'MOCK {kind} {c.generation} {tid or self.target.pid} {cookie} {process} {arg}')

    def computation(self):
        self.event('PHASE',1)
        for _ in range(2):
            self.event('ENTER',4096);self.event('RETURN',0)
        self.event('PHASE',2)
        for _ in range(3):
            self.event('ENTER',4096);self.event('RETURN',0)
        return 'MOCK_HTTP_RESULT_NOT_INFERENCE'

    def test_full_three_request_lifecycle_and_stop(self):
        self.assertEqual(self.start(),f'ACK 1 {self.target.pid} 0')
        c=self.connect();boundaries=[]
        for role in ['warmup-1','warmup-2','measured']:
            result=run_request(c,role,self.computation,lambda:boundaries.append('before'),lambda:boundaries.append('after'))
            self.assertEqual(result,'MOCK_HTTP_RESULT_NOT_INFERENCE')
        c.stop();self.assertEqual(boundaries,['before','after']*3)
        saved=json.loads((self.path/'h-control-complete.json').read_text())
        self.assertEqual(saved['terminal']['arms'],3)
        self.assertEqual(saved['terminal']['disarms'],3)
        self.assertEqual(saved['terminal']['prefill_enters'],6)
        self.assertEqual(saved['terminal']['decode_enters'],9)
        self.assertEqual(saved['terminal']['first_error'],0)
        c.close();self.client=None
        self.target.terminate();self.target.wait(timeout=3)
        stdout,stderr=self.native.communicate(timeout=3)
        self.assertEqual(self.native.returncode,0,stderr+stdout)
        terminal=json.loads(stdout.split('H_MOCK_TERMINAL ',1)[1])
        self.assertEqual(terminal['stops'],1)

    def test_wrong_executable_registration_rejected(self):
        self.assertNotEqual(self.start(expected='/usr/bin/true'),f'ACK 1 {self.target.pid} 0')
        self.native.communicate(timeout=3);self.assertNotEqual(self.native.returncode,0)

    def test_product_client_rejects_actual_unprivileged_peer(self):
        self.start()
        with self.assertRaisesRegex(ValueError,'control peer UID'):
            Client(self.address,dict(pid=self.target.pid),self.path,time.monotonic()+5)

    def test_wrong_pid_rejected(self):
        self.assertNotEqual(self.start(register_pid=os.getpid()),f'ACK 1 {os.getpid()} 0')

    def test_runner_starttime_mismatch_rejected_by_real_ack(self):
        self.start();c=self.connect();c.server['starttime']=-1
        with self.assertRaisesRegex(ValueError,'starttime differs'):c.arm('measured')

    def test_runner_executable_mismatch_rejected_by_real_ack(self):
        self.start();c=self.connect();c.server['exe']='/usr/bin/true'
        with self.assertRaisesRegex(ValueError,'executable identity differs'):c.arm('measured')

    def test_missing_ack_and_first_error_preserved(self):
        self.start(fault='drop-arm-ack');c=self.connect()
        with self.assertRaises(TimeoutError):c.arm('measured')
        records=list(self.path.glob('h-control-*.json'));self.assertEqual(len(records),1)
        self.assertEqual(json.loads(records[0].read_text())['status'],'FAILED')

    def test_eof_without_stop_is_failure_and_only_target_cleaned(self):
        dev=subprocess.Popen([str(BUILD/'mock-target')],stdout=subprocess.DEVNULL)
        self.addCleanup(lambda:(dev.terminate()if dev.poll()is None else None,dev.wait(timeout=3)))
        self.start();c=self.connect();c.arm('measured');c.close();self.client=None
        stdout,stderr=self.native.communicate(timeout=3)
        self.assertNotEqual(self.native.returncode,0)
        self.assertGreater(json.loads(stdout.split('H_MOCK_TERMINAL ',1)[1])['first_error'],0)
        self.assertEqual(self.target.wait(timeout=3),-signal.SIGTERM)
        self.assertIsNone(dev.poll())

    def test_first_http_error_and_cleanup_error_both_preserved(self):
        self.start();c=self.connect()
        def fail():
            self.event('PHASE',1);self.event('ENTER',4096)
            raise RuntimeError('FIRST_HTTP_FAILURE')
        with self.assertRaisesRegex(RuntimeError,'FIRST_HTTP_FAILURE'):
            run_request(c,'measured',fail)
        record=json.loads((self.path/'h-request-001-errors.json').read_text())
        self.assertIn('FIRST_HTTP_FAILURE',record['primary'])
        self.assertIn('H command rejected',record['cleanup'])

    def test_target_exits_before_control_registration(self):
        self.start();self.target.terminate();self.target.wait(timeout=3)
        out,_=self.native.communicate(timeout=3);self.assertNotEqual(self.native.returncode,0)
        self.assertIn('H_MOCK_TERMINAL',out)

    def test_same_pid_exec_is_rejected_before_arm(self):
        self.start();c=self.connect()
        original=Path(f'/proc/{self.target.pid}/exe').resolve()
        self.target.send_signal(signal.SIGUSR1)
        deadline=time.monotonic()+2
        while Path(f'/proc/{self.target.pid}/exe').resolve()==original and time.monotonic()<deadline:
            time.sleep(0.01)
        self.assertNotEqual(Path(f'/proc/{self.target.pid}/exe').resolve(),original)
        with self.assertRaises((ValueError,ConnectionError)):c.arm('measured')
        self.native.communicate(timeout=3);self.assertEqual(self.native.returncode,71)

    def test_restarted_server_is_not_adopted_or_signalled(self):
        self.start();c=self.connect()
        self.target.terminate();self.target.wait(timeout=3)
        replacement=subprocess.Popen([str(BUILD/'mock-target')],stdout=subprocess.DEVNULL)
        try:
            with self.assertRaises((ValueError,ConnectionError)):c.arm('measured')
            self.native.communicate(timeout=3)
            self.assertNotEqual(self.native.returncode,0)
            self.assertIsNone(replacement.poll())
        finally:
            replacement.terminate();replacement.wait(timeout=3)

    def test_keyboard_interrupt_preserved(self):
        self.start();c=self.connect()
        with self.assertRaises(KeyboardInterrupt):
            run_request(c,'measured',lambda:(_ for _ in ()).throw(KeyboardInterrupt()))
        d=json.loads((self.path/'h-request-001-errors.json').read_text())
        self.assertIn('KeyboardInterrupt',d['primary'])

    def test_stop_proc_teardown_waits_for_same_pidfd_exit(self):
        self.start(fault='terminal-pin-race'); c=self.connect()
        run_request(c,'measured',self.computation); c.stop()
        timer=threading.Timer(0.05,self.target.terminate); timer.start()
        try:
            with self.assertRaises((ValueError,ConnectionError)):
                c.exchange('STATUS',c.generation)
            out,err=self.native.communicate(timeout=3)
        finally:
            timer.join()
        self.assertEqual(self.native.returncode,0,out+err)
        self.assertEqual(json.loads(out.split('H_MOCK_TERMINAL ',1)[1])['first_error'],0)

    def test_stop_identity_failure_without_pidfd_exit_is_rejected(self):
        self.start(fault='terminal-pin-race'); c=self.connect()
        run_request(c,'measured',self.computation); c.stop()
        with self.assertRaises((ValueError,ConnectionError,TimeoutError)):
            c.exchange('STATUS',c.generation)
        out,err=self.native.communicate(timeout=3)
        self.assertEqual(self.native.returncode,71,out+err)

    def tearDown(self):
        if self.client:self.client.close()
        if self.target.poll() is None:self.target.terminate()
        self.target.wait(timeout=3)
        if self.native:
            try:self.native.communicate(timeout=3)
            except subprocess.TimeoutExpired:
                self.native.terminate();self.native.communicate(timeout=3)
        self.temp.cleanup()
