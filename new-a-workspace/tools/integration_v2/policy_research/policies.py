"""Two independent active policies; unsafe slice-contract trial preserved offline."""
from hashlib import sha256
from intel_experiment import require
from hybrid.build import NATIVE

PARENT = '137df2edd674a60fe7fcc74bd5e40744abb69e7f2742dfee96896c36a7292696'
CANDIDATES = {
 'F': dict(name='H_SHARED_FIFO',principle='shared queue ordering',stage='Prefill and Decode',risk='Weight-based queue order replaced with FIFO'),
 'R': dict(name='H_RANDOM_TIER_START',principle='CPU search starting-point distribution',stage='D fallback tiers in all phases',risk='Random helper cost and locality loss; no speed claim'),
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
    if variant=='F':
        return once(source,'scx_bpf_dsq_insert_vtime(p, SHARED_DSQ, SCX_SLICE_DFL, vtime, enq_flags);',
                    'scx_bpf_dsq_insert(p, SHARED_DSQ, SCX_SLICE_DFL, enq_flags);')
    # One fresh scalar helper sample per nonempty tier scan. No cached mask,
    # topology, idle ownership, task state or cross-callback mutable state.
    return once(source,'start = (u32)p->pid % count;','start = bpf_get_prandom_u32() % count;')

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
