/* SPDX-License-Identifier: GPL-2.0 */
#ifndef TOPOLOGY_DIRECT_OBJECT_IDENTITY_H
#define TOPOLOGY_DIRECT_OBJECT_IDENTITY_H
#include <bpf/bpf.h>
#include <bpf/libbpf.h>
#include <errno.h>
#include <fcntl.h>
#include "sha256.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

/* Keep the verified ELF bytes alive until libbpf closes the object. */
static void *runtime_elf_bytes;
static struct bpf_object *runtime_open_verified(const char *path)
{
    struct stat before, after;
    unsigned char digest[SHA256_DIGEST_SIZE];
    char hex[2 * SHA256_DIGEST_SIZE + 1];
    size_t done = 0;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return NULL;
    if (fstat(fd, &before) || !S_ISREG(before.st_mode) || before.st_size < 64 || before.st_size > 16 * 1024 * 1024) goto fail;
    runtime_elf_bytes = malloc((size_t)before.st_size);
    if (!runtime_elf_bytes) goto fail;
    while (done < (size_t)before.st_size) {
        ssize_t n = read(fd, (char *)runtime_elf_bytes + done, (size_t)before.st_size - done);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) goto fail;
        done += (size_t)n;
    }
    if (fstat(fd, &after) || before.st_ino != after.st_ino || before.st_dev != after.st_dev ||
        before.st_size != after.st_size || before.st_mtim.tv_sec != after.st_mtim.tv_sec ||
        before.st_mtim.tv_nsec != after.st_mtim.tv_nsec) goto fail;
    sha256_hash(digest, runtime_elf_bytes, done);
    for (size_t i = 0; i < sizeof(digest); i++) snprintf(hex + 2 * i, 3, "%02x", digest[i]);
    if (strcmp(hex, RUNTIME_OBJECT_SHA256)) goto fail;
    close(fd);
    return bpf_object__open_mem(runtime_elf_bytes, done, NULL);
fail:
    close(fd);
    free(runtime_elf_bytes);
    runtime_elf_bytes = NULL;
    errno = EUCLEAN;
    return NULL;
}

static int runtime_identity_loaded(struct bpf_object *object)
{
    struct bpf_program *program;
    unsigned int count = 0;
    fprintf(stderr, "TOPOLOGY_DIRECT_OBJECT_IDENTITY: {\"policy\":\"%s\",\"object_sha256\":\"%s\",\"programs\":[", RUNTIME_POLICY, RUNTIME_OBJECT_SHA256);
    bpf_object__for_each_program(program, object) {
        struct bpf_prog_info info = {};
        __u32 length = sizeof(info);
        if (++count > 16 || bpf_prog_get_info_by_fd(bpf_program__fd(program), &info, &length) || !info.id || !info.btf_id) return -EUCLEAN;
        fprintf(stderr, "%s{\"symbol\":\"%s\",\"id\":%u,\"btf_id\":%u,\"tag\":\"", count == 1 ? "" : ",", bpf_program__name(program), info.id, info.btf_id);
        for (size_t i = 0; i < sizeof(info.tag); i++) fprintf(stderr, "%02x", info.tag[i]);
        fprintf(stderr, "\"}");
    }
    fprintf(stderr, "]}\n");
    fflush(stderr);
    return count == 12 ? 0 : -EUCLEAN;
}
#endif
