// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * Adapters, converters, {@code text_factory}, {@code row_factory} and {@code PARSE_COLNAMES} (N6 ticket 6 fills this
 * file). Ticket 4 created it as a shell with the neutral hooks: values bind as they are, text columns decode as
 * {@code str}, rows are plain tuples, column names are unchanged.
 */
final class Sqlite3Types {
    private Sqlite3Types() {}

    /** Adds this file's methods and attributes to Connection and Cursor (none yet). */
    static void install(PyClass connection, PyClass cursor, PyModule module) {}

    /** Called for every bound parameter before the native bind; returns the value to bind. */
    static Object adapt(Sqlite3Connection.ConnState c, Object value) { return value; }

    /** One row from the raw column values of {@link Sqlite3Statement#readRow} (TEXT arrives as UTF-8 {@code byte[]}). */
    static Object convertRow(Sqlite3Cursor.CursorState cs, Sqlite3Statement.StmtState s, Object[] raw) {
        PyTuple t = new PyTuple();
        for (int i = 0; i < raw.length; i++) {
            Object v = raw[i];
            t.items.add(v instanceof byte[] b ? Sqlite3Statement.decodeText(s, i, b) : v);
        }
        return t;
    }

    /** The first item of a {@code description} entry for the column named {@code name}. */
    static Object describe(Sqlite3Connection.ConnState c, String name) { return name; }

    /** The row {@code fetch*} and iteration return (the cursor's row factory, ticket 6). */
    static Object applyRowFactory(Object cursor, Sqlite3Cursor.CursorState cs, Object row) { return row; }
}
