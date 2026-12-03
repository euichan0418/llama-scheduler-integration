/* SPDX-License-Identifier: GPL-2.0 */
/* Read-only compiled contract and failure-only diagnostics, no policy changes. */
#ifndef RESEARCH_INITIAL_USED
#define RESEARCH_INITIAL_USED 0
#endif
#define RESEARCH_STR1(x) #x
#define RESEARCH_STR(x) RESEARCH_STR1(x)
__attribute__((used,section(".research_bind")))static const char research_binding[]=
 "schema=1\nroot=" CDH_ROOT "\nrule=" CDH_RULE "\nlimit=" RESEARCH_STR(RESEARCH_LIMIT)
 "\ninitial=" RESEARCH_STR(RESEARCH_INITIAL_USED) "\nuid=" RESEARCH_STR(CDH_UID)
 "\nkernel=" CDH_KERNEL "\nboot=" CDH_BOOT_ID "\nh_loader=" CDH_H_LOADER
 "\nf_loader=" RESEARCH_F_LOADER "\nr_loader=" RESEARCH_R_LOADER
 "\nserver=" H_SERVER_ELF "\nmarker=" H_MARKER_ELF "\n";
static void research_json(const char *s){
 fputc('"',stderr);for(const unsigned char*p=(const unsigned char*)s;*p;p++){
  if(*p=='"'||*p=='\\')fprintf(stderr,"\\%c",*p);else if(*p<32)fprintf(stderr,"\\u%04x",*p);else fputc(*p,stderr);
 }fputc('"',stderr);
}
static int research_mismatch(const char *name,const char *path,const char *expected,const char *observed){
 int error=errno;fputs("RESEARCH_BROKER_ERROR: {\"reason\":",stderr);research_json(name);
 fputs(",\"path\":",stderr);research_json(path);fputs(",\"expected\":",stderr);research_json(expected);
 fputs(",\"observed\":",stderr);research_json(observed);fprintf(stderr,",\"errno\":%d,\"exit_code\":70}\n",error);fflush(stderr);return 70;
}
static int research_number(const char *name,long long expected,long long observed){
 char a[32],b[32];snprintf(a,sizeof a,"%lld",expected);snprintf(b,sizeof b,"%lld",observed);return research_mismatch(name,"",a,b);
}
static int research_digest(const char *path,const char *expected,const char *reason){
 if(!h_digest_matches(path,expected))return 0;
 /* Failure diagnostics only. This second read never converts failure to PASS. */
 int saved=errno;char actual[65]="UNREADABLE_OR_CHANGED";unsigned char data[65536],value[32];sha256_t ctx;
 int fd=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);ssize_t n=-1;struct stat a,b;
 if(fd>=0){if(!fstat(fd,&a)&&S_ISREG(a.st_mode)){
  sha256_init(&ctx);while((n=read(fd,data,sizeof data))>0)sha256_update(&ctx,data,(size_t)n);
  if(n==0&&!fstat(fd,&b)&&a.st_dev==b.st_dev&&a.st_ino==b.st_ino&&a.st_size==b.st_size&&a.st_mtim.tv_sec==b.st_mtim.tv_sec&&a.st_mtim.tv_nsec==b.st_mtim.tv_nsec){sha256_final(&ctx,value);for(int i=0;i<32;i++)snprintf(actual+2*i,3,"%02x",value[i]);}
 }close(fd);}errno=saved;return research_mismatch(reason,path,expected,actual);
}
static int research_path(const char *path,const char *reason){
 if(!h_root_chain(path))return 0;struct stat st;char observed[96]="UNAVAILABLE";int saved=errno;
 if(!lstat(path,&st))snprintf(observed,sizeof observed,"uid=%u mode=%o size=%llu",st.st_uid,st.st_mode,(unsigned long long)st.st_size);
 errno=saved;return research_mismatch(reason,path,"root-owned protected regular path",observed);
}
static int research_final_seal(void){
 char a[66]={0},b[66]={0};FILE*f=fopen(CDH_ROOT "/FINAL_INPUTS.sha256","re");
 if(!f)return research_mismatch("FINAL_SEAL_OPEN",CDH_ROOT "/FINAL_INPUTS.sha256","two SHA256 lines","unreadable");
 int ok=fgets(a,sizeof a,f)&&fgets(b,sizeof b,f)&&fgetc(f)==EOF;fclose(f);
 if(!ok||strlen(a)!=65||strlen(b)!=65)return research_mismatch("FINAL_SEAL_FORMAT",CDH_ROOT "/FINAL_INPUTS.sha256","65+65 bytes; two newline-terminated SHA256 lines","invalid");
 a[64]=b[64]=0;
 int rc=research_path(CDH_ROOT "/FINAL_INPUTS.sha256","FINAL_SEAL_PROTECTION");if(rc)return rc;
 rc=research_path(CDH_RULE,"FINAL_RULE_PROTECTION");if(rc)return rc;
 rc=research_digest(CDH_ROOT "/broker",a,"FINAL_BROKER_DIGEST");if(rc)return rc;
 return research_digest(CDH_RULE,b,"FINAL_RULE_DIGEST");
}
static int research_assets(void){
 struct utsname u;char boot[80]={0};FILE*f=fopen("/proc/sys/kernel/random/boot_id","re");
 if(!f)return research_mismatch("BOOT_ID_OPEN","/proc/sys/kernel/random/boot_id",CDH_BOOT_ID,"unreadable");
 int ok=fgets(boot,sizeof boot,f)!=NULL;fclose(f);boot[strcspn(boot,"\n")]=0;
 if(!ok)return research_mismatch("BOOT_ID_READ","/proc/sys/kernel/random/boot_id",CDH_BOOT_ID,"empty");
 if(uname(&u))return research_mismatch("UNAME","",CDH_KERNEL,"unavailable");
 if(strcmp(u.release,CDH_KERNEL))return research_mismatch("KERNEL_RELEASE","",CDH_KERNEL,u.release);
 if(strcmp(boot,CDH_BOOT_ID))return research_mismatch("BOOT_ID","",CDH_BOOT_ID,boot);
 if(h_engine_guard(H_SERVER_ELF,H_MARKER_ELF)){
  for(size_t i=0;i<sizeof(h_engine_assets)/sizeof(h_engine_assets[0]);i++){
   int rc=research_path(h_engine_assets[i].path,"BORROWED_ASSET_PROTECTION");if(rc)return rc;
   rc=research_digest(h_engine_assets[i].path,h_engine_assets[i].sha256,"BORROWED_ASSET_DIGEST");if(rc)return rc;
  }
  return research_mismatch("ENGINE_GUARD","","stable verified engine identity","failed; no later re-read can clear failure");
 }
 return research_final_seal();
}
static int research_precondition(void){
 if(getuid()!=0)return research_number("REAL_UID",0,getuid());if(geteuid()!=0)return research_number("EFFECTIVE_UID",0,geteuid());
 const char*u=getenv("SUDO_UID");unsigned long long uid;
 if(!u)return research_mismatch("SUDO_UID","","decimal approved UID","missing");
 if(!decimal(u,&uid))return research_mismatch("SUDO_UID","","decimal approved UID","invalid decimal");
 if(uid!=CDH_UID)return research_number("SUDO_UID",CDH_UID,(long long)uid);
 int policy=sched_getscheduler(0);if(policy!=SCHED_OTHER)return research_number("BROKER_SCHEDULING_POLICY",SCHED_OTHER,policy);
 int rc=research_assets();if(rc)return rc;
 if(!statistics_off())return research_mismatch("RUNTIME_STATISTICS","/proc/sys/kernel/bpf_stats_enabled","0 newline","not disabled or unreadable");
 return 0;
}
