// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * The {@code _socket.socket} methods {@code bind}, {@code listen}, {@code _accept}, {@code connect}, {@code connect_ex},
 * {@code getsockname}, {@code getpeername}, {@code send}, {@code sendall}, {@code sendto}, {@code recv},
 * {@code recv_into}, {@code recvfrom}, {@code recvfrom_into} and {@code shutdown} (n3_plan 1.1). POSIX only; never loaded
 * on Windows. Ticket 6 (stream and datagram I/O) fills this class; until then {@link #install} adds nothing, so those
 * methods are absent.
 */
final class PosixSocketIo {
    private PosixSocketIo() {}

    static void install(PyClass cls) {}
}
