/* SPDX-License-Identifier: GPL-2.0 */
#include "h_state.h"
#include <stddef.h>
#include <pthread.h>
#include <stdatomic.h>
size_t state_size(void){return sizeof(struct h_state);}
int step(struct h_state *s,int op,struct h_actor a,__u64 value)
{
 switch(op){
 case 1:return h_register(s,value);
 case 2:return h_arm(s,value);
 case 3:return h_marker(s,a,value);
 case 4:return h_enter(s,a,value);
 case 5:return h_return(s,a,(long)value);
 case 6:return h_disarm(s,value);
 case 7:return h_stop(s,value);
 case 9:return h_stopped_target_exited(s,(int)value);
 default:return h_fail(s,H_CHANNEL,H_IO_EVENT,a,value);
 }
}
unsigned long long gate(struct h_state *s,unsigned long long tgid){return h_selection_gate(s,tgid);}
struct stress {struct h_state s;atomic_int done;atomic_int failed;};
static void *reader(void *arg)
{
 struct stress *p=arg;
 while(!atomic_load(&p->done)){
  __u64 g=h_selection_gate(&p->s,42);
  if(g && (!(g&1) || (g>>1)>10000 || (g&H_POISON)))atomic_store(&p->failed,1);
  if(h_selection_gate(&p->s,99))atomic_store(&p->failed,1);
 }
 return NULL;
}
int concurrent_gate_test(void)
{
 struct stress p={0};struct h_actor a={42,43,100,200};pthread_t t[3];
 if(h_register(&p.s,42))return 1;
 for(int j=0;j<3;j++)if(pthread_create(t+j,NULL,reader,&p))return 2;
 for(__u64 i=1;i<=10000;i++){
  if(h_arm(&p.s,i)||h_marker(&p.s,a,1)||h_enter(&p.s,a,4096)||
     h_return(&p.s,a,0)||h_marker(&p.s,a,2)||h_enter(&p.s,a,4096)||
     h_return(&p.s,a,0)||h_disarm(&p.s,i))atomic_store(&p.failed,1);
 }
 atomic_store(&p.done,1);for(int j=0;j<3;j++)pthread_join(t[j],NULL);
 return atomic_load(&p.failed)||p.s.first_error||p.s.gate;
}
