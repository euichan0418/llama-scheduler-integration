/* SPDX-License-Identifier: GPL-2.0 */
#include <bpf/libbpf.h>
#include <stddef.h>
#include <stdio.h>
#include "core.h"
int main(int argc,char**argv){
 if(argc!=2)return 64;struct bpf_object*o=bpf_object__open_file(argv[1],0);if(libbpf_get_error(o))return 1;
 printf("{\"abi\":%d,\"state_size\":%zu,\"calls_offset\":%zu,\"call_size\":%zu,\"fault_offset\":%zu,\"programs\":[",CPS_ABI,sizeof(struct cps_state),offsetof(struct cps_state,calls),sizeof(struct cps_call),offsetof(struct cps_state,fault));
 struct bpf_program*p;int i=0;bpf_object__for_each_program(p,o)printf("%s\"%s\"",i++?",":"",bpf_program__name(p));printf("],\"maps\":{");struct bpf_map*m;i=0;bpf_object__for_each_map(m,o)printf("%s\"%s\":{\"value_size\":%u,\"max_entries\":%u,\"type\":%u}",i++?",":"",bpf_map__name(m),bpf_map__value_size(m),bpf_map__max_entries(m),bpf_map__type(m));puts("}}");bpf_object__close(o);return 0;
}
