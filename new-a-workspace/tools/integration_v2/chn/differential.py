# SPDX-License-Identifier: GPL-2.0
"""Differential helper transcripts and state, not a second scheduler model."""
import ctypes as C,random,subprocess
from pathlib import Path
from intel_experiment import require
from hybrid.build import NATIVE
from .policy import HERE,validate_source

def check(out):
    validate_source();libs={}
    for label,source in [('H',NATIVE/'h.bpf.c'),('N',HERE/'n.bpf.c')]:
        dst=out/label;dst.mkdir();text=source.read_text()
        # Real diagnostic normal/error paths, and real running/stopping/DSQ callbacks.
        body=text[text.index('static __always_inline int read_mask'):text.index('\nvoid BPF_STRUCT_OPS(new_a_set_cpumask')]
        callbacks=text[text.index('void BPF_STRUCT_OPS(llama_enqueue'):text.index('\nvoid BPF_STRUCT_OPS(llama_enable')]
        (dst/'callbacks.inc').write_text('static __always_inline bool time_before(u64 a,u64 b){return(s64)(a-b)<0;}\n'+body+callbacks)
        target=dst/'callbacks.so';subprocess.run(['cc','-shared','-fPIC','-O2','-g','-Wall','-Wextra','-Werror','-Wno-unused-function','-Wno-unused-parameter','-I'+str(dst),'-I'+str(HERE.parents[2]/'scheduler/include'),'-DNEW_A_DIAGNOSTICS',str(HERE/'differential.c'),'-o',str(target)],check=True,capture_output=True,text=True)
        lib=C.CDLL(str(target));lib.run_case.argtypes=[C.c_uint]*5;libs[label]=lib
    class Result(C.Structure):_fields_=[('state',C.c_ubyte*2048),('state_size',C.c_uint),('trace_size',C.c_uint),('trace',C.c_ulonglong*4096)]
    for lib in libs.values():lib.run_case.restype=C.POINTER(Result)
    rng=random.Random(20261202);count=0;removed=0
    for i in range(20000):
        callback=i%4;flags=rng.randrange(1024);cpu=rng.choice([0,1,3,15,63,65,127,511,1023]);bits=rng.choice([0,1,16,64,65,1024,1025]);seed=rng.randrange(2**24)
        a=libs['H'].run_case(flags,callback,cpu,bits,seed).contents;b=libs['N'].run_case(flags,callback,cpu,bits,seed).contents
        require(a.state_size==b.state_size and bytes(a.state[:a.state_size])==bytes(b.state[:b.state_size]),f'State/Guard/DSQ mismatch case{i}')
        ta=list(a.trace[:a.trace_size]);tb=list(b.trace[:b.trace_size])
        if callback==0:
            require(ta and ta[0]>>32==8,'Parent unused CPU read changed');ta=ta[1:];removed+=1
        require(ta==tb,f'Helper arguments/order/side effects mismatch case{i}');count+=1
    return dict(status='PASS',cases=count,stopping_cases_with_exactly_one_removed_pure_read=removed,compared='Real stats/events/tracking/mask/DSQ/vtime/slice and all retained helper arguments/order; dynamic mask/task mutations at retained helper boundaries',kernel_concurrency='NOT_PROVEN',latency_or_cycles='NOT_MEASURED')
