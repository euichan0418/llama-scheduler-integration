/* SPDX-License-Identifier: GPL-2.0 */
/* Kernel callback delivery double. The state machine and ABI are production core.h. */
#define _GNU_SOURCE
#include <sys/mman.h>
#include <sys/syscall.h>
#include <fcntl.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
#include "core.h"
#include "h_identity.h"
int api_command(struct cps_state*s,unsigned long op,unsigned long gen,unsigned long measured,unsigned long now){return cps_command(s,op,gen,measured,now);}
int api_probe(struct cps_state*s,unsigned long event,unsigned long value,unsigned long now,unsigned long tid,unsigned long cookie,unsigned long context){struct cps_actor a={s->target,tid,cookie,cookie,context};return cps_probe(s,event,value,now,a);}
int api_schedule(struct cps_state*s,unsigned long event,unsigned long value,unsigned long now,unsigned long tid,unsigned long cookie){struct cps_actor a={s->target,tid,cookie,cookie,0};return cps_schedule(s,event,value,now,a);}
static struct cps_state*observer;
static unsigned long long tick(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (unsigned long long)t.tv_sec*1000000000+t.tv_nsec;}
static void observer_event(unsigned long event,unsigned long value,unsigned long context){
 if(!observer){const char*path=getenv("CPS_TEST_MAP");if(!path)return;int fd=open(path,O_RDWR|O_CLOEXEC);if(fd<0)return;observer=mmap(0,sizeof(*observer),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);close(fd);if(observer==MAP_FAILED){observer=0;return;}}
 struct cps_actor a={getpid(),syscall(SYS_gettid),h_starttime(getpid()),h_starttime(syscall(SYS_gettid)),context};
 cps_probe(observer,event,value,tick(),a);
 if(event==CE_ENTER&&observer->call_phase==1&&!observer->first_error){
  /* Explicit legal trace delivery double: sleep -> wake -> IN on this call.
     These are not kernel tracepoints or measured LLM execution. */
  cps_schedule(observer,CE_OUT,0,tick(),a);struct timespec delay={0,100000};nanosleep(&delay,0);
  cps_schedule(observer,CE_WAKE,0,tick(),a);nanosleep(&delay,0);cps_schedule(observer,CE_IN,0,tick(),a);
 }
}
