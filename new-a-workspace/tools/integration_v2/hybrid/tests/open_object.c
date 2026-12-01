/* SPDX-License-Identifier: GPL-2.0 */
#include <bpf/libbpf.h>
#include <stdio.h>
#include "h_state.h"
int main(int argc,char **argv)
{
 if(argc!=2)return 64;
 struct bpf_object *o=bpf_object__open_file(argv[1],NULL);if(!o)return 1;
 struct bpf_map *m=bpf_object__find_map_by_name(o,".data.hybrid");
 if(!m || bpf_map__value_size(m)!=sizeof(struct h_state) || !(bpf_map__map_flags(m)&BPF_F_MMAPABLE))return 2;
 int n=0;struct bpf_program *p;bpf_object__for_each_program(p,o)n++;
 if(n!=12)return 3;
 printf("OPEN_ONLY_NO_LOAD: programs=%d h_state_bytes=%zu mmapable=1\n",n,sizeof(struct h_state));
 bpf_object__close(o);return 0;
}
