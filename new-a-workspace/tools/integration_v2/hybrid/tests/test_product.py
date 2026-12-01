# SPDX-License-Identifier: GPL-2.0
import copy
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from hybrid import build, client, session
import runtime


class ProductContractTests(unittest.TestCase):
    def valid_mode(self):
        return dict(backend='openmp', policy='phase-fixed', pool='roles', transport='scalar', mixed_prefill='off',
                    role_options=False, native_barrier='not-applicable', topology=dict(portable_plan=dict(architecture='INTEL_HYBRID')))

    def test_mode_contract_and_rejected_modes(self):
        value = self.valid_mode()
        session.validate_mode(value)
        for name, invalid in [('backend', 'cuda'), ('backend', 'native'), ('policy', 'pressure'),
                              ('pool', 'off'), ('transport', 'state'), ('mixed_prefill', 'head64'),
                              ('role_options', True), ('native_barrier', 'park'), ('parallel', 8)]:
            with self.subTest(name=name, invalid=invalid), self.assertRaises(RuntimeError):
                session.validate_mode(value | {name: invalid})

    def test_unknown_and_homogeneous_topology_not_claimed_supported(self):
        for architecture in ['HOMOGENEOUS', 'UNKNOWN']:
            value = self.valid_mode()
            value['topology']['portable_plan']['architecture'] = architecture
            with self.assertRaisesRegex(RuntimeError, 'Intel Hybrid'):
                session.validate_mode(value)

    def test_state_only_server_rejected_before_symbols_or_inference(self):
        with patch.object(runtime, 'verify_build', return_value=dict(backend='openmp', markers='state-only')):
            with self.assertRaisesRegex(RuntimeError, 'state-only'):
                build.server_contract(Path('/not-run'))

    def test_install_namespace_has_no_opt_or_user_specific_path(self):
        self.assertTrue(build.valid_install_root(build.INSTALL_BASE / ('h-' + 'a'*32)))
        for path in ['/opt/new-a-h', '/home/chan/bin/h-'+'a'*32, '/usr/local/libexec/llama-scheduler/../other',
                     '/usr/local/libexec/llama-scheduler/h-invalid']:
            self.assertFalse(build.valid_install_root(path))

    def test_power_change_and_throttle_not_ignored(self):
        base = dict(settings={'ac': ['1']}, throttle={'0/core': '1'})
        session.check_host(base, base)
        for now in [base | {'settings': {'ac': ['0']}}, base | {'throttle': {'0/core': '2'}}]:
            with self.assertRaises(RuntimeError):
                session.check_host(now, base)

    def test_first_error_survives_evidence_write_failure(self):
        original = RuntimeError('FIRST_REQUEST_ERROR')
        with patch.object(client, 'save', side_effect=OSError('DISK_WRITE_FAILURE')):
            client.save_preserving('/not-written', {'primary': str(original)}, original)
        self.assertIn('DISK_WRITE_FAILURE', original.__notes__[0])

    def test_deadline_does_not_extend_to_recover_a_missing_ack(self):
        c = client.Client.__new__(client.Client)
        c.clock, c.deadline = lambda: 100.0, 99.9
        with self.assertRaises(TimeoutError):
            c.remaining()

    def test_python310_secondary_evidence_error_keeps_original(self):
        original = RuntimeError('FIRST_ERROR')
        original.add_note = None
        with patch.object(client, 'save', side_effect=OSError('DISK_FAILED')):
            client.save_preserving('/not-written', {}, original)
        self.assertEqual(str(original), 'FIRST_ERROR')
        self.assertIn('DISK_FAILED', original.__notes__[0])

    def test_failed_client_cannot_arm_next_request(self):
        c = client.Client.__new__(client.Client)
        c.armed, c.stopped, c.failed = False, False, True
        with self.assertRaisesRegex(ValueError, 'safe request boundary'):
            c.arm('next')

    def test_poison_incomplete_calls_links_and_guards_rejected(self):
        terminal = dict(arms=3, disarms=3, stops=1, stopped=1, first_error=0, last_error=0,
                        error_count=0, gate=0, armed=0, call_depth=0)
        valid = dict(hybrid_control=terminal, hybrid_links_errors=0, hybrid_links_attached=2,
                     hybrid_links_closed=2, events_export_error=0, live_monitor=dict(status='PASS', failures=0),
                     cpus=[dict(mask_violations=0, tracking_failures=0, events_dropped=0)],
                     hybrid_choices=[dict(decode_x_attempts=0, inactive_x_attempts=0, prefill_x_successes=1, prefill_x_attempts=2)])
        session.validate_terminal(valid, terminal)
        for key in ['first_error', 'gate', 'armed', 'call_depth']:
            invalid = copy.deepcopy(valid)
            invalid['hybrid_control'][key] = 1
            with self.assertRaises(RuntimeError):
                session.validate_terminal(invalid, invalid['hybrid_control'])
        for key in ['hybrid_links_closed', 'hybrid_links_errors', 'events_export_error']:
            invalid = copy.deepcopy(valid)
            invalid[key] = 1
            with self.assertRaises(RuntimeError):
                session.validate_terminal(invalid, terminal)
        invalid = copy.deepcopy(valid)
        invalid['hybrid_choices'][0]['decode_x_attempts'] = 1
        with self.assertRaisesRegex(RuntimeError, 'scope'):
            session.validate_terminal(invalid, terminal)

    def test_install_never_runs_as_normal_user(self):
        with self.assertRaisesRegex(RuntimeError, 'administrator'):
            build.install(Path('/not-read'))


class BundleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='h-bundle-contract-')
        self.path = Path(self.temp.name)
        (self.path/'engine/bin').mkdir(parents=True)
        (self.path/'engine/bin/libtest.so.1.2').write_bytes(b'unit test bytes, not a runtime')
        (self.path/'engine/bin/libtest.so.1').symlink_to('libtest.so.1.2')
        (self.path/'engine/bin/libtest.so').symlink_to('libtest.so.1')
        self.manifest = dict(schema=1, status='COMPILED_NOT_LOADED', install_root=str(build.INSTALL_BASE/('h-'+'b'*32)),
            kernel=os.uname().release, btf_sha256=build.sha(build.scx.BTF),
            files={'engine/bin/libtest.so.1.2': build.sha(self.path/'engine/bin/libtest.so.1.2')},
            symlinks={'engine/bin/libtest.so': 'libtest.so.1', 'engine/bin/libtest.so.1': 'libtest.so.1.2'})
        self.write()

    def write(self):
        (self.path/'h-manifest.json').write_text(json.dumps(self.manifest))

    def tearDown(self):
        self.temp.cleanup()

    def test_relative_soname_chain_resolves_only_to_sealed_file(self):
        build.verify_bundle(self.path)

    def test_manifest_cannot_self_reference(self):
        self.manifest['files']['h-manifest.json'] = '0'*64
        self.write()
        with self.assertRaisesRegex(RuntimeError, 'cannot self reference'):
            build.verify_bundle(self.path)

    def test_tampered_runtime_bytes_rejected(self):
        (self.path/'engine/bin/libtest.so.1.2').write_bytes(b'tampered')
        with self.assertRaisesRegex(RuntimeError, 'artifact differs'):
            build.verify_bundle(self.path)

    def test_cross_kernel_and_btf_rejected(self):
        for key in ['kernel', 'btf_sha256']:
            old = self.manifest[key]
            self.manifest[key] = 'OTHER'
            self.write()
            with self.assertRaisesRegex(RuntimeError, 'kernel/BTF'):
                build.verify_bundle(self.path)
            self.manifest[key] = old

    def test_alias_escape_and_path_traversal_rejected(self):
        self.manifest['symlinks']['engine/bin/libtest.so'] = '../../outside'
        self.write()
        with self.assertRaisesRegex(RuntimeError, 'unsafe engine alias'):
            build.verify_bundle(self.path)
        self.manifest['symlinks'] = {}
        self.manifest['files']['../../outside'] = '0'*64
        self.write()
        with self.assertRaisesRegex(RuntimeError, 'unsafe bundle filename'):
            build.verify_bundle(self.path)
