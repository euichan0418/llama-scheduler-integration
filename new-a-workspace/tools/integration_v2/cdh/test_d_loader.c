/* SPDX-License-Identifier: GPL-2.0 */
/* Include the exact generated production Loader, not just its lifecycle.
 * ELF bytes, hash, maps, program enumeration, topology parser, registration,
 * identity and cleanup are real. Only kernel privilege/load/FD/probes are doubles.
 */
#define _GNU_SOURCE
#include <bpf/bpf.h>
#include <bpf/libbpf.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <dirent.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "new_a.h"
#include "llama_scx_state.h"
#include "guard_domain.h"
static int test_control=-1, test_stats=-1, test_events=-1;
static unsigned int test_programs;
static int h_engine_guard(const char*s,const char*m){return access(s,R_OK)||access(m,R_OK);}
static uid_t root_double(void){return 0;}
#define H_ENGINE_GUARD_H
#define H_MOCK
#define getuid root_double
#define geteuid root_double
#include "loader.c"
int __wrap_bpf_object__load(struct bpf_object*o){
 struct bpf_program*p;test_programs=0;bpf_object__for_each_program(p,o)test_programs++;
 test_control=memfd_create("D_KERNEL_MAP_DOUBLE",MFD_CLOEXEC);
 test_stats=memfd_create("D_KERNEL_STATS_DOUBLE",MFD_CLOEXEC);
 test_events=memfd_create("D_KERNEL_EVENTS_DOUBLE",MFD_CLOEXEC);
 fprintf(stderr,"D_LOADER_REAL_OBJECT_INIT: programs=%u; KERNEL_LOAD_NOT_RUN\n",test_programs);
 return test_control<0||test_stats<0||test_events<0||ftruncate(test_control,sysconf(_SC_PAGESIZE));
}
int __wrap_bpf_map__fd(const struct bpf_map*m){const char*n=bpf_map__name(m);return !strcmp(n,"new_a_stats")?test_stats:!strcmp(n,"new_a_events")?test_events:test_control;}
int __wrap_bpf_map_update_elem(int fd,const void*k,const void*v,__u64 f){(void)fd;(void)k;(void)v;(void)f;return 0;}
int __wrap_bpf_map_lookup_elem(int fd,const void*k,void*v){struct stat a,b;(void)k;if(fstat(fd,&a)||fstat(test_stats,&b))return -1;size_t n=a.st_ino==b.st_ino?sizeof(struct new_a_stats):sizeof(struct new_a_event);memset(v,0,n*(size_t)libbpf_num_possible_cpus());return 0;}
int __wrap_bpf_program__fd(const struct bpf_program*p){(void)p;return 42;}
int __wrap_bpf_prog_get_info_by_fd(int fd,struct bpf_prog_info*i,__u32*n){(void)fd;(void)n;static int id;memset(i,0,sizeof(*i));i->id=++id;i->btf_id=7;return 0;}
static void set_state(const char*s){FILE*f=fopen(getenv("H_TEST_SCX"),"w");fputs(s,f);fclose(f);}
struct bpf_link*__wrap_bpf_map__attach_struct_ops(const struct bpf_map*m){(void)m;set_state("enabled");return(void*)3;}
struct bpf_link*__wrap_bpf_program__attach_uprobe_opts(const struct bpf_program*p,pid_t pid,const char*path,size_t off,const struct bpf_uprobe_opts*opt){(void)p;(void)pid;(void)path;(void)off;if(strcmp(opt->func_name,"llama_scx_phase_v1")||opt->retprobe)return NULL;fputs("D_TEST_MARKER_ONLY_NO_DECODE_PROBES\n",stderr);return(void*)4;}
int __wrap_bpf_link__destroy(struct bpf_link*p){if(p==(void*)3)set_state("disabled");return 0;}
static int fds(void){DIR*d=opendir("/proc/self/fd");struct dirent*e;int n=0;if(!d)return -1;while((e=readdir(d)))if(e->d_name[0]!='.')n++;closedir(d);return n;}
static int fd_before;
__attribute__((constructor))static void capture_fds(void){fd_before=fds();}
__attribute__((destructor))static void finish_fds(void){if(test_control>=0)close(test_control);if(test_stats>=0)close(test_stats);if(test_events>=0)close(test_events);fprintf(stderr,"D_TEST_FDS: %d %d\n",fd_before,fds());}
