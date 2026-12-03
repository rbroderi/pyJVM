// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.List;

/**
 * {@code sqlite3.Row} (N6 ticket 6 fills this file with the sequence and mapping methods). Ticket 4 created the class
 * with its constructor only, so that {@code import sqlite3} works ({@code dbapi2.py} registers Row as a Sequence).
 */
final class Sqlite3Row {
    private Sqlite3Row() {}

    static volatile PyClass rowC;

    /** A row's Java state: the values tuple and the cursor's description when the row was made. */
    static final class RowState {
        final PyTuple data;
        final Object description;

        RowState(PyTuple data, Object description) { this.data = data; this.description = description; }
    }

    static PyClass define() {
        PyClass cls = NativeTypes.define("sqlite3", "Row", null);
        PyRuntime.classAddMethodEx(cls, "__new__", Sqlite3Row.class, "rowNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(cls, "__new__", cls.methods.get("__new__").function);
        rowC = cls;
        return cls;
    }

    /** {@code Row(cursor, data, /)}: the clinic checks of {@code row.c}. */
    public static Object rowNew(Object cls, Object args, Object kwargs) {
        List<Object> a = Sqlite3Connection.pos(args);
        Sqlite3Args.noKeywords("Row()", Sqlite3Connection.kw(kwargs));
        Sqlite3Args.positional("Row", a, 2, 2);
        Object cursor = a.get(0);
        if (!(cursor instanceof PyInstance ci && ci.cls.mro.contains(Sqlite3Cursor.cursorC))) {
            throw Sqlite3Args.badArgument("Row", "argument 1", "sqlite3.Cursor", cursor);
        }
        if (!(NativeSubclass.unwrap(a.get(1)) instanceof PyTuple data)) throw Sqlite3Args.badArgument("Row", "argument 2", "tuple", a.get(1));
        Object description = ci.slotValues.get(NativeTypes.STATE) instanceof Sqlite3Cursor.CursorState cs ? cs.description : null;
        PyInstance row = PyInstance.create((PyClass) cls);
        NativeTypes.setState(row, new RowState(data, description));
        return row;
    }
}
