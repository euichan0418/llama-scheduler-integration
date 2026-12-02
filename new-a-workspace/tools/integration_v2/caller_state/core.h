/* SPDX-License-Identifier: GPL-2.0 */
#ifndef CALLER_STATE_CORE_H
#define CALLER_STATE_CORE_H
#ifndef __VMLINUX_H__
#include <linux/types.h>
#endif
#ifdef CPS_BPF
#define CI static __always_inline
#else
#define CI static inline
#endif
#define CPS_ABI 1
#define CPS_RECORDS 6
enum cps_kind { CS_UNKNOWN, CS_RUN, CS_WAKE, CS_PREEMPT, CS_REQUEUE, CS_SLEEP, CS_KINDS };
enum cps_event { CE_BEGIN=1,CE_END,CE_STOP,CE_MARKER,CE_ENTER,CE_RETURN,CE_IN,CE_OUT,CE_WAKE,CE_ABORT,CE_READY };
enum cps_error { CQ_OK,CQ_BUSY,CQ_ABI,CQ_IDENTITY,CQ_GENERATION,CQ_PHASE,CQ_ORDER,CQ_NESTED,CQ_TIME,CQ_CAPACITY,CQ_RETURN,CQ_INCOMPLETE,CQ_CHANNEL,CQ_MAP,CQ_WAKE_RUNNING };
struct cps_actor { __u64 tgid,tid,process_cookie,task_cookie,context; };
struct cps_call {
 __u64 generation,ordinal,measured,begin,end,ns[CS_KINDS];
 __u64 ins,outs,wakes,duplicate_wakes,left_clipped,right_clipped,initial_unknown;
};
struct cps_fault { __u64 committed,event,now,generation,kind,since,depth,tid,cookie,left,right,state_valid; };
struct cps_state {
 __u64 abi,lock,first_error,last_error,errors;
 __u64 target,process_cookie,caller,caller_cookie,context,generation,active,stopped;
 __u64 phase,fresh,decode_seen,depth,call_phase,call_generation;
 __u64 since,kind,call_count,prefill_enters,prefill_returns,decode_enters,decode_returns;
 __u64 request_prefill,request_decode,measured;
 __u64 request_begin,request_end,last_event_ns;
 struct cps_fault fault;
 struct cps_call calls[CPS_RECORDS];
};
CI int cps_fail(struct cps_state*s,__u64 error,__u64 event,__u64 now,struct cps_actor a,__u64 l,__u64 r){
 __sync_lock_test_and_set(&s->last_error,error);__sync_fetch_and_add(&s->errors,1);
 if(__sync_val_compare_and_swap(&s->first_error,0,error)==0){
  s->fault=(struct cps_fault){.event=event,.now=now,.generation=error==CQ_BUSY?0:s->generation,.kind=error==CQ_BUSY?0:s->kind,.since=error==CQ_BUSY?0:s->since,.depth=error==CQ_BUSY?0:s->depth,.tid=a.tid,.cookie=a.task_cookie,.left=l,.right=r,.state_valid=error!=CQ_BUSY};
  __sync_lock_test_and_set(&s->fault.committed,1);
 }return -(int)error;
}
CI int cps_lock(struct cps_state*s,__u64 event,__u64 now,struct cps_actor a){
 if(__sync_val_compare_and_swap(&s->lock,0,1))return cps_fail(s,CQ_BUSY,event,now,a,1,0);
 if(s->abi!=CPS_ABI){cps_fail(s,CQ_ABI,event,now,a,s->abi,CPS_ABI);__sync_lock_test_and_set(&s->lock,0);return -CQ_ABI;}
 return 0;
}
CI void cps_unlock(struct cps_state*s){__sync_lock_test_and_set(&s->lock,0);}
CI int cps_actor_ok(struct cps_state*s,struct cps_actor a){
 return a.tgid==s->target && a.tid==s->caller && a.process_cookie && a.task_cookie &&
  (!s->process_cookie||s->process_cookie==a.process_cookie)&&(!s->caller_cookie||s->caller_cookie==a.task_cookie);
}
CI struct cps_call*cps_slot(struct cps_state*s,__u64 index){
 switch(index){case 0:return &s->calls[0];case 1:return &s->calls[1];case 2:return &s->calls[2];
 case 3:return &s->calls[3];case 4:return &s->calls[4];case 5:return &s->calls[5];default:return 0;}
}
CI struct cps_call*cps_current(struct cps_state*s){return cps_slot(s,s->call_count-1);}
CI int cps_close_interval(struct cps_state*s,__u64 now,__u64 event,struct cps_actor a){
 struct cps_call*c=cps_current(s);
 if(!c||s->kind>=CS_KINDS)return cps_fail(s,CQ_ORDER,event,now,a,s->kind,CS_KINDS);
 if(now<s->since)return cps_fail(s,CQ_TIME,event,now,a,now,s->since);
 /* switch on constant slots: no variable array offset range assumption. */
 __u64 part=now-s->since;
 switch(s->kind){case CS_UNKNOWN:c->ns[0]+=part;if(s->since==c->begin)c->initial_unknown=1;break;case CS_RUN:c->ns[1]+=part;break;
 case CS_WAKE:c->ns[2]+=part;break;case CS_PREEMPT:c->ns[3]+=part;break;
 case CS_REQUEUE:c->ns[4]+=part;break;case CS_SLEEP:c->ns[5]+=part;break;default:return -CQ_ORDER;}
 s->since=now;return 0;
}
CI int cps_command(struct cps_state*s,__u64 op,__u64 gen,__u64 measured,__u64 now){
 struct cps_actor a={};int r=0;
 if(cps_lock(s,op,now,a))return -CQ_BUSY;
 if(op==CE_ABORT){r=cps_fail(s,CQ_CHANNEL,op,now,a,0,0);goto out;}
 if(s->first_error){r=-(int)s->first_error;goto out;}
 if(op==CE_READY){if(s->active||s->generation)r=cps_fail(s,CQ_ORDER,op,now,a,1,0);else s->since=now;}
 else if(op==CE_BEGIN){
  if(s->active||s->depth||s->stopped||gen!=s->generation+1||gen>3||measured!=(gen==3))r=cps_fail(s,CQ_GENERATION,op,now,a,gen,s->generation+1);
  else if(now<s->last_event_ns)r=cps_fail(s,CQ_TIME,op,now,a,now,s->last_event_ns);
  else {s->generation=gen;s->measured=measured;s->active=1;s->phase=s->fresh=s->decode_seen=0;s->request_prefill=s->request_decode=0;s->kind=CS_UNKNOWN;s->since=0;s->request_begin=s->last_event_ns=now;s->request_end=0;}
 }else if(op==CE_END){
  if(!s->active||gen!=s->generation||s->depth||s->request_prefill!=2||s->request_decode!=127||!s->decode_seen)r=cps_fail(s,CQ_INCOMPLETE,op,now,a,s->request_prefill,s->request_decode);
  else if(now<s->last_event_ns)r=cps_fail(s,CQ_TIME,op,now,a,now,s->last_event_ns);
  else {s->active=0;s->request_end=s->last_event_ns=now;}
 }else if(op==CE_STOP){
  if(s->active||s->depth||s->stopped||gen!=3||gen!=s->generation||s->call_count!=6)r=cps_fail(s,CQ_INCOMPLETE,op,now,a,gen,s->call_count);
  else s->stopped=1;
 }else r=cps_fail(s,CQ_ORDER,op,now,a,op,0);
out:cps_unlock(s);return r;
}
CI int cps_probe(struct cps_state*s,__u64 event,__u64 value,__u64 now,struct cps_actor a){
 int r=0;if(!s->active||s->stopped)return 0;
 if(cps_lock(s,event,now,a))return -CQ_BUSY;
 if(s->first_error){r=-(int)s->first_error;goto out;}
 if(now<s->last_event_ns||now<s->request_begin){r=cps_fail(s,CQ_TIME,event,now,a,now,s->last_event_ns);goto out;}s->last_event_ns=now;
 if(!cps_actor_ok(s,a)){r=cps_fail(s,CQ_IDENTITY,event,now,a,a.tid,s->caller);goto out;}
 if(!s->process_cookie){s->process_cookie=a.process_cookie;s->caller_cookie=a.task_cookie;}
 if(event==CE_MARKER){
  if(s->depth||value<1||value>2||(s->fresh&&value==s->phase)||(value==1&&s->decode_seen)){r=cps_fail(s,CQ_PHASE,event,now,a,value,s->phase);goto out;}
  if(value==2&&!s->request_prefill){r=cps_fail(s,CQ_ORDER,event,now,a,value,1);goto out;}
  s->phase=value;s->fresh=1;if(value==2)s->decode_seen=1;
 }else if(event==CE_ENTER){
  if(s->depth){r=cps_fail(s,CQ_NESTED,event,now,a,s->depth,0);goto out;}
  if(!s->fresh||!a.context||(s->context&&s->context!=a.context)){r=cps_fail(s,CQ_ORDER,event,now,a,a.context,s->context);goto out;}
  s->context=a.context;s->depth=1;s->call_phase=s->phase;s->call_generation=s->generation;
  if(s->phase==1){
   if(s->decode_seen||s->call_count>=CPS_RECORDS||s->request_prefill>=2){r=cps_fail(s,CQ_CAPACITY,event,now,a,s->call_count,CPS_RECORDS);goto out;}
   struct cps_call*c=cps_slot(s,s->call_count);if(!c){r=cps_fail(s,CQ_CAPACITY,event,now,a,s->call_count,CPS_RECORDS);goto out;}
   *c=(struct cps_call){.generation=s->generation,.ordinal=s->request_prefill+1,.measured=s->measured,.begin=now,.left_clipped=1};
   s->call_count++;s->prefill_enters++;s->kind=CS_RUN;s->since=now;
   /* Entry uprobe executes in the caller: RUN is observed here, not inferred from a phase marker. */
  }else if(s->phase==2)s->decode_enters++;
  else r=cps_fail(s,CQ_PHASE,event,now,a,s->phase,0);
 }else if(event==CE_RETURN){
  if(!s->depth||s->call_generation!=s->generation||value){r=cps_fail(s,CQ_RETURN,event,now,a,value,s->depth);goto out;}
  if(s->call_phase==1){
   if(s->kind!=CS_RUN){r=cps_fail(s,CQ_ORDER,event,now,a,s->kind,CS_RUN);goto out;}
   if((r=cps_close_interval(s,now,event,a)))goto out;
   struct cps_call*c=cps_current(s);if(!c){r=-CQ_ORDER;goto out;}c->end=now;c->right_clipped=1;s->prefill_returns++;s->request_prefill++;
  }else {s->decode_returns++;s->request_decode++;}
  s->depth=0;s->call_phase=0;s->kind=CS_UNKNOWN;
 }else r=cps_fail(s,CQ_ORDER,event,now,a,event,0);
out:cps_unlock(s);return r;
}
CI int cps_schedule(struct cps_state*s,__u64 event,__u64 value,__u64 now,struct cps_actor a){
 int r=0;if(!s->active||s->stopped||!s->depth||s->call_phase!=1)return 0;
 if(cps_lock(s,event,now,a))return -CQ_BUSY;
 if(s->first_error){r=-(int)s->first_error;goto out;}
 if(now<s->last_event_ns||now<s->request_begin){r=cps_fail(s,CQ_TIME,event,now,a,now,s->last_event_ns);goto out;}s->last_event_ns=now;
 if(!cps_actor_ok(s,a)){r=cps_fail(s,CQ_IDENTITY,event,now,a,a.task_cookie,s->caller_cookie);goto out;}
 struct cps_call*c=cps_current(s);if(!c){r=cps_fail(s,CQ_ORDER,event,now,a,0,1);goto out;}
 if(event==CE_WAKE&&s->kind==CS_RUN){
  /* A wake trace can race a remote IN or be an on-CPU wake. This minimal
     observer cannot disambiguate those histories: never invent a wait. */
  r=cps_fail(s,CQ_WAKE_RUNNING,event,now,a,s->kind,CS_WAKE);goto out;
 }
 if(event==CE_WAKE && s->kind!=CS_SLEEP && s->kind!=CS_UNKNOWN){
  /* Duplicate wake while already waiting: preserve the original wait anchor. */
  if(now<s->since){r=cps_fail(s,CQ_TIME,event,now,a,now,s->since);goto out;}c->wakes++;c->duplicate_wakes++;goto out;
 }
 if(event==CE_OUT&&s->kind!=CS_RUN){r=cps_fail(s,CQ_ORDER,event,now,a,s->kind,CS_RUN);goto out;}
 if(event==CE_IN&&(s->kind==CS_RUN||s->kind==CS_SLEEP)){r=cps_fail(s,CQ_ORDER,event,now,a,s->kind,CS_WAKE);goto out;}
 if((r=cps_close_interval(s,now,event,a)))goto out;
 if(event==CE_OUT){c->outs++;s->kind=value==1?CS_PREEMPT:value==2?CS_REQUEUE:CS_SLEEP;}
 else if(event==CE_IN){c->ins++;s->kind=CS_RUN;}
 else if(event==CE_WAKE){c->wakes++;s->kind=CS_WAKE;}
 else r=cps_fail(s,CQ_ORDER,event,now,a,event,0);
out:cps_unlock(s);return r;
}
#endif
