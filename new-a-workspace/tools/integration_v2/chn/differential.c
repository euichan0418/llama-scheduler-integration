/* SPDX-License-Identifier: GPL-2.0 */
/* Real extracted H/N FULL diagnostic and scheduler functions, kernel helpers only doubled. */
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include "new_a.h"
typedef uint32_t u32;typedef __u64 u64;typedef __s64 s64;typedef int32_t s32;
struct cpumask{unsigned long bits[16];};
struct task_struct{u32 pid,tgid,nr_cpus_allowed,migration_disabled,on_cpu,on_rq;void*migration_pending;u64 start_time;struct cpumask*cpus_ptr;struct cpumask cpus_mask;struct{u64 dsq_vtime,slice;u32 weight;}scx;};
struct new_a_task_observation{u64 start_ns;u32 last_cpu_plus_one;};
static struct new_a_task_observation task_state;
static struct new_a_stats stats;
static struct new_a_event event;
static struct new_a_diagnostic_config config;
static int new_a_stats,new_a_tasks,new_a_events,new_a_diagnostic_config;
static u32 test_cpu,test_flags,step,probe_count;
static u64 vtime_now;
static struct task_struct*active;
struct outcome{unsigned char state[2048];u32 state_size,trace_size;u64 trace[4096];};
static struct outcome out;
static void record(u32 kind,u32 value){if(out.trace_size<4096)out.trace[out.trace_size++]=((u64)kind<<32)|value;}
static void change(void){step++;if(step==5&&(test_flags&256)){active->cpus_ptr->bits[0]^=1ULL<<test_cpu;}if(step==8&&(test_flags&512))active->on_rq^=1;}
static u32 bpf_get_smp_processor_id(void){record(8,test_cpu);return test_cpu;}
static void*bpf_map_lookup_elem(const void*m,const void*k){(void)k;change();if(m==&new_a_stats){record(1,1);return test_flags&1?NULL:&stats;}if(m==&new_a_diagnostic_config){record(1,2);return test_flags&8?NULL:&config;}record(1,3);return test_flags&16?NULL:&event;}
static u64 bpf_ktime_get_ns(void){change();record(5,0);return 100000;}
static void*bpf_task_storage_get(void*m,struct task_struct*p,void*v,u64 f){(void)m;(void)p;(void)v;change();record(156,f);return test_flags&2?NULL:&task_state;}
static bool bpf_cpumask_test_cpu(u32 c,const struct cpumask*m){change();record(200,c);return c<1024&&((m->bits[c/64]>>(c%64))&1);}
static u32 bpf_cpumask_weight(const struct cpumask*m){change();record(201,0);u32 n=0;for(u32 i=0;i<16;i++)n+=__builtin_popcountl(m->bits[i]);return n;}
static int bpf_probe_read_kernel(void*d,u32 n,const void*s){change();record(113,n);probe_count++;if((test_flags&32)&&probe_count==2)return -14;memcpy(d,s,n);return 0;}
static u64 bpf_get_current_pid_tgid(void){change();record(14,0);return ((u64)37<<32)|41;}
static s32 scx_bpf_task_cpu(const struct task_struct*p){(void)p;change();record(202,0);return test_flags&64?-1:3;}
#define BPF_LOCAL_STORAGE_GET_F_CREATE 1
#define BPF_CORE_READ(p,field) ((p)->field)
#define __builtin_preserve_access_index(p) (p)
#define SCX_SLICE_DFL 20000000ULL
#define SHARED_DSQ 0
#define BPF_STRUCT_OPS(name,...) name(__VA_ARGS__)
static void scx_bpf_dsq_insert_vtime(struct task_struct*p,u64 q,u64 slice,u64 vtime,u64 flags){(void)p;record(203,(u32)q);record(204,(u32)slice);record(205,(u32)vtime);record(206,(u32)flags);}
static bool scx_bpf_dsq_move_to_local(u64 q){record(207,(u32)q);return true;}
#include "callbacks.inc"
static void store(const void*p,u32 n){memcpy(out.state+out.state_size,p,n);out.state_size+=n;}
const struct outcome*run_case(u32 flags,u32 callback,u32 cpu,u32 bits,u32 seed){
 struct task_struct task;struct cpumask mask;memset(&task,0,sizeof task);memset(&mask,0,sizeof mask);memset(&out,0,sizeof out);memset(&stats,0,sizeof stats);memset(&event,0,sizeof event);memset(&task_state,0,sizeof task_state);
 task.pid=41;task.tgid=37;task.start_time=99;task.nr_cpus_allowed=4;task.cpus_ptr=&mask;task.scx.slice=seed%20000001;task.scx.weight=1+seed%10000;task.scx.dsq_vtime=seed*31ULL;task.on_cpu=1;task.on_rq=1;
 for(u32 i=0;i<16;i++){mask.bits[i]=0xa5a5a5a5a5a5a5a5ULL^(seed*17ULL);task.cpus_mask.bits[i]=mask.bits[i];}
 if(!(flags&4))mask.bits[cpu/64]|=1ULL<<(cpu%64);else mask.bits[cpu/64]&=~(1ULL<<(cpu%64));
 task_state.start_ns=seed%2?50000:0;task_state.last_cpu_plus_one=seed%5;config.mask_bits=bits;test_cpu=cpu;test_flags=flags;step=probe_count=0;active=&task;vtime_now=seed*101ULL;
 if(flags&128)stats.events_attempted=32;
 if(callback==0)llama_stopping(&task,true);else if(callback==1)llama_running(&task);else if(callback==2)llama_enqueue(&task,77);else llama_dispatch(0,&task);
 store(&stats,sizeof stats);store(&event,sizeof event);store(&task_state,sizeof task_state);store(&task.scx,sizeof task.scx);store(&vtime_now,sizeof vtime_now);store(&mask,sizeof mask);return &out;
}
