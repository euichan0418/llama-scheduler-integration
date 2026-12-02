/* SPDX-License-Identifier: GPL-2.0 */
/* Real child fork/exec/registration/wait. Only kernel state/policy authority is doubled. */
#define _GNU_SOURCE
#include <sys/syscall.h>
#include <sys/types.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <stdlib.h>
#include <errno.h>
static int test_open(const char *path,int flags){return open(!strcmp(path,"/sys/kernel/sched_ext/state")?getenv("H_TEST_SCX"):path,flags);}
static int test_policy(pid_t pid){return pid?7:0;}
static long test_syscall(long number,...){if(number==SYS_sched_setattr)return 0;errno=ENOSYS;return -1;}
#define open test_open
#define sched_getscheduler test_policy
#define syscall test_syscall
#include "llama_scx_child.c"
