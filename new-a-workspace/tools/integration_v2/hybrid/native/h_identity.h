/* SPDX-License-Identifier: GPL-2.0 */
#ifndef NEW_A_H_IDENTITY_H
#define NEW_A_H_IDENTITY_H
#include <sys/stat.h>
#include <unistd.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
struct h_process_pin { pid_t pid; unsigned long long starttime; dev_t device; ino_t inode; };
static unsigned long long h_starttime(pid_t pid)
{
 char path[64],text[8192];snprintf(path,sizeof(path),"/proc/%d/stat",pid);
 FILE *f=fopen(path,"re");if(!f)return 0;
 if(!fgets(text,sizeof(text),f)){fclose(f);return 0;}fclose(f);
 char *p=strrchr(text,')');if(!p)return 0;p+=2;
 for(int i=0;i<19;i++){p=strchr(p,' ');if(!p)return 0;p++;}
 return strtoull(p,NULL,10);
}
static int h_pin(struct h_process_pin *pin,pid_t pid,const struct stat *expected)
{
 char path[64];struct stat st;snprintf(path,sizeof(path),"/proc/%d/exe",pid);
 unsigned long long tick=h_starttime(pid);
 if(!tick || stat(path,&st) || st.st_dev!=expected->st_dev || st.st_ino!=expected->st_ino)return -1;
 *pin=(struct h_process_pin){pid,tick,st.st_dev,st.st_ino};return 0;
}
static int h_pin_current(const struct h_process_pin *pin)
{
 struct stat st={.st_dev=pin->device,.st_ino=pin->inode};struct h_process_pin now;
 return !h_pin(&now,pin->pid,&st) && now.starttime==pin->starttime;
}
#endif
