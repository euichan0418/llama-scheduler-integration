"""Reviewed, unique-anchor transformation of the production fixed broker."""
import json,re
from .policies import once

QUOTA = r'''
static int research_error(const char *reason,int line){
 fprintf(stderr,"RESEARCH_BROKER_ERROR: {\"reason\":\"%s\",\"line\":%d,\"errno\":%d,\"exit_code\":70}\n",reason,line,errno);fflush(stderr);return 70;
}
#define FAIL(reason) research_error(reason,__LINE__)
#ifndef RESEARCH_ROOT_UID
#define RESEARCH_ROOT_UID 0
#endif
static int read_quota(int fd){
 struct stat st;char b[32]={0};unsigned long long n;
 if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_uid!=RESEARCH_ROOT_UID||st.st_mode&0022)return -1;
 ssize_t len=read(fd,b,sizeof b-1);if(len<2||len>3||b[len-1]!='\n')return -1;b[len-1]=0;
 if(!decimal(b,&n)||n>RESEARCH_LIMIT)return -1;return (int)n;
}
#include "install_checks.h"
#include "lease.h"
static int admission(void){
 if(research_layout())return FAIL("PARTIAL_INSTALL");
 int lock=open(CDH_ROOT "/run/active.lock",O_RDWR|O_NOFOLLOW|O_CLOEXEC);
 if(lock<0)return FAIL("PARTIAL_INSTALL");
 if(flock(lock,LOCK_EX|LOCK_NB)){close(lock);return FAIL("ADMISSION_BUSY");}
 int fd=open(CDH_ROOT "/run/quota",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
 int used=fd<0?-1:read_quota(fd);if(fd>=0)close(fd);close(lock);
 if(used<0)return FAIL("INVALID_QUOTA");
 printf("RESEARCH_ADMISSION: {\"used\":%d,\"limit\":%d,\"remaining\":%d}\n",used,RESEARCH_LIMIT,RESEARCH_LIMIT-used);fflush(stdout);return 0;
}
'''

def generate(source, old_root):
    # Complete original Guard, owner identity, stop, child env, stderr, timeout
    # and diagnostic forwarding retained. No generic executable/object argument.
    text=source.replace('return 70;', 'return FAIL("NATIVE_PRECONDITION");')
    text=once(text,'static int execute(char policy,const char*token,pid_t owner,unsigned long long ticks){',QUOTA+'\nstatic int execute(char policy,const char*token,pid_t owner,unsigned long long ticks){')
    # The original guard predicates remain in research_precondition; each failed
    # subcondition now records expected/observed data rather than one OR error.
    old_main='const char*u=getenv("SUDO_UID");unsigned long long n;if(getuid()||geteuid()||!u||!decimal(u,&n)||n!=CDH_UID||sched_getscheduler(0)!=SCHED_OTHER||assets()||!statistics_off())return FAIL("NATIVE_PRECONDITION");'
    text=once(text,old_main,'int precondition=research_precondition();if(precondition)return precondition;')
    # The old helpers are preserved for source comparison, not called twice.
    text=text.replace('static int final_seal(void)', 'static int __attribute__((unused)) final_seal(void)').replace('static int assets(void)', 'static int __attribute__((unused)) assets(void)')

    text=once(text,'static volatile sig_atomic_t halted;', 'static int research_error(const char *,int);\n#define FAIL(reason) research_error(reason,__LINE__)\nstatic volatile sig_atomic_t halted;')
    text=once(text,'!strcmp(a[0],"probe")','!strcmp(a[0],"probe")||!strcmp(a[0],"status")')
    text=once(text,'strchr("CDH",a[0][0])','strchr("CHFR",a[0][0])')
    text=once(text,'unsigned long long p,t;if(n==1', 'unsigned long long p,t,q;if(n==6&&!strcmp(a[0],"visit"))return strlen(a[1])==1&&strchr("CHFR",a[1][0])&&token_ok(a[2])&&decimal(a[3],&p)&&p>1&&p<=INT_MAX&&decimal(a[4],&t)&&t&&decimal(a[5],&q)&&q>0&&q<=RESEARCH_LIMIT;if(n==1')
    old='int quota=open(CDH_ROOT "/run/quota",O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);if(quota<0)return FAIL("NATIVE_PRECONDITION");char q[32]={0};if(read(quota,q,sizeof q-1)<0)return FAIL("NATIVE_PRECONDITION");int attempts=*q?atoi(q):0;if(attempts>=42)return FAIL("NATIVE_PRECONDITION");'
    new='int parent_lock=open("'+old_root+'/run/active.lock",O_RDWR|O_NOFOLLOW|O_CLOEXEC);if(parent_lock<0||flock(parent_lock,LOCK_EX|LOCK_NB))return FAIL("PARENT_BROKER_ACTIVE");int quota=open(CDH_ROOT "/run/quota",O_RDWR|O_NOFOLLOW|O_CLOEXEC);if(quota<0)return FAIL("PARTIAL_INSTALL_NO_QUOTA");int attempts=read_quota(quota);if(attempts<0)return FAIL("INVALID_QUOTA");if(attempts>=RESEARCH_LIMIT)return FAIL("QUOTA_EXHAUSTED_BEFORE_GUARD_OR_FORK");'
    text=once(text,old,new)
    text=once(text,'if(mkdir(CDH_ROOT "/run",0700)&&errno!=EEXIST)return FAIL("NATIVE_PRECONDITION");','if(research_layout())return FAIL("PARTIAL_INSTALL");if(!research_owner(owner,ticks))return FAIL("ENTRY_OWNER_INVALID");')
    text=once(text,'open(CDH_ROOT "/run/active.lock",O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600)','open(CDH_ROOT "/run/active.lock",O_RDWR|O_NOFOLLOW|O_CLOEXEC)')
    text=once(text,'if(lock<0||flock(lock,LOCK_EX|LOCK_NB))return 75;','if(lock<0)return FAIL("PARTIAL_INSTALL");if(flock(lock,LOCK_EX|LOCK_NB))return FAIL("ADMISSION_BUSY");')
    text=once(text,'fclose(r);\n snprintf(guard', 'fclose(r);if(research_reserve(token,policy,owner,ticks,lock,attempts+1,dir))return FAIL("LEASE_PUBLICATION_FAILED");\n snprintf(guard')
    text=once(text,"if(policy=='C'){int rc=linux_watch();close(lock);return rc;}","if(research_running())return FAIL(\"LEASE_RUNNING_FAILED\");\n if(policy=='C'){int rc=linux_watch();rc=research_finish(rc);close(lock);return rc;}")
    text=once(text,'if(!disabled())rc=rc?:70;close(lock);return rc;', 'if(!disabled())rc=rc?:70;rc=research_finish(rc);close(lock);return rc;')
    text=once(text,'policy==\'H\'?CDH_H_LOADER:CDH_D_LOADER',"policy=='F'?RESEARCH_F_LOADER:policy=='R'?RESEARCH_R_LOADER:CDH_H_LOADER")
    text=once(text,'if(!strcmp(argv[1],"probe")){puts("CDH_FIXED_BROKER_READY");return 0;}', 'if(!strcmp(argv[1],"status"))return admission();\n if(!strcmp(argv[1],"visit")){unsigned long long p,t,q;if(!decimal(argv[4],&p)||!decimal(argv[5],&t)||!decimal(argv[6],&q))return 64;return research_owned(argv[2][0],argv[3],(pid_t)p,t,(int)q); }\n if(!strcmp(argv[1],"probe")){if(research_layout())return FAIL("PARTIAL_INSTALL");puts("CDH_FIXED_BROKER_READY");return 0;}')
    return text


def rebind_header(text,root,rule,limit,initial):
    """Regenerate each independent macro; never relocate by root substring."""
    for key,value in dict(CDH_ROOT=json.dumps(str(root)),CDH_RULE=json.dumps(str(rule)),RESEARCH_LIMIT=str(limit)).items():
        pattern=r'(?m)^#define '+key+r' .+$'
        if len(re.findall(pattern,text))!=1:raise RuntimeError('Header binding missing/duplicate: '+key)
        text=re.sub(pattern,lambda m:'#define '+key+' '+value,text)
    if re.search(r'(?m)^#define RESEARCH_INITIAL_USED ',text):text=re.sub(r'(?m)^#define RESEARCH_INITIAL_USED .+$','#define RESEARCH_INITIAL_USED '+str(initial),text)
    else:text+='#define RESEARCH_INITIAL_USED '+str(initial)+'\n'
    return text
