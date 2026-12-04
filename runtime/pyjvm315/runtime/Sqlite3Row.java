// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.math.BigInteger;
import java.util.List;

/**
 * {@code sqlite3.Row} (CPython's {@code row.c}): an immutable sequence of the row's values that also indexes by column
 * name (ASCII case-insensitively), compares and hashes by description and data. Ticket 4 created the class with its
 * constructor so that {@code import sqlite3} works ({@code dbapi2.py} registers Row as a Sequence); ticket 6 adds the rest.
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
        Class<?> c = Sqlite3Row.class;
        PyClass cls = NativeTypes.define("sqlite3", "Row", null);
        PyRuntime.classAddMethodEx(cls, "__new__", c, "rowNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(cls, "__new__", cls.methods.get("__new__").function);
        NativeTypes.method(cls, c, "keys", "rowKeys", "self");
        NativeTypes.method(cls, c, "__len__", "rowLen", "self");
        NativeTypes.method(cls, c, "__getitem__", "rowGetitem", "self,idx");
        NativeTypes.method(cls, c, "__iter__", "rowIter", "self");
        NativeTypes.method(cls, c, "__hash__", "rowHash", "self");
        NativeTypes.method(cls, c, "__eq__", "rowEq", "self,other");
        NativeTypes.method(cls, c, "__ne__", "rowNe", "self,other");
        NativeTypes.method(cls, c, "__lt__", "rowOrdered", "self,other");
        NativeTypes.method(cls, c, "__le__", "rowOrdered", "self,other");
        NativeTypes.method(cls, c, "__gt__", "rowOrdered", "self,other");
        NativeTypes.method(cls, c, "__ge__", "rowOrdered", "self,other");
        NativeTypes.noPickle(cls, true);
        rowC = cls;
        return cls;
    }

    private static RowState row(Object self) { return NativeTypes.state(self, RowState.class, "sqlite3.Row"); }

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

    public static Object rowLen(Object self) { return (long) row(self).data.items.size(); }

    public static Object rowIter(Object self) { return PyRuntime.iter(row(self).data); }

    /** {@code Row.keys()}: the description's column names, {@code []} without a description. */
    public static Object rowKeys(Object self) {
        RowState r = row(self);
        List<Object> keys = new java.util.ArrayList<>();
        if (r.description instanceof PyTuple d) {
            for (Object entry : d.items) keys.add(((PyTuple) entry).items.get(0));
        }
        return keys;
    }

    /** {@code pysqlite_row_subscript}: an int index (negative counts from the end), a column name, or a slice of the data. */
    public static Object rowGetitem(Object self, Object idx) {
        RowState r = row(self);
        Object u = NativeSubclass.unwrap(idx);
        if (u instanceof Long || u instanceof Boolean || u instanceof BigInteger) {
            BigInteger b = u instanceof Long l ? BigInteger.valueOf(l) : u instanceof Boolean flag ? (flag ? BigInteger.ONE : BigInteger.ZERO) : (BigInteger) u;
            if (b.bitLength() > 63) throw new PyException("IndexError", "cannot fit '" + PyRuntime.typeName(idx) + "' into an index-sized integer");
            return item(r.data, b.longValue());
        }
        if (u instanceof String key) {
            if (!(r.description instanceof PyTuple d)) throw new PyException("IndexError", "No item with key " + PyRuntime.pyRepr(idx));
            for (int i = 0; i < d.items.size(); i++) {
                Object name = ((PyTuple) d.items.get(i)).items.get(0);
                if (equalIgnoreCase(key, name)) return item(r.data, i);
            }
            throw new PyException("IndexError", "No item with that key");
        }
        if (idx instanceof PySlice sl) {
            if (sl.step instanceof Long z && z == 0L) throw new PyException("ValueError", "slice step cannot be zero");
            return PyRuntime.getitem(r.data, idx);
        }
        throw new PyException("IndexError", "Index must be int or string");
    }

    /** {@code PyTuple_GetItem} after the negative-index adjustment of {@code pysqlite_row_subscript}. */
    private static Object item(PyTuple data, long idx) {
        int n = data.items.size();
        if (idx < 0) idx += n;
        if (idx < 0 || idx >= n) throw new PyException("IndexError", "tuple index out of range");
        return data.items.get((int) idx);
    }

    /** {@code equal_ignore_case}: equal, or both ASCII and equal after lower-casing ASCII letters only. */
    private static boolean equalIgnoreCase(String left, Object right) {
        if (PyRuntime.truth(PyRuntime.eq(left, right))) return true;
        if (!(NativeSubclass.unwrap(right) instanceof String r) || left.length() != r.length()) return false;
        for (int i = 0; i < left.length(); i++) {
            char x = left.charAt(i), y = r.charAt(i);
            if (x > 127 || y > 127) return false;
            if (x >= 'A' && x <= 'Z') x += 'a' - 'A';
            if (y >= 'A' && y <= 'Z') y += 'a' - 'A';
            if (x != y) return false;
        }
        return true;
    }

    /** {@code hash(description) ^ hash(data)}. */
    public static Object rowHash(Object self) {
        RowState r = row(self);
        long h = ((Number) PyRuntime.hash(r.description)).longValue() ^ ((Number) PyRuntime.hash(r.data)).longValue();
        return h == -1L ? -2L : h;
    }

    public static Object rowEq(Object self, Object other) { return compare(self, other, true); }

    public static Object rowNe(Object self, Object other) { return compare(self, other, false); }

    /** {@code pysqlite_row_richcompare} for == and !=: Rows with equal descriptions compare their data, others are unequal. */
    private static Object compare(Object self, Object other, boolean eq) {
        RowState r = row(self);
        if (!(other instanceof PyInstance oi && oi.cls.mro.contains(rowC) && oi.slotValues.get(NativeTypes.STATE) instanceof RowState o)) {
            return PyRuntime.NOT_IMPLEMENTED;
        }
        if (PyRuntime.truth(PyRuntime.eq(r.description, o.description))) return eq ? PyRuntime.eq(r.data, o.data) : PyRuntime.ne(r.data, o.data);
        return !eq;
    }

    /** {@code <}, {@code <=}, {@code >} and {@code >=} are not supported: NotImplemented, so the operators raise TypeError. */
    public static Object rowOrdered(Object self, Object other) { return PyRuntime.NOT_IMPLEMENTED; }
}
