/* SPDX-License-Identifier: GPL-2.0 */
/* Campaign-specific fixed native broker. No caller paths, commands or objects. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <sys/utsname.h>
#include <time.h>
#include <unistd.h>
#include "fixed.h"
#include "guard_domain.h"
#include "engine_guard.h"
#define FG_PARSER_ONLY
#include "monitor.h"
#ifndef CDH_POLICY_IDS
#define CDH_POLICY_IDS "CDH"
#endif
#ifndef CDH_SECOND_LOADER
#define CDH_SECOND_LOADER CDH_D_LOADER
#endif
static volatile sig_atomic_t halted;
static void interrupted(int n){(void)n;halted=1;}
static double clock_s(void){struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))_exit(70);return t.tv_sec+t.tv_nsec/1e9;}
static int token_ok(const char *s){if(strlen(s)!=32)return 0;for(int i=0;i<32;i++)if(!((s[i]>='0'&&s[i]<='9')||(s[i]>='a'&&s[i]<='f')))return 0;return 1;}
static int decimal(const char *s,unsigned long long *n){if(!*s)return 0;for(const char*p=s;*p;p++)if(*p<'0'||*p>'9')return 0;errno=0;char *e;*n=strtoull(s,&e,10);return !errno&&!*e;}
static int arguments(int n,char **a){unsigned long long p,t;if(n==1&&(!strcmp(a[0],"probe")||!strcmp(a[0],"programs")||!strcmp(a[0],"links")))return 1;if(n==2&&!strcmp(a[0],"stop"))return token_ok(a[1]);return n==4&&strlen(a[0])==1&&strchr(CDH_POLICY_IDS,a[0][0])&&token_ok(a[1])&&decimal(a[2],&p)&&decimal(a[3],&t)&&p<=INT_MAX&&((p>1&&t)||(!p&&!t&&!strcmp(a[1],"00000000000000000000000000000000")));}
static int disabled(void){char s[64]={0};FILE*f=fopen("/sys/kernel/sched_ext/state","re");if(!f)return 0;int ok=fgets(s,sizeof s,f)&&!strcmp(s,"disabled\n");fclose(f);return ok;}
static int statistics_off(void){char s[32]={0};FILE*f=fopen("/proc/sys/kernel/bpf_stats_enabled","re");if(!f)return 0;int ok=fgets(s,sizeof s,f)&&!strcmp(s,"0\n");fclose(f);return ok;}
static int final_seal(void){char a[66],b[66];FILE*f=fopen(CDH_ROOT "/FINAL_INPUTS.sha256","re");if(!f)return -1;int ok=fgets(a,sizeof a,f)&&fgets(b,sizeof b,f)&&fgetc(f)==EOF;fclose(f);if(!ok||strlen(a)!=65||strlen(b)!=65)return -1;a[64]=b[64]=0;return h_root_chain(CDH_ROOT "/FINAL_INPUTS.sha256")||h_root_chain(CDH_RULE)||h_digest_matches(CDH_ROOT "/broker",a)||h_digest_matches(CDH_RULE,b);}
static int assets(void){struct utsname u;char boot[80]={0};FILE*f=fopen("/proc/sys/kernel/random/boot_id","re");if(!f)return -1;int ok=fgets(boot,sizeof boot,f)!=NULL;fclose(f);boot[strcspn(boot,"\n")]=0;if(!ok||uname(&u)||strcmp(u.release,CDH_KERNEL)||strcmp(boot,CDH_BOOT_ID))return -1;return h_engine_guard(H_SERVER_ELF,H_MARKER_ELF)||final_seal();}
static int make_guard(const char *path,pid_t owner,unsigned long long ticks){
 struct ug_domain d={.magic=0x4e415547,.version=1,.owner=(uint32_t)owner,.uid=CDH_UID,.start_ticks=ticks};
 if(ug_read_mask("/sys/devices/system/cpu/possible",d.possible)||ug_read_mask("/sys/devices/system/cpu/online",d.online))return -1;
 cpu_set_t set;if(sched_getaffinity(owner,sizeof set,&set)||sched_getscheduler(owner)!=SCHED_OTHER||ug_ticks(owner)!=ticks)return -1;
 for(int c=0;c<NEW_A_MAX_CPUS;c++){d.allowed[c]=CPU_ISSET(c,&set);d.selected[c]=cdh_selected[c];if(d.possible[c]){d.limit=c+1;d.count++;}if(d.selected[c]&&(!d.allowed[c]||!d.online[c]))return -1;}
 if(memcmp(d.allowed,cdh_allowed,sizeof(d.allowed)))return -1;
 int fd=open(path,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);if(fd<0)return -1;
 int bad=fchown(fd,CDH_UID,0)||write(fd,&d,sizeof d)!=sizeof d||fsync(fd);close(fd);return bad||ug_load(path);
}
static int stop_owned(const char *token){char path[PATH_MAX];snprintf(path,sizeof path,CDH_ROOT "/run/%s/pid",token);if(h_root_chain(path))return 70;
 FILE*f=fopen(path,"re");if(!f)return 70;int pid;unsigned long long ticks;int ok=fscanf(f,"%d %llu",&pid,&ticks)==2;fclose(f);if(!ok||pid<=1||ug_ticks(pid)!=ticks)return 70;
 char ex[64];struct stat a,b;snprintf(ex,sizeof ex,"/proc/%d/exe",pid);if(stat(ex,&a)||stat(CDH_ROOT "/broker",&b)||a.st_ino!=b.st_ino||a.st_dev!=b.st_dev)return 70;
 int fd=(int)syscall(SYS_pidfd_open,pid,0);if(fd<0)return 70;int rc=ug_ticks(pid)==ticks?(int)syscall(SYS_pidfd_send_signal,fd,SIGTERM,NULL,0):-1;close(fd);return rc?70:0;}
static int send_diagnostics(const char*path,double end){
 int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);struct stat st;if(fd<0)return -1;
 if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_uid||st.st_size<2||st.st_size>2097152){close(fd);return -1;}
 size_t size=(size_t)st.st_size,got=0;char*data=malloc(size+64);if(!data){close(fd);return -1;}
 const char*prefix="CDH_BROKER_DIAGNOSTICS: ";size_t pos=strlen(prefix);memcpy(data,prefix,pos);
 while(got<size){ssize_t n=read(fd,data+pos+got,size-got);if(n<=0){free(data);close(fd);return -1;}got+=(size_t)n;}close(fd);
 size_t len=pos;for(size_t i=0;i<size;i++)if(data[pos+i]!='\n')data[len++]=data[pos+i];data[len++]='\n';
 int flags=fcntl(1,F_GETFL);if(flags<0||fcntl(1,F_SETFL,flags|O_NONBLOCK)){free(data);return -1;}
 size_t sent=0;while(sent<len){double left=end-clock_s();if(left<=0){free(data);return -1;}struct pollfd p={1,POLLOUT,0};int rc=poll(&p,1,(int)(left*1000));if(rc<0&&errno==EINTR)continue;if(rc<=0){free(data);return -1;}ssize_t n=write(1,data+sent,len-sent);if(n<0&&(errno==EINTR||errno==EAGAIN))continue;if(n<=0){free(data);return -1;}sent+=(size_t)n;}
 free(data);return fcntl(1,F_SETFL,flags);
}
static int linux_watch(void){int fd=open("/dev/kmsg",O_RDONLY|O_NONBLOCK|O_CLOEXEC);if(fd<0||lseek(fd,0,SEEK_END)<0)return 70;char buf[65536];unsigned long long last=0,samples=0;int have=0,error=0;
 if(!disabled()||ug_current()||!statistics_off()){close(fd);return 70;}printf("CDH_LINUX_GUARD_READY: {\"pid\":%d,\"starttime\":%llu,\"owner_pid\":%u,\"owner_start\":%llu}\n",getpid(),ug_ticks(getpid()),ug.owner,(unsigned long long)ug.start_ticks);fflush(stdout);
 double end=clock_s()+480;
 while(!halted&&clock_s()<end){if(!disabled()||ug_current()||!statistics_off()){error=70;break;}samples++;
 for(int i=0;i<4096;i++){ssize_t n=read(fd,buf,sizeof buf-1);if(n<0&&errno==EAGAIN)break;if(n<0&&errno==EINTR){i--;continue;}if(n<=0){error=70;break;}buf[n]=0;struct fg_kernel_record r;
 if(fg_parse_kernel_record(buf,&r)||r.bad||(have&&r.sequence!=last+1)){error=70;break;}have=1;last=r.sequence;fprintf(stderr,"FULL_GUARD_KERNEL_RECORD: %s",buf);if(i==4095)error=70;}
 if(error)break;struct pollfd p={fd,POLLIN,0};poll(&p,1,1000);}
 if(!halted)error=70;close(fd);printf("CDH_LINUX_GUARD_FINAL: {\"status\":\"%s\",\"samples\":%llu,\"sched_ext\":\"disabled\"}\n",error?"FAIL":"PASS",samples);fflush(stdout);return error;}
static int execute(char policy,const char*token,pid_t owner,unsigned long long ticks){
 char dir[256],guard[512],diag[512],record[512],sock[80],uid[24];
 if(mkdir(CDH_ROOT "/run",0700)&&errno!=EEXIST)return 70;
 int lock=open(CDH_ROOT "/run/active.lock",O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);if(lock<0||flock(lock,LOCK_EX|LOCK_NB))return 75;
 int quota=open(CDH_ROOT "/run/quota",O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);if(quota<0)return 70;char q[32]={0};if(read(quota,q,sizeof q-1)<0)return 70;int attempts=*q?atoi(q):0;if(attempts>=42)return 70;if(lseek(quota,0,SEEK_SET)<0||ftruncate(quota,0)||dprintf(quota,"%d\n",attempts+1)<0||fsync(quota))return 70;close(quota);
 snprintf(dir,sizeof dir,CDH_ROOT "/run/%s",token);if(mkdir(dir,0700))return 75;
 snprintf(record,sizeof record,"%s/pid",dir);FILE*r=fopen(record,"wxe");if(!r)return 70;fprintf(r,"%d %llu\n",getpid(),ug_ticks(getpid()));fclose(r);
 snprintf(guard,sizeof guard,"%s/guard",dir);snprintf(diag,sizeof diag,"%s/diagnostics.json",dir);
 if(make_guard(guard,owner,ticks)||!disabled())return 70;
 cpu_set_t c;CPU_ZERO(&c);CPU_SET(CDH_HOUSEKEEPING,&c);if(sched_setaffinity(0,sizeof c,&c))return 70;
 struct sigaction sa={.sa_handler=interrupted};sigemptyset(&sa.sa_mask);sigaction(SIGINT,&sa,NULL);sigaction(SIGTERM,&sa,NULL);sigaction(SIGHUP,&sa,NULL);signal(SIGPIPE,SIG_IGN);
 if(policy=='C'){int rc=linux_watch();close(lock);return rc;}
 snprintf(sock,sizeof sock,"@cdh-%s",token);snprintf(uid,sizeof uid,"%u",CDH_UID);
 char *cmd[]={"/usr/bin/timeout","--signal=TERM","--kill-after=20s","480s",policy=='H'?CDH_H_LOADER:CDH_SECOND_LOADER,"--topology",CDH_ROOT "/topology.bin","--diagnostics-output",diag,"--phase-uid",uid,"--phase-register-socket",sock,"--server-exe",H_SERVER_ELF,"--marker-elf",H_MARKER_ELF,"--guard-domain",guard,"-v",NULL};
 pid_t child=fork();if(child<0)return 70;
 if(!child){if(setpgid(0,0)||prctl(PR_SET_PDEATHSIG,SIGTERM)||getppid()==1)_exit(70);if(clearenv()||setenv("PATH","/usr/bin:/bin",1)||setenv("LC_ALL","C",1)||chdir("/"))_exit(70);execv(cmd[0],cmd);_exit(71);}
 int status=0,done=0,sent=0;double end=clock_s()+505,kill_at=0;
 while(clock_s()<end){pid_t p=waitpid(child,&status,WNOHANG);if(p==child){done=1;break;}if(p<0&&errno!=EINTR)break;if(halted&&!sent){kill(-child,SIGTERM);sent=1;kill_at=clock_s()+20;}if(sent&&clock_s()>kill_at)kill(-child,SIGKILL);struct timespec pause={0,25000000};nanosleep(&pause,NULL);}
 if(!done){kill(-child,SIGKILL);while(waitpid(child,&status,0)<0&&errno==EINTR){};}
 int rc=done&&WIFEXITED(status)?WEXITSTATUS(status):70;if(send_diagnostics(diag,end))rc=rc?:70;if(!disabled())rc=rc?:70;close(lock);return rc;
}
int main(int argc,char **argv){
 if(argc>1&&!strcmp(argv[1],"--validate-argv")){if(!arguments(argc-2,argv+2))return 64;puts("VALID_FIXED_ARGUMENTS_NO_EXECUTION");return 0;}
 if(!arguments(argc-1,argv+1))return 64;
 const char*u=getenv("SUDO_UID");unsigned long long n;if(getuid()||geteuid()||!u||!decimal(u,&n)||n!=CDH_UID||sched_getscheduler(0)!=SCHED_OTHER||assets()||!statistics_off())return 70;
 if(!strcmp(argv[1],"probe")){puts("CDH_FIXED_BROKER_READY");return 0;}
 if(!strcmp(argv[1],"programs")||!strcmp(argv[1],"links")){char *cmd[]={"/usr/bin/timeout","--signal=TERM","--kill-after=2s","5s",CDH_BPFTOOL,"-j",!strcmp(argv[1],"links")?"link":"prog","show",NULL};if(clearenv()||setenv("PATH","/usr/bin:/bin",1)||chdir("/"))return 70;execv(cmd[0],cmd);return 71;}
 if(!strcmp(argv[1],"stop")){if(!strcmp(argv[2],"00000000000000000000000000000000")){puts("AUTHORIZATION_ONLY_NO_RESOURCE_STARTED");return 0;}return stop_owned(argv[2]);}
 if(!strcmp(argv[2],"00000000000000000000000000000000")){puts("AUTHORIZATION_ONLY_NO_RESOURCE_STARTED");return 0;}
 unsigned long long p,t;if(!decimal(argv[3],&p)||!decimal(argv[4],&t))return 64;return execute(argv[1][0],argv[2],(pid_t)p,t);
}
