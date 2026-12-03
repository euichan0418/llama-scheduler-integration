/* Exact production Loader + real ELF/ABI/maps/IPC. Kernel and root authority only are doubles. */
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
#include "h_state.h"
static int test_control=-1,test_stats=-1,test_events=-1,test_h=-1,test_choices=-1;
static int h_engine_guard(const char*s,const char*m){return access(s,R_OK)||access(m,R_OK);}
static uid_t root_double(void){return 0;}
#define H_ENGINE_GUARD_H
#define H_MOCK
#define getuid root_double
#define geteuid root_double
/* Production Loader including new_a_object_load, runtime_open_verified and h_register. */
#include "loader.c"
static int same(int a,int b){struct stat x,y;return !fstat(a,&x)&&!fstat(b,&y)&&x.st_ino==y.st_ino&&x.st_dev==y.st_dev;}
int __wrap_bpf_object__load(struct bpf_object*o){
 (void)o;test_control=memfd_create("control",MFD_CLOEXEC);test_stats=memfd_create("stats",MFD_CLOEXEC);test_events=memfd_create("events",MFD_CLOEXEC);test_choices=memfd_create("choices",MFD_CLOEXEC);
 test_h=open(getenv("H_TEST_MAP"),O_CREAT|O_EXCL|O_RDWR|O_CLOEXEC,0600);
 return test_control<0||test_h<0||test_choices<0||test_events<0||test_stats<0||ftruncate(test_h,sysconf(_SC_PAGESIZE))||ftruncate(test_control,sysconf(_SC_PAGESIZE));
}
int __wrap_bpf_map__fd(const struct bpf_map*m){const char*n=bpf_map__name(m);return !strcmp(n,"new_a_stats")?test_stats:!strcmp(n,"new_a_events")?test_events:!strcmp(n,".data.hybrid")?test_h:!strcmp(n,"h_choices")?test_choices:test_control;}
int __wrap_bpf_map_update_elem(int fd,const void*k,const void*v,__u64 f){(void)fd;(void)k;(void)v;(void)f;return 0;}
int __wrap_bpf_map_lookup_elem(int fd,const void*k,void*v){
 (void)k;size_t n=same(fd,test_stats)?sizeof(struct new_a_stats):same(fd,test_choices)?sizeof(struct h_selection_counts):sizeof(struct new_a_event);
 memset(v,0,n*(size_t)libbpf_num_possible_cpus());
 if(same(fd,test_choices))((struct h_selection_counts*)v)[0].prefill_x_attempts=1; /* kernel-selection seam */
 return 0;
}
int __wrap_bpf_program__fd(const struct bpf_program*p){(void)p;static int fd=42;return fd++;}
int __wrap_bpf_prog_get_info_by_fd(int fd,struct bpf_prog_info*i,__u32*n){(void)n;memset(i,0,sizeof(*i));i->id=fd;i->btf_id=7;return 0;}
static void set_state(const char*s){FILE*f=fopen(getenv("H_TEST_SCX"),"w");fputs(s,f);fclose(f);}
struct bpf_link*__wrap_bpf_map__attach_struct_ops(const struct bpf_map*m){(void)m;set_state("enabled");return(void*)3;}
struct bpf_link*__wrap_bpf_program__attach_uprobe_opts(const struct bpf_program*p,pid_t pid,const char*path,size_t off,const struct bpf_uprobe_opts*opt){
 (void)p;(void)pid;(void)off;if(access(path,R_OK))return NULL;
 if(strcmp(opt->func_name,"llama_scx_phase_v1")&&strcmp(opt->func_name,"llama_decode_with_options"))return NULL;
 return(void*)4;
}
int __wrap_bpf_link__destroy(struct bpf_link*p){if(p==(void*)3)set_state("disabled");return 0;}
static int fds(void){DIR*d=opendir("/proc/self/fd");struct dirent*e;int n=0;if(!d)return -1;while((e=readdir(d)))if(e->d_name[0]!='.')n++;closedir(d);return n;}
static int fd_before;
__attribute__((constructor))static void capture_fds(void){fd_before=fds();}
__attribute__((destructor))static void finish_fds(void){
 int all[]={test_control,test_stats,test_events,test_h,test_choices};for(unsigned i=0;i<sizeof all/sizeof all[0];i++)if(all[i]>=0)close(all[i]);
 fprintf(stderr,"RESEARCH_TEST_FDS: %d %d\n",fd_before,fds());
}
