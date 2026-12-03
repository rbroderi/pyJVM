// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * Transactions of {@code sqlite3} (N6 ticket 5 fills this file). Ticket 4 created it as a shell: the hooks below are
 * called by {@code Sqlite3Connection} and {@code Sqlite3Cursor} at their places and do nothing yet, and {@link #install}
 * adds no attribute.
 */
final class Sqlite3Txn {
    private Sqlite3Txn() {}

    /** Adds this file's methods and attributes to Connection and Cursor (none yet). */
    static void install(PyClass connection, PyClass cursor, PyModule module) {}

    /** After a successful open in {@code Connection.__init__}, under the lock ({@code autocommit=False} begins here). */
    static void afterOpen(Sqlite3Connection.ConnState c) {}

    /** Before {@code close()} closes the handle, under the lock; a returned error is raised after the close. */
    static PyException beforeClose(Sqlite3Connection.ConnState c) { return null; }

    /** In {@code execute} after the reset and before the first bind (the implicit BEGIN of legacy mode). */
    static void beforeExecute(Sqlite3Connection.ConnState c, Sqlite3Statement.StmtState s) {}

    /** In {@code executescript} before the first statement (the COMMIT of legacy mode). */
    static void beforeScript(Sqlite3Connection.ConnState c) {}
}
