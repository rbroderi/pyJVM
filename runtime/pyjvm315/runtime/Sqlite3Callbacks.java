// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * User functions, aggregates, window functions, collations, authorizer, progress handler and trace callback (N6 ticket
 * 7 fills this file). Ticket 4 created it as a shell: no callback can be registered yet, so the hooks do nothing.
 */
final class Sqlite3Callbacks {
    private Sqlite3Callbacks() {}

    /** Adds this file's methods and attributes to Connection and Cursor (none yet). */
    static void install(PyClass connection, PyClass cursor, PyModule module) {}

    /** After every prepare and step on the stepping thread: raises the exception a callback left in {@code d.pending}. */
    static void rethrowPending(Sqlite3Connection.DbState d) {}

    /** After {@code sqlite3_close_v2}: forgets every callback registered for {@code d}. */
    static void onClose(Sqlite3Connection.DbState d) {}
}
