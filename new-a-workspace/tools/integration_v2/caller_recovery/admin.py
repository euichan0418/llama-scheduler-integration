#!/usr/bin/env python3
"""Isolated Git-free, held-byte installer for a seven-load continuation grant.

The existing root quota is *read*, never reset or increased. A new namespace is
created only after proving the old failure preceded token/guard/Loader creation.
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
FILES = {'broker', 'sudoers', 'FINAL_INPUTS.sha256'}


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
    user = pwd.getpwuid(m['uid']).pw_name
    require(re.fullmatch('[a-zA-Z0-9_-]+',user), 'Unsafe user')
    b = m['install_root']+'/broker'
    return (f'{user} ALL=(root) NOPASSWD: {b} ^probe$, {b} ^status$, {b} ^programs$, {b} ^links$, '
            f'{b} ^[CH] [0-9a-f]{{32}} [0-9]+ [0-9]+$, {b} ^stop [0-9a-f]{{32}}$\n').encode()


def validate(stage, expected, installer):
    raw = held(stage/'manifest.json',stage.stat().st_uid,1048576)
    require(digest(raw) == expected, 'Approved grant changed')
    m = json.loads(raw)
    require(m['schema'] == 1 and m['installer_sha256'] == installer and m['uid'] == stage.stat().st_uid and not stage.is_symlink() and not stage.stat().st_mode & 0o022, 'Stage/installer mismatch')
    r = Path(m['install_root'])
    require(r.parent == BASE and re.fullmatch('cgr-[0-9a-f]{32}',r.name) and m['rule'] == '/etc/sudoers.d/llama-'+r.name, 'Unsafe grant destination')
    require(m['sequence'] == 'HCCHCHC' and m['limit'] == 7 and set(m['files']) == FILES, 'Not the reviewed seven-load continuation')
    require(m['kernel'] == os.uname().release and m['boot'] == Path('/proc/sys/kernel/random/boot_id').read_text().strip() and m['btf'] == digest(Path('/sys/kernel/btf/vmlinux').read_bytes()), 'Kernel/boot/BTF changed')
    for kind, item in m['borrowed'].items():
        p = Path(item['root'])
        require(p.parent == BASE and re.fullmatch(kind+'-[0-9a-f]{32}',p.name), 'Unsafe borrowed namespace')
        borrowed=receipt(p,item['receipt'],item['sha256'])
        if kind=='cps':
            protected(Path('/usr/sbin/visudo'))
            require(digest(held(Path('/usr/sbin/visudo'),0))==borrowed['admin_tools']['visudo'],'Administrator tool changed')
    data = {n:held(stage/n,m['uid']) for n in FILES}
    require(all(digest(b) == m['files'][n] for n,b in data.items()), 'Held payload changed')
    require(data['sudoers'] == rule_text(m) and data['FINAL_INPUTS.sha256'] == (m['files']['broker']+'\n'+m['files']['sudoers']+'\n').encode(), 'Rule/final receipt mismatch')
    require(data['broker'][:6] == b'\x7fELF\x02\x01' and int.from_bytes(data['broker'][18:20],'little') == 62, 'Wrong native ELF')
    require(Path('/sys/kernel/sched_ext/state').read_text().strip() == 'disabled' and Path('/proc/sys/kernel/bpf_stats_enabled').read_text().strip() == '0', 'Not a safe disabled/statistics-OFF boundary')
    return m,raw,data


def admission(m):
    """Read protected old quota/lease, prove the failed token never got a guard."""
    root = Path(m['borrowed']['cdh']['root'])
    protected(root/'run/active.lock')
    lock = os.open(root/'run/active.lock',os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        protected(root/'run/quota')
        q = held(root/'run/quota',0,32)
        require(q == b'42\n', 'OLD_QUOTA_NOT_42: no automatic recovery')
        token = m['failed_token']
        require(re.fullmatch('[a-f0-9]{32}',token), 'Bad failed token')
        require(not os.path.lexists(root/'run'/token), 'FAILED_TOKEN_CREATED: cleanup review required')
        # Final required manual confirmation is recorded before any new load.
        return lock,dict(old_quota=42,failed_token_absent=True,old_active_lease='EXCLUSIVE',kernel_load='NOT_STARTED')
    except BaseException:
        os.close(lock)
        raise


def install(stage, expected, installer):
    require(os.getuid() == os.geteuid() == 0, 'Real administrator entry required')
    m,raw,data = validate(stage,expected,installer)
    root,rule = Path(m['install_root']),Path(m['rule'])
    require(not os.path.lexists(root) and not os.path.lexists(rule), 'Existing/partial grant preserved; never overwrite')
    protected(root.parent);protected(rule.parent)
    lock,proof = admission(m)
    try:
        root.mkdir(mode=0o755)
        for n,b in {**data,'manifest.json':raw}.items():
            with (root/n).open('xb') as f:
                f.write(b);f.flush();os.fsync(f.fileno())
            (root/n).chmod(0o555 if n == 'broker' else 0o444)
            protected(root/n)
            require(held(root/n,0) == b, 'Installed bytes differ')
        (root/'run').mkdir(mode=0o700)
        for n,b in [('quota',b'0\n'),('active.lock',b'')]:
            with (root/'run'/n).open('xb') as f:
                f.write(b);f.flush();os.fsync(f.fileno())
            (root/'run'/n).chmod(0o600)
        with (root/'admission.json').open('x') as f:json.dump(proof,f)
        (root/'admission.json').chmod(0o444)
        subprocess.run(['/usr/sbin/visudo','-cf',str(root/'sudoers')],check=True,timeout=10,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
        with rule.open('xb') as f:
            f.write(data['sudoers']);f.flush();os.fsync(f.fileno())
        rule.chmod(0o440);protected(rule)
        require(held(rule,0) == data['sudoers'], 'Activated rule differs')
        subprocess.run(['/usr/sbin/visudo','-cf',str(rule)],check=True,timeout=10,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    finally:os.close(lock)
    print('CGR_ROOT_ADMISSION_CONFIRMED '+json.dumps(proof),flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--stage',type=Path,required=True);p.add_argument('--manifest-sha256',required=True);p.add_argument('--installer-sha256',required=True);a=p.parse_args()
    require(globals().get('VERIFIED_INSTALLER_SHA256') == a.installer_sha256, 'Sealed isolated bootstrap required')
    install(a.stage,a.manifest_sha256,a.installer_sha256)


if __name__ == '__main__':main()
