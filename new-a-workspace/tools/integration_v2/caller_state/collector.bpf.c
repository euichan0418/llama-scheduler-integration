/* SPDX-License-Identifier: GPL-2.0 */
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wmissing-declarations"
#include "vmlinux.h"
#pragma clang diagnostic pop
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_core_read.h>
#include <bpf/bpf_tracing.h>
#define CPS_BPF
#include "core.h"
char LICENSE[] SEC("license")="GPL";
struct cps_config { __u64 target,ticks,hz,controller,controller_ticks; };
struct {__uint(type,BPF_MAP_TYPE_ARRAY);__uint(max_entries,1);__type(key,__u32);__type(value,struct cps_state);} states SEC(".maps");
struct {__uint(type,BPF_MAP_TYPE_ARRAY);__uint(max_entries,1);__uint(map_flags,BPF_F_RDONLY_PROG);__type(key,__u32);__type(value,struct cps_config);} cps_config_map SEC(".maps");
struct {__uint(type,BPF_MAP_TYPE_PERCPU_ARRAY);__uint(max_entries,1);__type(key,__u32);__type(value,__u64);} map_errors SEC(".maps");
static __always_inline struct cps_state*state(void){__u32 z=0;struct cps_state*s=bpf_map_lookup_elem(&states,&z);if(!s){__u64*n=bpf_map_lookup_elem(&map_errors,&z);if(n)(*n)++;}return s;}
static __always_inline int identity_failure(struct cps_state*s,__u64 event,__u64 now,struct cps_actor a){
 if(cps_lock(s,event,now,a))return -CQ_BUSY;int result=cps_fail(s,CQ_IDENTITY,event,now,a,a.process_cookie,s->process_cookie);cps_unlock(s);return result;
}
static __always_inline int actor(struct task_struct*p,struct cps_actor*a){
 __u32 z=0;struct cps_config*c=bpf_map_lookup_elem(&cps_config_map,&z);if(!c){__u64*n=bpf_map_lookup_elem(&map_errors,&z);if(n)(*n)++;return 0;}
 a->tgid=BPF_CORE_READ(p,tgid);if(a->tgid!=c->target)return 0;
 a->tid=BPF_CORE_READ(p,pid);a->process_cookie=BPF_CORE_READ(p,group_leader,start_boottime);a->task_cookie=BPF_CORE_READ(p,start_boottime);
 /* Same proc starttime tick conversion as the registered process; no cached PID-only identity. */
 if(a->process_cookie/1000000000ULL*c->hz+(a->process_cookie%1000000000ULL)*c->hz/1000000000ULL!=c->ticks)return -1;
 return 1;
}
static __always_inline int current_probe(__u64 event,__u64 value,__u64 context){
 struct cps_actor a={};int ok=actor((void*)bpf_get_current_task_btf(),&a);if(!ok)return 0;
 struct cps_state*s=state();if(!s)return 0;__u64 now=bpf_ktime_get_ns();a.context=context;
 if(ok<0)return identity_failure(s,event,now,a);
 return cps_probe(s,event,value,now,a);
}
SEC("uprobe") int BPF_UPROBE(cps_marker,__u32 phase){return current_probe(CE_MARKER,phase,0);}
SEC("uprobe") int BPF_UPROBE(cps_enter,void*context){return current_probe(CE_ENTER,0,(__u64)context);}
SEC("uretprobe") int BPF_URETPROBE(cps_return,int result){return current_probe(CE_RETURN,(__u64)(long)result,0);}
SEC("uprobe") int BPF_UPROBE(cps_command_probe,__u64 action,__u64 generation,__u64 measured){
 __u32 z=0;struct cps_config*c=bpf_map_lookup_elem(&cps_config_map,&z);if(!c){__u64*n=bpf_map_lookup_elem(&map_errors,&z);if(n)(*n)++;return 0;}
 struct task_struct*p=(void*)bpf_get_current_task_btf();__u64 cookie=BPF_CORE_READ(p,group_leader,start_boottime);
 if((bpf_get_current_pid_tgid()>>32)!=c->controller||cookie/1000000000ULL*c->hz+(cookie%1000000000ULL)*c->hz/1000000000ULL!=c->controller_ticks)return 0;
 struct cps_state*s=state();return s?cps_command(s,action,generation,measured,bpf_ktime_get_ns()):0;
}
static __always_inline void scheduled(struct task_struct*p,__u64 event,__u64 value){
 struct cps_actor a={};int ok=actor(p,&a);if(!ok)return;
 struct cps_state*s=state();if(!s)return;if(a.tid!=s->caller)return;
 __u64 now=bpf_ktime_get_ns();if(ok<0)identity_failure(s,event,now,a);
 else cps_schedule(s,event,value,now,a);
}
SEC("raw_tp/sched_switch") int cps_switch(struct bpf_raw_tracepoint_args*ctx){
 scheduled((void*)ctx->args[1],CE_OUT,ctx->args[0]?1:ctx->args[3]==0?2:0);
 scheduled((void*)ctx->args[2],CE_IN,0);return 0;
}
SEC("raw_tp/sched_wakeup") int cps_wakeup(struct bpf_raw_tracepoint_args*ctx){scheduled((void*)ctx->args[0],CE_WAKE,0);return 0;}
