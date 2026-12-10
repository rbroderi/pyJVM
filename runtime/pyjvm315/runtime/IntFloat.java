// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.math.BigInteger;

/** int to float conversion and exact, correctly rounded int / int true division. */
final class IntFloat {
    private IntFloat() {}

    /** CPython's int to float: round half to even, OverflowError when the result would be infinite. */
    static double toDouble(BigInteger n) {
        double out = n.doubleValue();
        if (Double.isInfinite(out)) throw new PyException("OverflowError", "int too large to convert to float");
        return out;
    }

    private static PyException divisionOverflow() {
        return new PyException("OverflowError", "integer division result too large for a float");
    }

    /** a / b rounded once, half to even, with no intermediate float; the quotient may be subnormal. */
    static double trueDivide(BigInteger a, BigInteger b) {
        if (b.signum() == 0) throw new ArithmeticException("division by zero");
        boolean negative = (a.signum() < 0) != (b.signum() < 0);
        if (a.signum() == 0) return b.signum() < 0 ? -0.0 : 0.0;
        a = a.abs();
        b = b.abs();
        if (a.bitLength() <= 53 && b.bitLength() <= 53) {
            double q = a.doubleValue() / b.doubleValue();
            return negative ? -q : q;
        }
        int d = a.bitLength() - b.bitLength();
        if (d > 1024) throw divisionOverflow();
        if (d < -1076) return negative ? -0.0 : 0.0;
        int k = Math.max(d - 55, -1076);
        BigInteger[] qr = k >= 0 ? a.divideAndRemainder(b.shiftLeft(k)) : a.shiftLeft(-k).divideAndRemainder(b);
        boolean sticky = qr[1].signum() != 0;
        BigInteger q = qr[0];
        if (q.signum() == 0) return negative ? -0.0 : 0.0;
        int e = q.bitLength() - 1 + k;
        int ulpExp = Math.max(e - 52, -1074);
        int drop = ulpExp - k;
        long m = q.shiftRight(drop).longValueExact();
        BigInteger rem = q.subtract(BigInteger.valueOf(m).shiftLeft(drop));
        BigInteger half = BigInteger.ONE.shiftLeft(drop - 1);
        int cmp = rem.compareTo(half);
        if (cmp > 0 || (cmp == 0 && (sticky || (m & 1) != 0))) m++;
        double result = Math.scalb((double) m, ulpExp);
        if (Double.isInfinite(result)) throw divisionOverflow();
        return negative ? -result : result;
    }
}
