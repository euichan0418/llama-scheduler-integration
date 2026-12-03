/* Actual enqueue/dispatch/running/stopping/enable bodies are generated into callbacks.inc. */
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <assert.h>
typedef uint64_t u64;typedef int64_t s64;typedef int32_t s32;
#define SCX_SLICE_DFL 20000000ULL
#define SHARED_DSQ 0
#define BPF_STRUCT_OPS(name,...) name(__VA_ARGS__)
#define observe_runtime(p,running) do{}while(0)
struct task_struct {struct {u64 dsq_vtime,slice,weight;}scx;};
static u64 vtime_now,issued,seen_vtime,seen_flags;static int mode,moves;
static bool time_before(u64 a,u64 b){return (s64)(a-b)<0;}
static void scx_bpf_dsq_insert(struct task_struct*p,u64 dsq,u64 slice,u64 flags){(void)p;assert(dsq==0);mode=1;issued=slice;seen_flags=flags;}
static void scx_bpf_dsq_insert_vtime(struct task_struct*p,u64 dsq,u64 slice,u64 vt,u64 flags){scx_bpf_dsq_insert(p,dsq,slice,flags);mode=2;seen_vtime=vt;}
static void scx_bpf_dsq_move_to_local(u64 dsq){assert(dsq==0);moves++;}
#include "callbacks.inc"
int main(void){
 for(unsigned w=1;w<=200;w++)for(unsigned i=0;i<80;i++){
  vtime_now=1000000000;struct task_struct p={.scx={.dsq_vtime=vtime_now-i*1000000ULL,.weight=w}};
  u64 old=p.scx.dsq_vtime;llama_enqueue(&p,17);assert(seen_flags==17&&issued==QUANTUM&&mode==QUEUE_MODE);
  if(mode==2)assert(seen_vtime==(time_before(old,vtime_now-SCX_SLICE_DFL)?vtime_now-SCX_SLICE_DFL:old));
  p.scx.slice=QUANTUM-i*(QUANTUM/80);llama_stopping(&p,true);
  assert(p.scx.dsq_vtime==old+(QUANTUM-p.scx.slice)*100/w);
  llama_running(&p);llama_dispatch(0,&p);llama_enable(&p);assert(p.scx.dsq_vtime==vtime_now);
 }
 assert(moves==16000);puts("ACTUAL_CALLBACKS_16000_CASES_PASS_NO_KERNEL");
}
