# SPDX-License-Identifier: GPL-2.0
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import uuid

from hybrid import session
from hybrid.client import Client

HERE = Path(__file__).resolve().parent
BUILD = Path(os.environ['NEWA_H_TEST_BUILD'])


class MockAttachmentSession(session.SequentialSession):
    """Use real processes, HTTP, native H state, ACKs and production request flow.

    Probe events, SCHED_EXT and detached link statistics are attachment doubles.
    """
    fault = None
    captured = None

    def start(self):
        type(self).captured = self
        token = uuid.uuid4().hex
        self.headers = {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'}
        self.process = subprocess.Popen([sys.executable, '-B', str(HERE/'mock_http.py')],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            env=os.environ | {'MOCK_API_KEY': token}, start_new_session=True)
        self.pid = self.process.pid
        self.port = int(self.process.stdout.readline())
        address = '@integration-h-' + uuid.uuid4().hex
        self.native = subprocess.Popen([str(BUILD/'loader-mock'), '--mock', address, str(Path(sys.executable).resolve())],
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        assert self.native.stdout.readline().strip() == 'H_MOCK_READY_NO_BPF'
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
            channel.settimeout(2)
            channel.connect('\0' + address[1:])
            channel.sendall(f'REGISTER 1 {self.pid}'.encode())
            assert channel.recv(128).decode() == f'ACK 1 {self.pid} 0'
        self.client = Client(address, dict(pid=self.pid, starttime=session.scx.proc_start(self.pid),
                                         exe=str(Path(sys.executable).resolve())), self.out, self.deadline,
                             expected_peer_uid=os.getuid())

    def event(self, kind, value):
        c = self.client
        return c.exchange('MOCK', c.generation, f'MOCK {kind} {c.generation} {self.pid} 123 456 {value}')

    def verify_libraries(self):
        return dict(scope='HTTP_PROCESS_DOUBLE_NO_LLAMA_MODEL_OR_DSOS', actual_inference='NOT_RUN')

    def verify_loader(self, terminal):
        return dict(scope='ATTACH_AND_PROGRAM_IDS_MOCKED_NO_BPF', actual_attach='NOT_RUN')

    def http(self, method, endpoint, payload=None):
        self.event('PHASE', 1)
        self.event('ENTER', 4096)
        if self.fault == 'http':
            raise RuntimeError('PRIMARY_HTTP_FAILURE')
        if self.fault == 'cancel':
            raise KeyboardInterrupt('PRIMARY_CANCEL')
        result = super().http(method, endpoint, payload)
        self.event('RETURN', 0)
        self.event('PHASE', 2)
        self.event('ENTER', 4096)
        self.event('RETURN', 0)
        return result

    def cleanup(self):
        errors = super().cleanup()
        stdout, stderr = self.native.communicate(timeout=3)
        if self.native.returncode:
            print('NATIVE_MOCK_EXIT', self.native.returncode, stdout, stderr, file=sys.stderr)
        terminal = json.loads(stdout.split('H_MOCK_TERMINAL ', 1)[1])
        (self.out/'loader.log').write_text('MOCK_ATTACH_NO_BPF\ndisabled (unregistered from user space)\n')
        (self.out/'loader-exit.txt').write_text(f'{self.native.returncode} 0\n')
        session.save(self.out/'scheduler-stats.json', dict(mock_attachment_only=True, hybrid_control=terminal,
            hybrid_links_errors=0, hybrid_links_attached=2, hybrid_links_closed=2, events_export_error=0,
            cpus=[dict(mask_violations=0, tracking_failures=0, events_dropped=0)],
            live_monitor=dict(status='PASS', failures=0),
            hybrid_choices=[dict(decode_x_attempts=0, inactive_x_attempts=0, prefill_x_successes=0, prefill_x_attempts=1)]))
        if self.process.stdout:
            self.process.stdout.close()
            self.process.stderr.close()
        if self.fault == 'cleanup':
            errors.append('SECONDARY_CLEANUP_FAILURE')
        return errors


class SessionProcessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='integration-h-session-')
        self.out = Path(self.temp.name)
        session.save(self.out/'checkpoint.json', dict(installation=str(self.out), effective=dict(cpus=sorted(os.sched_getaffinity(0)))))
        MockAttachmentSession.fault = None

    def tearDown(self):
        self.temp.cleanup()

    def execute(self):
        # Scheduling class 7 is provided by the mocked attachment, not the host.
        with patch.object(session.os, 'sched_getscheduler', return_value=7):
            return session.execute(self.out, MockAttachmentSession)

    def test_real_three_request_flow_http_ack_stop_and_no_process_left(self):
        result = self.execute()
        self.assertEqual(result['status'], 'H_CONTROLLED_SINGLE_REQUEST_PASS')
        self.assertEqual(len(result['rows']), 3)
        proof = session.read(self.out/'h-control-complete.json')
        self.assertEqual(proof['roles'], ['warmup-1', 'warmup-2', 'measured'])
        self.assertEqual(proof['terminal']['arms'], 3)
        self.assertEqual(proof['terminal']['first_error'], 0)
        current = MockAttachmentSession.captured
        self.assertIsNotNone(current.native.returncode)
        self.assertIsNotNone(current.process.returncode)
        self.assertEqual(session.read(self.out/'cleanup.json')['status'], 'PASS')

    def test_failed_http_keeps_first_and_disarm_errors_without_retry(self):
        MockAttachmentSession.fault = 'http'
        with self.assertRaisesRegex(RuntimeError, 'PRIMARY_HTTP_FAILURE'):
            self.execute()
        self.assertIn('PRIMARY_HTTP_FAILURE', session.read(self.out/'failure.json')['primary'])
        errors = session.read(self.out/'h-request-001-errors.json')
        self.assertIn('H command rejected', errors['cleanup'])
        self.assertFalse((self.out/'measured-response.json').exists())
        with self.assertRaises(FileExistsError):
            self.execute()

    def test_cancel_closes_control_and_preserves_primary(self):
        MockAttachmentSession.fault = 'cancel'
        with self.assertRaisesRegex(KeyboardInterrupt, 'PRIMARY_CANCEL'):
            self.execute()
        self.assertIn('PRIMARY_CANCEL', session.read(self.out/'failure.json')['primary'])
        self.assertIsNotNone(MockAttachmentSession.captured.native.returncode)

    def test_cleanup_failure_is_not_success(self):
        MockAttachmentSession.fault = 'cleanup'
        with self.assertRaisesRegex(RuntimeError, 'cleanup failed'):
            self.execute()
        self.assertEqual(session.read(self.out/'cleanup.json')['status'], 'FAIL')
        self.assertFalse((self.out/'summary.json').exists())

    def test_complete_session_is_never_automatically_repeated(self):
        self.execute()
        with self.assertRaises(FileExistsError):
            self.execute()

    def test_control_eof_only_after_server_reaped(self):
        real_close = Client.close
        checked = []
        def close_after_reap(control):
            checked.append(MockAttachmentSession.captured.process.poll())
            real_close(control)
        with patch.object(Client, 'close', close_after_reap):
            self.execute()
        self.assertEqual(len(checked), 1)
        self.assertIsNotNone(checked[0])
