// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * Backup, serialize, limits, configuration, extensions, dump and interrupt (N6 ticket 9 fills this file). Ticket 4
 * created it as a shell.
 */
final class Sqlite3Extras {
    private Sqlite3Extras() {}

    /** Adds this file's methods and attributes to Connection (none yet). */
    static void install(PyClass connection, PyClass cursor, PyModule module) {}
}
