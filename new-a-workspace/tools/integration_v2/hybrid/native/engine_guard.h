/* SPDX-License-Identifier: GPL-2.0 */
#ifndef H_ENGINE_GUARD_H
#define H_ENGINE_GUARD_H
#include "sha256.h"
#include "engine-seal.h"

static int h_root_chain(const char *path)
{
    char copy[PATH_MAX]; struct stat st;
    if (!path || path[0]!='/' || strlen(path)>=sizeof(copy)) return -1;
    strcpy(copy,path);
    for (char *p=copy+1;;p++) {
        if (*p!='/' && *p) continue;
        char saved=*p; *p=0;
        if (lstat(copy,&st) || st.st_uid || st.st_mode&0022 ||
            (saved ? !S_ISDIR(st.st_mode) : !S_ISREG(st.st_mode))) return -1;
        *p=saved; if (!saved) break;
    }
    return 0;
}

static int h_digest_matches(const char *path,const char *expected)
{
    int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    struct stat before,after; sha256_t ctx; unsigned char bytes[65536],digest[32];
    char hex[65]; ssize_t n;
    if (fd<0) return -1;
    if (fstat(fd,&before) || !S_ISREG(before.st_mode)) {close(fd);return -1;}
    sha256_init(&ctx);
    while ((n=read(fd,bytes,sizeof(bytes)))>0) sha256_update(&ctx,bytes,(size_t)n);
    int bad=n<0 || fstat(fd,&after) || before.st_dev!=after.st_dev || before.st_ino!=after.st_ino ||
        before.st_size!=after.st_size || before.st_mtim.tv_sec!=after.st_mtim.tv_sec ||
        before.st_mtim.tv_nsec!=after.st_mtim.tv_nsec;
    close(fd); sha256_final(&ctx,digest);
    for (int i=0;i<32;i++) snprintf(hex+2*i,3,"%02x",digest[i]);
    return bad || strcmp(hex,expected) ? -1 : 0;
}

static int h_engine_guard(const char *server,const char *marker)
{
    if (strcmp(server,H_SERVER_ELF) || strcmp(marker,H_MARKER_ELF)) return -1;
    for (size_t i=0;i<sizeof(h_engine_assets)/sizeof(h_engine_assets[0]);i++)
        if (h_root_chain(h_engine_assets[i].path) ||
            h_digest_matches(h_engine_assets[i].path,h_engine_assets[i].sha256)) return -1;
    return 0;
}
#endif
