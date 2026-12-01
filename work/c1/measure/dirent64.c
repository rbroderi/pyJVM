// SPDX-License-Identifier: GPL-3.0-or-later
// C1 ticket 2 (U7): measure the layout of struct linux_dirent64 as returned by getdents64 (Linux x86-64).
// Lists its own mkdtemp directory only and removes it.
#define _GNU_SOURCE
#include <dirent.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

struct linux_dirent64 {
    uint64_t d_ino;
    int64_t d_off;
    unsigned short d_reclen;
    unsigned char d_type;
    char d_name[];
};

int main(void) {
    char tmpl[] = "/tmp/c1t2measureXXXXXX";
    char *d = mkdtemp(tmpl);
    if (!d) return 1;
    char p[256];
    snprintf(p, sizeof p, "%s/a\xe7w\xf0.dir", d);
    mkdir(p, 0700);
    snprintf(p, sizeof p, "%s/plain.txt", d);
    int f = open(p, O_CREAT | O_WRONLY, 0600);
    close(f);
    printf("offsetof d_ino=%zu d_off=%zu d_reclen=%zu d_type=%zu d_name=%zu\n", offsetof(struct linux_dirent64, d_ino),
           offsetof(struct linux_dirent64, d_off), offsetof(struct linux_dirent64, d_reclen), offsetof(struct linux_dirent64, d_type),
           offsetof(struct linux_dirent64, d_name));
    printf("SYS_getdents64=%d DT_DIR=%d DT_REG=%d DT_LNK=%d DT_UNKNOWN=%d\n", (int) SYS_getdents64, DT_DIR, DT_REG, DT_LNK, DT_UNKNOWN);
    int fd = open(d, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    char buf[32768];
    long n;
    int count = 0;
    while ((n = syscall(SYS_getdents64, fd, buf, sizeof buf)) > 0) {
        for (long off = 0; off < n;) {
            struct linux_dirent64 *e = (struct linux_dirent64 *) (buf + off);
            printf("reclen=%u type=%u namelen=%zu\n", e->d_reclen, e->d_type, strlen(e->d_name));
            off += e->d_reclen;
            count++;
        }
    }
    printf("entries=%d (incl . and ..)\n", count);
    close(fd);
    snprintf(p, sizeof p, "%s/a\xe7w\xf0.dir", d);
    rmdir(p);
    snprintf(p, sizeof p, "%s/plain.txt", d);
    unlink(p);
    rmdir(d);
    return 0;
}
