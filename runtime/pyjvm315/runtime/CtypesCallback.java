// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * Callbacks for {@code _ctypes} (N6 ticket 8): {@code CallbackPtr}, the one process-wide upcall stub and the closure
 * map. Ticket 4 leaves this a shell: {@link #install} registers nothing yet.
 */
final class CtypesCallback {
    private CtypesCallback() {}

    static void install(PyModule m) {
        // ticket 8 registers CallbackPtr here
    }
}
