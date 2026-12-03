"""Real cleaned-environment validation; only protected destination writes doubled."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import runtime
from hybrid import build
from . import assets, admin_install as admin, runner

STAGE = None

# Run this isolated child with the same env-i/PATH/Python-I boundary as installation.
# Actual administrator validation and visudo are unchanged. Destination ownership
# and writes are mapped to an unprivileged temporary tree, never /etc or /usr.
CHILD = r'''
import hashlib,os,stat,sys,json,pathlib
script,expected,stage,seal,dest,mode=sys.argv[1:]
fd=os.open(script,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
with os.fdopen(fd,'rb')as f:b=f.read()
assert hashlib.sha256(b).hexdigest()==expected
n={'__name__':'admin_validation_test','__file__':script}
exec(compile(b,script,'exec'),n)
def forbid(event,args):
 if event=='subprocess.Popen' and args[0]!='/usr/sbin/visudo':raise AssertionError('Unexpected administrator subprocess: '+str(args[0]))
sys.addaudithook(forbid)
class Writer(n['RootWriter']):
 def __init__(self):pass # root authentication/privileged writes are NOT_RUN
 def path(self,p):return pathlib.Path(dest)/str(p).lstrip('/')
 def parents(self,root,rule):root.parent.mkdir(parents=True,exist_ok=True);rule.parent.mkdir(parents=True,exist_ok=True)
 def owner(self,p):
  s=p.lstat();assert s.st_uid==os.getuid() and not s.st_mode&0o022 and not p.is_symlink()
 def syntax(self,p):
  if mode=='syntax-fail':raise RuntimeError('TEST_FAILED_BEFORE_RULE_ACTIVATION')
  return super().syntax(p)
 if mode=='swap-after-read':
  def parents(self,root,rule):
   root.parent.mkdir(parents=True,exist_ok=True);rule.parent.mkdir(parents=True,exist_ok=True)
   # All payload bytes already validated; changing pathname cannot change copy.
   p=pathlib.Path(stage)/'collector';p.write_bytes(b'replaced after validation')
writer=Writer()
if mode=='partial':
 m=json.loads((pathlib.Path(stage)/'manifest.json').read_text());p=writer.path(pathlib.Path(m['install_root']));p.mkdir(parents=True);(p/'partial-evidence').write_text('PRESERVE')
root=n['install_stage'](pathlib.Path(stage),seal,expected,writer)
print('CLEAN_ENV_ADMIN_VALIDATION_AND_WRITE_DOUBLE_COMPLETE '+str(root))
'''


class AdministratorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='cps-admin-test-')
        self.out = Path(self.tmp.name)
        self.stage = self.out / 'stage'
        shutil.copytree(STAGE, self.stage, ignore=shutil.ignore_patterns('include', 'build-log.json'))
        self.manifest = json.loads((self.stage / 'manifest.json').read_text())
        self.seal = assets.sha(self.stage / 'manifest.json')
        self.installer = self.manifest['sources'][admin.INSTALLER_KEY]

    def tearDown(self):
        dest = os.environ.get('CPS_TEST_EVIDENCE')
        if dest:
            shutil.copytree(self.out, Path(dest) / ('admin-' + self._testMethodName))
        self.tmp.cleanup()

    def child(self, mode='normal'):
        command = ['/usr/bin/env', '-i', 'PATH=/usr/bin:/bin',
                   'GIT_CONFIG_NOSYSTEM=1', 'GIT_CONFIG_GLOBAL=/dev/null',
                   'GIT_TEST_ASSUME_DIFFERENT_OWNER=1', '/usr/bin/python3', '-I', '-B', '-c', CHILD,
                   str(assets.HERE / 'admin_install.py'), self.installer,
                   str(self.stage), self.seal, str(self.out / 'destination'), mode]
        result = subprocess.run(command, capture_output=True, text=True)
        (self.out / ('child-' + mode + '.json')).write_text(json.dumps(dict(argv=command, returncode=result.returncode,
                stdout=result.stdout, stderr=result.stderr), indent=2))
        return result

    def test_real_old_server_contract_git_failure_and_new_clean_environment(self):
        runtime.SOURCE = Path(self.manifest['source_checkout'])
        capture = runtime.run_capture
        def real_fault(argv):
            if argv[0] != 'git':
                return capture(argv)
            # This changes the real Git ownership input, never its return value.
            env = {'PATH': '/usr/bin:/bin', 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': '/dev/null',
                   'GIT_TEST_ASSUME_DIFFERENT_OWNER': '1'}
            return subprocess.check_output(argv, env=env, text=True, stderr=subprocess.PIPE)
        with patch.object(runtime, 'run_capture', real_fault):
            with self.assertRaises(subprocess.CalledProcessError) as error:
                build.server_contract(Path(self.manifest['engine']))
        self.assertEqual(error.exception.returncode, 128)
        self.assertIn('dubious ownership', error.exception.stderr)
        (self.out / 'actual-git-failure.json').write_text(json.dumps(dict(argv=error.exception.cmd,
                rc=128, stderr=error.exception.stderr,real_git=True,source_uid=Path(runtime.SOURCE).stat().st_uid),indent=2))
        r = self.child()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('CLEAN_ENV_ADMIN_VALIDATION', r.stdout)

    def test_payload_manifest_source_provenance_and_modes_reject(self):
        original = (self.stage / 'manifest.json').read_bytes()
        p = self.stage / 'collector';data = p.read_bytes();p.write_bytes(data+b'bad')
        self.assertNotEqual(self.child().returncode, 0);p.write_bytes(data)
        m = json.loads(original);m['provenance']['source_head'] = '0'*40
        (self.stage / 'manifest.json').write_text(json.dumps(m))
        self.assertNotEqual(self.child().returncode, 0) # old approved manifest hash
        with self.assertRaisesRegex(RuntimeError,'manifest changed'):
            assets.administrator_command(self.stage,self.manifest,self.seal)
        with self.assertRaisesRegex(RuntimeError, 'provenance'):
            assets.verify(self.stage) # actual user Git HEAD, no fake success
        (self.stage / 'manifest.json').write_bytes(original)
        p.chmod(0o666)
        self.assertNotEqual(self.child().returncode, 0);p.chmod(0o755)
        self.assertFalse((self.out/'destination').exists())

    def test_held_bytes_swap_duplicate_and_partial_install_preserved(self):
        raw = (self.stage / 'collector').read_bytes()
        r = self.child('swap-after-read');self.assertEqual(r.returncode, 0, r.stderr)
        root = self.out/'destination'/self.manifest['install_root'].lstrip('/')
        self.assertEqual((root/'collector').read_bytes(),raw)
        (self.stage/'collector').write_bytes(raw)
        before = {str(p.relative_to(root)):assets.sha(p)for p in root.iterdir()}
        self.assertNotEqual(self.child().returncode, 0)
        self.assertEqual(before,{str(p.relative_to(root)):assets.sha(p)for p in root.iterdir()})

    def test_failed_install_preserves_partial_and_blocks_next_visit(self):
        r = self.child('syntax-fail');self.assertNotEqual(r.returncode, 0)
        root=self.out/'destination'/self.manifest['install_root'].lstrip('/')
        rule=self.out/'destination'/self.manifest['rule'].lstrip('/')
        self.assertTrue((root/'manifest.json').exists());self.assertFalse(rule.exists())
        self.assertNotEqual(self.child().returncode,0)
        # Actual isolated administrative argv must refuse non-root, not reach Git.
        c = assets.administrator_command(self.stage,self.manifest,self.seal)
        r = subprocess.run(c,capture_output=True,text=True)
        self.assertNotEqual(r.returncode,0);self.assertIn('real root',r.stderr)
        out=self.out/'campaign';out.mkdir()
        real_run=subprocess.run
        def no_sudo(command,**kw):
            if command[0]!='/usr/bin/sudo':return real_run(command,**kw)
            self.assertEqual(command[0],'/usr/bin/sudo')
            raise subprocess.CalledProcessError(1,command,stderr='ADMIN_TEST_WRITE_BOUNDARY_STOP')
        with patch.object(runner,'check',return_value=self.manifest),patch.object(subprocess,'run',side_effect=no_sudo),patch.object(runner,'run_visit',side_effect=AssertionError('Next visit started')):
            with self.assertRaises(subprocess.CalledProcessError):
                runner.execute(self.stage,out,self.seal)
        ledger=json.loads((out/'ledger.json').read_text())
        self.assertEqual(ledger['attempts'],{});self.assertFalse(ledger['active']);self.assertEqual(ledger['segments'],0)

    def test_bootstrap_rejects_installer_replacement_and_no_global_config(self):
        command=assets.administrator_command(self.stage,self.manifest,self.seal)
        i=command.index(assets.BOOTSTRAP);changed=list(command);changed[i+2]='0'*64
        r=subprocess.run(changed,capture_output=True,text=True)
        self.assertNotEqual(r.returncode,0);self.assertIn('installer bytes changed',r.stderr)
        self.assertNotIn('safe.directory', (assets.HERE/'admin_install.py').read_text())


def run(stage, output):
    global STAGE
    STAGE=Path(stage)
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(AdministratorTests))
    with Path(output).open('x')as f:json.dump(dict(status='PASS'if result.wasSuccessful()else'FAIL',tests=result.testsRun,
        real_git_ownership_failure=True,clean_environment=True,actual_root_borrowed_assets=True,
        privileged_writes='TEMPORARY_USER_DIRECTORY_DOUBLE',actual_root_install='NOT_RUN',kernel='NOT_RUN'),f,indent=2)
    return 0 if result.wasSuccessful()else 1
