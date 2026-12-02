/* SPDX-License-Identifier: GPL-2.0 */
/* HTTP/kernel-callback delivery double. No llama or model code is linked. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <sys/socket.h>
#include <unistd.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <signal.h>
extern void test_corrupt_abi(void);
extern int test_open(const char *path),test_before_arm(void),test_bad_cookie(void);
extern int llama_scx_phase_v1(unsigned long),llama_decode_with_options(unsigned long);
int main(int argc,char **argv){
 int port=0;for(int i=1;i+1<argc;i++)if(!strcmp(argv[i],"--port"))port=atoi(argv[i+1]);
 if(!port||test_open(getenv("H_TEST_MAP")))return 60;
 int listener=socket(AF_INET,SOCK_STREAM,0),one=1;setsockopt(listener,SOL_SOCKET,SO_REUSEADDR,&one,sizeof(one));
 struct sockaddr_in address={.sin_family=AF_INET,.sin_port=htons((unsigned short)port),.sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
 if(bind(listener,(void *)&address,sizeof(address))||listen(listener,4))return 61;
 int health=0;const char *fault=getenv("H_TEST_FAULT");if(!fault)fault="none";
 for(;;){
  int fd=accept(listener,NULL,NULL);if(fd<0)return 62;
  char request[32768]={0};size_t used=0;char *end;
  while(!(end=strstr(request,"\r\n\r\n"))&&used<sizeof(request)-1){ssize_t n=read(fd,request+used,sizeof(request)-1-used);if(n<=0)break;used+=(size_t)n;}
  if(!end){close(fd);continue;}
  char *length=strcasestr(request,"Content-Length:");size_t wanted=(size_t)(end+4-request)+(length?(size_t)strtoul(length+15,NULL,10):0);
  if(wanted>=sizeof(request)){close(fd);return 66;}
  while(used<wanted){ssize_t n=read(fd,request+used,wanted-used);if(n<=0)break;used+=(size_t)n;}
  char authorization[256];snprintf(authorization,sizeof(authorization),"Authorization: Bearer %s",getenv("LLAMA_API_KEY"));
  if(!strstr(request,authorization)){close(fd);return 67;}
  const char *body;int status=200;
  if(!strncmp(request,"GET /health ",12)){
   health++;if(!strcmp(fault,"early-exit"))return 42;
   if(!strcmp(fault,"cancel-before-ready")||!strcmp(fault,"term-before-ready"))kill(atoi(getenv("H_TEST_CONTROLLER")),!strcmp(fault,"cancel-before-ready")?SIGINT:SIGTERM);
   if(health>1&&!strcmp(fault,"abi"))test_corrupt_abi();
   if(health==1||!strcmp(fault,"forever-loading")){
    if(!strcmp(fault,"inactive")&&test_before_arm())return 63;
    status=!strcmp(fault,"health500")?500:503;
    body=!strcmp(fault,"health503other")?"{\"error\":{\"message\":\"Other failure\",\"type\":\"unavailable_error\",\"code\":503}}":"{\"error\":{\"message\":\"Loading model\",\"type\":\"unavailable_error\",\"code\":503}}";
   }else body="{\"status\":\"ok\"}";
  }else if(!strncmp(request,"POST /completion ",17)){
   if(!strcmp(fault,"post503")){status=503;body="{\"error\":{\"message\":\"Loading model\",\"type\":\"unavailable_error\",\"code\":503}}";}
   else {
    if(llama_scx_phase_v1(1))return 64;
    if(!strcmp(fault,"cookie"))test_bad_cookie();
    if(llama_decode_with_options(4096)||llama_decode_with_options(4096)||llama_scx_phase_v1(2)||llama_decode_with_options(4096))return 65;
    body="{\"content\":\"MOCK_NO_INFERENCE\",\"tokens_predicted\":128,\"stop_type\":\"limit\",\"truncated\":false,\"timings\":{\"prompt_n\":920,\"cache_n\":0}}";
   }
  }else {status=404;body="{}";}
  dprintf(fd,"HTTP/1.1 %d %s\r\nContent-Type: application/json\r\nContent-Length: %zu\r\nConnection: close\r\n\r\n%s",status,status==200?"OK":"Unavailable",strlen(body),body);close(fd);
 }
}
