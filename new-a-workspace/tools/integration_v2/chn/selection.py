# SPDX-License-Identifier: GPL-2.0
import ctypes as C,random,subprocess
from pathlib import Path
from intel_experiment import require
from hybrid.build import HERE as H_HERE,NATIVE
from .policy import HERE,validate_source

def check(out):
    validate_source();template=(H_HERE/'tests/selection_harness.c').read_text()
    template=template.replace('#include "new_a.h"','#include "new_a.h"\n#include "h_state.h"\nstatic struct h_state hybrid_state;\nstatic struct h_selection_counts h_counts;\nstatic int h_choices;')
    template=template.replace('u32 pid;','u32 pid,tgid;struct task_struct*group_leader;u64 start_boottime;')
    template=template.replace('#define BPF_CORE_READ(p, field) ((p)->field)','#define R1(p,a) ((p)->a)\n#define R2(p,a,b) ((p)->a->b)\n#define GET(_1,_2,N,...) N\n#define BPF_CORE_READ(p,...) GET(__VA_ARGS__,R2,R1)(p,__VA_ARGS__)')
    template=template.replace('(void)map; (void)key;','(void)key;if(map==&h_choices)return &h_counts;')
    template=template.replace('policy = *topology;','task.tgid=42;task.group_leader=&task;task.start_boottime=200;policy = *topology;')
    template=template.replace('static struct result result;','static struct result result;\nstatic uint64_t trace[8192];static unsigned int trace_size,step,mutation,fail_claim;\nstatic void rec(unsigned kind,unsigned value){if(trace_size<8192)trace[trace_size++]=((uint64_t)kind<<32)|value;step++;if(mutation&&step==4){online.bits[value%1024]^=1;allowed.bits[(value+1)%1024]^=1;}}')
    template=template.replace('return cpu < NEW_A_MAX_CPUS && mask->bits[cpu];','rec(mask==&online?2:1,cpu);return cpu < NEW_A_MAX_CPUS && mask->bits[cpu];')
    template=template.replace('if (cpu == previous)','rec(3,(unsigned)cpu);if(fail_claim){fail_claim=0;return false;}\n if (cpu == previous)')
    template=template.replace('result.gets++;','rec(4,0);result.gets++;').replace('result.puts++;','rec(5,0);result.puts++;').replace('result.fallback++;','rec(6,(unsigned)prev);result.fallback++;').replace('result.inserts++;','result.inserts++;')
    template=template.replace('policy = *topology;','trace_size=step=0;memset(&h_counts,0,sizeof h_counts);policy = *topology;')
    template+='\nvoid configure(unsigned long long gate,unsigned m,unsigned fail){memset(&hybrid_state,0,sizeof hybrid_state);hybrid_state.target_tgid=42;hybrid_state.process_cookie=200;hybrid_state.gate=gate;mutation=m;fail_claim=fail;}\nunsigned trace_count(void){return trace_size;}\nconst uint64_t*trace_data(void){return trace;}\n'
    class Topology(C.Structure):_fields_=[('magic',C.c_uint),('enabled',C.c_uint),('count',C.c_uint*3),('cpus',(C.c_uint*1024)*3)]
    class Result(C.Structure):_fields_=[('cpu',C.c_int)]+[(n,C.c_uint)for n in ['tier','claims','fallback','inserts','gets','puts','prev_attempts']]+[('fallback_prev',C.c_int),('fallback_flags',C.c_ulonglong)]
    libs=[]
    for label,source in [('H',NATIVE/'h.bpf.c'),('N',HERE/'n.bpf.c')]:
        p=out/label;p.mkdir();s=source.read_text();(p/'selection.inc').write_text(s[s.index('static __always_inline s32 pick_idle_from_list'):s.index('\nvoid BPF_STRUCT_OPS(llama_enqueue')]);(p/'harness.c').write_text(template)
        dest=p/'select.so';subprocess.run(['cc','-shared','-fPIC','-O2','-Wall','-Werror','-Wno-unknown-pragmas','-I'+str(NATIVE),'-I'+str(HERE.parents[2]/'scheduler/include'),str(p/'harness.c'),'-o',str(dest)],check=True,capture_output=True,text=True)
        lib=C.CDLL(str(dest));lib.run_select.restype=Result;lib.run_select.argtypes=[C.POINTER(Topology),C.POINTER(C.c_uint),C.POINTER(C.c_uint),C.POINTER(C.c_uint),*[C.c_uint]*3,C.c_int,*[C.c_uint]*3,C.c_int,C.c_uint,C.c_ulonglong];lib.configure.argtypes=[C.c_ulonglong,C.c_uint,C.c_uint];lib.trace_data.restype=C.POINTER(C.c_ulonglong);libs.append(lib)
    rng=random.Random(20261203)
    for i in range(16000):
        t=Topology();t.magic=0x4e455741;t.enabled=i%19!=0
        tiers=[[0,2,4,6],[8,9,10,11],[1,3,5,7]]if i%2 else[[0,65,1023],[17,31],[]]
        if i%11==0:tiers[rng.randrange(3)]=[]
        for k,cs in enumerate(tiers):t.count[k]=len(cs);t.cpus[k][:len(cs)]=cs
        if i%71==0:t.count[2]=1025
        cpus=sum(tiers,[])or[0];masks=[[c for c in cpus if rng.randrange(4)]for _ in range(3)]
        if i%17==0:masks[2]=[]
        arrays=[(C.c_uint*len(x))(*x)for x in masks];args=[C.byref(t),*arrays,*map(len,masks),rng.choice(cpus+[-1,1024]),rng.randrange(2**31),i%23==0,i%29==0,0,i%2,0x12345678]
        for gate in [0,3,(1<<63)|3]:
            actual=[]
            for lib in libs:
                lib.configure(gate,i%7==0,i%13==0);r=lib.run_select(*args);actual.append(([getattr(r,n)for n,_ in Result._fields_],list(lib.trace_data()[:lib.trace_count()])))
            require(actual[0]==actual[1],f'Select/idle/online/fallback/DSQ transcript mismatch {i} gate{gate}')
    return dict(status='PASS',cases=48000,compared='CPU/tier/claims/local DSQ/fallback/online-mask get-put plus full ordered mask+idle helper transcript; empty tiers/restricted masks/online mutation/idle failure/active/inactive/fault gates')
