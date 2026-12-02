# SPDX-License-Identifier: GPL-2.0
"""Pre-verifier instructions are evidence of code delta, not runtime cost."""
import struct
from intel_experiment import require

def compare_stopping(h,hr,n,nr):
    ins=[h[i:i+8]for i in range(0,len(h),8)]
    sites=[i for i,x in enumerate(ins)if x[0]==0x85 and x[1]==0 and struct.unpack_from('<i',x,4)[0]==8]
    require(len(sites)==2,'Parent stopping CPU read sites changed; review')
    removed=sites[0];require(removed<10,'Unused entry read moved; review')
    expected=[]
    for pc,x in enumerate(ins):
        if pc==removed:continue
        if x[0]&7 in (5,6)and x[0]not in [0x85,0x95]:
            off=struct.unpack_from('<h',x,2)[0];target=pc+1+off;require(target!=removed,'CPU read became branch destination')
            mapped_pc=pc-(pc>removed);mapped_target=target-(target>removed)
            x=x[:2]+struct.pack('<h',mapped_target-mapped_pc-1)+x[4:]
        expected.append(x)
    require(b''.join(expected)==n,'More than unused CPU read/branch fixups changed')
    require([(off-(8 if off>removed*8 else 0),kind,name)for off,kind,name in hr]==nr,'Relocations differ beyond removed instruction')
    return dict(status='EXACT_UNUSED_CPU_READ_REMOVAL_PRE_VERIFIER',parent_slots=len(h)//8,candidate_slots=len(n)//8,removed_slot=removed,CPU_helper_sites_before=2,CPU_helper_sites_after=1,changed_branches='OFFSET_RELOCATION_ONLY_NO_NEW_BRANCH',other_helpers='IDENTICAL_ORDER_AND_SITES',jit_runtime_cost='NOT_VERIFIED')
