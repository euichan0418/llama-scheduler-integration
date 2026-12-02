/* SPDX-License-Identifier: GPL-2.0 */
#ifndef NEW_A_H_CHANNEL_H
#define NEW_A_H_CHANNEL_H
#include "h_state.h"
#include <inttypes.h>
#include <sys/socket.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <stdlib.h>
#define H_STATE_FIELDS(X) \
 X(abi) X(gate) X(first_error) X(last_error) X(error_count) \
 X(target_tgid) X(process_cookie) X(owner_tid) X(owner_cookie) X(context) \
 X(generation) X(armed) X(stopped) X(phase) X(phase_fresh) X(decode_seen) \
 X(call_depth) X(call_armed) X(call_phase) X(call_tid) X(call_cookie) X(call_context) \
 X(arms) X(disarms) X(stops) X(prefill_enters) X(prefill_returns) \
 X(decode_enters) X(decode_returns) X(inactive_enters) X(inactive_returns) \
 X(request_prefill_enters) X(request_prefill_returns) X(request_decode_enters) X(request_decode_returns) \
 X(fault_event) X(fault_generation) X(fault_tid) X(fault_cookie) X(fault_context) \
 X(registered_starttime_ticks) X(registered_exe_device) X(registered_exe_inode)
static void h_json(FILE *out,const struct h_state *s)
{
 int comma=0; fputc('{',out);
#define H_PRINT(n) fprintf(out,"%s\"" #n "\":%llu",comma++?",":"",(unsigned long long)s->n);
 H_STATE_FIELDS(H_PRINT)
#undef H_PRINT
 fputc('}',out);
}
static int h_command(struct h_state *s,const char *message,size_t n,char action[16],__u64 *generation)
{
 char text[128],extra; unsigned long long gen; struct h_actor a={0};
 if(!n || n>=sizeof(text) || memchr(message,0,n)) return h_fail(s,H_PROTOCOL,H_IO_EVENT,a,0);
 memcpy(text,message,n);text[n]=0;
 if(sscanf(text,"H1 %15s %llu %c",action,&gen,&extra)!=2 || !gen || gen>H_MAX_GENERATION)
  return h_fail(s,H_PROTOCOL,H_IO_EVENT,a,0);
 *generation=gen;
 /* Reject signs, whitespace suffixes and alternate integer representations. */
 char exact[128]; int k=snprintf(exact,sizeof(exact),"H1 %s %llu",action,gen);
 if(k<0 || (size_t)k!=n || memcmp(exact,message,n)) return h_fail(s,H_PROTOCOL,H_IO_EVENT,a,0);
 if(!strcmp(action,"ARM")) return h_arm(s,gen);
 if(!strcmp(action,"DISARM")) return h_disarm(s,gen);
 if(!strcmp(action,"STOP")) return h_stop(s,gen);
 if(!strcmp(action,"STATUS") && gen==s->generation && !s->armed && !s->call_depth) return s->first_error?-(int)s->first_error:0;
 return h_fail(s,H_PROTOCOL,H_IO_EVENT,a,0);
}
static int h_ack(int fd,const char *action,__u64 gen,int status,const struct h_state *s)
{
 char *data=NULL;size_t n=0;FILE *f=open_memstream(&data,&n);
 if(!f) return -ENOMEM;
 fprintf(f,"{\"protocol\":1,\"action\":\"%s\",\"generation\":%llu,\"status\":%d,\"state\":",action,(unsigned long long)gen,status);
 h_json(f,s);fputs("}",f);
 if(fclose(f)){free(data);return -EIO;}
 ssize_t sent=send(fd,data,n,MSG_NOSIGNAL|MSG_DONTWAIT);free(data);
 return sent==(ssize_t)n?0:-(errno?errno:EIO);
}
static int h_service(int fd,struct h_state *s)
{
 char message[128],action[16]="INVALID";__u64 gen=0;struct h_actor a={0};
 ssize_t n=recv(fd,message,sizeof(message),MSG_TRUNC|MSG_DONTWAIT);
 if(n<=0) {
  if(!n && s->stopped) return 1;
  return h_fail(s,H_CHANNEL,H_IO_EVENT,a,0);
 }
 int status=h_command(s,message,(size_t)n,action,&gen);
 if(status==-H_PROTOCOL)strcpy(action,"INVALID");
 if(h_ack(fd,action,gen,status,s)) return h_fail(s,H_CHANNEL,H_IO_EVENT,a,0);
 return status;
}
#endif
