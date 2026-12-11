// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.math.BigInteger;
import java.util.NoSuchElementException;

/**
 * {@code range_iterator} / {@code longrange_iterator} (Q1b T4), for {@code iter(range)} and {@code reversed(range)}.
 * When the start, the stop, the step and the length fit in a Java {@code long} the elements are
 * {@code start + index * step} in {@code long} arithmetic (exact: every element fits, and the wrap-around of the
 * product cancels); otherwise
 * {@code BigInteger}. The type name follows CPython's {@code range_iter}: {@code range_iterator} when start, stop, step
 * and length fit a C long (32 bits on Windows, 64 on Linux) and the last step cannot overflow it, else
 * {@code longrange_iterator}. Without {@code MT} each entry point is an index test and a fetch; under {@code MT} they
 * are {@link PyLazyIterator}'s steps (the iterator's own monitor and per-thread claims).
 */
final class PyRangeIterator extends PyLazyIterator {
    private final PyRange range;   // the sequence iterated (for reversed(r): the reversed range), read for the type name only
    private final boolean fast;
    private final long start, step, len;
    private long index;
    private final BigInteger bigStep, bigLen;   // the BigInteger form, when !fast
    private BigInteger bigNext, bigIndex;

    PyRangeIterator(PyRange range) {
        this.range = range;
        BigInteger n = range.length();
        // every element lies between start and stop, so when both fit (and the step and the length) all of them do
        if (range.start.bitLength() < 64 && range.stop.bitLength() < 64 && range.step.bitLength() < 64 && n.bitLength() < 64) {
            fast = true; start = range.start.longValue(); step = range.step.longValue(); len = n.longValue();
            bigStep = bigLen = null;
        } else {
            fast = false; start = step = len = 0;
            bigStep = range.step; bigLen = n; bigNext = range.start; bigIndex = BigInteger.ZERO;
        }
    }

    /** The type name when it is not the forward test's (reversed: CPython's range_reverse test), else null. */
    private String name;

    /** reversed(range): the same elements in the opposite order, as a range of its own. */
    static PyRangeIterator reversed(PyRange r) {
        BigInteger n = r.length();
        BigInteger last = r.start.add(n.subtract(BigInteger.ONE).multiply(r.step));
        PyRangeIterator it = new PyRangeIterator(new PyRange(last, r.start.subtract(r.step), r.step.negate()));
        it.name = reverseCLongFast(r) ? "range_iterator" : "longrange_iterator";
        return it;
    }

    @Override String pyTypeName() { return name != null ? name : cLongFast() ? "range_iterator" : "longrange_iterator"; }

    private static BigInteger cLongMax() { return BigInteger.ONE.shiftLeft((ImportSupport.WINDOWS ? 32 : 64) - 1).subtract(BigInteger.ONE); }

    /**
     * CPython's range_reverse test on the original range: start, stop and step fit a C long, step is not LONG_MIN,
     * {@code start - step} does not overflow and the length fits.
     */
    private static boolean reverseCLongFast(PyRange r) {
        BigInteger max = cLongMax(), min = max.negate().subtract(BigInteger.ONE);
        BigInteger a = r.start, b = r.stop, c = r.step;
        for (BigInteger v : new BigInteger[]{a, b, c}) if (v.compareTo(min) < 0 || v.compareTo(max) > 0) return false;
        if (c.equals(min)) return false;
        BigInteger back = a.subtract(c);
        if (back.compareTo(min) < 0 || back.compareTo(max) > 0) return false;
        return r.length().compareTo(max) <= 0;
    }

    /** CPython's range_iter test for its C long iterator (fast_range_iter). */
    private boolean cLongFast() {
        BigInteger max = cLongMax(), min = max.negate().subtract(BigInteger.ONE);
        BigInteger a = range.start, b = range.stop, c = range.step;
        if (a.compareTo(min) < 0 || a.compareTo(max) > 0 || b.compareTo(min) < 0 || b.compareTo(max) > 0 || c.compareTo(min) < 0 || c.compareTo(max) > 0) return false;
        BigInteger n = range.length();
        if (n.compareTo(max) > 0) return false;
        if (n.signum() == 0) return true;
        if (c.signum() > 0) return b.compareTo(max.subtract(c.subtract(BigInteger.ONE))) <= 0;
        return b.compareTo(min.add(BigInteger.ONE.negate().subtract(c))) >= 0;
    }

    @Override boolean hasLengthHint() { return true; }
    @Override Object lengthHint() {
        if (fast) return Math.max(0, len - index);
        return PyRuntime.compact(bigLen.subtract(bigIndex).max(BigInteger.ZERO));
    }

    @Override Object compute() {
        if (fast) {
            if (index >= len) throw new NoSuchElementException();
            return start + index++ * step;
        }
        if (bigIndex.compareTo(bigLen) >= 0) throw new NoSuchElementException();
        BigInteger out = bigNext;
        bigNext = bigNext.add(bigStep); bigIndex = bigIndex.add(BigInteger.ONE);
        return PyRuntime.compact(out);
    }
    @Override public boolean hasNext() {
        if (SyncSupport.MT) return super.hasNext();
        return fast ? index < len : bigIndex.compareTo(bigLen) < 0;
    }
    @Override public Object next() {
        if (SyncSupport.MT) return super.next();
        return compute();
    }
    @Override Object step() {
        // the MT and BigInteger paths are out of line: PyRuntime.iterStep inlines this body
        if (fast && !SyncSupport.MT) return index < len ? (Object) (start + index++ * step) : PyRuntime.ITER_END;
        return stepSlow();
    }
    private Object stepSlow() {
        // MT: the base class's monitor (this); with no claim pending the long path is direct (no virtual compute())
        if (SyncSupport.MT) synchronized (this) {
            if (!fast || owner != null || moreClaims != null) return super.step();
            return index < len ? (Object) (start + index++ * step) : PyRuntime.ITER_END;
        }
        if (bigIndex.compareTo(bigLen) >= 0) return PyRuntime.ITER_END;
        return compute();
    }
}
