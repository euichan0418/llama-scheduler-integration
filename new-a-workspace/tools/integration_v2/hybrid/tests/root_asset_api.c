/* SPDX-License-Identifier: GPL-2.0 */
#define _GNU_SOURCE
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "engine_guard.h"
int root_chain(const char *p) { return h_root_chain(p); }
int digest_matches(const char *p,const char *s) { return h_digest_matches(p,s); }
int all_assets(const char *s,const char *m) { return h_engine_guard(s,m); }
