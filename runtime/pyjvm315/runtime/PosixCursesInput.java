// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * Input, keys and the mouse of {@code _curses} (N6 curses plan 1.1, 1.7, 3.1, 3.2): filled by ticket 5. Until then it
 * registers nothing, so its methods and functions are absent.
 */
final class PosixCursesInput {
    private PosixCursesInput() {}

    /** Adds this ticket's methods to {@code window} and functions to {@code module} (none yet). */
    static void install(PyModule module, PyClass window) {}
}
