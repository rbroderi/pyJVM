// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.math.BigInteger;

/**
 * Pure helpers of the {@code _socket} module with no OS reference and no FFM: timeout parsing with the texts of the
 * three reference lanes (n3_plan 3.6, 3.8), the {@code timed out} error and CPython's argument-count messages
 * ({@code socket.bind() takes exactly one argument (0 given)} and friends). Used by {@link PosixSocketModule} now;
 * Windows moves onto it in its own later phase (owner decision Q1: no {@code Windows*} file changes in N3).
 */
final class SocketCommon {
    private SocketCommon() {}

    /** Parsed timeouts at or above this many seconds overflow CPython's {@code PyTime_t} (nanoseconds in 63 bits). */
    private static final double MAX_NS = 9.223372036854775807e18;

    /**
     * {@code settimeout}/{@code setdefaulttimeout} argument to nanoseconds: {@code None} is -1 (blocking), 0 is
     * non-blocking, a positive value is rounded up to a whole nanosecond. An int, float or bool is accepted, and an
     * object with {@code __index__} (measured: preferred over {@code __float__} when it has both); from 3.15 also an
     * object with {@code __float__} ({@code Decimal}, {@code Fraction}: CPython 3.15 takes any real number). Any other
     * type is a {@code TypeError} with the lane's text (3.13 "'str' object cannot be interpreted as an integer", 3.14 adds
     * "or float", 3.15 "must be real number, not str"); a negative value is {@code ValueError('Timeout value out of
     * range')}, NaN {@code ValueError('Invalid value NaN (not a number)')}, a value that does not fit
     * {@code OverflowError('timestamp out of range for C PyTime_t')}.
     * <p>The bare type name of the 3.13 and 3.15 texts (CPython's {@code tp_name}) holds for heap classes only: CPython's
     * C types carry their module ({@code 'decimal.Decimal'} on 3.13), and the same classes are heap classes here
     * ({@code _pydecimal}), so pyJVM prints {@code 'Decimal'}. There is no general way to tell which classes are C types
     * in CPython; the difference is pinned in tests/test_posix_socket_core.py.
     */
    static long parseTimeout(Object o) {
        o = NativeSubclass.unwrap(o);
        if (o == null) return -1;
        double d;
        if (o instanceof Double x) d = x;
        else if (o instanceof Boolean b) d = b ? 1.0 : 0.0;
        else if (o instanceof Long n) d = n;
        else if (o instanceof BigInteger big) d = big.doubleValue();
        else if (o instanceof PyInstance i && i.cls.lookupMethod("__index__") != null) d = BuiltinsExtra.rangeIndex(o).doubleValue();
        else if (LangVersion.atLeast(3, 15) && o instanceof PyInstance i && i.cls.lookupMethod("__float__") != null) d = dunderFloat(i);
        else if (LangVersion.atLeast(3, 15)) throw new PyException("TypeError", "must be real number, not " + PyRuntime.typeName(o));
        else if (LangVersion.atLeast(3, 14)) throw new PyException("TypeError", "'" + fullTypeName(o) + "' object cannot be interpreted as an integer or float");
        else throw new PyException("TypeError", "'" + PyRuntime.typeName(o) + "' object cannot be interpreted as an integer");
        if (Double.isNaN(d)) throw new PyException("ValueError", "Invalid value NaN (not a number)");
        if (d < 0) throw new PyException("ValueError", "Timeout value out of range");
        double ns = Math.ceil(d * 1e9);
        if (ns >= MAX_NS) throw new PyException("OverflowError", "timestamp out of range for C PyTime_t");
        return (long) ns;
    }

    /** 3.14's {@code %T}: {@code module.Name} of a class instance, the bare name for builtins and {@code __main__} (measured: 3.13 and 3.15 print the bare name). */
    private static String fullTypeName(Object o) {
        if (o instanceof PyInstance i && i.cls.moduleName != null && !i.cls.moduleName.equals("builtins") && !i.cls.moduleName.equals("__main__"))
            return i.cls.moduleName + "." + i.cls.name;
        return PyRuntime.typeName(o);
    }

    /** {@code __float__()} of a 3.15 real-number timeout ({@code Decimal}, {@code Fraction}): must give a float. */
    private static double dunderFloat(PyInstance i) {
        Object r = NativeSubclass.unwrap(PyRuntime.invoke(i, i.cls.lookupMethod("__float__"), new Object[0]));
        if (r instanceof Double x) return x;
        throw new PyException("TypeError", PyRuntime.typeName(i) + ".__float__() must return a float, not " + PyRuntime.typeName(r));
    }

    /** {@code TimeoutError('timed out')}: {@code args == ('timed out',)}, no errno. */
    static PyException timedOut() { return new PyException("TimeoutError", "timed out"); }

    /** {@code TypeError("<name> takes exactly one argument (<given> given)")}, e.g. {@code socket.bind()}. */
    static PyException takesExactlyOne(String name, int given) {
        return new PyException("TypeError", name + " takes exactly one argument (" + given + " given)");
    }

    /** {@code TypeError("<name> takes no arguments (<given> given)")}, e.g. {@code socket.gettimeout()}. */
    static PyException takesNoArguments(String name, int given) {
        return new PyException("TypeError", name + " takes no arguments (" + given + " given)");
    }

    /** {@code TypeError("<name> takes no keyword arguments")}, e.g. {@code socket.recv()}. */
    static PyException takesNoKeywords(String name) {
        return new PyException("TypeError", name + " takes no keyword arguments");
    }
}
