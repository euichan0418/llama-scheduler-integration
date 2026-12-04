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
    text=text.replace('#include "new_a.h"','#include "new_a.h"\n#include "h_state.h"\nstatic struct h_state hybrid_state;static struct h_selection_counts h_counts;static int h_choices;\nstatic unsigned rng_value,rng_calls,ntrace,trace[8192],fail_once,close_gate,last_default_pid,counts_failure,nreads,read_trace[16],nmasktrace,masktrace[32768],mutate_at,mutate_cpu;\nstatic unsigned long long process_birth=200,task_birth=300,task_tgid=42;')
    text=text.replace('return cpu < NEW_A_MAX_CPUS && mask->bits[cpu];','if(nmasktrace<32768)masktrace[nmasktrace++]=(mask==&allowed?0x10000:mask==&online?0x20000:0x30000)|cpu;if(mutate_at&&nmasktrace==mutate_at&&mutate_cpu<NEW_A_MAX_CPUS){online.bits[mutate_cpu]=!online.bits[mutate_cpu];allowed.bits[mutate_cpu]=!allowed.bits[mutate_cpu];}return cpu < NEW_A_MAX_CPUS && mask->bits[cpu];')
    text=text.replace('u32 pid;','u32 pid,tgid;struct task_struct*group_leader;u64 start_boottime;')
    text=text.replace('#define BPF_CORE_READ(p, field) ((p)->field)', 'static void record_read(const char*s){if(nreads<16)read_trace[nreads++]=!strcmp(s,"start_boottime")?1:!strcmp(s,"group_leader.start_boottime")?2:3;}\n#define READ1(p,a) (record_read(#a),((p)->a))\n#define READ2(p,a,b) (record_read(#a "." #b),((p)->a->b))\n#define GETREAD(_1,_2,NAME,...) NAME\n#define BPF_CORE_READ(p,...) GETREAD(__VA_ARGS__,READ2,READ1)(p,__VA_ARGS__)')
    text=text.replace('(void)map; (void)key;', '(void)key;if(map==&h_choices)return counts_failure?NULL:&h_counts;')
    text=text.replace('policy = *topology;', 'struct task_struct leader={.start_boottime=process_birth};task.tgid=task_tgid;task.group_leader=&leader;task.start_boottime=task_birth;rng_calls=ntrace=nreads=nmasktrace=0;policy = *topology;')
    text=text.replace('if (cpu == previous)', 'if(ntrace<8192)trace[ntrace++]=(u32)cpu;if(close_gate){__atomic_store_n(&hybrid_state.gate,0,__ATOMIC_RELEASE);close_gate=0;}if(fail_once&&cpu>=0&&cpu<NEW_A_MAX_CPUS){idle.bits[cpu]=false;fail_once=0;}\n\tif (cpu == previous)')
    text=text.replace('(void)p;\n\tresult.fallback++;','last_default_pid=p->pid;\n\tresult.fallback++;')
    text=text.replace('/* Generated directly', 'static unsigned __attribute__((unused)) bpf_get_prandom_u32(void){rng_calls++;return rng_value;}\n/* Generated directly')
    text=text.replace('/* Generated directly','#include "first-enter.inc"\n/* Generated directly')
    text+=r'''
void configure(unsigned long long gate,unsigned value,unsigned fail,unsigned close,unsigned long long birth,unsigned long long group_birth,unsigned long long tgid){
 memset(&hybrid_state,0,sizeof hybrid_state);hybrid_state.target_tgid=42;hybrid_state.process_cookie=200;hybrid_state.gate=gate;
 rng_value=value;fail_once=fail;close_gate=close;task_birth=birth;process_birth=group_birth;task_tgid=tgid;
}
unsigned get_trace(unsigned*out){memcpy(out,trace,ntrace*sizeof*trace);return ntrace;}
void mask_change(unsigned at,unsigned cpu){mutate_at=at;mutate_cpu=cpu;}
unsigned get_masktrace(unsigned*out){memcpy(out,masktrace,nmasktrace*sizeof*masktrace);return nmasktrace;}
unsigned get_rng(void){return rng_calls;}
unsigned get_default_pid(void){return last_default_pid;}
void set_counts_failure(unsigned v){counts_failure=v;}
unsigned long long get_error(void){return hybrid_state.first_error;}
unsigned long long get_gate(void){return hybrid_state.gate;}
static struct h_actor actor={42,55,300,200};
unsigned get_reads(unsigned*out){memcpy(out,read_trace,nreads*sizeof*read_trace);return nreads;}
void state_actor(unsigned long long tid,unsigned long long cookie){actor.tid=tid;actor.task_cookie=cookie;}
unsigned long long get_prefills(void){return hybrid_state.request_prefill_enters;}
void state_counts(unsigned long long n){hybrid_state.request_prefill_enters=n;}
void state_generation(unsigned long long n){hybrid_state.generation=n;}
void state_lock(void){hybrid_state.lock=1;}
void state_reset(void){memset(&hybrid_state,0,sizeof hybrid_state);actor=(struct h_actor){42,55,300,200};}
int state_event(unsigned event,unsigned long long gen,unsigned phase){
 switch(event){case 1:return h_register(&hybrid_state,42);case 2:return h_arm(&hybrid_state,gen);
 case 3:return h_marker(&hybrid_state,actor,phase);case 4:return STATE_ENTER(&hybrid_state,actor,4096);
 case 5:return h_return(&hybrid_state,actor,(long)phase);case 6:return h_disarm(&hybrid_state,gen);case 7:return h_stop(&hybrid_state,gen);default:return -1;}
}
'''
    sources=dict(H=policies.parent(),F=policies.generate('F'),R=policies.generate('R'),REF=policies.generate_first_call_reference('F'))
    libs={}
    for name,source in sources.items():
        d=out/name;d.mkdir();(d/'first-enter.inc').write_text((policies.first_enter_definition()if name in ['F','REF']else '')+'\n#define STATE_ENTER '+('h_first_prefill_enter'if name in ['F','REF']else'h_enter')+'\n');(d/'selection.inc').write_text(source[(source.index('static __attribute__((noinline)) s32 scan_idle_ring')if name=='F'else source.index('static __always_inline s32 pick_idle_from_list')):source.index('\nvoid BPF_STRUCT_OPS(llama_enqueue')]);(d/'harness.c').write_text(text)
        p=subprocess.run(['cc','-shared','-fPIC','-O2','-Wall','-Wextra','-Werror','-Wno-unknown-pragmas','-Wno-misleading-indentation','-I'+str(d),'-I'+str(build.NATIVE),'-I'+str(runtime.WORKSPACE/'scheduler/include'),str(d/'harness.c'),'-o',str(d/'selector.so')],capture_output=True,text=True);require(p.returncode==0,p.stderr)
        lib=C.CDLL(str(d/'selector.so'));lib.run_select.restype=Result;lib.run_select.argtypes=[C.POINTER(Topology),*[C.POINTER(C.c_uint)]*3,*[C.c_uint]*3,C.c_int,*[C.c_uint]*3,C.c_int,C.c_uint,C.c_ulonglong]
        lib.get_default_pid.restype=C.c_uint
        lib.configure.argtypes=[C.c_ulonglong,C.c_uint,C.c_uint,C.c_uint,C.c_ulonglong,C.c_ulonglong,C.c_ulonglong];lib.get_gate.restype=lib.get_error.restype=C.c_ulonglong
        lib.state_counts.argtypes=lib.state_generation.argtypes=[C.c_ulonglong];lib.state_actor.argtypes=[C.c_ulonglong,C.c_ulonglong];lib.get_prefills.restype=C.c_ulonglong
        lib.state_event.argtypes=[C.c_uint,C.c_ulonglong,C.c_uint];libs[name]=lib
    return libs,sources

def mix(birth,gate,pid):
    mask=(1<<32)-1;x=(birth^(birth>>32)^gate^(gate>>32)^pid)&mask
    x^=x>>16;x=x*0x7feb352d&mask;x^=x>>15;x=x*0x846ca68b&mask;x^=x>>16;return x

def run(out):
    libs,src=compile_selectors(out);rng=random.Random(20261204);checks=0;tag=policies.FIRST_PREFILL_TAG
    def call(name,t,masks,prev,pid,gate,value=0,fail=0,close=0,birth=300,group=200,tgid=42,disabled=0,missing=0,counts_fail=0,mutation=(0,0)):
        lib=libs[name];lib.configure(gate,value,fail,close,birth,group,tgid);lib.set_counts_failure(counts_fail);lib.mask_change(*mutation)
        arrays=[(C.c_uint*len(v))(*v)for v in masks]
        result=lib.run_select(C.byref(t),*arrays,*map(len,masks),prev,pid,disabled,missing,0,1,0x1234)
        trace=(C.c_uint*8192)();n=lib.get_trace(trace);reads=(C.c_uint*16)();nr=lib.get_reads(reads)
        require(result.claims<=1 and result.inserts<=1 and result.gets==result.puts,'Claim/DSQ/mask reference ownership')
        require(not result.fallback or result.claims==0,'Default helper called after custom idle claim')
        require(not result.fallback or lib.get_default_pid()==pid,'Default helper changed task identity')
        mt=(C.c_uint*32768)();nm=lib.get_masktrace(mt)
        return tuple(getattr(result,k)for k,_ in Result._fields_),list(trace[:n]),list(reads[:nr]),lib.get_error(),list(mt[:nm])
    for i in range(6000):
        t=Topology();t.magic=0x4e455741;t.enabled=i%31!=0
        tiers=[[0,2,4,6],[8,9,10,11],[1,3,5,7]]if i%2 else[[17,65],[31,127],[18,66]]
        for tier,cpus in enumerate(tiers):
            if i%17==tier:cpus=[]
            if i%29==tier:cpus=cpus[:1]
            t.count[tier]=len(cpus)
            for j,cpu in enumerate(cpus):t.cpus[tier][j]=cpu
        cpus=sum(tiers,[]);masks=[[c for c in cpus if rng.randrange(4)]for _ in range(3)]
        if i%13==0:masks[2]=[]
        prev=rng.choice(cpus+[-1,1024]);pid=rng.choice([0,1,55,0xffffffff]);birth=rng.choice([1,300,1<<32,(1<<64)-1])
        common=dict(fail=int(i%7==0),close=int(i%11==0),birth=birth,disabled=int(i%23==0),missing=int(i%37==0))
        for gate in [0,3,tag|3,tag|5,(1<<63)|tag|3]:
            actual=call('F',t,masks,prev,pid,gate,**common)
            require(actual==call('REF',t,masks,prev,pid,gate,**common),'Repaired vs failed selector mask/read/atomic/fallback side effects differ')
            active=bool(gate&tag and not gate&(1<<63));ref='R'if active else'H'
            expected=call(ref,t,masks,prev,pid,gate&~tag,**common)
            require(actual==expected,'First-call CPU/idle/helper read order/fallback/DSQ/error mismatch')
            if gate in [0,3]:require(1 not in actual[2],'Later/Decode/inactive executed hash lifetime read')
            # The parent T must also skip hash-specific reads in Decode/inactive;
            # no behavior-preserving gate-motion candidate is justified.
            if gate==0:require(call('R',t,masks,prev,pid,0,**common)==call('H',t,masks,prev,pid,0,**common),'Parent T Decode effects/reads differ')
            checks+=1
    t=Topology();t.magic=0x4e455741;t.enabled=1
    for count in [0,1,1024,1025,0xffffffff]:
        t.count[0]=count
        for i in range(min(count,1024)):t.cpus[0][i]=i
        for pid in [0,0xffffffff]:
            a=call('F',t,[[0,2,1023],[0,2,1023],[2]],-1,pid,tag|3)
            b=call('R',t,[[0,2,1023],[0,2,1023],[2]],-1,pid,3);require(a==b,'Index/count boundary')
    # Full 1024-entry exhaustion, at the original maximum, not a host-sized cut.
    t.count[0]=1024
    for i in range(1024):t.cpus[0][i]=i
    for gate in [0,3,tag|3,tag|5]:
        for pid in [0,1,1023,0xffffffff]:
            a=call('F',t,[list(range(1024)),list(range(1024)),[]],-1,pid,gate)
            b=call('REF',t,[list(range(1024)),list(range(1024)),[]],-1,pid,gate)
            require(a==b and len(a[1])==1024 and len(set(a[1]))==1024,'Full maximum ring not visited exactly once')
    for gate in [0,3,tag|3]:
        for at in [1,2,3,13,1024]:
            for cpu in [0,1,511,1023]:
                args=(t,[list(range(1024)),list(range(1024)),[cpu]],-1,55,gate)
                require(call('F',*args,mutation=(at,cpu))==call('REF',*args,mutation=(at,cpu)), 'Live mask change between helper observations changed behavior')
    t.count[0]=1;t.cpus[0][0]=2
    for name in ['F','R']:
        gate=tag|3 if name in ['F','REF']else 3
        result=call(name,t,[[2],[2],[2]],-1,55,gate,birth=0);require(result[3]!=0,'Missing lifetime accepted on hash path')
    for gate in [0,3]:
        a=call('F',t,[[2],[2],[2]],-1,55,gate,birth=0);b=call('H',t,[[2],[2],[2]],-1,55,gate,birth=0);require(a==b,'Non-hash path incorrectly reads task lifetime')
    for group,tgid in [(201,42),(200,43)]:
        a=call('F',t,[[2],[2],[2]],-1,55,tag|3,group=group,tgid=tgid)
        b=call('R',t,[[2],[2],[2]],-1,55,3,group=group,tgid=tgid);require(a==b,'Identity/TGID scope changed')
    a=call('F',t,[[2],[2],[2]],-1,55,tag|3,counts_fail=1)
    b=call('R',t,[[2],[2],[2]],-1,55,3,counts_fail=1)
    require(a==b and a[3]!=0,'Map failure changed fallback or hid error')
    f=libs['F']
    def event(e,g=0,p=0,ok=True):
        value=f.state_event(e,g,p);require((value==0)==ok,'Unexpected actual state return '+str((e,g,p,value)))
    def begin(gen=1):
        if gen==1:f.state_reset();event(1)
        event(2,gen);require(f.get_gate()==0 and f.get_prefills()==0,'ARM did not clear prior scope');event(3,p=1)
    f.state_reset();event(1);event(4);require(f.get_gate()==0,'Inactive call enabled first-call hash');event(5)
    for calls in [1,2,7]:
        begin()
        for generation in [1,2]:
            if generation==2:begin(2)
            for ordinal in range(1,calls+1):
                event(4);expected=(generation<<1)|1|(tag if ordinal==1 else 0)
                require(f.get_gate()==expected and f.get_prefills()==ordinal,'Call ordinal gate publication wrong')
                event(5);require(f.get_gate()==0,'Return leaked first-call scope')
            event(3,p=2);event(4);require(f.get_gate()==0,'Decode enabled hash');event(5);event(6,generation)
        event(7,2);require(f.get_gate()==0,'STOP enabled hash')
    # Actual invalid transitions; first-error, poison and outstanding semantics
    # are retained. No reset/retry inside a failed request.
    for fault in ['missing','repeat-marker','mixed','nested','cookie','tid-reuse','return-cookie','error-return','cancel','lock','overflow']:
        begin()
        if fault=='missing':
            f.state_reset();event(1);event(2,1);event(4,ok=False)
        elif fault=='repeat-marker':event(3,p=1,ok=False)
        elif fault=='mixed':event(3,p=3,ok=False)
        elif fault=='nested':event(4);event(4,ok=False)
        elif fault in ['cookie','tid-reuse']:
            f.state_actor(55 if fault=='cookie'else 56,301);event(4,ok=False)
        elif fault=='return-cookie':event(4);f.state_actor(55,301);event(5,ok=False)
        elif fault=='error-return':event(4);event(5,p=1,ok=False)
        elif fault=='cancel':event(4);event(6,1,ok=False)
        elif fault=='lock':f.state_lock();event(4,ok=False)
        else:f.state_counts((1<<64)-1);event(4,ok=False)
        first=f.get_error();require(first and f.get_gate()&(1<<63),'Fault not poisoned/preserved')
        event(2,2,ok=False);require(f.get_error()==first,'First error overwritten')
    begin();event(4);event(5);event(3,p=2);event(4);event(5);event(6,1)
    f.state_generation((1<<61)-2);event(2,(1<<61)-1);event(3,p=1);event(4)
    require(f.get_gate()==(((1<<61)-1)<<1)|1|tag,'Maximum generation overlaps first-call flag')
    event(5);require(f.get_gate()==0,'Maximum-generation return left a flag')
    save(out/'validation.json',dict(status='PASS',cases=checks,actual_selectors=True,actual_state=True,
        failed_F_source_sha256=sha256(src['REF'].encode()).hexdigest(), repaired_F_source_sha256=sha256(src['F'].encode()).hexdigest(),
        parent_T_source_sha256=sha256(src['R'].encode()).hexdigest(),first_call_state_source_sha256=sha256(policies.first_enter_definition().encode()).hexdigest(),
        compiler_read_trace='source-level logical CO-RE read order, not a kernel timing measurement',kernel_helpers='DOUBLE',verifier='NOT_RUN',
        limitations='Atomic gate snapshot may finish selection after return/close as H; does not prove all kernel concurrency'))
    return checks
