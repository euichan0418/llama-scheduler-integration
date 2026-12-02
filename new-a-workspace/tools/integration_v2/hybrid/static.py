# SPDX-License-Identifier: GPL-2.0
"""ELF/code/relocation comparison and libbpf open-only checks, never load."""
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from intel_experiment import require
import scx
from .build import HERE, verify_bundle


def elf(path):
    data = Path(path).read_bytes()
    header = struct.unpack_from('<16sHHIQQQIHHHHHH', data)
    require(header[0][:6] == b'\x7fELF\x02\x01', 'H static check requires little-endian ELF64')
    sections = [struct.unpack_from('<IIQQQQIIQQ', data, header[6] + i*header[11]) for i in range(header[12])]
    def raw(section):
        return data[section[4]:section[4]+section[5]]
    def string(table, offset):
        return table[offset:table.index(0, offset)].decode()
    names = raw(sections[header[13]])
    payload = {string(names, s[0]): raw(s) for s in sections}
    relocations = {}
    for section in sections:
        if section[1] != 9:
            continue
        symbols = sections[section[6]]
        symbol_names = raw(sections[symbols[6]])
        values = []
        for position in range(0, section[5], section[9]):
            offset, info = struct.unpack_from('<QQ', raw(section), position)
            symbol = struct.unpack_from('<IBBHQQ', data, symbols[4] + (info >> 32)*symbols[9])
            values.append((offset, info & 0xffffffff, string(symbol_names, symbol[0])))
        relocations[string(names, sections[section[7]][0])] = values
    return payload, relocations


def check(bundle):
    manifest = verify_bundle(bundle)
    with tempfile.TemporaryDirectory(prefix='h-static-') as temporary:
        out = Path(temporary)
        multiarch = subprocess.check_output(['cc', '-dumpmachine'], text=True).strip()
        includes = ['-I' + str(p) for p in [bundle/'include', HERE/'native', scx.SCHEDULER_HEADERS]]
        # Installed bundles omit build-only headers. Regenerate from the same BTF.
        if not (bundle/'include/vmlinux.h').exists():
            with (out/'vmlinux.h').open('x') as stream:
                subprocess.run(['bpftool', 'btf', 'dump', 'file', str(scx.BTF), 'format', 'c'], stdout=stream, check=True)
            includes.insert(0, '-I' + str(out))
        parent = out/'d.bpf.o'
        subprocess.run(['clang', '-target', 'bpf', '-D__TARGET_ARCH_x86', '-DNEW_A_DIAGNOSTICS',
            '-g', '-O2', '-Wall', '-Werror', *includes, '-I/usr/include/'+multiarch,
            '-c', str(HERE/'tests/reference/d.bpf.c'), '-o', str(parent)], check=True)
        d, dr = elf(parent)
        h, hr = elf(bundle/'h.bpf.o')
        unchanged = ['llama_enqueue', 'llama_dispatch', 'llama_running', 'llama_stopping',
                     'llama_enable', 'llama_init', 'llama_exit', 'new_a_set_cpumask']
        for name in unchanged:
            section = next(k for k in d if k.endswith('/'+name))
            require(d[section] == h[section] and dr.get(section) == hr.get(section), 'H parent callback changed: '+name)
        btf = subprocess.check_output(['bpftool', 'btf', 'dump', 'file', str(bundle/'h.bpf.o'), 'format', 'raw'], text=True)
        ops = btf.split("STRUCT 'sched_ext_ops'", 1)[1].split('\n[', 1)[0]
        bits = int(re.search(r"'flags' type_id=\d+ bits_offset=(\d+)", ops)[1])
        flags = struct.unpack_from('<Q', h['.struct_ops.link'], bits//8)[0]
        require(flags == 8, 'H must use SCX_OPS_SWITCH_PARTIAL only')
        helper = out/'open-only'
        subprocess.run(['cc', '-O2', '-Wall', '-Wextra', '-Werror', '-I'+str(HERE/'native'),
                        str(HERE/'tests/open_object.c'), '-o', str(helper), '-lbpf'], check=True)
        opened = subprocess.check_output([str(helper), str(bundle/'h.bpf.o')], text=True).strip()
    result = dict(status='STATIC_PASS_NOT_VERIFIER', policy='H', programs=12, ops_flags=flags,
                  unchanged_D_callbacks_code_and_relocations=unchanged, open_only=opened,
                  object_sha256=manifest['files']['h.bpf.o'], verifier='NOT_RUN', attach='NOT_RUN', inference='NOT_RUN')
    return result
