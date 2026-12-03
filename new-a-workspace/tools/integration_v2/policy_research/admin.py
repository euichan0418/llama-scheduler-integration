#!/usr/bin/env python3
"""Isolated Git-free, held-byte installer for finite policy research.

Old quotas are never reset or increased. Only a new sealed namespace is created.
No shell or caller-supplied executable is added to sudoers.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess

BASE = Path('/usr/local/libexec/llama-scheduler')
FILES = {'broker','sudoers','FINAL_INPUTS.sha256','topology.bin','F.bpf.o','R.bpf.o','loader-F','loader-R'}


def require(value, message):
    if not value:
        raise RuntimeError(message)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def held(path, uid, maximum=134217728):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    with os.fdopen(fd, 'rb') as f:
        a = os.fstat(f.fileno())
        require(stat.S_ISREG(a.st_mode) and a.st_uid == uid and not a.st_mode & 0o022, 'Unsafe held file: '+str(path))
        data = f.read(maximum+1)
        b = os.fstat(f.fileno())
    require(len(data) <= maximum and (a.st_dev,a.st_ino,a.st_size,a.st_mtime_ns,a.st_ctime_ns) == (b.st_dev,b.st_ino,b.st_size,b.st_mtime_ns,b.st_ctime_ns), 'Held file changed')
    return data


def protected(path):
    for p in [path, *path.parents]:
        s = p.lstat()
        require(not p.is_symlink() and s.st_uid == 0 and not s.st_mode & 0o022, 'Unprotected root path: '+str(p))


def receipt(root, filename, expected):
    protected(root/filename)
    raw = held(root/filename, 0)
    require(digest(raw) == expected, 'Borrowed receipt changed')
    m = json.loads(raw)
    for name, sha in m['files'].items():
        p = Path(name)
        require(not p.is_absolute() and '..' not in p.parts, 'Unsafe borrowed filename')
        protected(root/p)
        require(digest(held(root/p,0)) == sha, 'Borrowed file changed: '+name)
    for name, target in m.get('symlinks', {}).items():
        p = root/name
        require(Path(name).parent == Path('engine/bin') and Path(target).name == target, 'Unsafe alias')
        protected(p.parent)
        require(p.is_symlink() and p.lstat().st_uid == 0 and os.readlink(p) == target and p.resolve().parent == root/'engine/bin' and str(p.resolve().relative_to(root)) in m['files'], 'Borrowed alias changed')
    return m


def rule_text(m):
    user=pwd.getpwuid(m['uid']).pw_name
    require(re.fullmatch('[a-zA-Z0-9_-]+',user),'Unsafe sudo principal')
    b=m['install_root']+'/broker'
    return (f'{user} ALL=(root) NOPASSWD: {b} ^probe$, {b} ^status$, {b} ^programs$, {b} ^links$, '
            f'{b} ^visit [CHFR] [0-9a-f]{{32}} [0-9]+ [0-9]+ [0-9]+$, '
            f'{b} ^[CHFR] [0-9a-f]{{32}} [0-9]+ [0-9]+$, {b} ^stop [0-9a-f]{{32}}$\n').encode()

def validate(stage,expected,installer):
    require(not stage.is_symlink() and not stage.stat().st_mode&0o022,'Unsafe staging directory')
    raw=held(stage/'manifest.json',stage.stat().st_uid,1048576)
    require(digest(raw)==expected,'Approved manifest changed')
    m=json.loads(raw);root=Path(m['install_root'])
    require(m['schema']in [1,2] and m['uid']==stage.stat().st_uid and m['installer_sha256']==installer,'Stage/installer binding differs')
    require(root.parent==BASE and re.fullmatch('npr-[0-9a-f]{32}',root.name) and m['rule']=='/etc/sudoers.d/llama-'+root.name,'Unsafe install namespace')
    require(m['limit']==51+m.get('initial_used',0) and m.get('initial_used',0)in [0,1] and set(m['files'])==FILES,'Unreviewed finite budget/file set')
    require(m['kernel']==os.uname().release and m['boot']==Path('/proc/sys/kernel/random/boot_id').read_text().strip() and m['btf']==digest(Path('/sys/kernel/btf/vmlinux').read_bytes()),'Kernel/boot/BTF changed')
    for kind,item in m['borrowed'].items():
        p=Path(item['root']);require(kind in ['h','cdh','npr'] and p.parent==BASE and re.fullmatch(kind+'-[0-9a-f]{32}',p.name),'Untrusted borrowed namespace')
        receipt(p,item['receipt'],item['sha256'])
    protected(Path('/usr/sbin/visudo'))
    require(digest(held(Path('/usr/sbin/visudo'),0))==m['visudo_sha256'],'Admin tool changed')
    if m.get('replacement'):
        require(m['schema']==2 and m.get('initial_used')==1 and m['replacement']['expected_used']==1 and m['replacement']['root']==m['borrowed']['npr']['root'],'Unreviewed carried quota')
        expected={n:m['replacement']['root']+'/'+n for n in ['F.bpf.o','R.bpf.o','loader-F','loader-R']}
        require(m.get('hardlinks')==expected,'Unreviewed native reuse')
    else:require(m.get('initial_used',0)==0 and not m.get('hardlinks'),'Unexpected initial quota/reuse')
    data={n:held(stage/n,m['uid']) for n in FILES}
    require(all(digest(b)==m['files'][n]for n,b in data.items()),'Payload changed while held')
    require(data['sudoers']==rule_text(m) and data['FINAL_INPUTS.sha256']==(m['files']['broker']+'\n'+m['files']['sudoers']+'\n').encode(),'Fixed rule/final seal differs')
    for n in ['broker','loader-F','loader-R']:
        require(data[n][:6]==b'\x7fELF\x02\x01' and int.from_bytes(data[n][18:20],'little')==62,'Wrong native ELF')
    for n in ['F.bpf.o','R.bpf.o']:
        require(data[n][:6]==b'\x7fELF\x02\x01' and int.from_bytes(data[n][18:20],'little')==247,'Wrong BPF ELF')
    require(Path('/sys/kernel/sched_ext/state').read_text().strip()=='disabled' and Path('/proc/sys/kernel/bpf_stats_enabled').read_text().strip()=='0','Unsafe install boundary')
    return m,raw,data

def admission_receipt(m):
    return dict(limit=m['limit'],initial_used=m.get('initial_used',0),old_quota='UNCHANGED',kernel_load='NOT_STARTED',replacement=m.get('replacement'))

def check_replaced(m):
    item=m['replacement'];root=Path(item['root']);protected(root/'run/active.lock')
    lock=os.open(root/'run/active.lock',os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        require(held(root/'run/quota',0)==b'1\n','Prior quota changed; refuse admission migration')
        raw=held(root/'run'/item['token']/'pid',0).decode().split();require(len(raw)==2 and list(map(int,raw))==[item['broker_pid'],item['broker_start']],'Prior broker identity changed')
        path=Path('/proc')/str(item['broker_pid'])/'stat'
        if path.exists():
            body=path.read_text();ticks=int(body[body.rfind(')')+2:].split()[19]);require(ticks!=item['broker_start'],'Prior broker still alive')
    finally:os.close(lock)

def install(stage,expected,installer):
    require(os.getuid()==os.geteuid()==0,'Manual foreground administrator step only')
    m,raw,data=validate(stage,expected,installer);root=Path(m['install_root']);rule=Path(m['rule'])
    require(not root.exists() and not rule.exists(),'Never overwrite complete or partial installation')
    protected(root.parent);protected(rule.parent)
    parent=Path(m['borrowed']['cdh']['root']);protected(parent/'run/active.lock')
    lock=os.open(parent/'run/active.lock',os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if m.get('replacement'):check_replaced(m)
        root.mkdir(mode=0o755)
        for n,b in dict(data,**{'manifest.json':raw}).items():
            if n in m.get('hardlinks',{}):
                src=Path(m['hardlinks'][n]);protected(src);require(digest(held(src,0))==m['files'][n],'Protected reuse changed');os.link(src,root/n,follow_symlinks=False);require(digest(held(root/n,0))==m['files'][n],'Reused link differs');continue
            with (root/n).open('xb')as f:f.write(b);f.flush();os.fsync(f.fileno())
            (root/n).chmod(0o555 if n in ['broker','loader-F','loader-R']else 0o444)
        (root/'run').mkdir(mode=0o700)
        for n,b in [('active.lock',b''),('quota',(str(m.get('initial_used',0))+'\n').encode())]:
            with (root/'run'/n).open('xb')as f:f.write(b);f.flush();os.fsync(f.fileno())
            (root/'run'/n).chmod(0o600)
        with (root/'admission.json').open('x')as f:json.dump(admission_receipt(m),f)
        (root/'admission.json').chmod(0o444)
        subprocess.run(['/usr/sbin/visudo','-cf',str(root/'sudoers')],check=True,timeout=10,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
        # Rule activation last; a partial root is retained evidence, never PASS.
        with rule.open('xb')as f:f.write(data['sudoers']);f.flush();os.fsync(f.fileno())
        rule.chmod(0o440);protected(rule)
        require(held(rule,0)==data['sudoers'],'Activated rule differs')
        subprocess.run(['/usr/sbin/visudo','-cf',str(rule)],check=True,timeout=10,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    finally:os.close(lock)
    print('POLICY_RESEARCH_INSTALLED_FINITE '+str(m['limit'])+' carried='+str(m.get('initial_used',0)),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('--stage',type=Path,required=True);p.add_argument('--manifest-sha256',required=True);p.add_argument('--installer-sha256',required=True);a=p.parse_args()
    require(globals().get('VERIFIED_INSTALLER_SHA256')==a.installer_sha256,'Sealed isolated bootstrap required')
    install(a.stage,a.manifest_sha256,a.installer_sha256)

if __name__=='__main__':main()
