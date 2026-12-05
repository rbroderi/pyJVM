// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * Colours, modes and the terminal functions of {@code _curses} (N6 curses plan 1.1, 3.1): filled by ticket 6. Until
 * then it registers nothing, so its functions are absent.
 */
final class PosixCursesTerm {
    private PosixCursesTerm() {}

    /** Adds this ticket's functions to {@code module} and methods to {@code window} (none yet). */
    static void install(PyModule module, PyClass window) {}
}
