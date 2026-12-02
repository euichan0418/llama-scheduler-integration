#!/usr/bin/env python3
"""Git-free administrator boundary; stdlib only, immutable approved input bytes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess

BASE = Path('/usr/local/libexec/llama-scheduler')
NAMES = {'collector', 'broker', 'collector.bpf.o', 'sudoers', 'FINAL_INPUTS.sha256'}
INSTALLER_KEY = 'tools/integration_v2/caller_state/admin_install.py'
PROGRAMS = {'cps_marker', 'cps_enter', 'cps_return', 'cps_command_probe', 'cps_switch', 'cps_wakeup'}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def held(path, owner, maximum=16777216):
    """No second pathname open is used to copy verified payloads."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    with os.fdopen(fd, 'rb') as source:
        a = os.fstat(source.fileno())
        require(stat.S_ISREG(a.st_mode) and a.st_uid == owner and not a.st_mode & 0o022,
                'Unsafe file owner/type/mode: ' + str(path))
        data = source.read(maximum + 1)
        b = os.fstat(source.fileno())
    require(len(data) <= maximum and (a.st_dev, a.st_ino, a.st_size, a.st_mtime_ns, a.st_ctime_ns) ==
            (b.st_dev, b.st_ino, b.st_size, b.st_mtime_ns, b.st_ctime_ns), 'Input changed while held: ' + str(path))
    return data


def protected(path):
    for p in [path, *path.parents]:
        s = p.lstat()
        require(not p.is_symlink() and s.st_uid == 0 and not s.st_mode & 0o022,
                'Unprotected administrator path: ' + str(p))


def namespace(value, kind):
    p = Path(value)
    require(p.parent == BASE and re.fullmatch(kind + '-[a-f0-9]{32}', p.name), 'Unsafe install namespace')
    return p


def receipt(root, name, expected):
    protected(root / name)
    raw = held(root / name, 0, 1048576)
    require(digest(raw) == expected, 'Borrowed root receipt changed')
    m = json.loads(raw)
    for name, sha in m['files'].items():
        rel = Path(name)
        require(not rel.is_absolute() and '..' not in rel.parts, 'Unsafe borrowed filename')
        protected(root / rel)
        require(digest(held(root / rel, 0, 134217728)) == sha, 'Borrowed root asset changed: ' + name)
    for name, target in m.get('symlinks', {}).items():
        p = root / name
        require(Path(name).parent == Path('engine/bin') and Path(target).name == target,
                'Unsafe borrowed alias')
        protected(p.parent)
        require(p.is_symlink() and p.lstat().st_uid == 0 and os.readlink(p) == target,
                'Borrowed alias changed')
        resolved = p.resolve(strict=True)
        require(resolved.parent == root / 'engine/bin' and str(resolved.relative_to(root)) in m['files'],
                'Borrowed alias leaves verified engine')
    return m


def validate(stage, manifest_hash, installer_hash):
    # The passed hash approves exact bytes, not a user-reported PASS flag.
    raw = held(stage / 'manifest.json', stage.stat().st_uid, 1048576)
    require(digest(raw) == manifest_hash, 'Approved manifest snapshot changed')
    m = json.loads(raw)
    require(m['schema'] == 2 and stage.stat().st_uid == m['uid'] and
            not stage.is_symlink() and not stage.stat().st_mode & 0o022, 'Unsafe stage/schema/owner')
    require(m['sources'][INSTALLER_KEY] == installer_hash, 'Installer/manifest binding changed')
    root = namespace(m['install_root'], 'cps')
    require(m['rule'] == '/etc/sudoers.d/llama-' + root.name and set(m['files']) == NAMES,
            'Unsafe rule/payload inventory')
    require(m['kernel'] == os.uname().release and
            m['boot'] == Path('/proc/sys/kernel/random/boot_id').read_text().strip() and
            m['btf'] == digest(Path('/sys/kernel/btf/vmlinux').read_bytes()), 'Kernel/BTF/boot changed')
    a = m['abi']
    require(set(a['programs']) == PROGRAMS and len(a['programs']) == 6 and
            (a['state_size'], a['calls_offset'], a['call_size']) == (1216, 352, 144), 'Collector ABI changed')
    h = receipt(namespace(m['h_installation'], 'h'), 'h-manifest.json', m['h_receipt'])
    c = receipt(namespace(m['comparison_installation'], 'cdh'), 'manifest.json', m['comparison_receipt'])
    require(h['kernel'] == c['kernel'] == m['kernel'] and h['btf_sha256'] == c['btf_sha256'] == m['btf'],
            'Borrowed kernel/BTF differs')
    require(c['h_installation'] == m['h_installation'] and c['h_manifest_sha256'] == m['h_receipt'],
            'Borrowed H/CDH relation changed')
    p = m['provenance']
    require(re.fullmatch('[a-f0-9]{40}', p['source_head']) and
            p['build_id'] == h['engine']['build_id'] and
            p['build_source_revision'] == h['engine']['source_revision'], 'Approved build provenance differs')
    data = {name: held(stage / name, m['uid']) for name in NAMES}
    for name, value in data.items():
        require(digest(value) == m['files'][name], 'Held payload hash differs: ' + name)
    expected = ''.join(m['files'][n] + '\n' for n in ['broker', 'collector', 'collector.bpf.o', 'sudoers'])
    require(data['FINAL_INPUTS.sha256'] == expected.encode(), 'Final receipt order differs')
    for name, machine in [('broker', 62), ('collector', 62), ('collector.bpf.o', 247)]:
        require(data[name][:6] == b'\x7fELF\x02\x01' and int.from_bytes(data[name][18:20], 'little') == machine,
                'Wrong payload ELF: ' + name)
    user = pwd.getpwuid(m['uid']).pw_name
    require(re.fullmatch('[a-zA-Z0-9_-]+', user), 'Unsafe username')
    broker = str(root / 'broker')
    rule = f'{user} ALL=(root) NOPASSWD: {broker} ^probe$, {broker} ^links$, {broker} ^programs$, {broker} ^observe [CH] [0-9]+ [0-9]+ [0-9]+ [0-9]+$\n'
    require(data['sudoers'] == rule.encode(), 'Rule is not the fixed minimal broker rule')
    protected(Path('/usr/sbin/visudo'))
    require(digest(held(Path('/usr/sbin/visudo'), 0)) == m['admin_tools']['visudo'], 'Administrator tool changed')
    return m, raw, data


class RootWriter:
    def __init__(self):
        require(os.getuid() == os.geteuid() == 0, 'Administrator entry requires real root')

    def path(self, path):
        return path

    def parents(self, root, rule):
        protected(root.parent)
        protected(rule.parent)

    def owner(self, path):
        protected(path)

    def syntax(self, path):
        subprocess.run(['/usr/sbin/visudo', '-cf', str(path)], check=True,
                       env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'}, timeout=10)


def install_stage(stage, manifest_hash, installer_hash, writer):
    # All provenance-free administrator validation completes before first write.
    m, raw, data = validate(stage, manifest_hash, installer_hash)
    root, rule = writer.path(Path(m['install_root'])), writer.path(Path(m['rule']))
    require(not os.path.lexists(root) and not os.path.lexists(rule), 'Existing/partial install preserved; no overwrite')
    writer.parents(root, rule)
    root.mkdir(mode=0o755)
    for name in sorted(NAMES):
        with (root / name).open('xb') as f:
            f.write(data[name])
        (root / name).chmod(0o755 if name in ['collector', 'broker'] else 0o644)
    with (root / 'manifest.json').open('xb') as f:
        f.write(raw)
    (root / 'manifest.json').chmod(0o644)
    for name, content in {**data, 'manifest.json': raw}.items():
        writer.owner(root / name)
        require(held(root / name, (root / name).stat().st_uid) == content, 'Installed bytes differ')
    writer.syntax(root / 'sudoers')
    # No rule is activated until every root-owned payload is checked.
    with rule.open('xb') as f:
        f.write(data['sudoers'])
    rule.chmod(0o440)
    writer.owner(rule)
    require(held(rule, rule.stat().st_uid) == data['sudoers'], 'Installed rule differs')
    writer.syntax(rule)
    return root


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--stage', type=Path, required=True)
    p.add_argument('--manifest-sha256', required=True)
    p.add_argument('--installer-sha256', required=True)
    a = p.parse_args()
    require(globals().get('VERIFIED_INSTALLER_SHA256') == a.installer_sha256,
            'Use the sealed bootstrap; never import user modules as administrator')
    print(install_stage(a.stage, a.manifest_sha256, a.installer_sha256, RootWriter()))


if __name__ == '__main__':
    main()
