// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * Window output and attributes of {@code _curses.window} (N6 curses plan 1.1, 3.2): filled by ticket 4. Until then it
 * registers nothing, so its methods are absent.
 */
final class PosixCursesWinOut {
    private PosixCursesWinOut() {}

    /** Adds this ticket's methods to {@code window} and functions to {@code module} (none yet). */
    static void install(PyModule module, PyClass window) {}
}
