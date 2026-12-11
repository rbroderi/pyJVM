// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.math.BigDecimal;
import java.math.BigInteger;
import java.util.List;
import java.util.function.DoubleBinaryOperator;
import java.util.function.DoubleUnaryOperator;

/**
 * {@code math}. Functions follow CPython's argument handling (ints, bools, floats and objects with {@code __float__}),
 * its error classes ({@code ValueError: math domain error}, {@code OverflowError: math range error}) and its integer
 * results. {@code erf}, {@code erfc}, {@code gamma} and {@code lgamma} raise NotImplementedError: they need a
 * correctly rounded special-function implementation that is not written yet.
 */
public final class MathModule {
    private MathModule() {}

    private static double num(Object o) {
        if (o instanceof Double d) return d;
        if (o instanceof Long l) return l;
        if (o instanceof Boolean b) return b ? 1 : 0;
        if (o instanceof BigInteger b) return IntFloat.toDouble(b);
        if (o instanceof PyInstance i && i.payload != null) return num(i.payload);
        if (o == null || o instanceof String) throw new PyException("TypeError", "must be real number, not " + PyRuntime.typeName(o));
        Object f = PyRuntime.float_(o);
        if (f instanceof Double d) return d;
        throw new PyException("TypeError", "must be real number, not " + PyRuntime.typeName(o));
    }

    private static BigInteger integer(Object o) {
        if (o instanceof Long l) return BigInteger.valueOf(l);
        if (o instanceof BigInteger b) return b;
        if (o instanceof Boolean b) return b ? BigInteger.ONE : BigInteger.ZERO;
        if (o instanceof PyInstance i && i.payload != null) return integer(i.payload);
        throw new PyException("TypeError", "'" + PyRuntime.typeName(o) + "' object cannot be interpreted as an integer");
    }

    private static Object norm(BigInteger b) { return b.bitLength() < 64 ? (Object) b.longValue() : b; }

    private static double check(double result, double... inputs) {
        if (Double.isNaN(result)) {
            for (double in : inputs) if (Double.isNaN(in)) return result;
            throw new PyException("ValueError", "math domain error");
        }
        if (Double.isInfinite(result)) {
            for (double in : inputs) if (Double.isInfinite(in)) return result;
            throw new PyException("OverflowError", "math range error");
        }
        return result;
    }

    private static void def1(PyModule m, String name, DoubleUnaryOperator op) {
        NativeTypes.fn(m, name, (a, k) -> {
            if (a.size() != 1 || !k.isEmpty()) throw new PyException("TypeError", name + "() takes exactly one argument (" + a.size() + " given)");
            double x = num(a.get(0));
            return check(op.applyAsDouble(x), x);
        });
    }

    private static void def2(PyModule m, String name, DoubleBinaryOperator op) {
        NativeTypes.fn(m, name, (a, k) -> {
            if (a.size() != 2 || !k.isEmpty()) throw new PyException("TypeError", name + " expected 2 arguments, got " + a.size());
            double x = num(a.get(0)), y = num(a.get(1));
            return check(op.applyAsDouble(x, y), x, y);
        });
    }

    private static void domain1(PyModule m, String name, DoubleUnaryOperator op, java.util.function.DoublePredicate valid) {
        NativeTypes.fn(m, name, (a, k) -> {
            if (a.size() != 1 || !k.isEmpty()) throw new PyException("TypeError", name + "() takes exactly one argument (" + a.size() + " given)");
            double x = num(a.get(0));
            if (!Double.isNaN(x) && !valid.test(x)) throw new PyException("ValueError", "math domain error");
            return check(op.applyAsDouble(x), x);
        });
    }

    /** The ValueError of log, log2 and log10 for a value that is not positive: 3.13 "math domain error"; 3.14+ "expected a positive input" (", got x" for a float). */
    private static PyException logDomain(Object arg, double x) {
        if (!LangVersion.atLeast(3, 14)) return new PyException("ValueError", "math domain error");
        Object v = arg instanceof PyInstance i && i.payload != null ? i.payload : arg;
        return new PyException("ValueError", PyRuntime.isIntLike(v) ? "expected a positive input" : "expected a positive input, got " + PyRuntime.shortestFloat(x));
    }

    /** log of an int that does not fit a float: kind 0 natural, 1 base 2, 2 base 10; null for any other argument. */
    private static Double hugeLog(Object arg, int kind) {
        Object v = arg instanceof PyInstance i && i.payload != null ? i.payload : arg;
        if (!(v instanceof BigInteger b) || b.bitLength() < 1024) return null;
        if (b.bitLength() == 1024 && !Double.isInfinite(b.doubleValue())) return null;
        if (b.signum() <= 0) throw logDomain(arg, 0.0);
        int e = b.bitLength();
        double m = b.shiftRight(e - 53).doubleValue() / 0x1p53;   // frexp: m in [0.5, 1)
        return switch (kind) {
            case 1 -> Math.log(m) / Math.log(2) + e;
            case 2 -> Math.log10(m) + e * Math.log10(2);
            default -> Math.log(m) + e * Math.log(2);
        };
    }

    private static void logBase(PyModule m, String name, int kind, DoubleUnaryOperator op) {
        NativeTypes.fn(m, name, (a, k) -> {
            if (a.size() != 1 || !k.isEmpty()) throw new PyException("TypeError", name + "() takes exactly one argument (" + a.size() + " given)");
            Double huge = hugeLog(a.get(0), kind);
            if (huge != null) return huge;
            double x = num(a.get(0));
            if (!Double.isNaN(x) && !(x > 0)) throw logDomain(a.get(0), x);
            return check(op.applyAsDouble(x), x);
        });
    }

    private static Object log(Object arg) {
        Double huge = hugeLog(arg, 0);
        if (huge != null) return huge;
        double x = num(arg);
        if (x <= 0) throw logDomain(arg, x);
        return Math.log(x);
    }

    static synchronized PyModule create() {
        PyModule m = new PyModule("math", "pyjvm315.runtime.MathModule");
        m.attrs.put("pi", Math.PI);
        m.attrs.put("e", Math.E);
        m.attrs.put("tau", 2 * Math.PI);
        m.attrs.put("inf", Double.POSITIVE_INFINITY);
        m.attrs.put("nan", Double.NaN);

        def1(m, "exp", Math::exp);
        def1(m, "expm1", Math::expm1);
        def1(m, "exp2", x -> Math.pow(2, x));
        def1(m, "sin", Math::sin);
        def1(m, "cos", Math::cos);
        def1(m, "tan", Math::tan);
        def1(m, "atan", Math::atan);
        def1(m, "sinh", Math::sinh);
        def1(m, "cosh", Math::cosh);
        def1(m, "tanh", Math::tanh);
        def1(m, "asinh", x -> Double.isInfinite(x) ? x : Math.log(x + Math.sqrt(x * x + 1)));
        def1(m, "cbrt", Math::cbrt);
        def1(m, "fabs", Math::abs);
        def1(m, "degrees", Math::toDegrees);
        def1(m, "radians", Math::toRadians);
        domain1(m, "sqrt", Math::sqrt, x -> x >= 0);
        domain1(m, "asin", Math::asin, x -> x >= -1 && x <= 1);
        domain1(m, "acos", Math::acos, x -> x >= -1 && x <= 1);
        domain1(m, "acosh", x -> Math.log(x + Math.sqrt(x * x - 1)), x -> x >= 1);
        domain1(m, "atanh", x -> 0.5 * Math.log((1 + x) / (1 - x)), x -> x > -1 && x < 1);
        logBase(m, "log2", 1, x -> Double.isFinite(x) && x >= Double.MIN_NORMAL && x == Math.scalb(1.0, Math.getExponent(x)) ? Math.getExponent(x) : Math.log(x) / Math.log(2));
        logBase(m, "log10", 2, Math::log10);
        domain1(m, "log1p", Math::log1p, x -> x > -1);
        def2(m, "atan2", Math::atan2);
        def2(m, "copysign", Math::copySign);
        def2(m, "hypot", Math::hypot);
        def2(m, "nextafter", (x, y) -> x == y ? y : Math.nextAfter(x, y));
        NativeTypes.fn(m, "fmod", (a, k) -> {
            double x = num(a.get(0)), y = num(a.get(1));
            if (Double.isInfinite(x) && !Double.isNaN(y) || y == 0 && !Double.isNaN(x)) throw new PyException("ValueError", "math domain error");
            return x % y;
        });
        NativeTypes.fn(m, "remainder", (a, k) -> {
            double x = num(a.get(0)), y = num(a.get(1));
            if (Double.isInfinite(x) && !Double.isNaN(y) || y == 0 && !Double.isNaN(x)) throw new PyException("ValueError", "math domain error");
            return Math.IEEEremainder(x, y);
        });
        NativeTypes.fn(m, "pow", (a, k) -> {
            double x = num(a.get(0)), y = num(a.get(1));
            if (x == 0 && y < 0 && !Double.isInfinite(y)) throw new PyException("ValueError", "math domain error");
            if (x < 0 && !Double.isInfinite(x) && y != Math.rint(y) && !Double.isInfinite(y)) throw new PyException("ValueError", "math domain error");
            return check(Math.pow(x, y), x, y);
        });
        NativeTypes.fn(m, "log", (a, k) -> {
            if (a.isEmpty() || a.size() > 2) throw new PyException("TypeError", "log expected at least 1 argument, got " + a.size());
            Object lx = log(a.get(0));
            if (a.size() == 1) return lx;
            Object lb = log(a.get(1));
            double d = (Double) lb;
            if (d == 0) throw new PyException("ZeroDivisionError", "division by zero");
            return (Double) lx / d;
        });
        NativeTypes.fn(m, "floor", (a, k) -> roundInt(a, true));
        NativeTypes.fn(m, "ceil", (a, k) -> roundInt(a, false));
        NativeTypes.fn(m, "trunc", (a, k) -> {
            Object o = a.get(0);
            if (o instanceof Long || o instanceof BigInteger || o instanceof Boolean) return norm(integer(o));
            if (o instanceof PyInstance) { Object r = PyRuntime.callMethod(o, "__trunc__", new Object[0]); return r; }
            double x = num(o);
            return doubleToInt(x < 0 ? Math.ceil(x) : Math.floor(x));
        });
        NativeTypes.fn(m, "isnan", (a, k) -> Double.isNaN(num(a.get(0))));
        NativeTypes.fn(m, "isinf", (a, k) -> Double.isInfinite(num(a.get(0))));
        NativeTypes.fn(m, "isfinite", (a, k) -> { double x = num(a.get(0)); return !Double.isNaN(x) && !Double.isInfinite(x); });
        NativeTypes.fn(m, "isclose", (a, k) -> {
            double x = num(a.get(0)), y = num(a.get(1));
            double rel = k.containsKey("rel_tol") ? num(k.get("rel_tol")) : 1e-9, abs = k.containsKey("abs_tol") ? num(k.get("abs_tol")) : 0.0;
            if (rel < 0 || abs < 0) throw new PyException("ValueError", "tolerances must be non-negative");
            if (x == y) return true;
            if (Double.isInfinite(x) || Double.isInfinite(y)) return false;
            double diff = Math.abs(x - y);
            return diff <= Math.abs(rel * y) || diff <= Math.abs(rel * x) || diff <= abs;
        });
        NativeTypes.fn(m, "modf", (a, k) -> {
            double x = num(a.get(0));
            if (Double.isInfinite(x)) return NativeTypes.tuple(Math.copySign(0.0, x), x);
            double whole = x < 0 ? Math.ceil(x) : Math.floor(x);
            return NativeTypes.tuple(Math.copySign(x - whole, x), whole);
        });
        NativeTypes.fn(m, "frexp", (a, k) -> {
            double x = num(a.get(0));
            if (x == 0 || Double.isNaN(x) || Double.isInfinite(x)) return NativeTypes.tuple(x, 0L);
            int exp = Math.getExponent(x) + 1;
            if (exp < Double.MIN_EXPONENT) { double scaled = x * 0x1p54; exp = Math.getExponent(scaled) + 1 - 54; return NativeTypes.tuple(x / Math.scalb(1.0, exp), (long) exp); }
            return NativeTypes.tuple(x / Math.scalb(1.0, exp), (long) exp);
        });
        NativeTypes.fn(m, "ldexp", (a, k) -> {
            double x = num(a.get(0));
            BigInteger e = integer(a.get(1));
            int exp = e.bitLength() > 31 ? (e.signum() < 0 ? -100000 : 100000) : e.intValue();
            return check(Math.scalb(x, exp), x);
        });
        NativeTypes.fn(m, "ulp", (a, k) -> { double x = num(a.get(0)); return Double.isInfinite(x) ? Double.POSITIVE_INFINITY : Math.ulp(x); });
        NativeTypes.fn(m, "fsum", (a, k) -> fsum(a.get(0)));
        NativeTypes.fn(m, "prod", (a, k) -> {
            Object result = k.containsKey("start") ? k.get("start") : (Object) 1L;
            Object source = PyRuntime.iter(a.get(0));
            while (true) {
                try { result = PyRuntime.mul(result, PyLazyIterator.pull(source)); } catch (java.util.NoSuchElementException end) { return result; }
            }
        });
        NativeTypes.fn(m, "sumprod", MathModule::sumprod);
        NativeTypes.fn(m, "dist", (a, k) -> {
            List<Object> p = drain(a.get(0)), q = drain(a.get(1));
            if (p.size() != q.size()) throw new PyException("ValueError", "both points must have the same number of dimensions");
            double sum = 0;
            for (int i = 0; i < p.size(); i++) { double d = num(p.get(i)) - num(q.get(i)); sum += d * d; }
            return Math.sqrt(sum);
        });
        NativeTypes.fn(m, "hypot", (a, k) -> {
            double sum = 0, scale = 0;
            for (Object o : a) scale = Math.max(scale, Math.abs(num(o)));
            if (scale == 0 || Double.isInfinite(scale) || Double.isNaN(scale)) return scale;
            for (Object o : a) { double v = num(o) / scale; sum += v * v; }
            return scale * Math.sqrt(sum);
        });
        NativeTypes.fn(m, "factorial", (a, k) -> {
            BigInteger n = integer(a.get(0));
            if (n.signum() < 0) throw new PyException("ValueError", "factorial() not defined for negative values");
            BigInteger r = BigInteger.ONE;
            for (long i = 2; i <= n.longValueExact(); i++) r = r.multiply(BigInteger.valueOf(i));
            return norm(r);
        });
        NativeTypes.fn(m, "gcd", (a, k) -> { BigInteger r = BigInteger.ZERO; for (Object o : a) r = r.gcd(integer(o)); return norm(r); });
        NativeTypes.fn(m, "lcm", (a, k) -> {
            BigInteger r = BigInteger.ONE;
            for (Object o : a) {
                BigInteger v = integer(o).abs();
                if (v.signum() == 0) return 0L;
                r = r.multiply(v).divide(r.gcd(v));
            }
            return norm(r);
        });
        NativeTypes.fn(m, "isqrt", (a, k) -> {
            BigInteger n = integer(a.get(0));
            if (n.signum() < 0) throw new PyException("ValueError", "isqrt() argument must be nonnegative");
            return norm(n.sqrt());
        });
        NativeTypes.fn(m, "comb", (a, k) -> {
            BigInteger n = integer(a.get(0)), r = integer(a.get(1));
            if (n.signum() < 0) throw new PyException("ValueError", "n must be a non-negative integer");
            if (r.signum() < 0) throw new PyException("ValueError", "k must be a non-negative integer");
            if (r.compareTo(n) > 0) return 0L;
            r = r.min(n.subtract(r));
            BigInteger out = BigInteger.ONE;
            for (long i = 1; i <= r.longValueExact(); i++) out = out.multiply(n.subtract(BigInteger.valueOf(i - 1))).divide(BigInteger.valueOf(i));
            return norm(out);
        });
        NativeTypes.fn(m, "perm", (a, k) -> {
            BigInteger n = integer(a.get(0));
            BigInteger r = a.size() > 1 && a.get(1) != null ? integer(a.get(1)) : n;
            if (n.signum() < 0) throw new PyException("ValueError", "n must be a non-negative integer");
            if (r.signum() < 0) throw new PyException("ValueError", "k must be a non-negative integer");
            if (r.compareTo(n) > 0) return 0L;
            BigInteger out = BigInteger.ONE;
            for (long i = 0; i < r.longValueExact(); i++) out = out.multiply(n.subtract(BigInteger.valueOf(i)));
            return norm(out);
        });
        for (String unimplemented : new String[]{"erf", "erfc", "gamma", "lgamma"}) {
            NativeTypes.fn(m, unimplemented, (a, k) -> { throw new PyException("NotImplementedError", "math." + unimplemented + " is not implemented"); });
        }
        return m;
    }

    /** Width of a C long: CPython's sumprod integer accumulator is a C long, 32 bits on Windows and 64 on Linux. */
    private static final boolean CLONG32 = ImportSupport.WINDOWS;
    private static final Object SP_END = new Object();

    private static Object spPull(Object it) {
        try { return PyLazyIterator.pull(it); } catch (java.util.NoSuchElementException end) { return SP_END; }
    }

    /** True when an exact int operand is a C long. */
    private static boolean spFitsLong(Object o) {
        if (!(o instanceof Long l)) return false;
        return !CLONG32 || (l >= Integer.MIN_VALUE && l <= Integer.MAX_VALUE);
    }

    /** The int path step: adds p*q into acc[0] when both operands, the product and the sum fit a C long. */
    private static boolean spIntStep(long[] acc, Object x, Object y) {
        if (!spFitsLong(x) || !spFitsLong(y)) return false;
        long a = (Long) x, b = (Long) y, prod;
        if (CLONG32) {
            prod = a * b;
            if (prod < Integer.MIN_VALUE || prod > Integer.MAX_VALUE) return false;
            long sum = acc[0] + prod;
            if (sum < Integer.MIN_VALUE || sum > Integer.MAX_VALUE) return false;
            acc[0] = sum;
            return true;
        }
        long hi = Math.multiplyHigh(a, b);
        prod = a * b;
        if (!((hi == 0 && prod >= 0) || (hi == -1 && prod < 0))) return false;
        long sum = acc[0] + prod;
        if (((acc[0] ^ sum) & (prod ^ sum)) < 0) return false;
        acc[0] = sum;
        return true;
    }

    /** An exact int or bool as a double; infinity means the int is too large for a double (conversion overflow). */
    private static double spToDouble(Object o) {
        if (o instanceof Boolean b) return b ? 1.0 : 0.0;
        if (o instanceof Long l) return (double) l;
        return ((BigInteger) o).doubleValue();
    }

    private static boolean spIsInt(Object o) { return o instanceof Long || o instanceof BigInteger || o instanceof Boolean; }

    /** The float path step: acc = (hi, lo, tiny); adds x*y when the pair is float/float, float/int or int/float. */
    private static boolean spFloatStep(double[] acc, Object p, Object q) {
        double x, y;
        if (p instanceof Double a && q instanceof Double b) { x = a; y = b; }
        else if (p instanceof Double a && spIsInt(q)) { x = a; y = spToDouble(q); if (Double.isInfinite(y)) return false; }
        else if (q instanceof Double b && spIsInt(p)) { y = b; x = spToDouble(p); if (Double.isInfinite(x)) return false; }
        else return false;
        double z = x * y, zz = Math.fma(x, y, -z);
        double hi = acc[0], lo = acc[1];
        double sx = hi + z, sz = sx - hi, sy = (hi - (sx - sz)) + (z - sz);
        double r1x = lo + zz, r1z = r1x - lo, r1y = (lo - (r1x - r1z)) + (zz - r1z);
        double r2x = r1x + sy, r2z = r2x - r1x, r2y = (r1x - (r2x - r2z)) + (sy - r2z);
        if (!Double.isFinite(sx)) return false;
        acc[0] = sx;
        acc[1] = r2x;
        acc[2] = acc[2] + r1y + r2y;
        return true;
    }

    private static double spToD(double[] acc) {
        double x = acc[1] + acc[0], z = x - acc[1], y = (acc[1] - (x - z)) + (acc[0] - z);
        return acc[2] + y + x;
    }

    /** math.sumprod: CPython's accumulators (int path in a C long, float path in triple-length arithmetic, then generic). */
    private static Object sumprod(List<Object> a, java.util.Map<Object, Object> k) {
        if (!k.isEmpty()) throw new PyException("TypeError", "math.sumprod() takes no keyword arguments");
        if (a.size() != 2) throw new PyException("TypeError", "sumprod expected 2 arguments, got " + a.size());
        Object pIt = PyRuntime.iter(a.get(0)), qIt = PyRuntime.iter(a.get(1));
        Object total = 0L;
        boolean intPath = true, fltPath = true, intUsed = false, fltUsed = false;
        long[] intTotal = {0};
        double[] fltTotal = {0.0, 0.0, 0.0};
        while (true) {
            Object p = spPull(pIt), q = spPull(qIt);
            if ((p == SP_END) != (q == SP_END)) throw new PyException("ValueError", "Inputs are not the same length");
            boolean finished = p == SP_END;
            if (intPath) {
                if (!finished && spIntStep(intTotal, p, q)) { intUsed = true; continue; }
                intPath = false;
                if (intUsed) { total = PyRuntime.add(total, (Object) intTotal[0]); intUsed = false; }
            }
            if (fltPath) {
                if (!finished && spFloatStep(fltTotal, p, q)) { fltUsed = true; continue; }
                fltPath = false;
                if (fltUsed) { total = PyRuntime.add(total, (Object) spToD(fltTotal)); fltUsed = false; }
            }
            if (finished) return total;
            total = PyRuntime.add(total, PyRuntime.mul(p, q));
        }
    }

    private static List<Object> drain(Object iterable) {
        java.util.ArrayList<Object> out = new java.util.ArrayList<>();
        Object source = PyRuntime.iter(iterable);
        while (true) {
            try { out.add(PyLazyIterator.pull(source)); } catch (java.util.NoSuchElementException end) { return out; }
        }
    }

    private static Object doubleToInt(double x) {
        if (Double.isNaN(x)) throw new PyException("ValueError", "cannot convert float NaN to integer");
        if (Double.isInfinite(x)) throw new PyException("OverflowError", "cannot convert float infinity to integer");
        if (Math.abs(x) < 9.0e18) return (long) x;
        return norm(new BigDecimal(x).toBigInteger());
    }

    private static Object roundInt(List<Object> a, boolean floor) {
        Object o = a.get(0);
        if (o instanceof Long || o instanceof BigInteger || o instanceof Boolean) return norm(integer(o));
        if (o instanceof PyInstance inst && inst.payload == null) {
            return PyRuntime.callMethod(o, floor ? "__floor__" : "__ceil__", new Object[0]);
        }
        double x = num(o);
        return doubleToInt(floor ? Math.floor(x) : Math.ceil(x));
    }

    /** Shewchuk's exact summation, as in CPython. */
    private static Object fsum(Object iterable) {
        java.util.ArrayList<Double> partials = new java.util.ArrayList<>();
        double special = 0;
        boolean hasSpecial = false;
        for (Object o : drain(iterable)) {
            double x = num(o);
            if (Double.isNaN(x) || Double.isInfinite(x)) { special += x; hasSpecial = true; continue; }
            int used = 0;
            for (double y : new java.util.ArrayList<>(partials)) {
                if (Math.abs(x) < Math.abs(y)) { double t = x; x = y; y = t; }
                double hi = x + y, lo = y - (hi - x);
                if (lo != 0) partials.set(used++, lo);
                x = hi;
            }
            while (partials.size() > used) partials.remove(partials.size() - 1);
            partials.add(x);
        }
        if (hasSpecial) return special;
        double total = 0;
        for (int i = partials.size() - 1; i >= 0; i--) {
            double x = partials.get(i), hi = total + x, lo = x - (hi - total);
            total = hi;
            if (lo != 0) {
                if (i > 0 && (lo < 0) == (partials.get(i - 1) < 0)) {
                    double y = lo * 2, t = total + y;
                    if (y == t - total) total = t;
                }
                break;
            }
        }
        return total;
    }
}
