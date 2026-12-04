"""Two independent active policies; unsafe slice-contract trial preserved offline."""
from hashlib import sha256
from intel_experiment import require
from hybrid.build import NATIVE

PARENT = '137df2edd674a60fe7fcc74bd5e40744abb69e7f2742dfee96896c36a7292696'
STUDY = 'first-prefill-hash-v1'
# F/R are the existing fixed broker *slots*, not the old FIFO/full-random
# policies. Names and object hashes bind this new study at every layer.
ALIASES = {'C':'LINUX','H':'E_CORE_HYBRID','F':'FIRST_PREFILL_FIXED_HASH','R':'PREFILL_FIXED_HASH'}
CANDIDATES = {
 'F': dict(name='H_FIRST_PREFILL_FIXED_HASH',arm='첫 호출 한정 Prefill 고정 해시 분산',role='candidate',principle='Parent fixed hash only on first valid Prefill call',stage='first valid Prefill compute call only; H otherwise',gate_encoding='first-call-bit62-v1',risk='Prefill benefit may disappear; Decode carryover unproven'),
 'R': dict(name='H_PREFILL_LIFETIME_HASH_START',arm='Prefill 고정 해시 분산 (기존 T)',role='reference',principle='unchanged parent task-lifetime hash',stage='all valid Prefill calls',gate_encoding='H1',risk='Observed Decode regression; no equivalence claim'),
}

ARCHIVED = {'S':dict(name='H_QUANTUM_5MS',status='BLOCKED_KERNEL_REFILL_CONTRACT',reason='Kernel may refill SCX_SLICE_DFL=20ms; 5ms remaining-slice accounting not proven')}

def once(text, old, new):
    require(text.count(old)==1,'Pinned policy anchor changed: '+old[:80])
    return text.replace(old,new)

def parent(source=None):
    source=(NATIVE/'h.bpf.c').read_text() if source is None else source
    require(sha256(source.encode()).hexdigest()==PARENT,'Parent H source changed; review required')
    return source

def generate_previous_prefill(variant,source=None):
    source=parent(source)
    if variant=='H':return source
    require(variant in CANDIDATES,'Unknown or blocked independent candidate')
    # A known local diagnostic-map fault poisons H's gate; do not use a
    # previously read snapshot for the candidate after this same-call failure.
    source=once(source,'h_fail(&hybrid_state,H_PROTOCOL,H_ENTER_EVENT,actor,0);','h_fail(&hybrid_state,H_PROTOCOL,H_ENTER_EVENT,actor,0); gate=0;')
    # Keep H's validated gate snapshot (identity check, poison exclusion and
    # in-flight transition semantics). Never infer phase from the last marker.
    source=once(source,'const struct cpumask *online)\n{\n\tu32 start;',
                       'const struct cpumask *online, u64 selection_gate, u32 selection_seed)\n{\n\tu32 start;')
    if variant=='F':
        source=once(source,'start = (u32)p->pid % count;',
                    '(void)selection_seed;\n\tstart = selection_gate ? bpf_get_prandom_u32() % count : (u32)p->pid % count;')
    else:
        source=once(source,'start = (u32)p->pid % count;',
                    'start = selection_gate ? selection_seed % count : (u32)p->pid % count;')
    for tier in range(3):
        old=f'pick_idle_from_list(p, topology->cpus[{tier}], topology->count[{tier}], online)'
        source=once(source,old,old[:-1]+', gate, selection_seed)')
    seed='u32 selection_seed = 0;'
    if variant=='R':
        seed+=r"""
        if (gate && cpu < 0) {
            u64 birth = BPF_CORE_READ(p, start_boottime);
            if (!birth) {
                struct h_actor actor = { .tgid=(u32)p->tgid, .tid=(u32)p->pid };
                h_fail(&hybrid_state,H_IDENTITY,H_ENTER_EVENT,actor,0); gate=0;
            } else {
                /* No stored CPU/mask/task cache. Gate encodes request generation.
                 * Collisions are allowed and resolved by live atomic idle claim.
                 * Unsigned overflow is intentional; no division by zero. */
                selection_seed = (u32)birth ^ (u32)(birth >> 32) ^
                                 (u32)gate ^ (u32)(gate >> 32) ^ (u32)p->pid;
                selection_seed ^= selection_seed >> 16;
                selection_seed *= 0x7feb352dU;
                selection_seed ^= selection_seed >> 15;
                selection_seed *= 0x846ca68bU;
                selection_seed ^= selection_seed >> 16;
            }
        }
"""
    anchor='\t\tif (cpu < 0) {\n\t\t\tcpu = pick_idle_from_list(p, topology->cpus[0]'
    source=once(source,anchor,'\t\t'+seed+'\n'+anchor)
    return source


def generate_archived_slice(source=None):
    """Reproduce the abandoned development source; never admitted to a runner."""
    source=parent(source)
    # Charge the actual issued quantum, not 20ms minus a 5ms remaining slice.
    # The sleeper vtime clamp is deliberately unchanged (20ms).
    for old,new in [
        ('scx_bpf_dsq_insert(p, SCX_DSQ_LOCAL, SCX_SLICE_DFL, 0);','scx_bpf_dsq_insert(p, SCX_DSQ_LOCAL, 5000000ULL, 0);'),
        ('scx_bpf_dsq_insert_vtime(p, SHARED_DSQ, SCX_SLICE_DFL, vtime, enq_flags);','scx_bpf_dsq_insert_vtime(p, SHARED_DSQ, 5000000ULL, vtime, enq_flags);'),
        ('(SCX_SLICE_DFL - p->scx.slice) * 100 / p->scx.weight','(5000000ULL - p->scx.slice) * 100 / p->scx.weight')]:
        source=once(source,old,new)
    return source


H_STATE_PARENT = 'b782d3534725867246cf64da0c157dc1cf6183a2f677118e2e2c2787c02a017e'
FIRST_PREFILL_TAG = 1 << 62

def first_enter_definition():
    """Derive the actual validated enter body, only publication scope changes.

    Existing request_prefill_enters is read under the existing state lock. The
    first-call bit is published in the SAME atomic gate CAS, not a racing load
    of that counter in select_cpu. Struct/wire ABI and max generation stay H1.
    """
    text=(NATIVE/'h_state.h').read_text()
    require(sha256(text.encode()).hexdigest()==H_STATE_PARENT,'H state parent changed; review required')
    body=text[text.index('H_INLINE int h_enter('):text.index('\nH_INLINE int h_return(')]
    body=once(body,'h_enter(', 'h_first_prefill_enter(')
    body=once(body,'   __u64 expected=H_LOAD(&s->gate);',
        '   if(s->request_prefill_enters==~0ULL) { ret=h_fail(s,H_PROTOCOL,H_ENTER_EVENT,a,context); goto out; }\n   __u64 expected=H_LOAD(&s->gate);')
    body=once(body,'(s->generation<<1)|1);',
        '(s->generation<<1)|1|(s->request_prefill_enters==1 ? H_FIRST_PREFILL_TAG : 0));')
    return '#define H_FIRST_PREFILL_TAG (1ULL << 62)\n'+ \
        '_Static_assert(!(H_POISON & H_FIRST_PREFILL_TAG) && !(((H_MAX_GENERATION<<1)|1) & H_FIRST_PREFILL_TAG),"first-call tag overlaps H gate bits");\n'+body+'\n'

def generate_first_call_reference(variant,source=None):
    if variant in ['H','R']:return generate_previous_prefill(variant,source)
    require(variant=='F','Unknown or blocked independent candidate')
    text=generate_previous_prefill('R',source)
    text=once(text,'static __always_inline s32 pick_idle_from_list',first_enter_definition()+'\nstatic __always_inline s32 pick_idle_from_list')
    text=once(text,'h_enter(&hybrid_state,actor,(u64)llama_context);','h_first_prefill_enter(&hybrid_state,actor,(u64)llama_context);')
    text=once(text,'u32 selection_seed = 0;','u32 selection_seed = 0;\n        u64 hash_gate = (gate & H_FIRST_PREFILL_TAG) ? (gate & ~H_FIRST_PREFILL_TAG) : 0;')
    text=once(text,'if (gate && cpu < 0) {','if (hash_gate && cpu < 0) {')
    # The process-identity guard precedes hash_gate, so only the task-birth fault
    # needs to close both snapshots. Do not alter earlier identity handling.
    text=once(text,'h_fail(&hybrid_state,H_IDENTITY,H_ENTER_EVENT,actor,0); gate=0;\n            } else {',
        'h_fail(&hybrid_state,H_IDENTITY,H_ENTER_EVENT,actor,0); gate=0; hash_gate=0;\n            } else {')
    text=once(text,'(u32)gate ^ (u32)(gate >> 32) ^ (u32)p->pid;',
        '(u32)hash_gate ^ (u32)(hash_gate >> 32) ^ (u32)p->pid;')
    for tier in range(3):
        text=once(text,f'topology->count[{tier}], online, gate, selection_seed)',f'topology->count[{tier}], online, hash_gate, selection_seed)')
    return text


def generate(variant,source=None):
    """Same first-call policy; isolate the scan from gate/seed control flow.

    One dividend selection and remainder per nonempty tier, as before. The
    noinline callee has only the resulting start index, no policy selector.
    Two monotonic ranges preserve the old cyclic list order exactly. Live
    allowed/online tests and each atomic idle claim remain at each candidate.
    This is a verifier-structure repair, not a proven performance improvement.
    """
    text=generate_first_call_reference(variant,source)
    if variant!='F':return text
    start=text.index('static __always_inline s32 pick_idle_from_list')
    end=text.index('\nstatic __always_inline',start+1)
    replacement=r"""static __attribute__((noinline)) s32 scan_idle_ring(struct task_struct *p,
        const u32 *cpus, u32 count, const struct cpumask *online, u32 start)
{
    if (!count || count > NEW_A_MAX_CPUS || start >= count)
        return -1;
#pragma clang loop unroll(disable)
    for (u32 index = start; index < NEW_A_MAX_CPUS; index++) {
        if (index >= count)
            break;
        u32 cpu = cpus[index];
        if (cpu >= NEW_A_MAX_CPUS ||
            !bpf_cpumask_test_cpu(cpu, p->cpus_ptr) ||
            !bpf_cpumask_test_cpu(cpu, online))
            continue;
        if (scx_bpf_test_and_clear_cpu_idle(cpu))
            return cpu;
    }
#pragma clang loop unroll(disable)
    for (u32 index = 0; index < NEW_A_MAX_CPUS; index++) {
        if (index >= start)
            break;
        u32 cpu = cpus[index];
        if (cpu >= NEW_A_MAX_CPUS ||
            !bpf_cpumask_test_cpu(cpu, p->cpus_ptr) ||
            !bpf_cpumask_test_cpu(cpu, online))
            continue;
        if (scx_bpf_test_and_clear_cpu_idle(cpu))
            return cpu;
    }
    return -1;
}

static __always_inline s32 pick_idle_from_list(struct task_struct *p,
        const u32 *cpus, u32 count, const struct cpumask *online,
        u64 selection_gate, u32 selection_seed)
{
    if (!count || count > NEW_A_MAX_CPUS)
        return -1;
    u32 dividend = selection_gate ? selection_seed : (u32)p->pid;
    u32 start = dividend % count;
    return scan_idle_ring(p, cpus, count, online, start);
}
"""
    return text[:start]+replacement+text[end:]
