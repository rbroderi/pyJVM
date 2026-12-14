// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * {@code cmath}, ported function by function from CPython's {@code Modules/cmathmodule.c}: the same formulas, thresholds
 * and special-value tables ({@link CmathTables}). Each {@code c_*} function returns the C99 Annex G result together with the
 * {@code errno} the C code leaves: 0, {@code EDOM} (becomes {@code ValueError: math domain error}) or {@code ERANGE}
 * (becomes {@code OverflowError: math range error}). The real functions are {@code Math}'s, as {@link MathModule} uses them;
 * {@code asinh} is the fdlibm algorithm (the one in {@code MathModule} is a naive formula that loses precision).
 * Arguments convert as CPython's {@code Py_complex} converter does: a complex, else {@code __complex__}, else a real
 * number ({@code __float__}, then {@code __index__}); {@link ExtConvert#toF64} is the real-number step.
 */
final class CmathModule {
    private CmathModule() {}

    private static final int EDOM = 1, ERANGE = 2;

    private static final double LARGE = Double.MAX_VALUE / 4.;
    private static final double SQRT_LARGE = Math.sqrt(LARGE);
    private static final double LOG_LARGE = Math.log(LARGE);
    private static final double SQRT_DBL_MIN = Math.sqrt(Double.MIN_NORMAL);
    private static final double LN2 = 0.6931471805599453094;
    private static final double LN10 = 2.302585092994045684;
    /** {@code CM_SCALE_UP} is {@code 2*(DBL_MANT_DIG/2) + 1} and {@code CM_SCALE_DOWN} is {@code -(CM_SCALE_UP+1)/2}. */
    private static final int SCALE_UP = 53, SCALE_DOWN = -27;
    private static final int DBL_MANT_DIG = 53;
    private static final double INF = Double.POSITIVE_INFINITY;

    /** A C {@code Py_complex} result with the {@code errno} the function leaves. */
    private record C(double re, double im, int err) {}

    private interface Fn { C apply(double re, double im); }

    // ---- special values ----------------------------------------------------------------------------------------------

    /** C's {@code special_type}: 0 -inf, 1 negative finite, 2 -0, 3 +0, 4 positive finite, 5 +inf, 6 NaN. */
    private static int st(double d) {
        if (Double.isFinite(d)) {
            if (d != 0) return Math.copySign(1., d) == 1. ? 4 : 1;
            return Math.copySign(1., d) == 1. ? 3 : 2;
        }
        if (Double.isNaN(d)) return 6;
        return Math.copySign(1., d) == 1. ? 5 : 0;
    }

    private static C cell(double[] table, double re, double im) {
        int i = 2 * (st(re) * 7 + st(im));
        return new C(table[i], table[i + 1], 0);
    }

    /** C's {@code SPECIAL_VALUE}: the table cell (errno 0) when a part is not finite, else null. */
    private static C special(double re, double im, double[] table) {
        if (Double.isFinite(re) && Double.isFinite(im)) return null;
        return cell(table, re, im);
    }

    // ---- real helpers --------------------------------------------------------------------------------------------------

    private static double log1p(double x) { return x == 0.0 ? x : Math.log1p(x); }

    /** fdlibm's {@code asinh}. */
    private static double asinh(double x) {
        double ax = Math.abs(x);
        if (!(ax < INF)) return x + x;
        if (ax < 0x1p-28) return x;
        double w;
        if (ax > 0x1p28) w = Math.log(ax) + LN2;
        else if (ax > 2.0) w = Math.log(2.0 * ax + 1.0 / (Math.sqrt(x * x + 1.0) + ax));
        else {
            double t = x * x;
            w = Math.log1p(ax + t / (1.0 + Math.sqrt(1.0 + t)));
        }
        return Math.copySign(w, x);
    }

    /** {@code _Py_c_abs}: infinity when a part is infinite (even beside a NaN), NaN for a NaN, else hypot. */
    private static double cabs(double re, double im) {
        if (!Double.isFinite(re) || !Double.isFinite(im)) {
            if (Double.isInfinite(re)) return Math.abs(re);
            if (Double.isInfinite(im)) return Math.abs(im);
            return Double.NaN;
        }
        return Math.hypot(re, im);
    }

    // ---- the c_* functions -----------------------------------------------------------------------------------------------

    private static C acos(double re, double im) {
        C sp = special(re, im, CmathTables.ACOS);
        if (sp != null) return sp;
        double rr, ri;
        if (Math.abs(re) > LARGE || Math.abs(im) > LARGE) {
            rr = Math.atan2(Math.abs(im), re);
            ri = -Math.copySign(Math.log(Math.hypot(re / 2., im / 2.)) + LN2 * 2., im);
        } else {
            C s1 = sqrt(1. - re, -im);
            C s2 = sqrt(1. + re, im);
            rr = 2. * Math.atan2(s1.re, s2.re);
            ri = asinh(s2.re * s1.im - s2.im * s1.re);
        }
        return new C(rr, ri, 0);
    }

    private static C acosh(double re, double im) {
        C sp = special(re, im, CmathTables.ACOSH);
        if (sp != null) return sp;
        double rr, ri;
        if (Math.abs(re) > LARGE || Math.abs(im) > LARGE) {
            rr = Math.log(Math.hypot(re / 2., im / 2.)) + LN2 * 2.;
            ri = Math.atan2(im, re);
        } else {
            C s1 = sqrt(re - 1., im);
            C s2 = sqrt(re + 1., im);
            rr = asinh(s1.re * s2.re + s1.im * s2.im);
            ri = 2. * Math.atan2(s1.im, s2.re);
        }
        return new C(rr, ri, 0);
    }

    private static C asin(double re, double im) {
        C s = asinh(-im, re);   // asin(z) = -i asinh(iz)
        return new C(s.im, -s.re, s.err);
    }

    private static C asinh(double re, double im) {
        C sp = special(re, im, CmathTables.ASINH);
        if (sp != null) return sp;
        double rr, ri;
        if (Math.abs(re) > LARGE || Math.abs(im) > LARGE) {
            if (im >= 0.) rr = Math.copySign(Math.log(Math.hypot(re / 2., im / 2.)) + LN2 * 2., re);
            else rr = -Math.copySign(Math.log(Math.hypot(re / 2., im / 2.)) + LN2 * 2., -re);
            ri = Math.atan2(im, Math.abs(re));
        } else {
            C s1 = sqrt(1. + im, -re);
            C s2 = sqrt(1. - im, re);
            rr = asinh(s1.re * s2.im - s2.re * s1.im);
            ri = Math.atan2(im, s1.re * s2.re - s1.im * s2.im);
        }
        return new C(rr, ri, 0);
    }

    private static C atan(double re, double im) {
        C s = atanh(-im, re);   // atan(z) = -i atanh(iz)
        return new C(s.im, -s.re, s.err);
    }

    private static C atanh(double re, double im) {
        C sp = special(re, im, CmathTables.ATANH);
        if (sp != null) return sp;
        if (re < 0.) {   // reduce to re >= 0: atanh(z) = -atanh(-z)
            C n = atanh(-re, -im);
            return new C(-n.re, -n.im, n.err);
        }
        double ay = Math.abs(im), rr, ri;
        int err = 0;
        if (re > SQRT_LARGE || ay > SQRT_LARGE) {
            // atanh(z) ~ 1/z +/- i*pi/2 for large abs(z)
            double h = Math.hypot(re / 2., im / 2.);
            rr = re / 4. / h / h;
            ri = Math.copySign(Math.PI / 2., im);
        } else if (re == 1. && ay < SQRT_DBL_MIN) {
            // C99: atanh(1+/-0.) should be inf +/- 0i
            if (ay == 0.) {
                rr = INF;
                ri = im;
                err = EDOM;
            } else {
                rr = -Math.log(Math.sqrt(ay) / Math.sqrt(Math.hypot(ay, 2.)));
                ri = Math.copySign(Math.atan2(2., -ay) / 2, im);
            }
        } else {
            rr = log1p(4. * re / ((1 - re) * (1 - re) + ay * ay)) / 4.;
            ri = -Math.atan2(-2. * im, (1 - re) * (1 + re) - ay * ay) / 2.;
        }
        return new C(rr, ri, err);
    }

    private static C cos(double re, double im) {
        return cosh(-im, re);   // cos(z) = cosh(iz)
    }

    private static C cosh(double re, double im) {
        if (!Double.isFinite(re) || !Double.isFinite(im)) {
            C r;
            if (Double.isInfinite(re) && Double.isFinite(im) && im != 0.) {
                if (re > 0) r = new C(Math.copySign(INF, Math.cos(im)), Math.copySign(INF, Math.sin(im)), 0);
                else r = new C(Math.copySign(INF, Math.cos(im)), -Math.copySign(INF, Math.sin(im)), 0);
            } else {
                r = cell(CmathTables.COSH, re, im);
            }
            return new C(r.re, r.im, Double.isInfinite(im) && !Double.isNaN(re) ? EDOM : 0);
        }
        double rr, ri;
        if (Math.abs(re) > LOG_LARGE) {
            // cosh(re) overflows but cosh(z) may not
            double xm1 = re - Math.copySign(1., re);
            rr = Math.cos(im) * Math.cosh(xm1) * Math.E;
            ri = Math.sin(im) * Math.sinh(xm1) * Math.E;
        } else {
            rr = Math.cos(im) * Math.cosh(re);
            ri = Math.sin(im) * Math.sinh(re);
        }
        return new C(rr, ri, Double.isInfinite(rr) || Double.isInfinite(ri) ? ERANGE : 0);
    }

    private static C exp(double re, double im) {
        if (!Double.isFinite(re) || !Double.isFinite(im)) {
            C r;
            if (Double.isInfinite(re) && Double.isFinite(im) && im != 0.) {
                if (re > 0) r = new C(Math.copySign(INF, Math.cos(im)), Math.copySign(INF, Math.sin(im)), 0);
                else r = new C(Math.copySign(0., Math.cos(im)), Math.copySign(0., Math.sin(im)), 0);
            } else {
                r = cell(CmathTables.EXP, re, im);
            }
            boolean edom = Double.isInfinite(im) && (Double.isFinite(re) || (Double.isInfinite(re) && re > 0));
            return new C(r.re, r.im, edom ? EDOM : 0);
        }
        double rr, ri;
        if (re > LOG_LARGE) {
            double l = Math.exp(re - 1.);
            rr = l * Math.cos(im) * Math.E;
            ri = l * Math.sin(im) * Math.E;
        } else {
            double l = Math.exp(re);
            rr = l * Math.cos(im);
            ri = l * Math.sin(im);
        }
        return new C(rr, ri, Double.isInfinite(rr) || Double.isInfinite(ri) ? ERANGE : 0);
    }

    private static C log(double re, double im) {
        C sp = special(re, im, CmathTables.LOG);
        if (sp != null) return sp;
        double ax = Math.abs(re), ay = Math.abs(im), rr;
        if (ax > LARGE || ay > LARGE) {
            rr = Math.log(Math.hypot(ax / 2., ay / 2.)) + LN2;
        } else if (ax < Double.MIN_NORMAL && ay < Double.MIN_NORMAL) {
            if (ax > 0. || ay > 0.) {
                // hypot(ax, ay) may be subnormal
                rr = Math.log(Math.hypot(Math.scalb(ax, DBL_MANT_DIG), Math.scalb(ay, DBL_MANT_DIG))) - DBL_MANT_DIG * LN2;
            } else {
                // log(+/-0. +/- 0i)
                return new C(-INF, Math.atan2(im, re), EDOM);
            }
        } else {
            double h = Math.hypot(ax, ay);
            if (0.71 <= h && h <= 1.73) {
                double am = ax > ay ? ax : ay;
                double an = ax > ay ? ay : ax;
                rr = log1p((am - 1) * (am + 1) + an * an) / 2.;
            } else {
                rr = Math.log(h);
            }
        }
        return new C(rr, Math.atan2(im, re), 0);
    }

    private static C log10(double re, double im) {
        C r = log(re, im);
        return new C(r.re / LN10, r.im / LN10, r.err);
    }

    private static C sin(double re, double im) {
        C s = sinh(-im, re);   // sin(z) = -i sinh(iz)
        return new C(s.im, -s.re, s.err);
    }

    private static C sinh(double re, double im) {
        if (!Double.isFinite(re) || !Double.isFinite(im)) {
            C r;
            if (Double.isInfinite(re) && Double.isFinite(im) && im != 0.) {
                if (re > 0) r = new C(Math.copySign(INF, Math.cos(im)), Math.copySign(INF, Math.sin(im)), 0);
                else r = new C(-Math.copySign(INF, Math.cos(im)), Math.copySign(INF, Math.sin(im)), 0);
            } else {
                r = cell(CmathTables.SINH, re, im);
            }
            return new C(r.re, r.im, Double.isInfinite(im) && !Double.isNaN(re) ? EDOM : 0);
        }
        double rr, ri;
        if (Math.abs(re) > LOG_LARGE) {
            double xm1 = re - Math.copySign(1., re);
            rr = Math.cos(im) * Math.sinh(xm1) * Math.E;
            ri = Math.sin(im) * Math.cosh(xm1) * Math.E;
        } else {
            rr = Math.cos(im) * Math.sinh(re);
            ri = Math.sin(im) * Math.cosh(re);
        }
        return new C(rr, ri, Double.isInfinite(rr) || Double.isInfinite(ri) ? ERANGE : 0);
    }

    private static C sqrt(double re, double im) {
        C sp = special(re, im, CmathTables.SQRT);
        if (sp != null) return sp;
        if (re == 0. && im == 0.) return new C(0., im, 0);
        double ax = Math.abs(re), ay = Math.abs(im), s;
        if (ax < Double.MIN_NORMAL && ay < Double.MIN_NORMAL) {
            // hypot(ax, ay) may be subnormal
            ax = Math.scalb(ax, SCALE_UP);
            s = Math.scalb(Math.sqrt(ax + Math.hypot(ax, Math.scalb(ay, SCALE_UP))), SCALE_DOWN);
        } else {
            ax /= 8.;
            s = 2. * Math.sqrt(ax + Math.hypot(ax, ay / 8.));
        }
        double d = ay / (2. * s);
        if (re >= 0.) return new C(s, Math.copySign(d, im), 0);
        return new C(d, Math.copySign(s, im), 0);
    }

    private static C tan(double re, double im) {
        C s = tanh(-im, re);   // tan(z) = -i tanh(iz)
        return new C(s.im, -s.re, s.err);
    }

    private static C tanh(double re, double im) {
        if (!Double.isFinite(re) || !Double.isFinite(im)) {
            C r;
            if (Double.isInfinite(re) && Double.isFinite(im) && im != 0.) {
                double w = Math.copySign(0., 2. * Math.sin(im) * Math.cos(im));
                r = new C(re > 0 ? 1.0 : -1.0, w, 0);
            } else {
                r = cell(CmathTables.TANH, re, im);
            }
            return new C(r.re, r.im, Double.isInfinite(im) && Double.isFinite(re) ? EDOM : 0);
        }
        if (Math.abs(re) > LOG_LARGE) {
            // danger of overflow in 2.*im
            return new C(Math.copySign(1., re), 4. * Math.sin(im) * Math.cos(im) * Math.exp(-2. * Math.abs(re)), 0);
        }
        double tx = Math.tanh(re), ty = Math.tan(im), cx = 1. / Math.cosh(re), txty = tx * ty;
        double denom = 1. + txty * txty;
        return new C(tx * (1. + ty * ty) / denom, ((ty / denom) * cx) * cx, 0);
    }

    /** 3.14 added the recovery of infinities and zeros that divide to nan+nanj to {@code _Py_c_quot}; 3.13 lacks it. */
    private static final boolean RECOVER_QUOT = LangVersion.atLeast(3, 14);

    /** {@code _Py_c_quot}; {@code edom[0]} is set where the C code sets errno to EDOM. */
    private static C quot(C a, C b, boolean[] edom) {
        double absRe = b.re < 0 ? -b.re : b.re, absIm = b.im < 0 ? -b.im : b.im;
        double rr, ri;
        if (absRe >= absIm) {
            if (absRe == 0.0) {
                edom[0] = true;
                rr = 0.0;
                ri = 0.0;
            } else {
                double ratio = b.im / b.re, denom = b.re + b.im * ratio;
                rr = (a.re + a.im * ratio) / denom;
                ri = (a.im - a.re * ratio) / denom;
            }
        } else if (absIm >= absRe) {
            double ratio = b.re / b.im, denom = b.re * ratio + b.im;
            rr = (a.re * ratio + a.im) / denom;
            ri = (a.im * ratio - a.re) / denom;
        } else {
            rr = Double.NaN;   // a part of b is a NaN
            ri = Double.NaN;
        }
        // recover infinities and zeros that computed as nan+nanj (C11 Annex G.5.2, _Cdivd)
        if (RECOVER_QUOT && Double.isNaN(rr) && Double.isNaN(ri)) {
            if ((Double.isInfinite(a.re) || Double.isInfinite(a.im)) && Double.isFinite(b.re) && Double.isFinite(b.im)) {
                double x = Math.copySign(Double.isInfinite(a.re) ? 1.0 : 0.0, a.re);
                double y = Math.copySign(Double.isInfinite(a.im) ? 1.0 : 0.0, a.im);
                rr = INF * (x * b.re + y * b.im);
                ri = INF * (y * b.re - x * b.im);
            } else if ((Double.isInfinite(absRe) || Double.isInfinite(absIm)) && Double.isFinite(a.re) && Double.isFinite(a.im)) {
                double x = Math.copySign(Double.isInfinite(b.re) ? 1.0 : 0.0, b.re);
                double y = Math.copySign(Double.isInfinite(b.im) ? 1.0 : 0.0, b.im);
                rr = 0.0 * (a.re * x + a.im * y);
                ri = 0.0 * (a.im * x - a.re * y);
            }
        }
        return new C(rr, ri, 0);
    }

    // ---- argument handling -------------------------------------------------------------------------------------------------

    private static PyException typeError(String text) { return new PyException("TypeError", text); }

    private static void deprecation(String message) {
        WarningsModule.warn(List.<Object>of(message, PyRuntime.builtinType("DeprecationWarning"), 1L), new java.util.LinkedHashMap<Object, Object>());
    }

    /** CPython's {@code PyComplex_AsCComplex}: a complex (subclass included), else {@code __complex__}, else a real number. */
    private static PyComplex toComplex(Object o) {
        if (o instanceof PyComplex z) return z;
        if (o instanceof PyInstance w) {
            if (w.payload instanceof PyComplex z) return z;
            PyMethod m = w.cls.lookupMethod("__complex__");
            Object attr = m != null ? null : w.cls.lookupAttr("__complex__");
            if (m != null || attr != PyRuntime.MISSING) {
                // a non-method attribute (None included) is looked up on the type and called like CPython does
                Object r = m != null ? PyRuntime.invoke(w, m, new Object[0])
                    : PyRuntime.callFunction(PyRuntime.descriptorGet(attr, w, w.cls), new ArrayList<>(), new java.util.LinkedHashMap<>());
                if (r instanceof PyComplex z) return z;
                boolean v315 = LangVersion.atLeast(3, 15);
                String g = v315 ? NativeTypes.fullTypeName(r) : PyRuntime.typeName(r);
                String text = v315 ? NativeTypes.fullTypeName(w.cls) + ".__complex__() must return a complex, not " + g : "__complex__ returned non-complex (type " + g + ")";
                if (r instanceof PyInstance p && p.payload instanceof PyComplex z) {
                    deprecation(text + ".  The ability to return an instance of a strict subclass of complex is deprecated, and may be removed in a future version of Python.");
                    return z;
                }
                throw typeError(text);
            }
        }
        return new PyComplex(ExtConvert.toF64(o), 0.0);
    }

    private static PyException mathError(int err) {
        if (err == EDOM) return new PyException("ValueError", "math domain error");
        return new PyException("OverflowError", "math range error");
    }

    private static Object result(C r) {
        if (r.err != 0) throw mathError(r.err);
        return new PyComplex(r.re, r.im);
    }

    private static void noKeywords(String name, Map<Object, Object> k) {
        if (!k.isEmpty()) throw typeError("cmath." + name + "() takes no keyword arguments");
    }

    private static void unary(PyModule m, String name, Fn f) {
        NativeTypes.fn(m, name, (a, k) -> {
            noKeywords(name, k);
            if (a.size() != 1) throw typeError("cmath." + name + "() takes exactly one argument (" + a.size() + " given)");
            PyComplex z = toComplex(a.get(0));
            return result(f.apply(z.real, z.imag));
        });
    }

    /** A {@code Py_complex -> bool} or {@code -> tuple/float} function that takes one complex. */
    private interface Pred { Object apply(double re, double im); }

    private static void plain(PyModule m, String name, Pred f) {
        NativeTypes.fn(m, name, (a, k) -> {
            noKeywords(name, k);
            if (a.size() != 1) throw typeError("cmath." + name + "() takes exactly one argument (" + a.size() + " given)");
            PyComplex z = toComplex(a.get(0));
            return f.apply(z.real, z.imag);
        });
    }

    private static Object logFn(List<Object> a, Map<Object, Object> k) {
        noKeywords("log", k);
        if (a.isEmpty()) throw typeError("log expected at least 1 argument, got 0");
        if (a.size() > 2) throw typeError("log expected at most 2 arguments, got " + a.size());
        PyComplex z = toComplex(a.get(0));
        C x = log(z.real, z.imag);
        int err = x.err;
        if (a.size() == 2) {
            PyComplex b = toComplex(a.get(1));
            C y = log(b.real, b.imag);
            boolean[] edom = {false};
            x = quot(x, y, edom);
            err = edom[0] ? EDOM : y.err;   // errno is the base's c_log errno unless the division set EDOM
        }
        if (err != 0) throw mathError(err);
        return new PyComplex(x.re, x.im);
    }

    private static Object rectFn(List<Object> a, Map<Object, Object> k) {
        noKeywords("rect", k);
        if (a.size() != 2) throw typeError("rect expected 2 arguments, got " + a.size());
        double r = ExtConvert.toF64(a.get(0)), phi = ExtConvert.toF64(a.get(1));
        double zr, zi;
        int err = 0;
        if (!Double.isFinite(r) || !Double.isFinite(phi)) {
            if (Double.isInfinite(r) && Double.isFinite(phi) && phi != 0.) {
                if (r > 0) {
                    zr = Math.copySign(INF, Math.cos(phi));
                    zi = Math.copySign(INF, Math.sin(phi));
                } else {
                    zr = -Math.copySign(INF, Math.cos(phi));
                    zi = -Math.copySign(INF, Math.sin(phi));
                }
            } else {
                C c = cell(CmathTables.RECT, r, phi);
                zr = c.re;
                zi = c.im;
            }
            if (r != 0. && !Double.isNaN(r) && Double.isInfinite(phi)) err = EDOM;
        } else if (phi == 0.0) {
            zr = r;
            zi = r * phi;
        } else {
            zr = r * Math.cos(phi);
            zi = r * Math.sin(phi);
        }
        if (err != 0) throw mathError(err);
        return new PyComplex(zr, zi);
    }

    private static final String[] ISCLOSE_NAMES = {"a", "b", "rel_tol", "abs_tol"};

    /** {@code isclose(a, b, *, rel_tol=1e-09, abs_tol=0.0)} with the argument errors of Argument Clinic's keyword parser. */
    private static Object iscloseFn(List<Object> a, Map<Object, Object> k) {
        if (a.size() + k.size() > 4) throw typeError("isclose() takes at most 4 arguments (" + (a.size() + k.size()) + " given)");
        if (a.size() > 2) throw typeError("isclose() takes exactly 2 positional arguments (" + a.size() + " given)");
        Object[] v = new Object[4];
        for (int i = 0; i < 4; i++) {
            if (i < a.size()) { v[i] = a.get(i); continue; }
            if (k.containsKey(ISCLOSE_NAMES[i])) { v[i] = k.get(ISCLOSE_NAMES[i]); continue; }
            if (i < 2) throw typeError("isclose() missing required argument '" + ISCLOSE_NAMES[i] + "' (pos " + (i + 1) + ")");
        }
        for (Object key : k.keySet()) {
            if (!(key instanceof String name)) throw typeError("keywords must be strings");
            int idx = java.util.Arrays.asList(ISCLOSE_NAMES).indexOf(name);
            if (idx < 0) throw typeError("isclose() got an unexpected keyword argument '" + name + "'");
            if (idx < a.size()) throw typeError("argument for isclose() given by name ('" + name + "') and position (" + (idx + 1) + ")");
        }
        PyComplex x = toComplex(v[0]), y = toComplex(v[1]);
        double relTol = k.containsKey("rel_tol") ? ExtConvert.toF64(v[2]) : 1e-09;
        double absTol = k.containsKey("abs_tol") ? ExtConvert.toF64(v[3]) : 0.0;
        if (relTol < 0.0 || absTol < 0.0) throw new PyException("ValueError", "tolerances must be non-negative");
        if (x.real == y.real && x.imag == y.imag) return true;
        if (Double.isInfinite(x.real) || Double.isInfinite(x.imag) || Double.isInfinite(y.real) || Double.isInfinite(y.imag)) return false;
        double diff = cabs(x.real - y.real, x.imag - y.imag);
        return diff <= relTol * cabs(y.real, y.imag) || diff <= relTol * cabs(x.real, x.imag) || diff <= absTol;
    }

    static synchronized PyModule create() {
        PyModule m = new PyModule("cmath", "pyjvm315.runtime.CmathModule");
        m.attrs.put("__doc__", "This module provides access to mathematical functions for complex\nnumbers.");
        m.attrs.put("pi", Math.PI);
        m.attrs.put("e", Math.E);
        m.attrs.put("tau", 2 * Math.PI);
        m.attrs.put("inf", INF);
        m.attrs.put("infj", new PyComplex(0.0, INF));
        m.attrs.put("nan", Double.NaN);
        m.attrs.put("nanj", new PyComplex(0.0, Double.NaN));

        unary(m, "acos", CmathModule::acos);
        unary(m, "acosh", CmathModule::acosh);
        unary(m, "asin", CmathModule::asin);
        unary(m, "asinh", CmathModule::asinh);
        unary(m, "atan", CmathModule::atan);
        unary(m, "atanh", CmathModule::atanh);
        unary(m, "cos", CmathModule::cos);
        unary(m, "cosh", CmathModule::cosh);
        unary(m, "exp", CmathModule::exp);
        unary(m, "log10", CmathModule::log10);
        unary(m, "sin", CmathModule::sin);
        unary(m, "sinh", CmathModule::sinh);
        unary(m, "sqrt", CmathModule::sqrt);
        unary(m, "tan", CmathModule::tan);
        unary(m, "tanh", CmathModule::tanh);
        NativeTypes.fn(m, "log", CmathModule::logFn);
        NativeTypes.fn(m, "rect", CmathModule::rectFn);
        NativeTypes.fn(m, "isclose", CmathModule::iscloseFn);
        plain(m, "phase", (re, im) -> {
            double phi = Math.atan2(im, re);
            // cmath_phase_impl raises when errno is set after atan2. glibc's atan2 sets ERANGE when the result underflows to
            // zero (y nonzero, x finite); the C library of the Windows build does not. Measured on CPython 3.13 to 3.15.
            if (!ImportSupport.WINDOWS && phi == 0.0 && im != 0.0 && Double.isFinite(re)) throw mathError(ERANGE);
            return phi;
        });
        plain(m, "polar", (re, im) -> {
            double phi = Math.atan2(im, re);
            double r = cabs(re, im);
            if (Double.isFinite(re) && Double.isFinite(im) && Double.isInfinite(r)) throw mathError(ERANGE);
            return NativeTypes.tuple(r, phi);
        });
        plain(m, "isfinite", (re, im) -> Double.isFinite(re) && Double.isFinite(im));
        plain(m, "isnan", (re, im) -> Double.isNaN(re) || Double.isNaN(im));
        plain(m, "isinf", (re, im) -> Double.isInfinite(re) || Double.isInfinite(im));
        return m;
    }
}
