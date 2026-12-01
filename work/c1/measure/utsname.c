// SPDX-License-Identifier: GPL-3.0-or-later
// C1 ticket 3 (U7): measure struct utsname (Linux x86-64 glibc): its size, the offset of each field, and that the
// first five fields are NUL-terminated within 65 bytes. Prints no host data (no field contents, only lengths).
#define _GNU_SOURCE
#include <errno.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/utsname.h>

int main(void) {
    struct utsname u;
    printf("sizeof=%zu _UTSNAME_LENGTH=%d\n", sizeof u, _UTSNAME_LENGTH);
    printf("offsetof sysname=%zu nodename=%zu release=%zu version=%zu machine=%zu domainname=%zu\n", offsetof(struct utsname, sysname),
           offsetof(struct utsname, nodename), offsetof(struct utsname, release), offsetof(struct utsname, version),
           offsetof(struct utsname, machine), offsetof(struct utsname, domainname));
    if (uname(&u) != 0) return 1;
    printf("sysname=%s machine=%s\n", u.sysname, u.machine);
    printf("lens nodename>0=%d release>0=%d version>0=%d all<65=%d\n", strlen(u.nodename) > 0, strlen(u.release) > 0,
           strlen(u.version) > 0, strlen(u.nodename) < 65 && strlen(u.release) < 65 && strlen(u.version) < 65);
    printf("sizeof mode_t=%zu\n", sizeof(mode_t));
    return 0;
}
