"""Reviewed, unique-anchor transformation of the production fixed broker."""
from .policies import once

QUOTA = r'''
static int research_error(const char *reason,int line){
 fprintf(stderr,"RESEARCH_BROKER_ERROR: {\"reason\":\"%s\",\"line\":%d,\"errno\":%d,\"exit_code\":70}\n",reason,line,errno);fflush(stderr);return 70;
}
#define FAIL(reason) research_error(reason,__LINE__)
static int read_quota(int fd){
 struct stat st;char b[32]={0};unsigned long long n;
 if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_uid||st.st_mode&0022)return -1;
 ssize_t len=read(fd,b,sizeof b-1);if(len<2||len>3||b[len-1]!='\n')return -1;b[len-1]=0;
 if(!decimal(b,&n)||n>RESEARCH_LIMIT)return -1;return (int)n;
}
static int admission(void){
 int lock=open(CDH_ROOT "/run/active.lock",O_RDWR|O_NOFOLLOW|O_CLOEXEC);
 if(lock<0||flock(lock,LOCK_EX|LOCK_NB))return FAIL("ACTIVE_OR_PARTIAL_INSTALL");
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
    text=once(text,'static volatile sig_atomic_t halted;', 'static int research_error(const char *,int);\n#define FAIL(reason) research_error(reason,__LINE__)\nstatic volatile sig_atomic_t halted;')
    text=once(text,'!strcmp(a[0],"probe")','!strcmp(a[0],"probe")||!strcmp(a[0],"status")')
    text=once(text,'strchr("CDH",a[0][0])','strchr("CHFR",a[0][0])')
    old='int quota=open(CDH_ROOT "/run/quota",O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);if(quota<0)return FAIL("NATIVE_PRECONDITION");char q[32]={0};if(read(quota,q,sizeof q-1)<0)return FAIL("NATIVE_PRECONDITION");int attempts=*q?atoi(q):0;if(attempts>=42)return FAIL("NATIVE_PRECONDITION");'
    new='int parent_lock=open("'+old_root+'/run/active.lock",O_RDWR|O_NOFOLLOW|O_CLOEXEC);if(parent_lock<0||flock(parent_lock,LOCK_EX|LOCK_NB))return FAIL("PARENT_BROKER_ACTIVE");int quota=open(CDH_ROOT "/run/quota",O_RDWR|O_NOFOLLOW|O_CLOEXEC);if(quota<0)return FAIL("PARTIAL_INSTALL_NO_QUOTA");int attempts=read_quota(quota);if(attempts<0)return FAIL("INVALID_QUOTA");if(attempts>=RESEARCH_LIMIT)return FAIL("QUOTA_EXHAUSTED_BEFORE_GUARD_OR_FORK");'
    text=once(text,old,new)
    text=once(text,'policy==\'H\'?CDH_H_LOADER:CDH_D_LOADER',"policy=='F'?RESEARCH_F_LOADER:policy=='R'?RESEARCH_R_LOADER:CDH_H_LOADER")
    text=once(text,'if(!strcmp(argv[1],"probe")){puts("CDH_FIXED_BROKER_READY");return 0;}', 'if(!strcmp(argv[1],"status"))return admission();\n if(!strcmp(argv[1],"probe")){int rc=admission();if(rc)return rc;puts("CDH_FIXED_BROKER_READY");return 0;}')
    return text
