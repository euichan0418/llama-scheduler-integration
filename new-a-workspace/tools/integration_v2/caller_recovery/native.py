"""Generate a bounded continuation broker from the *pinned* production broker.

Only admission/diagnostics and asset locations differ. All guards, Loader argv,
watch loop, deadlines and stop/identity handling remain the reviewed production C.
"""
import re


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError('Pinned broker splice no longer unique: '+old[:80])
    return text.replace(old, new)


def generate(source, old_root, sequence):
    if not sequence or len(sequence) > 7 or any(p not in 'CH' for p in sequence):
        raise RuntimeError('Continuation admits at most seven fixed C/H loads')
    text = replace_once(source, 'static volatile sig_atomic_t halted;', '''
static int cgr_error(const char *reason,const char *function,int line,int saved_errno){
 fprintf(stderr,"CGR_BROKER_ERROR: {\\"reason\\":\\"%s\\",\\"function\\":\\"%s\\",\\"line\\":%d,\\"errno_snapshot\\":%d,\\"exit_code\\":70}\\n",reason,function,line,saved_errno);fflush(stderr);return 70;
}
#define CGR_FAIL(reason) cgr_error(reason,__func__,__LINE__,errno)
static int cgr_quota(int fd){
 char b[32]={0};struct stat st;
 if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_uid||st.st_mode&0022)return -1;
 ssize_t n=read(fd,b,sizeof b-1);
 if(n!=2||b[0]<'0'||b[0]>'7'||b[1]!='\\n')return -1;
 return b[0]-'0';
}
static int cgr_status(void){
 int lock=open(CDH_ROOT "/run/active.lock",O_RDWR|O_NOFOLLOW|O_CLOEXEC);
 if(lock<0||flock(lock,LOCK_EX|LOCK_NB))return CGR_FAIL("ACTIVE_OR_MISSING_LEASE");
 int fd=open(CDH_ROOT "/run/quota",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
 int used=fd<0?-1:cgr_quota(fd);if(fd>=0)close(fd);
 if(used<0){close(lock);return CGR_FAIL("INVALID_QUOTA");}
 printf("CGR_ADMISSION: {\\"used\\":%d,\\"limit\\":%d,\\"next_policy\\":\\"%c\\"}\\n",used,CGR_LIMIT,used<CGR_LIMIT?CGR_SEQUENCE[used]:'-');fflush(stdout);close(lock);return 0;
}
static volatile sig_atomic_t halted;''')
    # Add diagnostics to every existing silent software-error return. The native
    # return code and failure position are unchanged; verifier stderr is unfiltered.
    head, tail = text.split('static volatile sig_atomic_t halted;', 1)
    tail = tail.replace('return 70;', 'return CGR_FAIL("NATIVE_PRECONDITION");')
    text = head+'static volatile sig_atomic_t halted;'+tail
    text = replace_once(text, '!strcmp(a[0],"probe")', '!strcmp(a[0],"probe")||!strcmp(a[0],"status")')
    text = replace_once(text, 'strchr("CDH",a[0][0])', 'strchr("CH",a[0][0])')
    old = 'int quota=open(CDH_ROOT "/run/quota",O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);if(quota<0)return CGR_FAIL("NATIVE_PRECONDITION");char q[32]={0};if(read(quota,q,sizeof q-1)<0)return CGR_FAIL("NATIVE_PRECONDITION");int attempts=*q?atoi(q):0;if(attempts>=42)return CGR_FAIL("NATIVE_PRECONDITION");'
    new = '''int quota=open(CDH_ROOT "/run/quota",O_RDWR|O_NOFOLLOW|O_CLOEXEC);if(quota<0)return CGR_FAIL("QUOTA_OPEN_FAILED");int attempts=cgr_quota(quota);if(attempts<0)return CGR_FAIL("INVALID_QUOTA");if(attempts>=CGR_LIMIT)return CGR_FAIL("QUOTA_EXHAUSTED_BEFORE_GUARD_OR_FORK");if(policy!=CGR_SEQUENCE[attempts])return CGR_FAIL("FIXED_POLICY_ORDER_MISMATCH");'''
    text = replace_once(text, old, 'int parent_lock=open(\"'+old_root+'/run/active.lock\",O_RDWR|O_NOFOLLOW|O_CLOEXEC);if(parent_lock<0||flock(parent_lock,LOCK_EX|LOCK_NB))return CGR_FAIL(\"PARENT_BROKER_ACTIVE\");'+new)
    text = replace_once(text, 'CDH_ROOT "/topology.bin"', '"'+old_root+'/topology.bin"')
    text = replace_once(text, 'if(!strcmp(argv[1],"probe"))', 'if(!strcmp(argv[1],"status"))return cgr_status();\n if(!strcmp(argv[1],"probe"))')
    # Probe itself now verifies finite admission: authentication success alone
    # must never claim load capacity exists.
    text = replace_once(text, 'puts("CDH_FIXED_BROKER_READY");return 0;', 'int rc=cgr_status();if(rc)return rc;puts("CGR_FIXED_BROKER_READY");return 0;')
    return text
