/* SPDX-License-Identifier: GPL-2.0 */
#include <stdio.h>
#include <string.h>
#include <bpf/libbpf.h>
int main(int argc,char**argv){if(argc!=2)return 64;struct bpf_object*o=bpf_object__open_file(argv[1],NULL);if(!o)return 1;struct bpf_program*p;int n=0,bad=0;bpf_object__for_each_program(p,o){n++;if(strstr(bpf_program__name(p),"h_decode"))bad=1;}if(bpf_object__find_map_by_name(o,".data.hybrid"))bad=1;bpf_object__close(o);if(n!=10||bad)return 1;puts("D_OPEN_ONLY_10_PROGRAMS_NO_H_MAP_NO_LOAD");return 0;}
