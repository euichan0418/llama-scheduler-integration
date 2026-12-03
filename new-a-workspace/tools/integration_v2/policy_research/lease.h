/* SPDX-License-Identifier: GPL-2.0 */
/* Admission is exclusive. An owned active visit is validated by proc/fdinfo,
 * never by opening/acquiring its flock a second time. Production UID is zero. */
#ifndef RESEARCH_ROOT_UID
#define RESEARCH_ROOT_UID 0
#endif
#include <sys/sysmacros.h>
static char research_dir[PATH_MAX];
static int research_terminal=70;
static int private_file(const char *path, struct stat *out){
 return lstat(path,out)||!S_ISREG(out->st_mode)||out->st_uid!=RESEARCH_ROOT_UID||(out->st_mode&0022);
}
static int research_layout(void){
 struct stat st;
 if(lstat(CDH_ROOT "/run",&st)||!S_ISDIR(st.st_mode)||st.st_uid!=RESEARCH_ROOT_UID||(st.st_mode&0077))return -1;
 return private_file(CDH_ROOT "/run/active.lock",&st)||private_file(CDH_ROOT "/run/quota",&st);
}
static int research_owner(pid_t pid,unsigned long long ticks){
 char path[80];struct stat st;snprintf(path,sizeof path,"/proc/%d",pid);
 return pid>1&&ticks&&ug_ticks(pid)==ticks&&!stat(path,&st)&&st.st_uid==CDH_UID&&sched_getscheduler(pid)==SCHED_OTHER;
}
static int research_text(const char *path,char *data,size_t size){
 struct stat st;if(private_file(path,&st)||st.st_size<=0||(unsigned long long)st.st_size>=size)return -1;
 int fd=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);if(fd<0)return -1;
 struct stat held;if(fstat(fd,&held)||held.st_dev!=st.st_dev||held.st_ino!=st.st_ino){close(fd);return -1;}
 ssize_t n=read(fd,data,size-1);close(fd);if(n!=st.st_size)return -1;data[n]=0;return 0;
}
static int research_write(const char *name,const char *text){
 char path[PATH_MAX];int n=snprintf(path,sizeof path,"%s/%s",research_dir,name);if(n<0||(size_t)n>=sizeof path)return -1;
 int fd=open(path,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);if(fd<0)return -1;
 size_t len=strlen(text);int bad=write(fd,text,len)!=(ssize_t)len||fsync(fd);close(fd);return bad;
}
static int research_end_record(void){
 if(!research_dir[0])return 0;
 char text[64];snprintf(text,sizeof text,"exit=%d\n",research_terminal);
 if(research_write("ended",text)){fprintf(stderr,"RESEARCH_LEASE_END_RECORD_FAILED errno=%d\n",errno);return -1;}return 0;
}
static void research_ended(void){(void)research_end_record();}
static int research_reserve(const char *token,char policy,pid_t owner,unsigned long long ticks,int lock,int reservation,const char *dir){
 char text[256];if(strlen(dir)>=sizeof research_dir)return -1;strcpy(research_dir,dir);
 snprintf(text,sizeof text,"1 %c %s %d %llu %d %llu %d %d\n",policy,token,owner,ticks,getpid(),ug_ticks(getpid()),lock,reservation);
 if(research_write("lease",text))return -1;
 return atexit(research_ended);
}
static int research_running(void){return research_write("running","RUNNING\n");}
static int research_finish(int rc){
 research_terminal=rc;if(research_end_record())rc=rc?:70;research_dir[0]=0;return rc;
}
static int research_holds_lock(pid_t broker,int lockfd){
 char path[128],line[1024];struct stat target,fd;
 if(private_file(CDH_ROOT "/run/active.lock",&target))return 0;
 snprintf(path,sizeof path,"/proc/%d/fd/%d",broker,lockfd);
 if(stat(path,&fd)||fd.st_dev!=target.st_dev||fd.st_ino!=target.st_ino)return 0;
 snprintf(path,sizeof path,"/proc/%d/fdinfo/%d",broker,lockfd);FILE*f=fopen(path,"re");if(!f)return 0;
 int found=0;while(fgets(line,sizeof line,f)){
  unsigned long long serial,inode;unsigned int maj,min;int holder;
  if(sscanf(line,"lock: %llu: FLOCK ADVISORY WRITE %d %x:%x:%llu",&serial,&holder,&maj,&min,&inode)==5&&holder==broker&&maj==major(target.st_dev)&&min==minor(target.st_dev)&&inode==target.st_ino)found=1;
 }
 fclose(f);return found;
}
static int research_owned(char policy,const char*token,pid_t owner,unsigned long long ticks,int reservation){
 if(research_layout())return FAIL("PARTIAL_INSTALL");
 if(!research_owner(owner,ticks))return FAIL("VISIT_OWNER_INVALID");
 char dir[PATH_MAX],path[PATH_MAX+32],text[256],saved_token[33],saved_policy,extra;
 int abi,saved_owner,broker,lockfd,saved_reservation;unsigned long long saved_ticks,broker_ticks;
 if(snprintf(dir,sizeof dir,CDH_ROOT "/run/%s",token)>=(int)sizeof dir)return FAIL("VISIT_PATH");
 if(snprintf(path,sizeof path,"%s/lease",dir)>=(int)sizeof path||research_text(path,text,sizeof text))return FAIL("VISIT_LEASE_MISSING_OR_UNTRUSTED");
 if(sscanf(text,"%d %c %32s %d %llu %d %llu %d %d %c",&abi,&saved_policy,saved_token,&saved_owner,&saved_ticks,&broker,&broker_ticks,&lockfd,&saved_reservation,&extra)!=9||abi!=1||saved_policy!=policy||strcmp(token,saved_token)||saved_owner!=owner||saved_ticks!=ticks||saved_reservation!=reservation||broker<=1||lockfd<0||lockfd>4096)return FAIL("VISIT_IDENTITY_MISMATCH");
 snprintf(path,sizeof path,"%s/ended",dir);struct stat st;if(!lstat(path,&st)||errno!=ENOENT)return FAIL("VISIT_ALREADY_ENDED");
 snprintf(path,sizeof path,"%s/running",dir);if(research_text(path,text,sizeof text)||strcmp(text,"RUNNING\n"))return FAIL("VISIT_NOT_RUNNING");
 int pidfd=(int)syscall(SYS_pidfd_open,broker,0);if(pidfd<0)return FAIL("VISIT_BROKER_DEAD");
 snprintf(path,sizeof path,"/proc/%d/exe",broker);struct stat exe,wanted;
 int valid=ug_ticks(broker)==broker_ticks&&!stat(path,&exe)&&!stat(CDH_ROOT "/broker",&wanted)&&exe.st_dev==wanted.st_dev&&exe.st_ino==wanted.st_ino;
 snprintf(path,sizeof path,"/proc/%d",broker);valid=valid&&!stat(path,&st)&&st.st_uid==RESEARCH_ROOT_UID&&research_holds_lock(broker,lockfd);
 struct pollfd watch={pidfd,POLLIN,0};valid=valid&&poll(&watch,1,0)==0&&ug_ticks(broker)==broker_ticks&&research_owner(owner,ticks);close(pidfd);
 if(!valid)return FAIL("VISIT_BROKER_OR_LOCK_IDENTITY_MISMATCH");
 int fd=open(CDH_ROOT "/run/quota",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);int used=fd<0?-1:read_quota(fd);if(fd>=0)close(fd);
 if(used!=reservation)return FAIL("VISIT_RESERVATION_MISMATCH");
 if((policy=='C')!=disabled())return FAIL("VISIT_SCHEDULER_STATE_MISMATCH");
 printf("RESEARCH_OWNED_VISIT: {\"policy\":\"%c\",\"token\":\"%s\",\"owner_pid\":%d,\"owner_start\":%llu,\"broker_pid\":%d,\"broker_start\":%llu,\"reservation\":%d,\"used\":%d,\"state\":\"RUNNING\",\"lock_owner_verified\":true}\n",policy,token,owner,ticks,broker,broker_ticks,reservation,used);fflush(stdout);return 0;
}
