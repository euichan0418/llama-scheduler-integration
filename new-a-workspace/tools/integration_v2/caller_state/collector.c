/* SPDX-License-Identifier: GPL-2.0 */
#define _GNU_SOURCE
#include <bpf/bpf.h>
#include <bpf/libbpf.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#include <dirent.h>
#include "core.h"
#include "h_identity.h"
#include "fixed.h"
struct cps_config { __u64 target,ticks,hz,controller,controller_ticks; };
static volatile sig_atomic_t cancelled;
static struct bpf_object*object;
static struct bpf_link*links[6];static unsigned int ids[6];
static unsigned int program_ids[6],btf_ids[6];
static unsigned long long map_failures;
static int snapshot_failure;
static int owned_total,owned_closed;
static int owner_fd=-1,target_fd=-1,closed=0,absence=0;
#ifndef CPS_TEST
static int state_fd=-1,error_fd=-1;
#endif
static struct cps_state snapshot;
#ifdef CPS_TEST
static struct cps_state*shared;
static int shared_fd=-1;
#endif
static unsigned long long now_ns(void){struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))_exit(70);return (unsigned long long)t.tv_sec*1000000000+t.tv_nsec;}
static int fd_count(void){DIR*d=opendir("/proc/self/fd");if(!d)return -1;int n=0;struct dirent*e;while((e=readdir(d)))if(e->d_name[0]!='.')n++;closedir(d);return n;}
static void sig(int n){cancelled=n;}
static int number(const char*s,unsigned long long*v){if(!*s)return -1;for(const char*p=s;*p;p++)if(*p<'0'||*p>'9')return -1;char*end;errno=0;*v=strtoull(s,&end,10);return errno||*end?-1:0;}
__attribute__((noinline,noclone,used,visibility("default"))) void cps_control_v1(unsigned long long op,unsigned long long gen,unsigned long long measured){
#ifdef CPS_TEST
 cps_command(shared,op,gen,measured,now_ns());
#else
 __asm__ volatile(""::"r"(op),"r"(gen),"r"(measured):"memory");
#endif
}
static int get_state(void){
#ifdef CPS_TEST
 if(!shared||shared==MAP_FAILED)return -1;snapshot=*shared;return 0;
#else
 unsigned int z=0;struct cps_state a,b;
 if(state_fd<0||bpf_map_lookup_elem(state_fd,&z,&a)||bpf_map_lookup_elem(state_fd,&z,&b)){if(!snapshot_failure)snapshot_failure=1;return -1;}
 if(memcmp(&a,&b,sizeof a)||a.lock){if(!snapshot_failure)snapshot_failure=2;return -1;}
 snapshot=a;int n=libbpf_num_possible_cpus();if(n<=0||n>1024)return -1;unsigned long long*errors=calloc(n,sizeof(*errors));if(!errors)return -1;
 int bad=bpf_map_lookup_elem(error_fd,&z,errors);for(int i=0;i<n;i++)if(errors[i]){bad=1;map_failures+=errors[i];}free(errors);
 if(bad){if(!snapshot_failure)snapshot_failure=3;return -1;}
 struct bpf_program*p;bpf_object__for_each_program(p,object){struct bpf_prog_info info={};unsigned int size=sizeof info;if(bpf_obj_get_info_by_fd(bpf_program__fd(p),&info,&size)||info.run_cnt||info.run_time_ns){if(!snapshot_failure)snapshot_failure=4;return -1;}}
 return 0;
#endif
}
static int attach_one(int index,const char*prog,const char*elf,const char*symbol,int pid,int ret){
 struct bpf_program*p=bpf_object__find_program_by_name(object,prog);if(!p)return -1;
 if(elf){LIBBPF_OPTS(bpf_uprobe_opts,o,.func_name=symbol,.retprobe=ret,.attach_mode=PROBE_ATTACH_MODE_LINK);links[index]=bpf_program__attach_uprobe_opts(p,pid,elf,0,&o);}
 else links[index]=bpf_program__attach_raw_tracepoint(p,symbol);
 if(libbpf_get_error(links[index])){links[index]=0;return -1;}
 struct bpf_link_info info={};unsigned int size=sizeof info;if(bpf_obj_get_info_by_fd(bpf_link__fd(links[index]),&info,&size)||!info.id||!info.prog_id)return -1;ids[index]=info.id;return 0;
}
static int setup(unsigned long long target,unsigned long long ticks){
 snapshot=(struct cps_state){.abi=CPS_ABI,.target=target,.caller=target};
#ifdef CPS_TEST
 const char*path=getenv("CPS_TEST_MAP");if(!path)return -1;
 shared_fd=open(path,O_CREAT|O_EXCL|O_RDWR|O_CLOEXEC,0600);if(shared_fd<0||ftruncate(shared_fd,sizeof snapshot))return -1;
 shared=mmap(0,sizeof snapshot,PROT_READ|PROT_WRITE,MAP_SHARED,shared_fd,0);if(shared==MAP_FAILED)return -1;*shared=snapshot;(void)ticks;return 0;
#else
 object=bpf_object__open_file(CPS_OBJECT,0);if(libbpf_get_error(object)){object=0;return -1;}
 if(bpf_object__load(object))return -1;
 const char*names[]={"cps_marker","cps_enter","cps_return","cps_command_probe","cps_switch","cps_wakeup"};
 struct bpf_program*p;int count=0;
 bpf_object__for_each_program(p,object){int found=-1;for(int i=0;i<6;i++)if(!strcmp(bpf_program__name(p),names[i]))found=i;
  struct bpf_prog_info info={};unsigned int size=sizeof info;if(found<0||bpf_obj_get_info_by_fd(bpf_program__fd(p),&info,&size)||!info.id||!info.btf_id||info.run_cnt||info.run_time_ns||program_ids[found])return -1;
  program_ids[found]=info.id;btf_ids[found]=info.btf_id;count++;}
 if(count!=6)return -1;
 if(bpf_map__value_size(bpf_object__find_map_by_name(object,"states"))!=sizeof snapshot||bpf_map__value_size(bpf_object__find_map_by_name(object,"cps_config_map"))!=sizeof(struct cps_config))return -1;
 state_fd=bpf_map__fd(bpf_object__find_map_by_name(object,"states"));error_fd=bpf_map__fd(bpf_object__find_map_by_name(object,"map_errors"));int config_fd=bpf_map__fd(bpf_object__find_map_by_name(object,"cps_config_map"));
 unsigned int z=0;struct cps_config c={target,ticks,sysconf(_SC_CLK_TCK),getpid(),h_starttime(getpid())};
 if(bpf_map_update_elem(state_fd,&z,&snapshot,BPF_ANY)||bpf_map_update_elem(config_fd,&z,&c,BPF_ANY))return -1;
 return attach_one(0,"cps_command_probe","/proc/self/exe","cps_control_v1",getpid(),0)||
  attach_one(1,"cps_marker",CPS_MARKER,"llama_scx_phase_v1",target,0)||
  attach_one(2,"cps_enter",CPS_DECODE,"llama_decode_with_options",target,0)||
  attach_one(3,"cps_return",CPS_DECODE,"llama_decode_with_options",target,1)||
  attach_one(4,"cps_switch",0,"sched_switch",-1,0)||attach_one(5,"cps_wakeup",0,"sched_wakeup",-1,0);
#endif
}
static int detach(void){int bad=0;
#ifdef CPS_TEST
 closed=absence=6;
#else
 for(int i=5;i>=0;i--)if(links[i]){
  int fd=bpf_link__fd(links[i]);if(bpf_link__destroy(links[i]))bad=1;links[i]=0;
  if(fcntl(fd,F_GETFD)!=-1||errno!=EBADF)bad=1;else closed++;
  int check=bpf_link_get_fd_by_id(ids[i]);if(check>=0){close(check);bad=1;}else if(errno==ENOENT)absence++;else bad=1;
 }
#endif
 return bad;
}
static int frame(const char*action,unsigned long long gen,int status,int fd_before,int fd_after){
#ifdef CPS_TEST
 const char*fault=getenv("CPS_TEST_FAULT");if(fault&&!strcmp(fault,"missing-ack")&&!strcmp(action,"BEGIN"))return 0;
 if(fault&&!strcmp(fault,"export-fail")&&!strcmp(action,"STOP")){errno=EIO;return -1;}
#endif
 printf("{\"protocol\":1,\"action\":\"%s\",\"generation\":%llu,\"status\":%d,\"abi\":%d,\"state_size\":%zu,\"calls_offset\":%zu,\"call_size\":%zu,\"links_closed\":%d,\"link_absence_verified\":%d,\"fd_before\":%d,\"fd_after\":%d,\"mock\":%s,\"link_ids\":[",action,gen,status,CPS_ABI,sizeof snapshot,offsetof(struct cps_state,calls),sizeof(struct cps_call),closed,absence,fd_before,fd_after,
#ifdef CPS_TEST
 "true"
#else
 "false"
#endif
 );for(int i=0;i<6;i++)printf("%s%u",i?",":"",ids[i]);printf("],\"program_ids\":[");for(int i=0;i<6;i++)printf("%s%u",i?",":"",program_ids[i]);printf("],\"btf_ids\":[");for(int i=0;i<6;i++)printf("%s%u",i?",":"",btf_ids[i]);printf("],\"collector_pid\":%d,\"collector_ticks\":%llu,\"owned_fds\":%d,\"owned_fds_closed\":%d,\"map_failures\":%llu,\"snapshot_failure\":%d,\"state_hex\":\"",getpid(),h_starttime(getpid()),owned_total,owned_closed,map_failures,snapshot_failure);const unsigned char*p=(void*)&snapshot;for(size_t i=0;i<sizeof snapshot;i++)printf("%02x",p[i]);puts("\"}");return fflush(stdout)||ferror(stdout)?-1:0;
}
int main(int argc,char**argv){
 unsigned long long target,ticks,owner,owner_ticks;
 if(argc!=5||number(argv[1],&target)||number(argv[2],&ticks)||number(argv[3],&owner)||number(argv[4],&owner_ticks)||target<=1||owner<=1||target>2147483647||owner>2147483647||!ticks||!owner_ticks)return 64;
#ifndef CPS_TEST
 if(geteuid()!=0||getuid()!=0)return 70;
#endif
 int before=fd_count(),rc=1,primary_errno=0,have_snapshot=0,stop=0;const char*stage="IDENTITY";
 struct stat target_stat,expected;char proc[80];snprintf(proc,sizeof proc,"/proc/%llu",target);if(stat(proc,&target_stat)||target_stat.st_uid!=CPS_UID||h_starttime(target)!=ticks||h_starttime(owner)!=owner_ticks)goto out;
 snprintf(proc,sizeof proc,"/proc/%llu",owner);if(stat(proc,&target_stat)||target_stat.st_uid!=CPS_UID)goto out;
#ifndef CPS_TEST
 snprintf(proc,sizeof proc,"/proc/%llu/exe",target);if(stat(proc,&target_stat)||stat(CPS_SERVER,&expected)||target_stat.st_dev!=expected.st_dev||target_stat.st_ino!=expected.st_ino)goto out;
#else
 (void)expected;
#endif
 owner_fd=syscall(SYS_pidfd_open,owner,0);target_fd=syscall(SYS_pidfd_open,target,0);if(owner_fd<0||target_fd<0)goto out;
 signal(SIGINT,sig);signal(SIGTERM,sig);signal(SIGHUP,sig);signal(SIGPIPE,SIG_IGN);
 stage="LOAD_ATTACH";if(setup(target,ticks))goto out;
 stage="READY";cps_control_v1(CE_READY,0,0);if(get_state()||!snapshot.since||snapshot.first_error||frame("READY",0,0,before,-1))goto out;
 char buf[128];size_t used=0;unsigned long long deadline=now_ns()+420ULL*1000000000;stage="CONTROL";const char*reason="CONTROL_EOF_OR_PROTOCOL";
#ifdef CPS_TEST
 if(getenv("CPS_TEST_DEADLINE_MS"))deadline=now_ns()+100000000;
#endif
 if(fcntl(0,F_SETFL,fcntl(0,F_GETFL)|O_NONBLOCK))goto out;
 while(!cancelled&&now_ns()<deadline){
  struct pollfd fds[3]={{0,POLLIN,0},{owner_fd,POLLIN,0},{target_fd,POLLIN,0}};int n=poll(fds,3,100);if(n<0&&errno==EINTR)continue;if(n<0){reason="POLL_ERROR";break;}if(fds[1].revents){reason="OWNER_EXIT";break;}if(fds[2].revents){reason="TARGET_EXIT";break;}
  if(!h_starttime(owner)||h_starttime(owner)!=owner_ticks||h_starttime(target)!=ticks){reason="IDENTITY_CHANGED";break;}
#ifndef CPS_TEST
  snprintf(proc,sizeof proc,"/proc/%llu/exe",target);if(stat(proc,&target_stat)||target_stat.st_dev!=expected.st_dev||target_stat.st_ino!=expected.st_ino){reason="IDENTITY_CHANGED";break;}
  snprintf(proc,sizeof proc,"/proc/%llu",target);if(stat(proc,&target_stat)||target_stat.st_uid!=CPS_UID){reason="IDENTITY_CHANGED";break;}
#endif
  if(!fds[0].revents)continue;
  ssize_t got=read(0,buf+used,sizeof(buf)-1-used);if(got<0&&(errno==EAGAIN||errno==EINTR))continue;if(got<=0)break;used+=got;buf[used]=0;
  char*nl=memchr(buf,'\n',used);if(!nl){if(used==sizeof(buf)-1)break;continue;}if((size_t)(nl-buf)!=used-1)break;*nl=0;
  char*saveptr=0;char*action=strtok_r(buf," ",&saveptr);char*g=strtok_r(0," ",&saveptr);char*m=strtok_r(0," ",&saveptr);char*extra=strtok_r(0," ",&saveptr);unsigned long long gen=0,measured=0;used=0;
  if(!action||!g||number(g,&gen)||extra)break;
  unsigned long long op=!strcmp(action,"BEGIN")?CE_BEGIN:!strcmp(action,"END")?CE_END:!strcmp(action,"STOP")?CE_STOP:0;
  if(!op||(op==CE_BEGIN&&(!m||number(m,&measured)))||(op!=CE_BEGIN&&m))break;
  cps_control_v1(op,gen,measured);if(get_state())break;
  if(snapshot.first_error){frame(action,gen,-(int)snapshot.first_error,before,-1);break;}
  if(op==CE_STOP){stop=1;rc=0;break;}
  if(frame(action,gen,0,before,-1))break;
 }
 if(cancelled)reason="SIGNAL";else if(now_ns()>=deadline)reason="DEADLINE";
 fprintf(stderr,"CPS_CONTROL_EXIT reason=%s\n",stop?"STOP":reason);stage=stop?"STOP":"ABORT";
 if(!stop){cps_control_v1(CE_ABORT,snapshot.generation,0);if(get_state())have_snapshot=0;else have_snapshot=1;}
out:primary_errno=errno;
 if(detach())rc=1;
 if(!get_state())have_snapshot=1;
 fprintf(stderr,"CPS_TERMINAL stage=%s pre_export_rc=%d errno=%d first_error=%llu last_error=%llu errors=%llu committed=%llu cancelled=%d\n",stage,rc,primary_errno,(unsigned long long)snapshot.first_error,(unsigned long long)snapshot.last_error,(unsigned long long)snapshot.errors,(unsigned long long)snapshot.fault.committed,cancelled);
 /* Recover the last state/fault before object/map FD closure, also when stdout peer died. */
 fprintf(stderr,"CPS_FINAL_STATE_HEX abi=%d size=%zu: ",CPS_ABI,sizeof snapshot);for(size_t i=0;i<sizeof snapshot;i++)fprintf(stderr,"%02x",((unsigned char*)&snapshot)[i]);fputc('\n',stderr);fflush(stderr);
 int owned[32],n_owned=0;
#ifndef CPS_TEST
 if(object){struct bpf_map*m;struct bpf_program*p;
  bpf_object__for_each_map(m,object)if(bpf_map__fd(m)>=0&&n_owned<30)owned[n_owned++]=bpf_map__fd(m);
  bpf_object__for_each_program(p,object)if(bpf_program__fd(p)>=0&&n_owned<30)owned[n_owned++]=bpf_program__fd(p);
  if(bpf_object__btf_fd(object)>=0&&n_owned<30)owned[n_owned++]=bpf_object__btf_fd(object);
 }
#else
 if(shared_fd>=0)owned[n_owned++]=shared_fd;
#endif
 if(owner_fd>=0)owned[n_owned++]=owner_fd;if(target_fd>=0)owned[n_owned++]=target_fd;owned_total=n_owned;
 if(object)bpf_object__close(object);
#ifdef CPS_TEST
 if(shared&&shared!=MAP_FAILED)munmap(shared,sizeof snapshot);if(shared_fd>=0)close(shared_fd);
#endif
 if(owner_fd>=0)close(owner_fd);if(target_fd>=0)close(target_fd);
 for(int i=0;i<n_owned;i++){if(fcntl(owned[i],F_GETFD)==-1&&errno==EBADF)owned_closed++;else rc=1;}
 int after=fd_count();if(after!=before||!have_snapshot||closed!=6||absence!=6)rc=1;
 if(frame(stop?"STOP":"ABORT",snapshot.generation,rc,before,after)){rc=1;fprintf(stderr,"CPS_NATIVE_ERROR stage=EXPORT errno=%d\n",errno);}
 fprintf(stderr,"CPS_EXIT actual_return_code=%d\n",rc);
 return rc;
}
