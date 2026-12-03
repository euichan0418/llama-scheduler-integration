"""Real runner argv -> real isolated bootstrap -> real installer -> native status.

Only sudo authority/root destinations and the existing broker kernel/LLM seams
are doubled. The approved input bytes, permissions and bootstrap never are.
"""
import argparse,builtins,contextlib,hashlib,json,os,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from intel_experiment import read,save,sha,require
from . import assets,admin,runner,installer_entry as entry,install_tests as installs,lifecycle_tests as life
REAL_EXEC=exec
REAL_RUN=subprocess.run

class Scope:
    def __init__(self,ns):object.__setattr__(self,'ns',ns)
    def __getattr__(self,key):
        try:return self.ns[key]
        except KeyError:raise AttributeError(key) from None
    def __setattr__(self,key,value):self.ns[key]=value
    def __delattr__(self,key):del self.ns[key]

def isolated_destination_main():
    # Executed by env -i/Python -I as UID1000, never sudo. Import only this
    # explicitly supplied repository test module, not user site/environment.
    base,bootstrap,*arguments=sys.argv[1:];base=Path(base)
    sys.argv=['-c',*arguments]
    with contextlib.ExitStack()as contexts:
        def checked_exec(code,scope=None,*args,**kwargs):
            result=REAL_EXEC(code,scope,*args,**kwargs)
            if scope and scope.get('__name__')=='sealed_policy_installer':
                # After real held-byte input validation and module execution,
                # translate only admin authority and root-owned destinations.
                contexts.enter_context(installs.destination_authority(base,Scope(scope)))
            return result
        with patch.object(builtins,'exec',checked_exec):
            REAL_EXEC(compile(bootstrap,'<actual-installer-bootstrap>','exec'),{'__name__':'__main__'})

WRAPPER="""import sys
sys.path[:0]=[sys.argv.pop(1),sys.argv.pop(1)]
from policy_research.installer_entry_tests import isolated_destination_main
isolated_destination_main()
"""

def translated(cmd,base,**kwargs):
    sudo=cmd[0]=='/usr/bin/sudo';plain=cmd[1:]if sudo else cmd
    require(plain[:7]==['/usr/bin/env','-i','PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-c'],'Unexpected administrator entry command')
    require(plain[7]==entry.BOOTSTRAP,'Bootstrap replaced')
    # Keep original -c program and all of its positional inputs. Only the
    # destination-authority context is inserted around it in the isolated child.
    command=plain[:7]+[WRAPPER,str(assets.HERE.parent),str(assets.HERE.parents[1]),str(base),*plain[7:]]
    return REAL_RUN(command,**kwargs)

class EntryFlow(installs.InstalledFlow):
    def callback(self,stage,m,module):
        self.stage=stage;self.m=m;self.module=module;self.command_records=[]
        c=dict(stage=str(stage),manifest_sha256=sha(stage/'manifest.json'))
        def invoke(cmd,**kwargs):
            self.command_records.append(dict(privileged_command=cmd[0]=='/usr/bin/sudo',argv=cmd))
            result=translated(cmd,self.base,**kwargs)
            if not kwargs.get('capture_output'):
                # Preserve actual process rc; stdout already forwarded by runner.
                self.last_install_rc=result.returncode
            return result
        def installed_verify(root,installed=False):
            self.assertTrue(installed);self.assertEqual(root,self.broker)
            with installs.destination_authority(self.base,module):
                module.verify_installed_check(root,m)
                module.receipt(root,'manifest.json',c['manifest_sha256'])
                self.assertEqual(read(root/'admission.json'),module.admission_receipt(m))
            return m
        with patch.object(runner.subprocess,'run',invoke),patch.object(assets,'verify',installed_verify):runner.install(c,m,self.base)
        check=read(self.broker/'installation-check.json')
        self.assertTrue(check['quota_unchanged'] and check['lock_released']);self.assertEqual(check['expected'],dict(used=0,limit=m['limit'],remaining=m['limit']))
        save(life.OUT/('runner-entry-'+self.broker.name+'.json'),dict(commands=self.command_records,installed_status=check,quota=(self.broker/'run/quota').read_text()))
    def run_boot(self,stage,m,*,args=None,manifest_sha=None):
        c=dict(stage=str(stage),manifest_sha256=manifest_sha or sha(stage/'manifest.json'))
        cmd=entry.command(c,m,'check',False)if args is None else args
        return translated(cmd,self.base,capture_output=True,text=True,timeout=30)
    def make(self):return installs.install_fixture(self.broker,entry=self.callback,admissions=56)
    def test_exact_runner_install_then_readonly_status_and_four_policy_lifecycles(self):
        m,stage=self.make()
        self.assertEqual([x['privileged_command']for x in self.command_records],[False,True])
        self.assertEqual((stage/'installer.py').read_bytes(),(assets.HERE/'admin.py').read_bytes())
        self.assertEqual((stage/'installer.py').stat().st_mode&0o777,0o644)
        self.assertEqual((self.broker/'run/quota').read_text(),'0\n')
        for variant in 'CHFR':self.connected(variant)
        self.assertEqual((self.broker/'run/quota').read_text(),'4\n')
    def test_old_bootstrap_rejects_exact_valid_bytes_when_checkout_group_writable(self):
        # Historical source is immutable Git history, not a simulated predicate.
        old=REAL_RUN(['git','show','576773d:new-a-workspace/tools/integration_v2/policy_research/assets.py'],capture_output=True,text=True,check=True).stdout
        begin=old.index('BOOTSTRAP = ')+len('BOOTSTRAP = ');end=old.index('\nfrom . import admin',begin)
        import ast
        bootstrap=ast.literal_eval(old[begin:end]);p=self.base/'original-installer.py';p.write_bytes((assets.HERE/'admin.py').read_bytes());p.chmod(0o664)
        command=['/usr/bin/env','-i','PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-c',bootstrap,str(p),sha(p)]
        r=REAL_RUN(command,capture_output=True,text=True)
        self.assertEqual(r.returncode,1);self.assertEqual(r.stderr.strip(),'Administrator installer bytes changed');self.assertFalse(self.broker.exists())
        save(life.OUT/'old-entry-reproduction.json',dict(returncode=r.returncode,stderr=r.stderr,expected_sha256=sha(p),actual_sha256=sha(p),mode='0664'))
    def test_one_byte_wrong_path_old_installer_and_contract_mismatch_blocked(self):
        m,stage=self.make();p=stage/'installer.py';data=p.read_bytes();p.write_bytes(data+b'\n')
        # Build exactly the real runner command before mutation, then pass it
        # across the boundary. Do not let a mocked success hide root validation.
        c=dict(stage=str(stage),manifest_sha256=sha(stage/'manifest.json'))
        cmd=['/usr/bin/env','-i','PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-c',entry.BOOTSTRAP,str(p),m['installer_sha256'],str(m['uid']),str(stage),c['manifest_sha256'],'check']
        r=translated(cmd,self.base,capture_output=True,text=True);self.assertIn('INSTALLER_SHA256',r.stderr);self.assertNotEqual(r.returncode,0)
        p.write_bytes(data)
        wrong=cmd.copy();wrong[8]=str(assets.HERE/'admin.py');r=translated(wrong,self.base,capture_output=True,text=True);self.assertIn('INSTALLER_PATH',r.stderr)
        wrong=cmd.copy();wrong[-2]='0'*64;r=translated(wrong,self.base,capture_output=True,text=True);self.assertIn('MANIFEST_SHA256',r.stderr)
        bad=dict(m,installer_sha256='0'*64)
        with self.assertRaisesRegex(RuntimeError,'input differs'):entry.command(c,bad,'check',False)
        m2=read(stage/'manifest.json');m2['installer_entry']['sha256']='0'*64;save(stage/'manifest.json',m2);(stage/'manifest.json').chmod(0o644)
        wrong=cmd.copy();wrong[-2]=sha(stage/'manifest.json');r=translated(wrong,self.base,capture_output=True,text=True);self.assertIn('INSTALLER_MANIFEST_BINDING',r.stderr)
        save(stage/'manifest.json',m);(stage/'manifest.json').chmod(0o644)
        old=cmd.copy();p.write_bytes(b'# old installer\n');old[-2]=sha(stage/'manifest.json');r=translated(old,self.base,capture_output=True,text=True);self.assertIn('INSTALLER_SHA256',r.stderr)
        with self.assertRaisesRegex(RuntimeError,'manifest differs'):entry.command(dict(c,manifest_sha256='0'*64),m,'check',False)
        self.assertEqual((self.broker/'run/quota').read_text(),'0\n')
    def test_installer_failure_stops_runner_before_any_visit_and_retains_ledger(self):
        def blocked(stage,m,module):
            (stage/'installer.py').write_bytes((stage/'installer.py').read_bytes()+b'\n')
            out=self.base/'campaign';out.mkdir();path=out/'protocol.json'
            c=dict(stage=str(stage),manifest_sha256=sha(stage/'manifest.json'),path=str(path))
            with patch.object(runner,'check',return_value=(c,m)),patch.object(runner,'execute_visit')as visit:
                with self.assertRaisesRegex(RuntimeError,'snapshot bytes differ'):runner.run(path)
            self.assertFalse(visit.called);self.assertFalse(self.broker.exists())
            self.assertEqual(read(out/'ledger.json')['attempts'],{});self.assertEqual(read(out/'ledger.json')['successes'],{})
            save(life.OUT/'failed-before-visit.json',dict(ledger=read(out/'ledger.json'),root_exists=self.broker.exists(),requests=0))
        installs.install_fixture(self.broker,entry=blocked)
    def test_generation_repeatability_unsafe_permissions_and_replaced_snapshot(self):
        template=dict(uid=os.getuid(),installer_sha256=sha(assets.HERE/'admin.py'),sources=assets.sources())
        records=[]
        for i in range(2):
            stage=self.base/('generation-'+str(i));stage.mkdir(mode=0o700);m=dict(template);entry.snapshot(stage,m);records.append((m['installer_entry'],(stage/'installer.py').read_bytes()))
        self.assertEqual(records[0],records[1])
        m,stage=self.make();cmd=entry.command(dict(stage=str(stage),manifest_sha256=sha(stage/'manifest.json')),m,'check',False)
        (stage/'installer.py').chmod(0o664);r=translated(cmd,self.base,capture_output=True,text=True);self.assertIn('FILE_MODE',r.stderr);self.assertNotEqual(r.returncode,0)
        (stage/'installer.py').unlink();(stage/'installer.py').symlink_to(assets.HERE/'admin.py');r=translated(cmd,self.base,capture_output=True,text=True);self.assertIn('FILE_OPEN',r.stderr)
        self.assertEqual((self.broker/'run/quota').read_text(),'0\n')

def main():
    p=argparse.ArgumentParser();p.add_argument('--stage',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();require(os.getuid()!=0,'Nonprivileged installer-entry tests only');os.umask(0o077)
    life.STAGE=a.stage.resolve();life.OUT=a.output.resolve();life.OUT.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='installer-entry-native-')as t:
        life.BUILD=Path(t);life.policy_tests.STAGE=life.STAGE;life.policy_tests.compile_fixtures(life.BUILD);life.compile_context_loaders(life.BUILD);life.oldtests.BUILD=life.BUILD
        names=[k for k in EntryFlow.__dict__ if k.startswith('test_')];result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(EntryFlow(k)for k in names))
        save(life.OUT/'validation.json',dict(status='PASS'if result.wasSuccessful()else'FAIL',tests=result.testsRun,actual_runner_command=True,actual_bootstrap=True,actual_clean_environment=True,actual_installer=True,actual_native_status=True,privileged_destinations='UID_TEMP_DOUBLE',kernel='DOUBLE',LLM='DOUBLE',sudo='NOT_RUN'))
        return int(not result.wasSuccessful())
if __name__=='__main__':raise SystemExit(main())
