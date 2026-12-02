# SPDX-License-Identifier: GPL-2.0
import copy,json,os
from pathlib import Path
import tempfile,unittest
from unittest.mock import patch
from hybrid import build
import runtime

class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='controller-receipt-');self.base=Path(self.temp.name)
        self.root=self.base/('h-'+'a'*32);self.root.mkdir()
        (self.root/'asset').write_bytes(b'unit test native asset; not executable')
        self.current=build.source_identity()
        old=dict(self.current);old['tools/integration_v2/hybrid/session.py']='0'*64;old.pop('tools/integration_v2/hybrid/one_terminal.py')
        self.old=dict(schema=1,status='COMPILED_NOT_LOADED',install_root=str(self.root),kernel=os.uname().release,
                      btf_sha256=build.sha(build.scx.BTF),files={'asset':build.sha(self.root/'asset')},symlinks={},sources=old)
        (self.root/'h-manifest.json').write_text(json.dumps(self.old))
        self.receipt=self.base/'receipt.json';self.scope=patch.object(build,'INSTALL_BASE',self.base);self.scope.start()
    def tearDown(self):self.scope.stop();self.temp.cleanup()
    def stage(self):
        build.stage_controller_update(self.root,self.receipt);return json.loads(self.receipt.read_text())
    def test_controller_only_update_stages_without_changing_installed_files(self):
        before=(self.root/'h-manifest.json').read_bytes();new=self.stage()
        self.assertEqual(new['files'],self.old['files']);self.assertEqual((self.root/'h-manifest.json').read_bytes(),before)
        self.assertEqual(new['controller_update']['changed_sources'],['tools/integration_v2/hybrid/one_terminal.py','tools/integration_v2/hybrid/session.py'])
    def test_native_source_change_refuses_receipt_only_update(self):
        value=self.stage();value['sources']['tools/integration_v2/hybrid/native/h_state.h']='0'*64
        with self.assertRaisesRegex(RuntimeError,'full build'):build.controller_transition(self.root,self.old,value)
    def test_native_artifact_swap_refused(self):
        value=self.stage();value['files']={'asset':'f'*64}
        with self.assertRaisesRegex(RuntimeError,'native/build/kernel'):build.controller_transition(self.root,self.old,value)
    def test_wrong_base_manifest_refused(self):
        value=self.stage();value['controller_update']['from_manifest_sha256']='f'*64
        with self.assertRaisesRegex(RuntimeError,'base or change'):build.controller_transition(self.root,self.old,value)
    def test_wrong_revision_refused(self):
        value=self.stage();value['controller_revision']='f'*40
        with self.assertRaisesRegex(RuntimeError,'revision'):build.controller_transition(self.root,self.old,value)
    def test_normal_user_cannot_install_controller_receipt(self):
        self.stage()
        with self.assertRaisesRegex(RuntimeError,'administrator'):build.install_controller_update(self.root,self.receipt)
    def test_stage_never_overwrites_previous_receipt(self):
        self.stage();before=self.receipt.read_bytes()
        with self.assertRaises(FileExistsError):self.stage()
        self.assertEqual(self.receipt.read_bytes(),before)

    def privilege_double(self):
        original=Path.lstat
        def root_metadata(path):
            values=list(original(path));values[0]&=~0o022;values[4]=0
            return os.stat_result(values)
        from contextlib import ExitStack
        stack=ExitStack();stack.enter_context(patch.object(build.os,'getuid',return_value=0))
        stack.enter_context(patch.object(build.os,'geteuid',return_value=0))
        stack.enter_context(patch.object(Path,'lstat',root_metadata))
        return stack
    def test_actual_backup_replace_verify_with_privilege_boundary_doubled(self):
        self.stage();old=(self.root/'h-manifest.json').read_bytes();asset=(self.root/'asset').read_bytes()
        with self.privilege_double():build.install_controller_update(self.root,self.receipt)
        self.assertEqual((self.root/'h-manifest.json').read_bytes(),self.receipt.read_bytes())
        self.assertEqual(next(self.root.glob('h-manifest.before-*.json')).read_bytes(),old)
        self.assertEqual((self.root/'asset').read_bytes(),asset)
    def test_replace_failure_preserves_old_manifest_and_backup(self):
        self.stage();old=(self.root/'h-manifest.json').read_bytes()
        with self.privilege_double(),patch.object(build.os,'replace',side_effect=OSError('RECEIPT_REPLACE_FAILED')):
            with self.assertRaisesRegex(OSError,'RECEIPT_REPLACE_FAILED'):build.install_controller_update(self.root,self.receipt)
        self.assertEqual((self.root/'h-manifest.json').read_bytes(),old)
        self.assertEqual(next(self.root.glob('h-manifest.before-*.json')).read_bytes(),old)
