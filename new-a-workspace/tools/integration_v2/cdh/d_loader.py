# SPDX-License-Identifier: GPL-2.0
"""Remove H-only control from the sealed product loader; never edit H's source.

D BPF is the exact sealed D_PID_DIRECT reference, not the integration observe policy.
Generated source and this explicit control-plane delta are retained in every build.
"""
from intel_experiment import require, sha
from hybrid.build import NATIVE

def between(text, first, last, replacement=''):
    require(text.count(first)==1 and text.count(last)==1, 'D adapter anchor changed; review, do not override')
    a,b=text.index(first),text.index(last)
    require(a<b,'D adapter order changed')
    return text[:a]+replacement+text[b:]

def sources():
    p=NATIVE/'neutral_lifecycle.c'
    require(sha(p)=='8bd4b89fe8f19fa50204cee1fac0b0129388cb6211e27b3f38912f7f73f27bae','Unreviewed H lifecycle for D port')
    s=p.read_text().replace('#include "h_channel.h"\n','').replace('#include "h_identity.h"\n','')
    s=between(s,'static struct h_state *h_live;','#ifndef BPF_OBJECT_PATH')
    s=between(s,'static int h_terminal_target_exit(', 'static int validate_target(')
    a=s.index('\tif (h_register(h_live,');b=s.index('\talive = target_alive(pidfd, 0);',a);s=s[:a]+s[b:]
    s=between(s,'\tif(h_live && h_live->target_tgid){','\tbpf_link__destroy(link);')
    s=s.replace('\th_decode_fd=open_elf(H_DECODE_ELF,false,&h_decode_identity);\n\tif(h_decode_fd<0){error=h_decode_fd;goto out;}\n','')
    s=s.replace('\th_loaded_object=object;\n','')
    s=s.replace('struct pollfd fds[3]', 'struct pollfd fds[2]')
    s=s.replace('\t\t\t{ .fd = pidfd>=0 ? (h_control_fd>=0?h_control_fd:listener) : -1, .events=POLLIN },\n','')
    s=s.replace('poll(fds, 3,', 'poll(fds, 2,').replace(' | fds[2].revents','')
    s=between(s,'\t\tif(pidfd>=0 && (fds[2].revents','\t\tif (!(fds[1].revents')
    s=between(s,'\tif(h_live && h_live->target_tgid && !h_live->stopped)', '\tif (listener >= 0)')
    s=between(s,'\tint detach_error=0;','\tdetach_error = bpf_link__destroy(phase_link);','\tint detach_error;\n')
    s=between(s,'\tif(h_live){h_saved=', '\tif (error)\n\t\tfprintf(stderr, "llama_scx: %s')
    s=s.replace('#include "object_identity.h"', '#include "d_object_identity.h"')
    require('h_live' not in s and 'h_decode_' not in s and 'h_control_' not in s,'H control leaked into D')
    p=NATIVE/'loader.c'
    require(sha(p)=='80feb2cf48ad088371fd2669211eada66c3012f80db918f3ac1bb6295cbe68ac','Unreviewed H loader for D port')
    t=p.read_text().replace('static int h_choices_fd=-1;\n','')
    t=between(t,'\tmap=bpf_object__find_map_by_name(object,".data.hybrid");','\tif (runtime_identity_loaded(object))')
    t=t.replace('H call-scoped Prefill X; otherwise D; policy-control probes included','D_PID_DIRECT; no H gate or call probes')
    t=between(t,'\t\t\tfprintf(output,",\\"hybrid_links_errors','\n\t\t\tif (export_events(output, count))')
    t=t.replace('\tif(h_choices_fd>=0)close(h_choices_fd);\n','')
    t=t.replace('#ifdef H_MOCK\n#include "h_mock.h"\n#endif\n','')
    t=t.replace('#ifdef H_MOCK\n if(argc>1 && !strcmp(argv[1],"--mock"))return h_mock_main(argc,argv);\n#endif\n','')
    require(sha(NATIVE/'object_identity.h')=='64d136ea8c7306ca518f5260de412dba164add1c0fce7aadd9a151f8f454ace7','Unreviewed H object identity for D port')
    identity=(NATIVE/'object_identity.h').read_text()
    require(identity.count('return count == 12 ? 0 : -EUCLEAN;')==1,'Identity contract changed; review D adapter')
    identity=identity.replace('return count == 12 ? 0 : -EUCLEAN;',
        'if(count != 10) fprintf(stderr,"CDH_D_IDENTITY_COUNT_MISMATCH: expected=10 actual=%u\\n",count);\n    return count == 10 ? 0 : -EUCLEAN;')
    return {'neutral_lifecycle.c':s,'loader.c':t,'d_object_identity.h':identity}
