/* SPDX-License-Identifier: GPL-2.0 */
/* Real generated D lifecycle; ONLY privilege, BPF and kernel authority are doubled. */
#define _GNU_SOURCE
#include <bpf/libbpf.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dirent.h>
#include "new_a.h"
#include "guard_domain.h"
static int test_control=-1;
static struct bpf_map*test_map(struct bpf_object*o,const char*n){(void)o;(void)n;return (void*)1;}
static struct bpf_program*test_program(struct bpf_object*o,const char*n){(void)o;(void)n;return (void*)2;}
static unsigned test_size(const struct bpf_map*m);
static unsigned test_flags(const struct bpf_map*m){(void)m;return BPF_F_MMAPABLE;}
static int test_fd(const struct bpf_map*m){(void)m;return test_control;}
static int test_load(struct bpf_object*o){(void)o;test_control=memfd_create("D_KERNEL_MAP_DOUBLE",MFD_CLOEXEC);return test_control<0||ftruncate(test_control,sysconf(_SC_PAGESIZE));}
static void set_state(const char*s){FILE*f=fopen(getenv("H_TEST_SCX"),"w");fputs(s,f);fclose(f);}
static struct bpf_link*test_attach(const struct bpf_map*m){(void)m;fputs("TOPOLOGY_DIRECT_OBJECT_IDENTITY: {\"policy\":\"D_PID_DIRECT\",\"object_sha256\":\"MOCK_KERNEL_NOT_LOADED\",\"programs\":[]}\n",stderr);set_state("enabled");return(void*)3;}
static struct bpf_link*test_probe(const struct bpf_program*p,pid_t pid,const char*path,size_t off,const struct bpf_uprobe_opts*opt){(void)p;(void)pid;(void)path;(void)off;if(strcmp(opt->func_name,"llama_scx_phase_v1")||opt->retprobe)return NULL;fputs("D_TEST_MARKER_ONLY_NO_DECODE_PROBES\n",stderr);return(void*)4;}
static int test_destroy(struct bpf_link*p){if(p==(void*)3)set_state("disabled");return 0;}
static void test_close(struct bpf_object*o){(void)o;if(test_control>=0)close(test_control);}
static struct bpf_object*runtime_open_verified(const char*p){(void)p;return(void*)5;}
static int h_engine_guard(const char*s,const char*m){return access(s,R_OK)||access(m,R_OK);}
static int analysis_monitor(void){return ug_current();}
static uid_t root_double(void){return 0;}
#define H_ENGINE_GUARD_H
#define TOPOLOGY_DIRECT_OBJECT_IDENTITY_H
#define H_MOCK
#define getuid root_double
#define geteuid root_double
#define bpf_object__find_map_by_name test_map
#define bpf_object__find_program_by_name test_program
#define bpf_map__value_size test_size
#define bpf_map__map_flags test_flags
#define bpf_map__fd test_fd
#define bpf_object__load test_load
#define bpf_map__attach_struct_ops test_attach
#define bpf_program__attach_uprobe_opts test_probe
#define bpf_link__destroy test_destroy
#define bpf_object__close test_close
#define main production_main
#include "d-neutral.c"
#undef main
static unsigned test_size(const struct bpf_map*m){(void)m;return sizeof(struct llama_scx_control_state);}
static int fds(void){DIR*d=opendir("/proc/self/fd");struct dirent*e;int n=0;if(!d)return -1;while((e=readdir(d)))if(e->d_name[0]!='.')n++;closedir(d);return n;}
int main(int n,char**a){int before=fds(),rc=production_main(n,a);fprintf(stderr,"D_TEST_FDS: %d %d\n",before,fds());return rc;}
