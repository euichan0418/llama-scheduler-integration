/* SPDX-License-Identifier: GPL-2.0 */
/* Include the actual production lifecycle; ONLY kernel/privilege seams are doubles. */
#define _GNU_SOURCE
#include <bpf/libbpf.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <stddef.h>
#include <dirent.h>
#include "new_a.h"
#include "guard_domain.h"
#include "h_state.h"
static int control_fd;
static struct bpf_map *test_map(struct bpf_object *o,const char *name){(void)o;return (struct bpf_map *)(!strcmp(name,".data")?1UL:2UL);}
static struct bpf_program *test_program(struct bpf_object *o,const char *name){(void)o;(void)name;return (struct bpf_program *)3UL;}
static unsigned int test_size(const struct bpf_map *m);
static unsigned int test_flags(const struct bpf_map *m){(void)m;return BPF_F_MMAPABLE;}
static int test_fd(const struct bpf_map *m){(void)m;return control_fd;}
static int test_load(struct bpf_object *o);
static void test_state(const char *value){FILE *f=fopen(getenv("H_TEST_SCX"),"w");fputs(value,f);fclose(f);}
static struct bpf_link *test_struct_ops(const struct bpf_map *m){(void)m;test_state("enabled");return (struct bpf_link *)4UL;}
static struct bpf_link *test_probe(const struct bpf_program *p,pid_t pid,const char *path,size_t offset,const struct bpf_uprobe_opts *opts){
 (void)p;(void)offset;struct stat st;char target[64];snprintf(target,sizeof(target),"/proc/%d/exe",pid);
 if(stat(target,&st)||access(path,R_OK)||(!strcmp(opts->func_name,"llama_decode_with_options") && !opts->retprobe && pid<=1))return NULL;
 fprintf(stderr,"TEST_PROBE_ATTACH func=%s ret=%d target=%d; KERNEL_ATTACH_NOT_RUN\n",opts->func_name,opts->retprobe,pid);
 return (struct bpf_link *)5UL;
}
static int test_destroy(struct bpf_link *p){if(p==(struct bpf_link *)4UL)test_state("disabled");return 0;}
static void test_close(struct bpf_object *o){(void)o;if(control_fd>=0)close(control_fd);}
static struct bpf_object *runtime_open_verified(const char *p){(void)p;return (struct bpf_object *)6UL;}
static int h_engine_guard(const char *server,const char *marker){return access(server,R_OK)||access(marker,R_OK);}
static int analysis_monitor(void){return ug_current();}
static uid_t test_privileged_uid(void){return 0;}
#define H_ENGINE_GUARD_H
#define TOPOLOGY_DIRECT_OBJECT_IDENTITY_H
#define H_MOCK /* Only the SCHED_OTHER authority double in validate_target; no alternative loop. */
#define getuid test_privileged_uid
#define geteuid test_privileged_uid
#define bpf_object__find_map_by_name test_map
#define bpf_object__find_program_by_name test_program
#define bpf_map__value_size test_size
#define bpf_map__map_flags test_flags
#define bpf_map__fd test_fd
#define bpf_object__load test_load
#define bpf_map__attach_struct_ops test_struct_ops
#define bpf_program__attach_uprobe_opts test_probe
#define bpf_link__destroy test_destroy
#define bpf_object__close test_close
#define main production_lifecycle_main
#include "neutral_lifecycle.c"
#undef main
static unsigned int test_size(const struct bpf_map *m){(void)m;return sizeof(struct llama_scx_control_state);}
static int test_load(struct bpf_object *o){
 (void)o;long page=sysconf(_SC_PAGESIZE);
 control_fd=memfd_create("mock-control-no-BPF",MFD_CLOEXEC);if(control_fd<0||ftruncate(control_fd,page))return -1;
 int fd=open(getenv("H_TEST_MAP"),O_CREAT|O_EXCL|O_RDWR|O_CLOEXEC,0600);
 if(fd<0||ftruncate(fd,page))return -1;
 h_map_length=(size_t)page;h_live=mmap(NULL,(size_t)page,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);close(fd);
 if(h_live==MAP_FAILED)return -1;
 fprintf(stderr,"TEST_LAYOUT size=%zu align=%zu abi=%zu gate=%zu target=%zu registered=%zu; BPF_MAP_NOT_RUN\n",sizeof(*h_live),_Alignof(struct h_state),offsetof(struct h_state,abi),offsetof(struct h_state,gate),offsetof(struct h_state,target_tgid),offsetof(struct h_state,registered_starttime_ticks));
 return 0;
}
static int test_fd_count(void){int n=0;DIR *d=opendir("/proc/self/fd");struct dirent *e;if(!d)return -1;while((e=readdir(d)))if(e->d_name[0]!='.')n++;closedir(d);return n;}
int main(int argc,char **argv){
 int before=test_fd_count(),result=production_lifecycle_main(argc,argv),after=test_fd_count();
 fprintf(stderr,"TEST_LIFECYCLE_CLEANUP: {\"fd_before\":%d,\"fd_after\":%d,\"call_links_attached\":%u,\"call_links_closed\":%u,\"call_links_errors\":%u,\"control_fd\":%d,\"decode_fd\":%d,\"mapped\":%s}\n",before,after,h_links_attached,h_links_closed,h_links_errors,h_control_fd,h_decode_fd,h_live?"true":"false");
 return result;
}
