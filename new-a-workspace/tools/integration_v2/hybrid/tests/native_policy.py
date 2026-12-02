# SPDX-License-Identifier: GPL-2.0
"""Compile actual policy selectors with native kernel helper doubles."""
import ctypes as C
from pathlib import Path
import random
import subprocess


def compile_and_check(here, output, include):
    native = here / 'native'
    template = (here / 'tests/selection_harness.c').read_text()
    template = template.replace('#include "new_a.h"', '#include "new_a.h"\n#include "h_state.h"\nstatic struct h_state hybrid_state;\nstatic struct h_selection_counts h_counts;\nstatic int h_choices;\nstatic int fail_previous_claim;')
    template = template.replace('u32 pid;', 'u32 pid, tgid;\n struct task_struct *group_leader;\n u64 start_boottime;')
    template = template.replace('#define BPF_CORE_READ(p, field) ((p)->field)',
        '#define READ1(p,a) ((p)->a)\n#define READ2(p,a,b) ((p)->a->b)\n#define GETREAD(_1,_2,NAME,...) NAME\n#define BPF_CORE_READ(p,...) GETREAD(__VA_ARGS__,READ2,READ1)(p,__VA_ARGS__)')
    template = template.replace('(void)map; (void)key;', '(void)key;\n if(map==&h_choices)return &h_counts;')
    template = template.replace('policy = *topology;', 'task.tgid=42;task.group_leader=&task;task.start_boottime=200;\n policy = *topology;')
    template = template.replace('if (cpu < 0 || cpu >= NEW_A_MAX_CPUS || !idle.bits[cpu])',
        'if(cpu==previous && fail_previous_claim){fail_previous_claim=0;return false;}\n\tif (cpu < 0 || cpu >= NEW_A_MAX_CPUS || !idle.bits[cpu])')
    template += '\nvoid set_claim_failure(int n){fail_previous_claim=n;}\nvoid *state_address(void){return &hybrid_state;}\nvoid set_gate(unsigned long long v){hybrid_state.target_tgid=42;hybrid_state.process_cookie=200;hybrid_state.gate=v;}\n'

    class Topology(C.Structure):
        _fields_ = [('magic', C.c_uint), ('enabled', C.c_uint), ('count', C.c_uint*3), ('cpus', (C.c_uint*1024)*3)]
    class Result(C.Structure):
        _fields_ = [('cpu', C.c_int)] + [(n, C.c_uint) for n in
            ['tier', 'claims', 'fallback', 'inserts', 'gets', 'puts', 'prev_attempts']] + [('fallback_prev', C.c_int), ('fallback_flags', C.c_ulonglong)]
    libraries = {}
    for name, source in {'D': here / 'tests/reference/d.bpf.c', 'X': here / 'tests/reference/x.bpf.c', 'H': native / 'h.bpf.c'}.items():
        target = output / ('selector-' + name)
        target.mkdir()
        text = source.read_text()
        selection = text[text.index('static __always_inline s32 pick_idle_from_list'):text.index('\nvoid BPF_STRUCT_OPS(llama_enqueue')]
        (target / 'selection.inc').write_text(selection)
        (target / 'harness.c').write_text(template)
        subprocess.run(['cc', '-shared', '-fPIC', '-O2', '-Wall', '-Werror', '-Wno-unknown-pragmas',
                        '-I' + str(native), '-I' + str(include), str(target / 'harness.c'), '-o', str(target / 'select.so')], check=True)
        lib = C.CDLL(str(target / 'select.so'))
        lib.run_select.restype = Result
        lib.run_select.argtypes = [C.POINTER(Topology), C.POINTER(C.c_uint), C.POINTER(C.c_uint), C.POINTER(C.c_uint),
                                  *[C.c_uint]*3, C.c_int, *[C.c_uint]*3, C.c_int, C.c_uint, C.c_ulonglong]
        lib.set_gate.argtypes = [C.c_ulonglong]
        libraries[name] = lib
    rng = random.Random(20261201)
    count = 0
    for iteration in range(16000):
        t = Topology()
        t.magic, t.enabled = 0x4e455741, iteration % 19 != 0
        tiers = [[0,2,4,6], list(range(8,16)), [1,3,5,7]] if iteration % 2 else [[0,17,65], [2,31,90,127], [1,18,66]]
        for i, cpus in enumerate(tiers):
            t.count[i] = len(cpus)
            for j, cpu in enumerate(cpus):
                t.cpus[i][j] = cpu
        cpus = sum(tiers, [])
        masks = [[c for c in cpus if rng.randrange(4)] for _ in range(3)]
        if iteration % 13 == 0:
            masks = [[0,2,4,6,8,9,10,11], cpus, cpus]
        if iteration % 17 == 0:
            masks[2] = []
        arrays = [(C.c_uint*len(mask))(*mask) for mask in masks]
        args = [C.byref(t), *arrays, *map(len, masks), rng.choice(cpus+[-1,1024]), rng.randrange(100000),
                int(iteration%23 == 0), int(iteration%29 == 0), 0, iteration%2, 0x12345678]
        for gate, reference in [(0, 'D'), (3, 'X'), ((1 << 63) | 3, 'D')]:
            libraries['H'].set_gate(gate)
            libraries['H'].set_claim_failure(int(iteration%11 == 0))
            libraries[reference].set_claim_failure(int(iteration%11 == 0))
            actual = libraries['H'].run_select(*args)
            expected = libraries[reference].run_select(*args)
            assert all(getattr(actual, f) == getattr(expected, f) for f, _ in Result._fields_), (iteration, gate)
            assert actual.claims <= 1 and actual.inserts <= 1 and actual.gets == actual.puts
            count += 1
    return count
