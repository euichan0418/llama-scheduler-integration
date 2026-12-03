/* Test-only OS authority and kernel-event seams. Lease/quota/flock/PID/fdinfo,
 * actual broker main/execute/status/visit/STOP and fork/exec are untouched. */
#include <stdarg.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static int test_kmsg=-1;
static int test_fstat(int fd,struct stat*s){int rc=fstat(fd,s);char path[80],name[4096];snprintf(path,sizeof path,"/proc/self/fd/%d",fd);ssize_t n=readlink(path,name,sizeof name-1);if(!rc&&n>0){name[n]=0;if(strstr(name,"/diagnostics.json"))s->st_uid=0;}return rc;}
static int test_open(const char*p,int flags,...){
 mode_t mode=0;if(flags&O_CREAT){va_list a;va_start(a,flags);mode=(mode_t)va_arg(a,int);va_end(a);}
 if(!strcmp(p,"/dev/kmsg")){int fds[2];if(pipe2(fds,O_NONBLOCK|O_CLOEXEC))return -1;test_kmsg=fds[0];return test_kmsg;}
 return flags&O_CREAT?open(p,flags,mode):open(p,flags);
}
static ssize_t test_read(int fd,void*b,size_t n){if(fd==test_kmsg){errno=EAGAIN;return -1;}return read(fd,b,n);}
static off_t test_lseek(int fd,off_t n,int whence){return fd==test_kmsg?0:lseek(fd,n,whence);}
static FILE*test_fopen(const char*p,const char*m){if(strcmp(p,"/sys/kernel/sched_ext/state"))return fopen(p,m);static char value[64];FILE*f=fopen(TEST_SCX_FILE,"r");if(!f)return NULL;if(!fgets(value,sizeof value-2,f)){fclose(f);return NULL;}fclose(f);value[strcspn(value,"\n")]=0;strcat(value,"\n");return fmemopen(value,strlen(value),"r");}
static uid_t test_root_uid(void){return 0;}
static int test_chown(int fd,uid_t uid,gid_t gid){(void)fd;return uid==CDH_UID&&gid==0?0:-1;}
#define fstat test_fstat
#define open test_open
#define read test_read
#define lseek test_lseek
#define fopen test_fopen
#define getuid test_root_uid
#define geteuid test_root_uid
#define fchown test_chown
