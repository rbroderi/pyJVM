// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * Foreign calls for {@code _ctypes} (N6 ticket 7): {@code FuncPtr}, {@code alt.FuncPtr}, {@code alt.types} and the cif
 * cache. Ticket 4 leaves this a shell: {@link #install} registers nothing yet.
 */
final class CtypesCall {
    private CtypesCall() {}

    static void install(PyModule m) {
        // ticket 7 registers the call names here
    }
}
