/* SPDX-License-Identifier: GPL-2.0 */
/* Real shared H functions, OS identity and mmap; callback delivery is NOT a uprobe. */
#define _GNU_SOURCE
#include "h_state.h"
#include "h_identity.h"
#include <sys/mman.h>
#include <sys/syscall.h>
#include <fcntl.h>
#include <errno.h>
static struct h_state *state;
static struct h_actor actor(void){return(struct h_actor){getpid(),syscall(SYS_gettid),h_starttime(syscall(SYS_gettid)),h_starttime(getpid())};}
int test_open(const char *path){int fd=open(path,O_RDWR|O_CLOEXEC);if(fd<0)return -errno;state=mmap(NULL,sysconf(_SC_PAGESIZE),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);close(fd);return state==MAP_FAILED?-1:0;}
int llama_scx_phase_v1(unsigned long phase){return h_marker(state,actor(),phase);}
int llama_decode_with_options(unsigned long context){int e=h_enter(state,actor(),context);if(e)return e;return h_return(state,actor(),0);}
int test_bad_cookie(void){struct h_actor a=actor();a.process_cookie++;return h_marker(state,a,1);}
int test_before_arm(void){return h_enter(state,actor(),4096)||h_return(state,actor(),0);}

/* Explicit map-corruption fault injection, never linked into production. */
void test_corrupt_abi(void){state->abi=2;}
