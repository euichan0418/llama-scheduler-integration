# SPDX-License-Identifier: GPL-2.0
"""Build a standalone installable bundle from the Integration V2 engine."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import uuid

from intel_experiment import read, require, run_logged, save, sha
import runtime
import scx

HERE = Path(__file__).resolve().parent
NATIVE = HERE / 'native'
INSTALL_BASE = Path('/usr/local/libexec/llama-scheduler')


def source_identity():
    source_files = [*NATIVE.glob('*'), *HERE.glob('*.py'), *HERE.glob('*.json'),
                    Path(runtime.__file__), Path(scx.__file__), scx.CODE / 'guard_domain.h', scx.CODE / 'monitor.h',
                    *scx.SCHEDULER_HEADERS.glob('*.h')]
    source_files += [p for p in runtime.TOPOLOGY.parent.rglob('*') if p.suffix in ['.py', '.c', '.h']]
    return {str(p.relative_to(runtime.WORKSPACE)): sha(p) for p in source_files}


def server_contract(directory):
    manifest = runtime.verify_build(directory)
    require(manifest['backend'] == 'openmp' and manifest['markers'] == 'all',
            'H requires the reviewed CPU OpenMP build with --markers all; state-only is unsupported')
    expected = read(HERE / 'server-contract.json')
    inputs = read(directory / 'inputs.json')
    require(runtime.input_fingerprint(inputs['source_files']) == expected['source_tree_fingerprint'],
            'H unreviewed server source tree; re-review the call/return contract, do not override')
    for name, digest in expected['source_files'].items():
        require(inputs['source_files'].get(name) == digest, 'H unreviewed server call structure: ' + name)
    for filename, symbol in [('libllama-server-impl.so', 'llama_scx_phase_v1'),
                             ('libllama.so', 'llama_decode_with_options')]:
        library = directory / 'bin' / filename
        symbols = subprocess.check_output(['nm', '-D', '--defined-only', str(library)], text=True)
        require(any(line.split()[-1] == symbol for line in symbols.splitlines()), 'H missing symbol: ' + symbol)
    return manifest


def valid_install_root(path):
    path = Path(path)
    return path.parent == INSTALL_BASE and re.fullmatch(r'h-[0-9a-f]{32}', path.name) is not None


def verify_artifacts(directory, manifest):
    require(manifest['schema'] == 1 and manifest['status'] == 'COMPILED_NOT_LOADED', 'H bundle schema/status differs')
    require(valid_install_root(manifest['install_root']), 'H install destination is outside the product namespace')
    require('h-manifest.json' not in manifest['files'], 'H manifest cannot self reference')
    require(manifest['kernel'] == os.uname().release and manifest['btf_sha256'] == sha(scx.BTF),
            'H kernel/BTF changed; rebuild, do not override')
    for name, digest in manifest['files'].items():
        relative = Path(name)
        require(not relative.is_absolute() and '..' not in relative.parts, 'H unsafe bundle filename')
        path = directory / relative
        require(not path.is_symlink() and sha(path) == digest, 'H artifact differs: ' + name)
    for name, target in manifest['symlinks'].items():
        require(Path(name).parent == Path('engine/bin') and Path(target).name == target and
                'engine/bin/' + target in (manifest['files'] | manifest['symlinks']), 'H unsafe engine alias')
        require((directory / name).is_symlink() and os.readlink(directory / name) == target, 'H engine alias differs')
        resolved = (directory / name).resolve(strict=True)
        require(resolved.parent == (directory / 'engine/bin').resolve() and
                resolved.relative_to(directory.resolve()).as_posix() in manifest['files'], 'H alias leaves sealed engine')
    return manifest


def verify_bundle(directory):
    manifest = read(directory / 'h-manifest.json')
    verify_artifacts(directory, manifest)
    for name, digest in manifest.get('sources', {}).items():
        require(sha(runtime.WORKSPACE / name) == digest, 'H integration source changed; rebuild: ' + name)
    return manifest


def build(directory, engine):
    manifest = server_contract(engine)
    sources = source_identity()
    require(shutil.disk_usage(directory.parent).free > 512 * 2**20, 'H build needs a 512 MiB free-space reserve')
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    include = directory / 'include'
    include.mkdir()
    root = INSTALL_BASE / ('h-' + uuid.uuid4().hex)
    shutil.copytree(engine / 'bin', directory / 'engine/bin', symlinks=True)
    for path in (directory / 'engine/bin').iterdir():
        require(not path.is_dir(), 'H engine must contain only files and local aliases')
        if path.is_symlink():
            require(Path(os.readlink(path)).name == os.readlink(path) and path.resolve().name in manifest['artifacts'] and
                    path.resolve().parent == (directory / 'engine/bin').resolve(),
                    'H engine alias escapes the verified artifact set')
        else:
            require(path.name in manifest['artifacts'], 'H engine contains an unsealed file: ' + path.name)
            require(sha(path) == manifest['artifacts'][path.name], 'H engine changed while copied: ' + path.name)
    with (include / 'vmlinux.h').open('x') as output:
        subprocess.run(['bpftool', 'btf', 'dump', 'file', str(scx.BTF), 'format', 'c'],
                       stdout=output, check=True, timeout=30)
    btf_sha = sha(scx.BTF)
    multiarch = subprocess.check_output(['cc', '-dumpmachine'], text=True).strip()
    includes = ['-I' + str(p) for p in [include, NATIVE, scx.CODE, scx.SCHEDULER_HEADERS]]
    includes += ['-I/usr/include/' + multiarch]
    obj = directory / 'h.bpf.o'
    run_logged(['clang', '-target', 'bpf', '-D__TARGET_ARCH_x86', '-DNEW_A_DIAGNOSTICS',
                '-g', '-O2', '-Wall', '-Werror', *includes, '-c', str(NATIVE / 'h.bpf.c'), '-o', str(obj)],
               directory / 'bpf-build.log', 120)
    library = (engine / 'bin/libllama.so').resolve().name
    server, marker = root / 'engine/bin/llama-server', root / 'engine/bin/libllama-server-impl.so'
    assets = [(p.relative_to(directory).as_posix(), sha(p)) for p in sorted((directory / 'engine/bin').iterdir())
              if not p.is_symlink()]
    assets.append(('h.bpf.o', sha(obj)))
    lines = ['#define H_SERVER_ELF ' + json.dumps(str(server)),
             '#define H_MARKER_ELF ' + json.dumps(str(marker)),
             'static const struct {const char *path,*sha256;} h_engine_assets[] = {']
    lines += ['{' + json.dumps(str(root / name)) + ',' + json.dumps(digest) + '},' for name, digest in assets]
    (include / 'engine-seal.h').write_text('\n'.join(lines) + '\n};\n')
    deps = runtime.SOURCE / 'examples/gguf-hash/deps/sha256'
    flags = ['cc', '-std=gnu11', '-O2', '-g', '-Wall', '-Wextra', '-Werror', '-Wno-misleading-indentation',
             '-DNEW_A_DIAGNOSTICS', *includes, '-I' + str(deps), '-I' + str(deps.parent),
             '-DBPF_OBJECT_PATH=' + json.dumps(str(root / 'h.bpf.o')),
             '-DRUNTIME_OBJECT_SHA256=' + json.dumps(sha(obj)), '-DRUNTIME_POLICY="H"',
             '-DH_DECODE_ELF=' + json.dumps(str(root / 'engine/bin' / library))]
    run_logged([*flags, str(NATIVE / 'loader.c'), str(deps / 'sha256.c'), '-o', str(directory / 'loader'),
                '-lbpf', '-lelf', '-lz'], directory / 'loader-build.log', 120)
    run_logged(['cc', '-std=gnu11', '-O2', '-Wall', '-Wextra', '-Werror', *includes,
                str(scx.CODE / 'llama_scx_child.c'), '-o', str(directory / 'llama_scx_child')],
               directory / 'child-build.log', 60)
    files = {name: digest for name, digest in assets}
    files.update({name: sha(directory / name) for name in ['loader', 'llama_scx_child']})
    symlinks = {p.relative_to(directory).as_posix(): os.readlink(p)
                for p in (directory / 'engine/bin').iterdir() if p.is_symlink()}
    require(sha(scx.BTF) == btf_sha, 'H BTF changed during build')
    require(source_identity() == sources, 'H integration source changed during build')
    save(directory / 'h-manifest.json', dict(schema=1, status='COMPILED_NOT_LOADED',
         kernel=os.uname().release, btf_sha256=btf_sha, install_root=str(root), engine=manifest,
         files=files, symlinks=symlinks, sources=sources,
         source_contract=read(HERE / 'server-contract.json'),
         verifier='NOT_RUN', attach='NOT_RUN', inference='NOT_RUN', policy='H_CALL_SCOPED_PREFILL_X_ELSE_D'))
    verify_bundle(directory)
    return root


def install(directory):
    require(os.getuid() == os.geteuid() == 0, 'install-h is an administrator-only manual step')
    manifest = verify_bundle(directory)
    root = Path(manifest['install_root'])
    require(not root.exists(), 'H never overwrites an existing installation')
    for parent in reversed(root.parents):
        if parent.exists():
            st = parent.lstat()
            require(not parent.is_symlink() and st.st_uid == 0 and st.st_mode & 0o022 == 0,
                    'H writable/untrusted installation parent: ' + str(parent))
        else:
            parent.mkdir(mode=0o755)
    root.mkdir(mode=0o755)
    # Exclusive files and hash revalidation close source replacement races.
    for name, digest in manifest['files'].items():
        src, dst = directory / name, root / name
        dst.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        fd = os.open(src, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        with os.fdopen(fd, 'rb') as input_stream, dst.open('xb') as output_stream:
            shutil.copyfileobj(input_stream, output_stream)
        dst.chmod(0o755 if name in ['loader', 'llama_scx_child', 'engine/bin/llama-server'] else 0o644)
        require(sha(dst) == digest, 'H installation copy/hash failure; incomplete installation retained: ' + str(root))
    for name, target in manifest['symlinks'].items():
        (root / name).symlink_to(target)
    with (root / 'h-manifest.json').open('x') as output:
        json.dump(manifest, output, indent=2)
        output.write('\n')
    (root / 'h-manifest.json').chmod(0o644)
    return root


CONTROLLER_UPDATE_FILES = {
    'tools/integration_v2/hybrid/session.py',
    'tools/integration_v2/hybrid/build.py',
    'tools/integration_v2/hybrid/cli.py',
    'tools/integration_v2/hybrid/one_terminal.py',
}


def controller_revision():
    # The manual env-i root installer has no SUDO_UID. Trust only this exact
    # approved checkout for a read-only rev-parse; never change global Git config.
    return runtime.run_capture(['git', '-c', 'safe.directory='+str(runtime.WORKSPACE.parent),
                                '-C', str(runtime.WORKSPACE), 'rev-parse', 'HEAD'])


def controller_transition(directory, old, new):
    """Explicit receipt migration; never relax verify_bundle or change native assets."""
    require(directory == Path(old['install_root']), 'Controller update requires the exact installed namespace')
    verify_artifacts(directory, old)
    require(set(old['sources']) <= set(new['sources']), 'Source inventory removed entries; full build required')
    changed = {name for name in new['sources'] if old['sources'].get(name) != new['sources'][name]}
    require(changed and changed <= CONTROLLER_UPDATE_FILES, 'Native/noncontroller sources changed; full build required')
    require(new['sources'] == source_identity(), 'Staged controller receipt does not match current sources')
    keep = ['schema', 'status', 'install_root', 'kernel', 'btf_sha256', 'files', 'symlinks', 'engine', 'source_contract', 'policy']
    require(all(old.get(k) == new.get(k) for k in keep), 'Controller update cannot replace native/build/kernel assets')
    require(new['controller_revision'] == controller_revision(),
            'Controller receipt revision differs from checkout')
    update = new['controller_update']
    require(update['from_manifest_sha256'] == sha(directory/'h-manifest.json') and
            update['changed_sources'] == sorted(changed), 'Controller update base or change inventory differs')
    for name, digest in new['sources'].items():
        require(sha(runtime.WORKSPACE/name) == digest, 'Controller update source changed: '+name)
    return changed


def stage_controller_update(directory, receipt):
    old = read(directory/'h-manifest.json')
    new = dict(old, sources=source_identity(),
               controller_revision=controller_revision())
    changed = sorted(name for name in new['sources'] if old['sources'].get(name) != new['sources'][name])
    new['controller_update'] = dict(from_manifest_sha256=sha(directory/'h-manifest.json'), changed_sources=changed,
                                  native_assets='UNCHANGED_REUSED', actual_kernel_validation='NOT_RUN')
    controller_transition(directory, old, new)
    with receipt.open('x') as stream:
        json.dump(new, stream, indent=2); stream.write('\n')
    return sha(receipt)


def install_controller_update(directory, receipt):
    require(os.getuid() == os.geteuid() == 0, 'Controller receipt installation is a manual administrator-only step')
    old, new = read(directory/'h-manifest.json'), read(receipt)
    require(valid_install_root(directory), 'Controller update outside product namespace')
    for p in [directory, *directory.parents, directory/'h-manifest.json', *[directory/n for n in old['files']]]:
        st = p.lstat()
        require(not p.is_symlink() and st.st_uid == 0 and not st.st_mode & 0o022, 'Untrusted installed asset: '+str(p))
    controller_transition(directory, old, new)
    previous = directory/('h-manifest.before-'+sha(directory/'h-manifest.json')+'.json')
    with previous.open('x') as output:
        output.write((directory/'h-manifest.json').read_text()); output.flush(); os.fsync(output.fileno())
    previous.chmod(0o644)
    pending = directory/('h-manifest.pending-'+uuid.uuid4().hex+'.json')
    with pending.open('x') as output:
        json.dump(new, output, indent=2); output.write('\n'); output.flush(); os.fsync(output.fileno())
    pending.chmod(0o644)
    require(sha(directory/'h-manifest.json') == new['controller_update']['from_manifest_sha256'], 'Installed receipt changed during update')
    os.replace(pending, directory/'h-manifest.json')
    verify_bundle(directory)
    return directory
