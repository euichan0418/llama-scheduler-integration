"""Actual generated selectors + actual H state, kernel helper effects are doubles."""
import ctypes as C,json,random,subprocess
from pathlib import Path
from hashlib import sha256
from intel_experiment import require,save
import runtime
from hybrid import build
from . import policies

class Topology(C.Structure):
    _fields_=[('magic',C.c_uint),('enabled',C.c_uint),('count',C.c_uint*3),('cpus',(C.c_uint*1024)*3)]
class Result(C.Structure):
    _fields_=[('cpu',C.c_int)]+[(n,C.c_uint)for n in ['tier','claims','fallback','inserts','gets','puts','prev_attempts']]+[('fallback_prev',C.c_int),('fallback_flags',C.c_ulonglong)]

def compile_selectors(out):
    out.mkdir(parents=True,exist_ok=False)
    text=(build.HERE/'tests/selection_harness.c').read_text()
    text=text.replace('#include "new_a.h"','#include "new_a.h"\n#include "h_state.h"\nstatic struct h_state hybrid_state;static struct h_selection_counts h_counts;static int h_choices;\nstatic unsigned rng_value,rng_calls,ntrace,trace[8192],fail_once,close_gate,last_default_pid,counts_failure;\nstatic unsigned long long process_birth=200,task_birth=300,task_tgid=42;')
    text=text.replace('u32 pid;','u32 pid,tgid;struct task_struct*group_leader;u64 start_boottime;')
    text=text.replace('#define BPF_CORE_READ(p, field) ((p)->field)', '#define READ1(p,a) ((p)->a)\n#define READ2(p,a,b) ((p)->a->b)\n#define GETREAD(_1,_2,NAME,...) NAME\n#define BPF_CORE_READ(p,...) GETREAD(__VA_ARGS__,READ2,READ1)(p,__VA_ARGS__)')
    text=text.replace('(void)map; (void)key;', '(void)key;if(map==&h_choices)return counts_failure?NULL:&h_counts;')
    text=text.replace('policy = *topology;', 'struct task_struct leader={.start_boottime=process_birth};task.tgid=task_tgid;task.group_leader=&leader;task.start_boottime=task_birth;rng_calls=ntrace=0;policy = *topology;')
    text=text.replace('if (cpu == previous)', 'if(ntrace<8192)trace[ntrace++]=(u32)cpu;if(close_gate){__atomic_store_n(&hybrid_state.gate,0,__ATOMIC_RELEASE);close_gate=0;}if(fail_once&&cpu>=0&&cpu<NEW_A_MAX_CPUS){idle.bits[cpu]=false;fail_once=0;}\n\tif (cpu == previous)')
    text=text.replace('(void)p;\n\tresult.fallback++;','last_default_pid=p->pid;\n\tresult.fallback++;')
    text=text.replace('/* Generated directly', 'static unsigned __attribute__((unused)) bpf_get_prandom_u32(void){rng_calls++;return rng_value;}\n/* Generated directly')
    text+=r'''
void configure(unsigned long long gate,unsigned value,unsigned fail,unsigned close,unsigned long long birth,unsigned long long group_birth,unsigned long long tgid){
 memset(&hybrid_state,0,sizeof hybrid_state);hybrid_state.target_tgid=42;hybrid_state.process_cookie=200;hybrid_state.gate=gate;
 rng_value=value;fail_once=fail;close_gate=close;task_birth=birth;process_birth=group_birth;task_tgid=tgid;
}
unsigned get_trace(unsigned*out){memcpy(out,trace,ntrace*sizeof*trace);return ntrace;}
unsigned get_rng(void){return rng_calls;}
unsigned get_default_pid(void){return last_default_pid;}
void set_counts_failure(unsigned v){counts_failure=v;}
unsigned long long get_error(void){return hybrid_state.first_error;}
unsigned long long get_gate(void){return hybrid_state.gate;}
static struct h_actor actor={42,55,300,200};
void state_reset(void){memset(&hybrid_state,0,sizeof hybrid_state);}
int state_event(unsigned event,unsigned long long gen,unsigned phase){
 switch(event){case 1:return h_register(&hybrid_state,42);case 2:return h_arm(&hybrid_state,gen);
 case 3:return h_marker(&hybrid_state,actor,phase);case 4:return h_enter(&hybrid_state,actor,4096);
 case 5:return h_return(&hybrid_state,actor,(long)phase);case 6:return h_disarm(&hybrid_state,gen);case 7:return h_stop(&hybrid_state,gen);default:return -1;}
}
'''
    sources=dict(H=policies.parent(),O=policies.once(policies.parent(),'start = (u32)p->pid % count;','start = bpf_get_prandom_u32() % count;'),F=policies.generate('F'),R=policies.generate('R'))
    libs={}
    for name,source in sources.items():
        d=out/name;d.mkdir();(d/'selection.inc').write_text(source[source.index('static __always_inline s32 pick_idle_from_list'):source.index('\nvoid BPF_STRUCT_OPS(llama_enqueue')]);(d/'harness.c').write_text(text)
        p=subprocess.run(['cc','-shared','-fPIC','-O2','-Wall','-Wextra','-Werror','-Wno-unknown-pragmas','-Wno-misleading-indentation','-I'+str(d),'-I'+str(build.NATIVE),'-I'+str(runtime.WORKSPACE/'scheduler/include'),str(d/'harness.c'),'-o',str(d/'selector.so')],capture_output=True,text=True);require(p.returncode==0,p.stderr)
        lib=C.CDLL(str(d/'selector.so'));lib.run_select.restype=Result;lib.run_select.argtypes=[C.POINTER(Topology),*[C.POINTER(C.c_uint)]*3,*[C.c_uint]*3,C.c_int,*[C.c_uint]*3,C.c_int,C.c_uint,C.c_ulonglong]
        lib.get_default_pid.restype=C.c_uint
        lib.configure.argtypes=[C.c_ulonglong,C.c_uint,C.c_uint,C.c_uint,C.c_ulonglong,C.c_ulonglong,C.c_ulonglong];lib.get_gate.restype=lib.get_error.restype=C.c_ulonglong
        lib.state_event.argtypes=[C.c_uint,C.c_ulonglong,C.c_uint];libs[name]=lib
    return libs,sources

def mix(birth,gate,pid):
    mask=(1<<32)-1;x=(birth^(birth>>32)^gate^(gate>>32)^pid)&mask
    x^=x>>16;x=x*0x7feb352d&mask;x^=x>>15;x=x*0x846ca68b&mask;x^=x>>16;return x

def run(out):
    libs,src=compile_selectors(out);rng=random.Random(20261204);checks=0
    def call(name,t,masks,prev,pid,gate,value,fail=0,close=0,birth=300,group=200,tgid=42,disabled=0,missing=0,counts_fail=0):
        lib=libs[name];lib.configure(gate,value,fail,close,birth,group,tgid);lib.set_counts_failure(counts_fail)
        arrays=[(C.c_uint*len(v))(*v)for v in masks]
        result=lib.run_select(C.byref(t),*arrays,*map(len,masks),prev,pid,disabled,missing,0,1,0x1234)
        trace=(C.c_uint*8192)();n=lib.get_trace(trace)
        require(result.claims<=1 and result.inserts<=1 and result.gets==result.puts,'Claim/DSQ/cpumask ownership violated')
        require(not result.fallback or result.claims==0,'Default helper after a custom idle claim')
        require(not result.fallback or lib.get_default_pid()==pid,'Default helper task identity changed')
        return tuple(getattr(result,k)for k,_ in Result._fields_),list(trace[:n]),lib.get_rng(),lib.get_error()
    for i in range(6000):
        t=Topology();t.magic=0x4e455741;t.enabled=i%31!=0
        tiers=[[0,2,4,6],[8,9,10,11],[1,3,5,7]]if i%2 else[[17,65],[31,127],[18,66]]
        for n,cpuids in enumerate(tiers):
            if i%17==n:cpuids=[]
            if i%29==n:cpuids=cpuids[:1]
            t.count[n]=len(cpuids)
            for k,c in enumerate(cpuids):t.cpus[n][k]=c
        allcpus=sum(tiers,[]);masks=[[c for c in allcpus if rng.randrange(4)]for _ in range(3)]
        if i%13==0:masks[2]=[]
        prev=rng.choice(allcpus+[-1,1024]);pid=rng.choice([0,1,55,0xffffffff]);value=rng.choice([0,1,2,7,1023,0xffffffff])
        fail=int(i%7==0);close=int(i%11==0);birth=rng.choice([1,300,1<<32,(1<<64)-1]);disabled=int(i%23==0);missing=int(i%37==0)
        for gate in [0,3,5,(1<<63)|3]:
            common=dict(fail=fail,close=close,birth=birth,disabled=disabled,missing=missing)
            p=call('F',t,masks,prev,pid,gate,value,**common);ref=call('O'if gate in [3,5]else'H',t,masks,prev,pid,gate,value,**common)
            require(p[:2]==ref[:2],'Prefill random reference CPU/claim trace differs')
            # Active P matches original full-R's helper invocation too. OFF P
            # matches H's entire effects and never executes PRNG.
            require(p[2]==ref[2]if gate in [3,5]else p[2]==0,'PRNG scope/count differs')
            actual=call('R',t,masks,prev,pid,gate,value,**common)
            reference_pid=mix(birth,gate,pid)if gate in [3,5]else pid
            expected=call('H',t,masks,prev,reference_pid,gate,value,**common)
            require(actual[:2]==expected[:2]and actual[2]==0,'Stable hash rule/claim/DSQ/default effects differ')
            checks+=2
        # Group identity mismatch and helper/aux task outside TGID must retain H
        # rejection/fallback; a zero per-task identity poisons T, never guesses.
        if i<100:
            for group,tgid in [(201,42),(200,43)]:
                for n in ['F','R']:
                    a=call(n,t,masks,prev,pid,3,value,group=group,tgid=tgid);b=call('H',t,masks,prev,pid,3,value,group=group,tgid=tgid)
                    require(a[:2]==b[:2]and a[2]==0,'Identity/auxiliary target scope differs')
    for count in [0,1,1024,1025,0xffffffff]:
        t=Topology();t.magic=0x4e455741;t.enabled=1;t.count[0]=count
        for j in range(min(count,1024)):t.cpus[0][j]=j
        masks=[[0,2,1023],[0,2,1023],[2]]
        for value in [0,0xffffffff]:
            actual=call('F',t,masks,-1,55,3,value);reference=call('O',t,masks,-1,55,3,value)
            require(actual[:3]==reference[:3],'PRNG/count/index boundary differs')
    t=Topology();t.magic=0x4e455741;t.enabled=1;t.count[0]=2;t.cpus[0][0]=0;t.cpus[0][1]=2
    for name in ['F','R']:
        actual=call(name,t,[[0,2],[0,2],[0,2]],-1,55,3,0xffffffff,counts_fail=1)
        reference=call('H',t,[[0,2],[0,2],[0,2]],-1,55,3,0xffffffff,counts_fail=1)
        require(actual[:2]==reference[:2]and actual[2]==0 and actual[3]!=0,'Known map fault used candidate or hid error')
    # Real H state transitions: no marker means inactive, repeated Prefill uses
    # call boundaries, Decode closes gate; new ARM clears stale phase.
    for name in ['F','R']:
        lib=libs[name];lib.state_reset()
        for e,g,p in [(1,0,0),(2,1,0),(3,0,1),(4,0,0)]:require(lib.state_event(e,g,p)==0,'State setup failed')
        require(lib.get_gate()==3,'Valid Prefill gate missing')
        require(lib.state_event(5,0,0)==0 and lib.get_gate()==0,'Return did not close gate')
        require(lib.state_event(4,0,0)==0 and lib.get_gate()==3,'Markerless consecutive Prefill lost')
        for e,g,p in [(5,0,0),(3,0,2),(4,0,0),(5,0,0),(6,1,0)]:require(lib.state_event(e,g,p)==0,'Decode/disarm failed')
        require(lib.get_gate()==0,'Decode/disarm left Prefill enabled');require(lib.state_event(2,2,0)==0,'New generation refused')
        require(lib.get_gate()==0,'New ARM kept old Prefill')
        for e,g,p in [(3,0,1),(4,0,0),(5,0,0),(3,0,2),(4,0,0),(5,0,0),(6,2,0),(7,2,0)]:require(lib.state_event(e,g,p)==0,'Generation2/STOP failed')
        require(lib.get_gate()==0,'STOP left feature enabled')
        lib.state_reset()
        for e,g,p in [(1,0,0),(2,1,0)]:require(lib.state_event(e,g,p)==0,'Reset failed')
        require(lib.get_gate()==0,'Old phase survives ARM');require(lib.state_event(4,0,0)!=0 and lib.get_error()!=0,'Missing marker silently accepted')
    # Missing task-lifetime metadata fails closed only when the T tier branch
    # would execute; X success remains exactly H and needs no T lifetime read.
    t=Topology();t.magic=0x4e455741;t.enabled=1;t.count[0]=1;t.cpus[0][0]=2
    result=call('R',t,[[2],[2],[2]],-1,55,3,0,birth=0)
    require(result[3]!=0 and libs['R'].get_gate()&(1<<63),'T guessed a missing lifetime')
    for invalid in [0,3]:
        for name in ['F','R']:
            lib=libs[name];lib.state_reset();require(lib.state_event(1,0,0)==0 and lib.state_event(2,1,0)==0,'Invalid-state setup')
            require(lib.state_event(3,0,invalid)!=0 and lib.get_error()!=0 and not(lib.get_gate()&1),'UNKNOWN/MIXED accepted')
    save(out/'validation.json',dict(status='PASS',cases=checks,actual_selectors=True,actual_state=True,full_R_source_sha256=sha256(src['O'].encode()).hexdigest(),kernel_helpers='DOUBLE',verifier='NOT_RUN',limitations='Gate snapshot permits in-flight selection after concurrent close, as H; does not prove all kernel concurrency'))
    return checks
