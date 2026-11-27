// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * The {@code _socket.socket} methods {@code getsockopt} and {@code setsockopt} (n3_plan 1.1, 1.7). POSIX only; never
 * loaded on Windows. Ticket 8 (socket options) fills this class; until then {@link #install} adds nothing, so the methods
 * are absent.
 */
final class PosixSocketOpts {
    private PosixSocketOpts() {}

    static void install(PyClass cls) {}
}
