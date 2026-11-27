// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * The local databases of {@code _socket}: {@code gethostname}, {@code sethostname}, {@code getservbyname},
 * {@code getservbyport}, {@code getprotobyname}, {@code if_nameindex}, {@code if_nametoindex} and
 * {@code if_indextoname} (n3_plan 1.1, 1.7). POSIX only; never loaded on Windows. Ticket 5 fills this class; until then
 * {@link #install} adds nothing, so those names are absent (in particular there is no made-up {@code gethostname}).
 */
final class PosixNetDb {
    private PosixNetDb() {}

    static void install(PyModule m) {}
}
