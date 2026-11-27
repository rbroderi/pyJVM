// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * The {@code _socket.socket} methods {@code sendmsg}, {@code recvmsg} and {@code recvmsg_into} and the module functions
 * {@code CMSG_LEN} and {@code CMSG_SPACE} (n3_plan 1.1, 1.7). POSIX only; never loaded on Windows. Ticket 9
 * ({@code sendmsg}, {@code recvmsg}, ancillary data) fills this class; until then {@link #install} adds nothing, so those
 * names are absent.
 */
final class PosixSocketMsg {
    private PosixSocketMsg() {}

    static void install(PyClass cls, PyModule m) {}
}
