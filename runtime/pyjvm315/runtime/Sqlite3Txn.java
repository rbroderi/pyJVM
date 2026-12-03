// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_INT;

import java.lang.foreign.FunctionDescriptor;
import java.lang.invoke.MethodHandle;
import java.util.List;
import java.util.Map;

/**
 * Transactions of {@code sqlite3} (N6 ticket 5; CPython's {@code connection.c} {@code commit}, {@code rollback},
 * {@code __enter__}, {@code __exit__}, {@code isolation_level}, {@code autocommit}, {@code in_transaction},
 * {@code total_changes}, and the transaction parts of {@code cursor.c}): the implicit {@code BEGIN} of legacy mode, the
 * {@code COMMIT} before a script, {@code autocommit=False}'s BEGIN at connect and ROLLBACK at close. The hooks are
 * called by {@code Sqlite3Connection} and {@code Sqlite3Cursor} under the connection lock.
 */
final class Sqlite3Txn {
    private Sqlite3Txn() {}

    private static final MethodHandle TOTAL_CHANGES = Sqlite3Native.fn("sqlite3_total_changes", FunctionDescriptor.of(JAVA_INT, ADDRESS));

    /** Adds this file's methods and attributes to Connection (the Cursor needs none). */
    static void install(PyClass connection, PyClass cursor, PyModule module) {
        Class<?> c = Sqlite3Txn.class;
        NativeTypes.methodVarKw(connection, c, "commit", "connCommit", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(connection, c, "rollback", "connRollback", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(connection, c, "__enter__", "connEnter", "self", "args", "kwargs", new PyDict());
        NativeTypes.methodVarKw(connection, c, "__exit__", "connExit", "self", "args", "kwargs", new PyDict());
        Sqlite3Connection.property(connection, "isolation_level", (a, k) -> getIsolationLevel(a.get(0)), (a, k) -> {
            setIsolationLevel(a.get(0), a.get(1));
            return null;
        }, "cannot delete attribute");
        Sqlite3Connection.property(connection, "autocommit", (a, k) -> getAutocommit(a.get(0)), (a, k) -> {
            setAutocommit(a.get(0), a.get(1));
            return null;
        }, "cannot delete autocommit attribute");
        String inTx = "attribute 'in_transaction' of 'sqlite3.Connection' objects is not writable";
        Sqlite3Connection.property(connection, "in_transaction", (a, k) -> getInTransaction(a.get(0)), (a, k) -> { throw new PyException("AttributeError", inTx); }, inTx);
        String total = "attribute 'total_changes' of 'sqlite3.Connection' objects is not writable";
        Sqlite3Connection.property(connection, "total_changes", (a, k) -> getTotalChanges(a.get(0)), (a, k) -> { throw new PyException("AttributeError", total); }, total);
    }

    // ---- hooks ---------------------------------------------------------------------------------------------------------

    /** After a successful open in {@code Connection.__init__}, under the lock: {@code autocommit=False} begins here. */
    static void afterOpen(Sqlite3Connection.ConnState c) {
        if (c.autocommit == Sqlite3Connection.AUTOCOMMIT_DISABLED) Sqlite3Statement.exec(c.d, "BEGIN");
    }

    /** Before {@code close()} closes the handle, under the lock; a returned error is raised after the close ({@code connection_close}). */
    static PyException beforeClose(Sqlite3Connection.ConnState c) {
        if (c.autocommit == Sqlite3Connection.AUTOCOMMIT_DISABLED && c.d.db != null && c.inTransaction()) {
            try {
                Sqlite3Statement.exec(c.d, "ROLLBACK");
            } catch (PyException e) {
                return e;
            }
        }
        return null;
    }

    /**
     * In {@code execute} after the reset and before the first bind: legacy mode begins a transaction before a DML statement
     * when {@code isolation_level} is not None and none is open ({@code begin_transaction}; the text is {@code "BEGIN "}
     * plus the level). An error is raised and the statement does not run.
     */
    static void beforeExecute(Sqlite3Connection.ConnState c, Sqlite3Statement.StmtState s) {
        if (c.autocommit == Sqlite3Connection.LEGACY && c.isolationLevel != null && s.isDml && !c.inTransaction()) {
            Sqlite3Statement.exec(c.d, "BEGIN " + c.isolationLevel);
        }
    }

    /** In {@code executescript} before the first statement: legacy mode commits an open transaction. */
    static void beforeScript(Sqlite3Connection.ConnState c) {
        if (c.autocommit == Sqlite3Connection.LEGACY && c.inTransaction()) Sqlite3Statement.exec(c.d, "COMMIT");
    }

    // ---- commit, rollback, context manager -------------------------------------------------------------------------------

    /** {@code pysqlite_connection_commit_impl}: thread check, closed check, then the mode's statements. */
    static void commit(Object self) {
        Sqlite3Connection.ConnState c = Sqlite3Connection.conn(self);
        c.checkThread();
        c.d.lock.lock();
        try {
            c.checkOpen();
            if (c.autocommit == Sqlite3Connection.LEGACY) {
                if (c.inTransaction()) Sqlite3Statement.exec(c.d, "COMMIT");
            } else if (c.autocommit == Sqlite3Connection.AUTOCOMMIT_DISABLED) {
                Sqlite3Statement.exec(c.d, "COMMIT");
                Sqlite3Statement.exec(c.d, "BEGIN");
            }
        } finally {
            c.d.lock.unlock();
        }
    }

    /** {@code pysqlite_connection_rollback_impl}. */
    static void rollback(Object self) {
        Sqlite3Connection.ConnState c = Sqlite3Connection.conn(self);
        c.checkThread();
        c.d.lock.lock();
        try {
            c.checkOpen();
            if (c.autocommit == Sqlite3Connection.LEGACY) {
                if (c.inTransaction()) Sqlite3Statement.exec(c.d, "ROLLBACK");
            } else if (c.autocommit == Sqlite3Connection.AUTOCOMMIT_DISABLED) {
                Sqlite3Statement.exec(c.d, "ROLLBACK");
                Sqlite3Statement.exec(c.d, "BEGIN");
            }
        } finally {
            c.d.lock.unlock();
        }
    }

    public static Object connCommit(Object self, Object args, Object kwargs) {
        Sqlite3Connection.noArgs("Connection.commit()", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs));
        commit(self);
        return null;
    }

    public static Object connRollback(Object self, Object args, Object kwargs) {
        Sqlite3Connection.noArgs("Connection.rollback()", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs));
        rollback(self);
        return null;
    }

    /** {@code __enter__}: only the closed check (no thread check); returns the connection. */
    public static Object connEnter(Object self, Object args, Object kwargs) {
        Sqlite3Connection.noArgs("Connection.__enter__()", Sqlite3Connection.pos(args), Sqlite3Connection.kw(kwargs));
        Sqlite3Connection.ConnState c = Sqlite3Connection.conn(self);
        c.d.lock.lock();
        try {
            c.checkOpen();
        } finally {
            c.d.lock.unlock();
        }
        return self;
    }

    /**
     * {@code __exit__}: commit when the three arguments are all None, else roll back and return False. A failed commit
     * tries a rollback to unlock the database; if that fails too, its error carries the commit's as context.
     */
    public static Object connExit(Object self, Object args, Object kwargs) {
        List<Object> a = Sqlite3Connection.pos(args);
        Map<Object, Object> k = Sqlite3Connection.kw(kwargs);
        Sqlite3Args.noKeywords("Connection.__exit__()", k);
        Sqlite3Args.positional("__exit__", a, 3, 3);
        if (a.get(0) == null && a.get(1) == null && a.get(2) == null) {
            try {
                commit(self);
            } catch (PyException commitFailure) {
                try {
                    rollback(self);
                } catch (PyException rollbackFailure) {
                    throw Sqlite3Statement.chained(rollbackFailure, commitFailure);
                }
                throw commitFailure;
            }
        } else {
            rollback(self);
        }
        return Boolean.FALSE;
    }

    // ---- attributes ------------------------------------------------------------------------------------------------------

    /** {@code isolation_level} getter: closed check only. */
    static Object getIsolationLevel(Object self) {
        Sqlite3Connection.ConnState c = Sqlite3Connection.conn(self);
        c.d.lock.lock();
        try {
            c.checkOpen();
            return c.isolationLevel;
        } finally {
            c.d.lock.unlock();
        }
    }

    /**
     * {@code isolation_level} setter: None stores None and then commits ({@code commit_impl}: thread and closed checks, and
     * an error leaves the level None); a string is converted and stored with no thread or closed check, as in CPython.
     */
    static void setIsolationLevel(Object self, Object value) {
        if (value == null) {
            Sqlite3Connection.ConnState c = Sqlite3Connection.conn(self);
            c.isolationLevel = null;
            commit(self);
            return;
        }
        // CPython runs only the converter for a non-None value: no init, thread or closed check. On an uninitialised
        // Connection there is no state to hold the value, so a valid value is dropped without error.
        String level = Sqlite3Connection.isolationLevel(value);
        if (self instanceof PyInstance i && i.slotValues.get(NativeTypes.STATE) instanceof Sqlite3Connection.ConnState c) {
            c.isolationLevel = level;
        }
    }

    /** {@code autocommit} getter: thread check, then closed check; True, False or -1. */
    static Object getAutocommit(Object self) {
        Sqlite3Connection.ConnState c = Sqlite3Connection.conn(self);
        c.checkThread();
        c.d.lock.lock();
        try {
            c.checkOpen();
            if (c.autocommit == Sqlite3Connection.AUTOCOMMIT_ENABLED) return Boolean.TRUE;
            if (c.autocommit == Sqlite3Connection.AUTOCOMMIT_DISABLED) return Boolean.FALSE;
            return (long) Sqlite3Connection.LEGACY;
        } finally {
            c.d.lock.unlock();
        }
    }

    /**
     * {@code autocommit} setter: thread and closed checks, the converter, then the switch: to True commits an open
     * transaction, to False begins one when none is open. The new mode is stored before the statement runs.
     */
    static void setAutocommit(Object self, Object value) {
        Sqlite3Connection.ConnState c = Sqlite3Connection.conn(self);
        c.checkThread();
        c.d.lock.lock();
        try {
            c.checkOpen();
            c.autocommit = Sqlite3Connection.autocommit(value);
            if (c.autocommit == Sqlite3Connection.AUTOCOMMIT_ENABLED) {
                if (c.inTransaction()) Sqlite3Statement.exec(c.d, "COMMIT");
            } else if (c.autocommit == Sqlite3Connection.AUTOCOMMIT_DISABLED) {
                if (!c.inTransaction()) Sqlite3Statement.exec(c.d, "BEGIN");
            }
        } finally {
            c.d.lock.unlock();
        }
    }

    /** {@code in_transaction}: closed check only; {@code !sqlite3_get_autocommit(db)}. */
    static Object getInTransaction(Object self) {
        Sqlite3Connection.ConnState c = Sqlite3Connection.conn(self);
        c.d.lock.lock();
        try {
            c.checkOpen();
            return c.inTransaction();
        } finally {
            c.d.lock.unlock();
        }
    }

    /** {@code total_changes}: closed check only; {@code sqlite3_total_changes(db)}. */
    static Object getTotalChanges(Object self) {
        Sqlite3Connection.ConnState c = Sqlite3Connection.conn(self);
        c.d.lock.lock();
        try {
            c.checkOpen();
            return (long) totalChanges(c);
        } finally {
            c.d.lock.unlock();
        }
    }

    private static int totalChanges(Sqlite3Connection.ConnState c) {
        try {
            return (int) TOTAL_CHANGES.invokeExact(c.d.db);
        } catch (Throwable t) {
            throw Sqlite3Native.rethrow(t);
        }
    }
}
