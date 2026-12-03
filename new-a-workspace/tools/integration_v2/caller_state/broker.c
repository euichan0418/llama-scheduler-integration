/* SPDX-License-Identifier: GPL-2.0 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#include <unistd.h>
#include "fixed.h"
#include "engine_guard.h"
#include "h_identity.h"
static int decimal(const char*s,unsigned long long*v){if(!*s)return 0;for(const char*p=s;*p;p++)if(*p<'0'||*p>'9')return 0;errno=0;char*e;*v=strtoull(s,&e,10);return !errno&&!*e;}
static int arguments(int n,char**a){
 if(n==1&&(!strcmp(a[0],"probe")||!strcmp(a[0],"programs")||!strcmp(a[0],"links")))return 1;
 if(n!=6||strcmp(a[0],"observe")||strlen(a[1])!=1||!strchr("CH",a[1][0]))return 0;
 unsigned long long v[4];for(int i=0;i<4;i++)if(!decimal(a[i+2],v+i)||!v[i])return 0;
 return v[0]>1&&v[0]<=INT_MAX&&v[2]>1&&v[2]<=INT_MAX;
}
static int global_off(const char*path,const char*expected){char s[80];FILE*f=fopen(path,"re");if(!f)return 0;int ok=fgets(s,sizeof s,f)&&!strcmp(s,expected);fclose(f);return ok;}
static int receipt(void){
 FILE*f=fopen(CPS_ROOT "/FINAL_INPUTS.sha256","re");char rows[4][66];if(!f)return -1;
 int good=1;for(int i=0;i<4;i++)if(!fgets(rows[i],sizeof rows[i],f)||strlen(rows[i])!=65)good=0;
 if(fgetc(f)!=EOF)good=0;fclose(f);if(!good)return -1;for(int i=0;i<4;i++)rows[i][64]=0;
 return h_root_chain(CPS_ROOT "/FINAL_INPUTS.sha256")||h_root_chain(CPS_RULE)||
 h_digest_matches(CPS_ROOT "/broker",rows[0])||h_digest_matches(CPS_ROOT "/collector",rows[1])||h_digest_matches(CPS_OBJECT,rows[2])||h_digest_matches(CPS_RULE,rows[3]);
}
int main(int argc,char**argv){
 if(argc>1&&!strcmp(argv[1],"--validate-argv")){if(!arguments(argc-2,argv+2))return 64;puts("CPS_FIXED_ARGUMENTS_ONLY_NO_EXECUTION");return 0;}
 if(!arguments(argc-1,argv+1))return 64;
 unsigned long long uid;const char*s=getenv("SUDO_UID");struct utsname u;
 if(getuid()||geteuid()||!s||!decimal(s,&uid)||uid!=CPS_UID||uname(&u)||strcmp(u.release,CPS_KERNEL)||!global_off("/proc/sys/kernel/random/boot_id",CPS_BOOT_LINE)||!global_off("/proc/sys/kernel/bpf_stats_enabled","0\n")||receipt()||h_engine_guard(CPS_SERVER,CPS_MARKER))return 70;
 if(!strcmp(argv[1],"probe")){puts("CPS_FIXED_BROKER_READY");return 0;}
 if(!strcmp(argv[1],"links")||!strcmp(argv[1],"programs")){
  char*cmd[]={"/usr/bin/timeout","--signal=TERM","--kill-after=2s","5s",CPS_BPFTOOL,"-j",!strcmp(argv[1],"links")?"link":"prog","show",0};
  if(clearenv()||setenv("PATH","/usr/bin:/bin",1)||chdir("/"))return 70;execv(cmd[0],cmd);return 71;
 }
 unsigned long long target,ticks,owner,owner_ticks;decimal(argv[3],&target);decimal(argv[4],&ticks);decimal(argv[5],&owner);decimal(argv[6],&owner_ticks);
 char path[80];struct stat st,expected;snprintf(path,sizeof path,"/proc/%llu",target);if(stat(path,&st)||st.st_uid!=CPS_UID||h_starttime(target)!=ticks||h_starttime(owner)!=owner_ticks||sched_getscheduler(owner)!=SCHED_OTHER)return 70;
 snprintf(path,sizeof path,"/proc/%llu",owner);if(stat(path,&st)||st.st_uid!=CPS_UID)return 70;
 snprintf(path,sizeof path,"/proc/%llu/exe",target);if(stat(path,&st)||stat(CPS_SERVER,&expected)||st.st_ino!=expected.st_ino||st.st_dev!=expected.st_dev)return 70;
 int policy=argv[2][0]=='C'?0:7;if(sched_getscheduler(target)!=policy||!global_off("/sys/kernel/sched_ext/state",policy?"enabled\n":"disabled\n"))return 70;
 cpu_set_t mask;if(sched_getaffinity(target,sizeof mask,&mask))return 70;for(int i=0;i<1024;i++)if(CPU_ISSET(i,&mask)!=cps_selected[i])return 70;
 int lease=open("/usr/local/libexec/llama-scheduler/caller-state-global.lock",O_CREAT|O_RDWR|O_NOFOLLOW,0600);if(lease<0||fstat(lease,&st)||st.st_uid||st.st_mode&0077||flock(lease,LOCK_EX|LOCK_NB))return 75;
 /* Inherit the root lease until collector exit. No caller-controlled executable or path. */
 char*cmd[]={"/usr/bin/timeout","--signal=TERM","--kill-after=20s","480s",CPS_ROOT "/collector",argv[3],argv[4],argv[5],argv[6],0};
 if(clearenv()||setenv("PATH","/usr/bin:/bin",1)||setenv("LC_ALL","C",1)||chdir("/"))return 70;execv(cmd[0],cmd);return 71;
}
