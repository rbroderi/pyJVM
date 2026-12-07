// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.math.BigInteger;
import java.util.List;
import java.util.Map;

/**
 * Methods of {@code slice} objects. {@code slice.indices(length)} is CPython's {@code _PySlice_GetLongIndices}: the
 * arithmetic is done on arbitrary integers, so a huge start, stop, step or length gives CPython's result, and the checks run in
 * CPython's order (length, step, step zero, start, stop). Pure Java, portable.
 */
final class SliceMethods {
    private SliceMethods() {}

    /** The bound {@code indices} method of {@code slice}: what {@code slice.indices} answers. */
    static Object boundIndices(PySlice slice) {
        return new NativeFunction("indices", (args, kwargs) -> indices(slice, args, kwargs));
    }

    /** The {@link TypeSlots} entry: {@code slice.indices(...)} called as a method; any other name keeps the old AttributeError. */
    static Object call(Object self, String name, Object[] args) {
        if (name.equals("indices")) return indices((PySlice) self, java.util.Arrays.asList(args), null);
        throw new PyException("AttributeError", "'" + PyRuntime.typeName(self) + "' object has no attribute '" + name + "'");
    }

    static Object indices(PySlice slice, List<Object> args, Map<Object, Object> kwargs) {
        if (kwargs != null && !kwargs.isEmpty()) throw new PyException("TypeError", "slice.indices() takes no keyword arguments");
        if (args.size() != 1) throw new PyException("TypeError", "slice.indices() takes exactly one argument (" + args.size() + " given)");
        BigInteger length = BuiltinsExtra.rangeIndex(args.get(0));
        if (length.signum() < 0) throw new PyException("ValueError", "length should not be negative");
        BigInteger step = slice.step == null ? BigInteger.ONE : bound(slice.step);
        if (step.signum() == 0) throw new PyException("ValueError", "slice step cannot be zero");
        boolean down = step.signum() < 0;
        BigInteger lower = down ? BigInteger.ONE.negate() : BigInteger.ZERO;
        BigInteger upper = down ? length.subtract(BigInteger.ONE) : length;
        BigInteger start = limit(slice.start, down ? upper : lower, lower, upper, length);
        BigInteger stop = limit(slice.stop, down ? lower : upper, lower, upper, length);
        PyTuple out = new PyTuple();
        out.items.add(PyRuntime.compact(start));
        out.items.add(PyRuntime.compact(stop));
        out.items.add(PyRuntime.compact(step));
        return out;
    }

    /** One slice bound: None gives {@code none}, else the index value, counted from the end when negative and clamped to [lower, upper]. */
    private static BigInteger limit(Object value, BigInteger none, BigInteger lower, BigInteger upper, BigInteger length) {
        if (value == null) return none;
        BigInteger v = bound(value);
        if (v.signum() < 0) {
            v = v.add(length);
            return v.compareTo(lower) < 0 ? lower : v;
        }
        return v.compareTo(upper) > 0 ? upper : v;
    }

    /** An int or an object with {@code __index__}; anything else is the TypeError of slice bounds. */
    private static BigInteger bound(Object value) {
        Object v = NativeSubclass.indexValue(value);
        boolean index = PyRuntime.isIntLike(v) || v instanceof PyInstance p && p.cls.lookupMethod("__index__") != null;
        if (!index) throw new PyException("TypeError", "slice indices must be integers or None or have an __index__ method");
        return BuiltinsExtra.rangeIndex(value);
    }
}
