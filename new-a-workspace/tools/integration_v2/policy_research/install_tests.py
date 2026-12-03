"""Actual installer -> actual generated broker -> official connected visit flow.
Only root ownership/destinations, kernel and LLM are doubled; hashes are real.
"""
import argparse,contextlib,hashlib,json,os,shutil,subprocess,sys,tempfile,types,unittest,uuid
from pathlib import Path
from unittest.mock import patch
from intel_experiment import read,save,sha,require
import scx
from . import admin,assets,lifecycle_tests as life
REAL_RUN=subprocess.run

@contextlib.contextmanager
def destination_authority(base,module):
    """Translate root-only ownership to private UID-owned test destinations.
    validate(), held reads, hashes, copy/link order, status and locks are actual.
    """
    held=module.held;protected=module.protected
    def local(p):return Path(p).is_relative_to(base)
    def protect(p):
        if not local(p):return protected(p)
        current=Path(p)
        while True:
            s=current.lstat();require(not current.is_symlink()and s.st_uid==REAL_UID and not s.st_mode&0o022,'Unsafe test destination '+str(p))
            if current==base:break
            current=current.parent
    with contextlib.ExitStack()as stack:
        stack.enter_context(patch.object(module,'BASE',base));stack.enter_context(patch.object(module,'RULE_BASE',base/'rules',create=True))
        stack.enter_context(patch.object(module,'protected',protect))
        stack.enter_context(patch.object(module,'held',lambda p,uid,*a:held(p,REAL_UID if uid==0 and local(p)else uid,*a)))
        # Only the installer's privilege entry predicate. C broker UID seam is
        # separately compiled and actual process identity remains UID1000.
        stack.enter_context(patch.object(module.os,'getuid',lambda:0));stack.enter_context(patch.object(module.os,'geteuid',lambda:0))
        yield
REAL_UID=os.getuid()

def install_fixture(root,*,initial=0,replace=None,old=False,bad_binding=False,bad_status=False,entry=None,admissions=51):
    base=root.parent;(base/'rules').mkdir(exist_ok=True)
    hroot=base/('h-'+uuid.uuid4().hex);hroot.mkdir();(hroot/'engine/bin').mkdir(parents=True)
    for source,target in [(base/'engine/bin/llama-server',hroot/'engine/bin/llama-server'),(life.BUILD/'callback-double.so',hroot/'engine/bin/libllama-server-impl.so'),(life.BUILD/'full-loader-H',hroot/'loader')]:
        if source.name=='callback-double.so':os.link(source,target)
        else:shutil.copyfile(source,target)
    (hroot/'loader').chmod(0o755);(hroot/'engine/bin/llama-server').chmod(0o700)
    hreceipt=dict(files={str(p.relative_to(hroot)):sha(p)for p in hroot.rglob('*')if p.is_file()});save(hroot/'h-manifest.json',hreceipt)
    parent=base/('cdh-'+uuid.uuid4().hex);(parent/'run').mkdir(parents=True);(parent/'run/active.lock').touch()
    original=read(life.STAGE/'manifest.json');real_h=original['borrowed']['h']['root']
    save(parent/'manifest.json',dict(files={},h_installation=real_h,borrowed={real_h+'/h.bpf.o':sha(Path(real_h)/'h.bpf.o')}))
    rule=base/'rules'/('llama-'+root.name);wrong=base/'rules'/('llama-old-'+root.name)
    wrong.write_bytes((life.STAGE/'sudoers').read_bytes());wrong.chmod(0o440)
    defs=dict(CDH_RULE=str(wrong if bad_binding else rule),CDH_H_LOADER=str(hroot/'loader'),RESEARCH_F_LOADER=str(root/'loader-F'),RESEARCH_R_LOADER=str(root/'loader-R'),H_SERVER_ELF=str(hroot/'engine/bin/llama-server'),H_MARKER_ELF=str(hroot/'engine/bin/libllama-server-impl.so'),COMPARISON_PARENT=str(parent))
    life.broker_fixture(root,cap=admissions+initial,initial=initial,compile_only=True,overrides=defs,historical_native=old)
    stage=base/('payload-'+uuid.uuid4().hex);root.rename(stage)
    # Staging contains no installed run/active.lock/quota. Only admin.install
    # creates those files at the final root. No successful state is synthesized.
    require(not (stage/'run').exists(),'Fixture constructed installed state')
    for v in 'FR':
        shutil.copyfile(life.STAGE/(v+'.bpf.o'),stage/(v+'.bpf.o'));shutil.copyfile(life.BUILD/('full-loader-'+v),stage/('loader-'+v));(stage/('loader-'+v)).chmod(0o755)
    m=dict(schema=2 if old else 3,compiled_contract=0 if old else 1,uid=REAL_UID,install_root=str(root),rule=str(rule),limit=admissions+initial,initial_used=initial,kernel=os.uname().release,boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),btf=sha(Path('/sys/kernel/btf/vmlinux')),visudo_sha256=sha(Path('/usr/sbin/visudo')),borrowed=dict(h=dict(root=str(hroot),receipt='h-manifest.json',sha256=sha(hroot/'h-manifest.json')),cdh=dict(root=str(parent),receipt='manifest.json',sha256=sha(parent/'manifest.json'))),fixture_runtime=str(hroot),fixture_comparison=str(parent))
    if admissions==56:m['study']='first-prefill-hash-v1'
    module=admin
    if old:
        module=types.ModuleType('historical_admin');text=REAL_RUN(['git','show','f689641:new-a-workspace/tools/integration_v2/policy_research/admin.py'],capture_output=True,text=True,check=True).stdout
        # Destination translation only; the historical install and validate
        # sequence, bytes, hash checks and success message are unmodified.
        text=text.replace("m['rule']=='/etc/sudoers.d/llama-'+root.name","m['rule']==str(RULE_BASE/('llama-'+root.name))")
        exec(compile(text,'<historical-admin>','exec'),module.__dict__)
    if replace:
        token=next(p.name for p in (replace/'run').iterdir()if p.is_dir());pid,start=(replace/'run'/token/'pid').read_text().split()
        m['replacement']=dict(root=str(replace),expected_used=1,token=token,broker_pid=int(pid),broker_start=int(start))
        m['borrowed']['npr']=dict(root=str(replace),receipt='manifest.json',sha256=sha(replace/'manifest.json'))
        m['hardlinks']={n:str(replace/n)for n in ['F.bpf.o','R.bpf.o','loader-F','loader-R']}
    source=Path(admin.__file__);m['installer_sha256']=sha(source)
    if entry:
        m['sources']=assets.sources();assets.installer_entry.snapshot(stage,m)
    (stage/'sudoers').write_bytes(module.rule_text(m))
    m['files']={n:sha(stage/n)for n in admin.FILES-{'FINAL_INPUTS.sha256'}}
    (stage/'FINAL_INPUTS.sha256').write_text(m['files']['broker']+'\n'+m['files']['sudoers']+'\n');m['files']['FINAL_INPUTS.sha256']=sha(stage/'FINAL_INPUTS.sha256');save(stage/'manifest.json',m)
    if entry:
        (stage/'manifest.json').chmod(0o644)
        entry(stage,m,module)
        return m,stage
    with destination_authority(base,module):
        # Historical mode: actual old installer prints success without running
        # status. New mode: actual installed status is mandatory before success.
        def status_input(cmd,**kwargs):
            if cmd==[str(root/'broker'),'status']:kwargs['env']=dict(kwargs['env'],SUDO_UID='999')
            return REAL_RUN(cmd,**kwargs)
        with contextlib.ExitStack()as stack:
            if bad_status:stack.enter_context(patch.object(module.subprocess,'run',status_input))
            module.install(stage,sha(stage/'manifest.json'),m['installer_sha256'])
    return m,stage

class InstalledFlow(life.ConnectedBroker):
    # Execute only named tests below (not inherited historical manual fixtures).
    def setUp(self):
        self.fixture=life.oldtests.ConnectionTests();self.fixture.setUp();self.base=self.fixture.out;self.started=[];self.temp=tempfile.TemporaryDirectory()
        self.broker=self.base/('npr-'+uuid.uuid4().hex)
    def test_new_install_then_C_H_F_R_continuous(self):
        m,stage=install_fixture(self.broker)
        self.assertEqual(read(self.broker/'installation-check.json')['status'],'PASS');self.assertEqual((self.broker/'run/quota').read_text(),'0\n')
        for v in 'CHFR':self.connected(v)
        self.assertEqual((self.broker/'run/quota').read_text(),'4\n')
        with destination_authority(self.base,admin):admin.verify_installed_check(self.broker,m)
        # Full installation cannot be repeated/overwritten.
        with destination_authority(self.base,admin),self.assertRaisesRegex(RuntimeError,'Never overwrite'):admin.install(stage,sha(stage/'manifest.json'),m['installer_sha256'])
    def test_carried_install_then_C_H_F_R_and_rejections(self):
        install_fixture(self.broker);self.connected('C');prior=self.broker
        new=self.base/('npr-'+uuid.uuid4().hex);m,stage=install_fixture(new,initial=1,replace=prior);self.broker=new
        self.assertEqual((new/'run/quota').read_text(),'1\n');self.assertEqual((prior/'run/quota').read_text(),'1\n')
        for v in 'CHFR':self.connected(v)
        self.assertEqual((new/'run/quota').read_text(),'5\n');self.assertEqual((prior/'run/quota').read_text(),'1\n')
        p,token=self.enter();self.wait_ready(p)
        self.assertNotEqual(life.call(new,'status').returncode,0);self.assertNotEqual(life.call(new,'C',uuid.uuid4().hex,os.getpid(),scx.proc_start(os.getpid())).returncode,0)
        self.assertNotEqual(life.call(new,'visit','C',token,os.getpid(),scx.proc_start(os.getpid())+1,6).returncode,0)
        life.call(new,'stop',token);self.assertEqual(p.wait(timeout=6),0)
        (new/'run/quota').write_text('52\n');self.assertIn('QUOTA_EXHAUSTED',life.call(new,'C',uuid.uuid4().hex,os.getpid(),scx.proc_start(os.getpid())).stderr)
        (new/'run/quota').write_text('1');self.assertIn('INVALID_QUOTA',life.call(new,'status').stderr)
        (new/'run/quota').unlink();self.assertIn('PARTIAL_INSTALL',life.call(new,'status').stderr)
    def test_actual_old_install_success_then_line122_failure(self):
        # First create and consume1 through the actual new installer/broker.
        install_fixture(self.broker);self.connected('C');prior=self.broker
        failed=self.base/('npr-'+uuid.uuid4().hex);m,stage=install_fixture(failed,initial=1,replace=prior,old=True,bad_binding=True)
        r=life.call(failed,'status');self.assertEqual(r.returncode,70);self.assertIn('"line":122',r.stderr);self.assertIn('"errno":0',r.stderr)
        self.assertEqual({p.name for p in (failed/'run').iterdir()},{'active.lock','quota'});self.assertEqual((failed/'run/quota').read_text(),'1\n')
        save(life.OUT/'old-installer-native-reproduction.json',dict(install_return='SUCCESS_WITHOUT_STATUS',returncode=r.returncode,stderr=r.stderr,quota=1,visits=0,rule=str(self.base/'rules'/('llama-old-'+failed.name)),manifest_rule=m['rule'],expected_rule_hash=m['files']['sudoers']))
    def test_actual_postinstall_status_failure_is_not_install_success(self):
        with self.assertRaisesRegex(RuntimeError,'INSTALLED_ADMISSION_CHECK_FAILED'):install_fixture(self.broker,bad_status=True)
        check=read(self.broker/'installation-check.json');self.assertEqual(check['status'],'FAIL');self.assertEqual(check['returncode'],70)
        self.assertIn('SUDO_UID',check['stderr']);self.assertTrue(check['quota_unchanged']);self.assertTrue(check['lock_released'])
        self.assertEqual((self.broker/'run/quota').read_text(),'0\n')
        with destination_authority(self.base,admin),self.assertRaisesRegex(RuntimeError,'Partial installation'):admin.verify_installed_check(self.broker,read(self.broker/'manifest.json'))
    def test_binding_rejected_before_copy_and_rule_tamper_diagnosed(self):
        with self.assertRaisesRegex(RuntimeError,'Compiled broker binding differs'):install_fixture(self.broker,bad_binding=True)
        self.assertFalse(self.broker.exists())
        self.broker=self.base/('npr-'+uuid.uuid4().hex);m,_=install_fixture(self.broker);rule=Path(m['rule']);rule.chmod(0o600);rule.write_text('TAMPERED_RULE_TEST_ONLY\n');rule.chmod(0o440)
        r=life.call(self.broker,'status');self.assertIn('FINAL_RULE_DIGEST',r.stderr);frame=json.loads(r.stderr.split(': ',1)[1]);self.assertEqual(frame['observed'],sha(rule));self.assertEqual(frame['expected'],m['files']['sudoers']);self.assertEqual((self.broker/'run/quota').read_text(),'0\n')


def main():
    p=argparse.ArgumentParser();p.add_argument('--stage',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();os.umask(0o077)
    life.STAGE=a.stage.resolve();life.OUT=a.output.resolve();life.OUT.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='installed-native-build-')as t:
        life.BUILD=Path(t);life.policy_tests.STAGE=life.STAGE;life.policy_tests.compile_fixtures(life.BUILD);life.compile_context_loaders(life.BUILD);life.oldtests.BUILD=life.BUILD
        names=[n for n in InstalledFlow.__dict__ if n.startswith('test_')]
        result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(InstalledFlow(n)for n in names))
        save(life.OUT/'validation.json',dict(status='PASS'if result.wasSuccessful()else'FAIL',actual_admin_install=True,actual_native_broker=True,actual_hash_checks=True,privileged_destinations='PRIVATE_UID_TEMP_DOUBLE',kernel='DOUBLE',inference='DOUBLE',sudo='NOT_RUN'))
        return int(not result.wasSuccessful())
if __name__=='__main__':raise SystemExit(main())
