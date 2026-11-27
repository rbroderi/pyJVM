// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * The resolver functions of {@code _socket}: {@code getaddrinfo}, {@code getnameinfo}, {@code gethostbyname},
 * {@code gethostbyname_ex} and {@code gethostbyaddr} (n3_plan 1.1, 1.7). POSIX only; never loaded on Windows. Ticket 7
 * fills this class; until then {@link #install} adds nothing, so those names are absent.
 */
final class PosixResolver {
    private PosixResolver() {}

    static void install(PyModule m) {}
}
