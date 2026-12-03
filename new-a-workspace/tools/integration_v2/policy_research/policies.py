"""Two independent active policies; unsafe slice-contract trial preserved offline."""
from hashlib import sha256
from intel_experiment import require
from hybrid.build import NATIVE

PARENT = '137df2edd674a60fe7fcc74bd5e40744abb69e7f2742dfee96896c36a7292696'
STUDY = 'prefill-selection-v1'
# F/R are the existing fixed broker *slots*, not the old FIFO/full-random
# policies. Names and object hashes bind this new study at every layer.
ALIASES = {'C':'C','H':'H','F':'P','R':'T'}
CANDIDATES = {
 'F': dict(name='H_PREFILL_RANDOM_TIER_START',arm='P',principle='fresh PRNG only inside validated Prefill',stage='valid Prefill D fallback tiers only',risk='RNG cost and carryover; X still precedes tier scan'),
 'R': dict(name='H_PREFILL_LIFETIME_HASH_START',arm='T',principle='stateless request/task-lifetime stable start',stage='valid Prefill D fallback tiers only',risk='Hash collisions, locality/carryover; no measured benefit'),
}

ARCHIVED = {'S':dict(name='H_QUANTUM_5MS',status='BLOCKED_KERNEL_REFILL_CONTRACT',reason='Kernel may refill SCX_SLICE_DFL=20ms; 5ms remaining-slice accounting not proven')}

def once(text, old, new):
    require(text.count(old)==1,'Pinned policy anchor changed: '+old[:80])
    return text.replace(old,new)

def parent(source=None):
    source=(NATIVE/'h.bpf.c').read_text() if source is None else source
    require(sha256(source.encode()).hexdigest()==PARENT,'Parent H source changed; review required')
    return source

def generate(variant,source=None):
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
