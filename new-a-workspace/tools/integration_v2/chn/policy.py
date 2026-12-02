# SPDX-License-Identifier: GPL-2.0
"""One source delta; H remains the pinned measured parent, never an alias of N."""
from pathlib import Path
from intel_experiment import require,sha
from hybrid.build import NATIVE
HERE=Path(__file__).resolve().parent
PARENT='137df2edd674a60fe7fcc74bd5e40744abb69e7f2742dfee96896c36a7292696'
OLD='u32 key = 0, cpu = bpf_get_smp_processor_id();'
NEW='u32 key = 0, cpu = running ? bpf_get_smp_processor_id() : 0;'
def validate_source():
    parent=NATIVE/'h.bpf.c';candidate=HERE/'n.bpf.c'
    require(sha(parent)==PARENT and parent.read_text().count(OLD)==1,'Parent H changed; review, do not override')
    require(candidate.read_text()==parent.read_text().replace(OLD,NEW),'Candidate must have exactly the one reviewed delta')
    return dict(H=sha(parent),N=sha(candidate))
