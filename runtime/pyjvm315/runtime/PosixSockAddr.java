// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * Python address to {@code sockaddr} and back for {@code AF_INET}, {@code AF_INET6} and {@code AF_UNIX} (n3_plan 1.4), and
 * the module functions {@code inet_aton}, {@code inet_ntoa}, {@code inet_pton}, {@code inet_ntop}, {@code htons},
 * {@code ntohs}, {@code htonl} and {@code ntohl}. POSIX only; never loaded on Windows. Ticket 4 fills this class; until
 * then {@link #install} adds nothing, so those names are absent from the module.
 */
final class PosixSockAddr {
    private PosixSockAddr() {}

    static void install(PyModule m) {}
}
