/* SPDX-License-Identifier: GPL-2.0 */
#ifndef NEW_A_H_STATE_H
#define NEW_A_H_STATE_H
#ifndef LLAMA_SCX_BPF
#include <linux/types.h>
#endif
#define H_ABI 1ULL
#define H_POISON (1ULL << 63)
#define H_MAX_GENERATION ((1ULL << 61) - 1)
#ifdef LLAMA_SCX_BPF
#define H_INLINE static __always_inline
#define H_LOAD(p) (*(volatile __u64 *)(p))
#else
#define H_INLINE static inline
#define H_LOAD(p) __atomic_load_n((p), __ATOMIC_ACQUIRE)
#endif
enum h_error {
 H_OK, H_LOCK_BUSY, H_REGISTER, H_ARM, H_DISARM, H_PHASE,
 H_ORDER, H_IDENTITY, H_CONTEXT, H_NESTED, H_RETURN,
 H_CALL_ERROR, H_OUTSTANDING, H_INCOMPLETE, H_CHANNEL, H_PROTOCOL,
 H_STOP, H_TARGET_EXIT
};
enum h_event_kind { H_REGISTER_EVENT=1, H_ARM_EVENT, H_MARKER_EVENT,
 H_ENTER_EVENT, H_RETURN_EVENT, H_DISARM_EVENT, H_STOP_EVENT, H_IO_EVENT };
struct h_actor { __u64 tgid, tid, task_cookie, process_cookie; };
struct h_state {
 __u64 abi, lock;
 __u64 gate_cacheline_pad[6];
 __u64 gate, first_error, last_error, error_count;
 __u64 target_tgid, process_cookie, owner_tid, owner_cookie, context;
 __u64 generation, armed, stopped, phase, phase_fresh, decode_seen;
 __u64 call_depth, call_armed, call_phase, call_tid, call_cookie, call_context;
 __u64 arms, disarms, stops, prefill_enters, prefill_returns;
 __u64 decode_enters, decode_returns, inactive_enters, inactive_returns;
 __u64 request_prefill_enters, request_prefill_returns;
 __u64 request_decode_enters, request_decode_returns;
 __u64 fault_event, fault_generation, fault_tid, fault_cookie, fault_context;
 __u64 registered_starttime_ticks, registered_exe_device, registered_exe_inode;
};
struct h_selection_counts {
 __u64 prefill_x_attempts, prefill_x_successes;
 __u64 decode_x_attempts, inactive_x_attempts;
};
H_INLINE void h_disable(struct h_state *s)
{
 __u64 old = H_LOAD(&s->gate);
 if (!(old & ~H_POISON)) return;
 /* A failed compare leaves a disabled or poisoned gate from another writer. */
 __sync_val_compare_and_swap(&s->gate, old, old & H_POISON);
}
H_INLINE int h_fail(struct h_state *s, __u64 error, __u64 event,
                    struct h_actor actor, __u64 context)
{
 __sync_fetch_and_or(&s->gate, H_POISON);
 __sync_fetch_and_add(&s->error_count, 1);
 __sync_lock_test_and_set(&s->last_error, error);
 if (__sync_val_compare_and_swap(&s->first_error, 0, error) == 0) {
  s->fault_event=event; s->fault_generation=s->generation;
  s->fault_tid=actor.tid; s->fault_cookie=actor.task_cookie;
  s->fault_context=context;
 }
 return -(int)error;
}
H_INLINE int h_lock(struct h_state *s, __u64 event, struct h_actor a, __u64 ctx)
{
 if (__sync_val_compare_and_swap(&s->lock, 0, 1))
  return h_fail(s,H_LOCK_BUSY,event,a,ctx);
 return 0;
}
H_INLINE void h_unlock(struct h_state *s) { __sync_lock_test_and_set(&s->lock,0); }
H_INLINE int h_actor_ok(struct h_state *s, struct h_actor a, int bind)
{
 if (!a.tgid || a.tgid!=s->target_tgid || !a.tid || !a.task_cookie || !a.process_cookie)
  return 0;
 if (s->process_cookie && s->process_cookie!=a.process_cookie) return 0;
 if (bind && !s->process_cookie) s->process_cookie=a.process_cookie;
 if (s->owner_tid && (s->owner_tid!=a.tid || s->owner_cookie!=a.task_cookie)) return 0;
 if (bind && !s->owner_tid) { s->owner_tid=a.tid; s->owner_cookie=a.task_cookie; }
 return 1;
}
H_INLINE int h_register(struct h_state *s, __u64 tgid)
{
 struct h_actor a={0}; int ret=0;
 if(h_lock(s,H_REGISTER_EVENT,a,0)) return -H_LOCK_BUSY;
 if(s->abi || !tgid || s->target_tgid) ret=h_fail(s,H_REGISTER,H_REGISTER_EVENT,a,0);
 else { s->abi=H_ABI; s->target_tgid=tgid; }
 h_unlock(s); return ret;
}
H_INLINE int h_arm(struct h_state *s, __u64 gen)
{
 struct h_actor a={0}; int ret=0;
 if(h_lock(s,H_ARM_EVENT,a,0)) return -H_LOCK_BUSY;
 if(s->first_error || s->abi!=H_ABI || !s->target_tgid || s->armed || s->stopped ||
    gen!=s->generation+1 || gen>H_MAX_GENERATION || !gen)
  ret=h_fail(s,H_ARM,H_ARM_EVENT,a,0);
 else if(s->call_depth) ret=h_fail(s,H_OUTSTANDING,H_ARM_EVENT,a,0);
 else {
  h_disable(s); s->generation=gen; s->armed=1; s->arms++;
  s->phase=0; s->phase_fresh=0; s->decode_seen=0;
  s->request_prefill_enters=0; s->request_prefill_returns=0;
  s->request_decode_enters=0; s->request_decode_returns=0;
 }
 h_unlock(s); return ret;
}
H_INLINE int h_marker(struct h_state *s, struct h_actor a, __u64 phase)
{
 int ret=0;
 if(h_lock(s,H_MARKER_EVENT,a,0)) return -H_LOCK_BUSY;
 if(!s->armed) { h_disable(s); goto out; }
 if(s->first_error) { ret=-(int)s->first_error; goto out; }
 if(!h_actor_ok(s,a,1)) ret=h_fail(s,H_IDENTITY,H_MARKER_EVENT,a,0);
 else if(s->call_depth || (phase!=1 && phase!=2) ||
         (s->phase_fresh && phase==s->phase) || (s->decode_seen && phase==1))
  ret=h_fail(s,H_PHASE,H_MARKER_EVENT,a,0);
 else if(phase==2 && !s->request_prefill_returns)
  ret=h_fail(s,H_ORDER,H_MARKER_EVENT,a,0);
 else {
  h_disable(s); s->phase=phase; s->phase_fresh=1;
  if(phase==2) s->decode_seen=1;
 }
out: h_unlock(s); return ret;
}
H_INLINE int h_enter(struct h_state *s, struct h_actor a, __u64 context)
{
 int ret=0;
 if(h_lock(s,H_ENTER_EVENT,a,context)) return -H_LOCK_BUSY;
 if(s->call_depth) { ret=h_fail(s,H_NESTED,H_ENTER_EVENT,a,context); goto out; }
 if(a.tgid!=s->target_tgid || !a.tid || !a.task_cookie || !a.process_cookie || !context) {
  ret=h_fail(s,H_IDENTITY,H_ENTER_EVENT,a,context); goto out;
 }
 s->call_depth=1; s->call_tid=a.tid; s->call_cookie=a.task_cookie;
 s->call_context=context; s->call_armed=s->armed; s->call_phase=s->phase;
 if(!s->armed) { s->inactive_enters++; goto out; }
 if(s->first_error) { ret=-(int)s->first_error; goto out; }
 if(!h_actor_ok(s,a,0)) ret=h_fail(s,H_IDENTITY,H_ENTER_EVENT,a,context);
 else if(!s->phase_fresh || (s->phase!=1 && s->phase!=2))
  ret=h_fail(s,H_ORDER,H_ENTER_EVENT,a,context);
 else if(s->context && s->context!=context) ret=h_fail(s,H_CONTEXT,H_ENTER_EVENT,a,context);
 else {
  s->context=context;
  if(s->phase==1 && !s->decode_seen) {
   __u64 expected=H_LOAD(&s->gate);
   s->prefill_enters++; s->request_prefill_enters++;
   if(!(expected&H_POISON))
    __sync_val_compare_and_swap(&s->gate,expected,(s->generation<<1)|1);
  } else if(s->phase==2 && s->decode_seen) {
   h_disable(s); s->decode_enters++; s->request_decode_enters++;
  } else ret=h_fail(s,H_ORDER,H_ENTER_EVENT,a,context);
 }
out: h_unlock(s); return ret;
}
H_INLINE int h_return(struct h_state *s, struct h_actor a, long result)
{
 int ret=0;
 if(h_lock(s,H_RETURN_EVENT,a,0)) return -H_LOCK_BUSY;
 h_disable(s);
 if(!s->call_depth || s->call_tid!=a.tid || s->call_cookie!=a.task_cookie ||
    a.tgid!=s->target_tgid || (s->process_cookie && s->process_cookie!=a.process_cookie))
  ret=h_fail(s,H_RETURN,H_RETURN_EVENT,a,0);
 else {
  if(s->call_armed) {
   if(s->call_phase==1) { s->prefill_returns++; s->request_prefill_returns++; }
   else if(s->call_phase==2) { s->decode_returns++; s->request_decode_returns++; }
   if(result) ret=h_fail(s,H_CALL_ERROR,H_RETURN_EVENT,a,s->call_context);
  } else s->inactive_returns++;
  s->call_depth=0; s->call_armed=0; s->call_phase=0;
 }
 h_unlock(s); return ret;
}
H_INLINE int h_disarm(struct h_state *s, __u64 gen)
{
 struct h_actor a={0}; int ret=0;
 if(h_lock(s,H_DISARM_EVENT,a,0)) return -H_LOCK_BUSY;
 h_disable(s);
 if(!s->armed || gen!=s->generation) ret=h_fail(s,H_DISARM,H_DISARM_EVENT,a,0);
 else {
  s->armed=0; s->phase_fresh=0; s->phase=0; s->disarms++;
  if(s->call_depth) ret=h_fail(s,H_OUTSTANDING,H_DISARM_EVENT,a,0);
  else if(!s->request_prefill_enters || !s->request_decode_enters ||
     s->request_prefill_enters!=s->request_prefill_returns ||
     s->request_decode_enters!=s->request_decode_returns)
   ret=h_fail(s,H_INCOMPLETE,H_DISARM_EVENT,a,0);
  else if(s->first_error) ret=-(int)s->first_error;
 }
 h_unlock(s); return ret;
}
H_INLINE int h_stop(struct h_state *s, __u64 gen)
{
 struct h_actor a={0}; int ret=0;
 if(h_lock(s,H_STOP_EVENT,a,0)) return -H_LOCK_BUSY;
 h_disable(s);
 if(s->armed || s->call_depth || gen!=s->generation || s->stopped || !s->disarms)
  ret=h_fail(s,H_STOP,H_STOP_EVENT,a,0);
 else { s->stopped=1; s->stops++; if(s->first_error) ret=-(int)s->first_error; }
 h_unlock(s); return ret;
}
H_INLINE __u64 h_selection_gate(struct h_state *s, __u64 tgid)
{
 __u64 gate=H_LOAD(&s->gate);
 return tgid==s->target_tgid && (gate&1) && !(gate&H_POISON) ? gate : 0;
}
H_INLINE int h_stopped_target_exited(struct h_state *s,int pidfd_exited)
{
 return pidfd_exited && s->stopped && !s->first_error && !s->armed &&
        !s->call_depth && !H_LOAD(&s->gate);
}
#endif
