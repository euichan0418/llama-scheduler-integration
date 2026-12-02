/* SPDX-License-Identifier: GPL-2.0 */
/* Compiled only into loader-mock. Production has no event injection command. */
static int h_mock_main(int argc,char **argv)
{
 if(argc<4 || argc>5)return 64;
 const char *fault=argc==5?argv[4]:"none";
 struct stat expected;struct h_state state={0};struct h_process_pin pin={0};
 if(stat(argv[3],&expected))return 65;
 int listener=open_registration_socket(argv[2]),client=-1,pidfd=-1,exit_code=0;
 if(listener<0)return 66;
 puts("H_MOCK_READY_NO_BPF");fflush(stdout);
 for(;;){
  struct pollfd fds[3]={{listener,POLLIN,0},{client,POLLIN,0},{pidfd,POLLIN,0}};
  if(poll(fds,3,1000)<0){exit_code=67;break;}
  if(fds[2].revents&(POLLIN|POLLHUP))break;
  if(fds[0].revents&POLLIN){
   int fd=accept4(listener,NULL,NULL,SOCK_CLOEXEC);struct ucred peer;socklen_t n=sizeof(peer);
   if(fd<0 || getsockopt(fd,SOL_SOCKET,SO_PEERCRED,&peer,&n) || peer.uid!=getuid()){exit_code=68;break;}
   if(!state.target_tgid){
    char msg[128];pid_t pid=0;ssize_t k=recv(fd,msg,sizeof(msg),MSG_TRUNC);
    int error=parse_registration(msg,(size_t)k,&pid);
    if(!error)error=validate_target(pid,&peer,getuid(),&expected);
    if(!error)error=h_pin(&pin,pid,&expected);
    if(!error)error=h_register(&state,(__u64)pid);
    if(!error){state.registered_starttime_ticks=pin.starttime;state.registered_exe_device=pin.device;state.registered_exe_inode=pin.inode;}
    if(!error){pidfd=(int)syscall(SYS_pidfd_open,pid,0);if(pidfd<0)error=-errno;}
    send_ack(fd,pid,error);close(fd);
    if(error){exit_code=69;break;}
   }else if(client<0)client=fd;
   else{close(fd);exit_code=70;break;}
  }
  if(client>=0 && fds[1].revents&(POLLIN|POLLHUP)){
   if(!h_pin_current(&pin) || (!strcmp(fault,"terminal-pin-race") && state.stopped)){
    if(h_terminal_target_exit(&state,pidfd))break;
    exit_code=71;break;
   }
   char peek[16]={0};ssize_t length=recv(client,peek,sizeof(peek)-1,MSG_PEEK|MSG_DONTWAIT);
   if(length>0 && !strncmp(peek,"MOCK ",5)){
    char msg[256],kind[16],extra;unsigned long long gen,tid,task,process,arg;
    ssize_t got=recv(client,msg,sizeof(msg)-1,MSG_TRUNC);if(got<=0 || got>=(ssize_t)sizeof(msg)){exit_code=72;break;}msg[got]=0;
    if(sscanf(msg,"MOCK %15s %llu %llu %llu %llu %llu %c",kind,&gen,&tid,&task,&process,&arg,&extra)!=6){exit_code=73;break;}
    struct h_actor a={state.target_tgid,tid,task,process};int status;
    if(gen!=state.generation)status=h_fail(&state,H_ORDER,H_IO_EVENT,a,0);
    else if(!strcmp(kind,"PHASE"))status=h_marker(&state,a,arg);
    else if(!strcmp(kind,"ENTER"))status=h_enter(&state,a,arg);
    else if(!strcmp(kind,"RETURN"))status=h_return(&state,a,(long)arg);
    else status=h_fail(&state,H_PROTOCOL,H_IO_EVENT,a,0);
    h_ack(client,"MOCK",gen,status,&state);
   }else if(length>0 && !strcmp(fault,"drop-arm-ack")){
    char msg[128],action[16];__u64 gen;ssize_t got=recv(client,msg,sizeof(msg),MSG_TRUNC);
    h_command(&state,msg,(size_t)got,action,&gen);fault="none";
   }else {
    int status=h_service(client,&state);
    if(status>0){close(client);client=-1;}
    else if(status<0){exit_code=74;break;}
   }
  }
 }
 if(!state.stopped){struct h_actor a={0};h_fail(&state,H_TARGET_EXIT,H_IO_EVENT,a,0);exit_code=exit_code?:75;}
 if(pidfd>=0){if(stop_target(pidfd))exit_code=76;close(pidfd);}
 if(client>=0)close(client);close(listener);
 fputs("H_MOCK_TERMINAL ",stdout);h_json(stdout,&state);fputc('\n',stdout);fflush(stdout);
 return exit_code;
}
