"""One sealed installer snapshot, shared clean-environment check/install entry.

The installer is input bytes, never a live worktree executable. No self hash is
embedded in those bytes: source -> snapshot -> digest -> manifest -> protocol.
"""
import copy,hashlib,json,os,shutil,stat,subprocess
from pathlib import Path
from intel_experiment import read,save,sha,require

NAME='installer.py'
# Standard-library only. The same program and input selection run before sudo
# and after env -i/Python -I. Execute only held bytes; never reopen as Python code.
BOOTSTRAP=r'''import hashlib,json,os,stat,sys

def fail(check,expected,observed):
 print('RESEARCH_INSTALLER_ERROR: '+json.dumps(dict(check=check,expected=expected,observed=observed),sort_keys=True),file=sys.stderr,flush=True)
 raise SystemExit(1)
def need(ok,check,expected,observed):
 if not ok:fail(check,expected,observed)
p,h,u,s,mhash,action=sys.argv[1:]
need(action in ['check','install'],'ACTION','check/install',action)
need(u.isdecimal(),'UID','decimal',u);uid=int(u)
need(os.path.isabs(s) and p==os.path.join(s,'installer.py'),'INSTALLER_PATH',os.path.join(s,'installer.py'),p)
try:
 directory=os.open(s,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
except OSError as e:fail('STAGE_OPEN','owned non-symlink directory',dict(errno=e.errno))
try:
 ds=os.fstat(directory)
 need(ds.st_uid==uid and not ds.st_mode&0o022,'STAGE_OWNER_MODE',dict(uid=uid,forbidden='0022'),dict(uid=ds.st_uid,mode=oct(stat.S_IMODE(ds.st_mode))))
 def held(name,maximum):
  try:fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=directory)
  except OSError as e:fail('FILE_OPEN',name,dict(errno=e.errno))
  with os.fdopen(fd,'rb')as f:
   a=os.fstat(f.fileno())
   need(stat.S_ISREG(a.st_mode),'FILE_TYPE',name,'not regular')
   need(a.st_uid==uid,'FILE_OWNER',uid,a.st_uid)
   need(stat.S_IMODE(a.st_mode)==0o644,'FILE_MODE',dict(file=name,mode='0o644'),oct(stat.S_IMODE(a.st_mode)))
   b=f.read(maximum+1);z=os.fstat(f.fileno())
  need(len(b)<=maximum,'FILE_SIZE',maximum,len(b))
  keys=lambda x:(x.st_dev,x.st_ino,x.st_size,x.st_mtime_ns,x.st_ctime_ns,x.st_uid,x.st_mode)
  need(keys(a)==keys(z),'FILE_CHANGED_WHILE_HELD','stable inode/metadata','changed')
  return b
 manifest=held('manifest.json',1048576);actual=hashlib.sha256(manifest).hexdigest()
 need(actual==mhash,'MANIFEST_SHA256',mhash,actual)
 try:m=json.loads(manifest)
 except ValueError as e:fail('MANIFEST_JSON','JSON',type(e).__name__)
 entry=m.get('installer_entry',{})
 expected=dict(schema=1,filename='installer.py',sha256=h,uid=uid,mode=420)
 observed={k:entry.get(k)for k in expected}
 need(observed==expected and m.get('installer_sha256')==h and m.get('uid')==uid,'INSTALLER_MANIFEST_BINDING',expected,observed)
 b=held('installer.py',1048576);actual=hashlib.sha256(b).hexdigest()
 need(actual==h,'INSTALLER_SHA256',h,actual)
 current=os.stat(s,follow_symlinks=False)
 need((ds.st_dev,ds.st_ino)==(current.st_dev,current.st_ino),'STAGE_REPLACED','held directory','different pathname inode')
finally:os.close(directory)
scope={'__name__':'sealed_policy_installer','__file__':p,'VERIFIED_INSTALLER_SHA256':h}
exec(compile(b,p,'exec'),scope)
sys.argv=[p,'--stage',s,'--manifest-sha256',mhash,'--installer-sha256',h]
if action=='install':scope['main']()
else:
 contract,raw,payload=scope['validate'](scope['Path'](s),mhash,h)
 print('RESEARCH_INSTALLER_CHECK_PASS '+json.dumps(dict(installer_sha256=h,manifest_sha256=mhash,limit=contract['limit'],initial_used=contract.get('initial_used',0),files=len(payload),administrator_writes='NOT_RUN'),sort_keys=True),flush=True)
'''

def snapshot(stage,m):
    """Finalize exact source bytes once, independently of checkout umask/mode."""
    from . import assets
    path=assets.HERE/'admin.py'
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
    with os.fdopen(fd,'rb')as f:
        a=os.fstat(f.fileno());data=f.read(1048577);z=os.fstat(f.fileno())
    require(stat.S_ISREG(a.st_mode) and a.st_uid==os.getuid() and not a.st_mode&0o002,'Unsafe installer source owner/type/world-write')
    keys=lambda x:(x.st_dev,x.st_ino,x.st_size,x.st_mtime_ns,x.st_ctime_ns,x.st_uid,x.st_mode)
    require(keys(a)==keys(z) and len(data)<=1048576,'Installer source changed while held')
    expected=m['sources']['tools/integration_v2/policy_research/admin.py']
    require(hashlib.sha256(data).hexdigest()==expected==m['installer_sha256'],'Installer source provenance differs')
    target=stage/NAME
    with target.open('xb')as f:
        os.fchmod(f.fileno(),0o644);f.write(data);f.flush();os.fsync(f.fileno())
    m['installer_entry']=dict(schema=1,filename=NAME,sha256=expected,uid=m['uid'],mode=0o644,bootstrap_sha256=hashlib.sha256(BOOTSTRAP.encode()).hexdigest())
    return m

def verify(stage,m,installed=False):
    from . import assets
    expected=dict(schema=1,filename=NAME,sha256=m['installer_sha256'],uid=m['uid'],mode=0o644,bootstrap_sha256=hashlib.sha256(BOOTSTRAP.encode()).hexdigest())
    require(m.get('installer_entry')==expected,'Installer entry contract differs')
    require(m['sources']['tools/integration_v2/policy_research/admin.py']==expected['sha256'],'Installer source binding differs')
    if installed:return
    # Same no-follow, held-byte and metadata checks as administrator bootstrap.
    require(not stage.is_symlink() and stage.stat().st_uid==m['uid'] and not stage.stat().st_mode&0o022,'Unsafe installer staging directory')
    for path in [stage/NAME,stage/'manifest.json']:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
        with os.fdopen(fd,'rb')as f:
            a=os.fstat(f.fileno());data=f.read(1048577);z=os.fstat(f.fileno())
        require(stat.S_ISREG(a.st_mode) and a.st_uid==m['uid'] and stat.S_IMODE(a.st_mode)==0o644,'Installer entry owner/mode differs: '+json.dumps(dict(file=path.name,expected_uid=m['uid'],observed_uid=a.st_uid,expected_mode='0o644',observed_mode=oct(stat.S_IMODE(a.st_mode)))))
        keys=lambda x:(x.st_dev,x.st_ino,x.st_size,x.st_mtime_ns,x.st_ctime_ns,x.st_uid,x.st_mode)
        require(keys(a)==keys(z) and len(data)<=1048576,'Installer entry changed while held')
        if path.name==NAME:require(hashlib.sha256(data).hexdigest()==expected['sha256'],'Installer snapshot bytes differ')

def command(c,m,action='install',privileged=True):
    from . import assets
    require(action in ['check','install'],'Unknown installer action')
    stage=Path(c['stage']).resolve()
    require(c['manifest_sha256']==sha(stage/'manifest.json'),'Installer command manifest differs')
    require(read(stage/'manifest.json')==m,'Installer command input differs from manifest')
    verify(stage,m)
    cmd=['/usr/bin/env','-i','PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-c',BOOTSTRAP,str(stage/NAME),m['installer_sha256'],str(m['uid']),str(stage),c['manifest_sha256'],action]
    return ['/usr/bin/sudo',*cmd]if privileged else cmd

def check(c,m,out):
    cmd=command(c,m,'check',False)
    result=subprocess.run(cmd,capture_output=True,text=True,timeout=30)
    save(out,dict(argv=cmd,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr,administrator_writes='NOT_RUN'))
    require(result.returncode==0,'Installer entry precheck failed: '+result.stderr.strip())
    return result

def repair(previous,out):
    """Repackage an unentered, uninstalled sealed grant; no BPF/Loader rebuild."""
    from . import assets,policies,plan
    from cdh import campaign
    from hybrid import session
    session.safe_boundary();c=read(previous/'protocol.json');oldstage=Path(c['stage']);old=read(oldstage/'manifest.json')
    require(sha(previous/'protocol.json')==read(previous/'protocol.sha256.json')['sha256'] and sha(oldstage/'manifest.json')==c['manifest_sha256'],'Historical seal differs')
    ledger=read(previous/'ledger.json')
    require(not ledger['attempts'] and not ledger['successes'] and not ledger['segments'] and not ledger['active'] and ledger['used_seconds']==0,'Only never-entered install failure can be repackaged')
    require(not Path(old['install_root']).exists() and not Path(old['rule']).exists(),'Existing/partial installation must not be overwritten')
    require(old['sources']==c['source_identity'] and old['controller_head_at_build']in [c['head'],*subprocess.check_output(['git','rev-list',c['head']],text=True).splitlines()],'Historical source identity differs')
    for name,digest in old['sources'].items():
        b=subprocess.check_output(['git','show',c['head']+':new-a-workspace/'+name]);require(hashlib.sha256(b).hexdigest()==digest,'Historical Git bytes differ: '+name)
    require(old['limit']==51 and old.get('initial_used',0)==0 and c['limits']==plan.LIMITS,'Grant/budget changed')
    require(old['study']==policies.STUDY and old['arm_aliases']==policies.ALIASES and c['candidate_definitions']==policies.CANDIDATES,'Study changed during installer repair')
    for v in 'FR':require(hashlib.sha256(policies.generate(v).encode()).hexdigest()==old['static'][v]['source_sha256'],'Policy changed during installer repair')
    require(old['installer_sha256']==sha(assets.HERE/'admin.py'),'Installer implementation changed, explicit new review required')
    out.mkdir(parents=True,mode=0o700,exist_ok=False)
    for name,digest in old['files'].items():
        require(not (oldstage/name).is_symlink() and sha(oldstage/name)==digest,'Historical payload differs')
        shutil.copyfile(oldstage/name,out/name);(out/name).chmod(0o755 if name in ['broker','loader-F','loader-R']else 0o644)
    m=copy.deepcopy(old);m.update(sources=assets.sources(),controller_head_at_build=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip())
    snapshot(out,m)
    saved=out/'preserved-tree.json';save(saved,campaign.tree(previous))
    m['preserved_campaign']=dict(path=str(previous),protocol_sha256=sha(previous/'protocol.json'),tree=str(saved),tree_sha256=sha(saved),completed_reused=0,reason='UNENTERED_INSTALLER_PERMISSION_REPAIR_IDENTICAL_NATIVE_PAYLOAD')
    save(out/'manifest.json',m);(out/'manifest.json').chmod(0o644)
    assets.verify(out);check(dict(stage=str(out),manifest_sha256=sha(out/'manifest.json')),m,out/'installer-check.json')
    return m
