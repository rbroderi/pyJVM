// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * The special-value tables of {@code Modules/cmathmodule.c} (C99 Annex G), as data: one 7 x 7 table per function, rows
 * indexed by the class of the real part and columns by the class of the imaginary part, in the C file's order of classes
 * (negative infinity, negative finite, -0, +0, positive finite, positive infinity, NaN). Each cell is {@code re,im}.
 * Symbols: {@code P} pi, {@code P14} pi/4, {@code P12} pi/2, {@code P34} 3*pi/4 (each the C product, {@code 0.25*Py_MATH_PI} and so on),
 * {@code INF}, {@code N} NaN, {@code U} the C file's placeholder for cells no argument reaches; a leading {@code -}
 * negates a symbol; anything else is a decimal literal ({@code -0.} is negative zero). A table is stored as a string, not
 * as an array initialiser, so that no method of this class comes near the method size limit.
 */
final class CmathTables {
    private CmathTables() {}

    /** C's {@code U}: "unlikely value, used as placeholder". */
    static final double U = -9.5426319407711027e33;

    private static double symbol(String s) {
        boolean neg = s.startsWith("-");
        String t = neg ? s.substring(1) : s;
        double v;
        switch (t) {
            case "P": v = Math.PI; break;
            case "P14": v = 0.25 * Math.PI; break;
            case "P12": v = 0.5 * Math.PI; break;
            case "P34": v = 0.75 * Math.PI; break;
            case "INF": v = Double.POSITIVE_INFINITY; break;
            case "N": v = Double.NaN; break;
            case "U": v = U; break;
            default: return Double.parseDouble(s);
        }
        return neg ? -v : v;
    }

    /** The 49 cells as 98 doubles, row-major, each cell {@code re, im}. */
    private static double[] parse(String name, String... rows) {
        double[] out = new double[98];
        int n = 0;
        for (String row : rows) {
            for (String cell : row.trim().split("\\s+")) {
                int comma = cell.indexOf(',');
                out[n++] = symbol(cell.substring(0, comma));
                out[n++] = symbol(cell.substring(comma + 1));
            }
        }
        if (n != 98) throw new IllegalStateException("cmath table " + name + " has " + (n / 2) + " cells");
        return out;
    }

    static final double[] ACOS = parse("acos",
        "P34,INF P,INF P,INF P,-INF P,-INF P34,-INF N,INF",
        "P12,INF U,U U,U U,U U,U P12,-INF N,N",
        "P12,INF U,U P12,0. P12,-0. U,U P12,-INF P12,N",
        "P12,INF U,U P12,0. P12,-0. U,U P12,-INF P12,N",
        "P12,INF U,U U,U U,U U,U P12,-INF N,N",
        "P14,INF 0.,INF 0.,INF 0.,-INF 0.,-INF P14,-INF N,INF",
        "N,INF N,N N,N N,N N,N N,-INF N,N");

    static final double[] ACOSH = parse("acosh",
        "INF,-P34 INF,-P INF,-P INF,P INF,P INF,P34 INF,N",
        "INF,-P12 U,U U,U U,U U,U INF,P12 N,N",
        "INF,-P12 U,U 0.,-P12 0.,P12 U,U INF,P12 N,P12",
        "INF,-P12 U,U 0.,-P12 0.,P12 U,U INF,P12 N,P12",
        "INF,-P12 U,U U,U U,U U,U INF,P12 N,N",
        "INF,-P14 INF,-0. INF,-0. INF,0. INF,0. INF,P14 INF,N",
        "INF,N N,N N,N N,N N,N INF,N N,N");

    static final double[] ASINH = parse("asinh",
        "-INF,-P14 -INF,-0. -INF,-0. -INF,0. -INF,0. -INF,P14 -INF,N",
        "-INF,-P12 U,U U,U U,U U,U -INF,P12 N,N",
        "-INF,-P12 U,U -0.,-0. -0.,0. U,U -INF,P12 N,N",
        "INF,-P12 U,U 0.,-0. 0.,0. U,U INF,P12 N,N",
        "INF,-P12 U,U U,U U,U U,U INF,P12 N,N",
        "INF,-P14 INF,-0. INF,-0. INF,0. INF,0. INF,P14 INF,N",
        "INF,N N,N N,-0. N,0. N,N INF,N N,N");

    static final double[] ATANH = parse("atanh",
        "-0.,-P12 -0.,-P12 -0.,-P12 -0.,P12 -0.,P12 -0.,P12 -0.,N",
        "-0.,-P12 U,U U,U U,U U,U -0.,P12 N,N",
        "-0.,-P12 U,U -0.,-0. -0.,0. U,U -0.,P12 -0.,N",
        "0.,-P12 U,U 0.,-0. 0.,0. U,U 0.,P12 0.,N",
        "0.,-P12 U,U U,U U,U U,U 0.,P12 N,N",
        "0.,-P12 0.,-P12 0.,-P12 0.,P12 0.,P12 0.,P12 0.,N",
        "0.,-P12 N,N N,N N,N N,N 0.,P12 N,N");

    static final double[] COSH = parse("cosh",
        "INF,N U,U INF,0. INF,-0. U,U INF,N INF,N",
        "N,N U,U U,U U,U U,U N,N N,N",
        "N,0. U,U 1.,0. 1.,-0. U,U N,0. N,0.",
        "N,0. U,U 1.,-0. 1.,0. U,U N,0. N,0.",
        "N,N U,U U,U U,U U,U N,N N,N",
        "INF,N U,U INF,-0. INF,0. U,U INF,N INF,N",
        "N,N N,N N,0. N,0. N,N N,N N,N");

    static final double[] EXP = parse("exp",
        "0.,0. U,U 0.,-0. 0.,0. U,U 0.,0. 0.,0.",
        "N,N U,U U,U U,U U,U N,N N,N",
        "N,N U,U 1.,-0. 1.,0. U,U N,N N,N",
        "N,N U,U 1.,-0. 1.,0. U,U N,N N,N",
        "N,N U,U U,U U,U U,U N,N N,N",
        "INF,N U,U INF,-0. INF,0. U,U INF,N INF,N",
        "N,N N,N N,-0. N,0. N,N N,N N,N");

    static final double[] LOG = parse("log",
        "INF,-P34 INF,-P INF,-P INF,P INF,P INF,P34 INF,N",
        "INF,-P12 U,U U,U U,U U,U INF,P12 N,N",
        "INF,-P12 U,U -INF,-P -INF,P U,U INF,P12 N,N",
        "INF,-P12 U,U -INF,-0. -INF,0. U,U INF,P12 N,N",
        "INF,-P12 U,U U,U U,U U,U INF,P12 N,N",
        "INF,-P14 INF,-0. INF,-0. INF,0. INF,0. INF,P14 INF,N",
        "INF,N N,N N,N N,N N,N INF,N N,N");

    static final double[] SINH = parse("sinh",
        "INF,N U,U -INF,-0. -INF,0. U,U INF,N INF,N",
        "N,N U,U U,U U,U U,U N,N N,N",
        "0.,N U,U -0.,-0. -0.,0. U,U 0.,N 0.,N",
        "0.,N U,U 0.,-0. 0.,0. U,U 0.,N 0.,N",
        "N,N U,U U,U U,U U,U N,N N,N",
        "INF,N U,U INF,-0. INF,0. U,U INF,N INF,N",
        "N,N N,N N,-0. N,0. N,N N,N N,N");

    static final double[] SQRT = parse("sqrt",
        "INF,-INF 0.,-INF 0.,-INF 0.,INF 0.,INF INF,INF N,INF",
        "INF,-INF U,U U,U U,U U,U INF,INF N,N",
        "INF,-INF U,U 0.,-0. 0.,0. U,U INF,INF N,N",
        "INF,-INF U,U 0.,-0. 0.,0. U,U INF,INF N,N",
        "INF,-INF U,U U,U U,U U,U INF,INF N,N",
        "INF,-INF INF,-0. INF,-0. INF,0. INF,0. INF,INF INF,N",
        "INF,-INF N,N N,N N,N N,N INF,INF N,N");

    static final double[] TANH = parse("tanh",
        "-1.,0. U,U -1.,-0. -1.,0. U,U -1.,0. -1.,0.",
        "N,N U,U U,U U,U U,U N,N N,N",
        "-0.0,N U,U -0.,-0. -0.,0. U,U -0.0,N -0.,N",
        "0.0,N U,U 0.,-0. 0.,0. U,U 0.0,N 0.,N",
        "N,N U,U U,U U,U U,U N,N N,N",
        "1.,0. U,U 1.,-0. 1.,0. U,U 1.,0. 1.,0.",
        "N,N N,N N,-0. N,0. N,N N,N N,N");

    static final double[] RECT = parse("rect",
        "INF,N U,U -INF,0. -INF,-0. U,U INF,N INF,N",
        "N,N U,U U,U U,U U,U N,N N,N",
        "0.,0. U,U -0.,0. -0.,-0. U,U 0.,0. 0.,0.",
        "0.,0. U,U 0.,-0. 0.,0. U,U 0.,0. 0.,0.",
        "N,N U,U U,U U,U U,U N,N N,N",
        "INF,N U,U INF,-0. INF,0. U,U INF,N INF,N",
        "N,N N,N N,0. N,0. N,N N,N N,N");

    /** Sets one cell (row, col in the order of classes above) of a table to {@code N,N}. */
    private static void nanCell(double[] table, int row, int col) {
        int i = 2 * (row * 7 + col);
        table[i] = Double.NaN;
        table[i + 1] = Double.NaN;
    }

    // The tables above are those of 3.14 and 3.15 (identical, read from both C files). 3.13's C file has N,N where they have
    // a value: acosh(+-0 + nan j) and the three cells of tanh with real part +-0 and imaginary part -inf, +inf or nan (the
    // first two raise EDOM, so only the nan cell shows).
    static {
        if (!LangVersion.atLeast(3, 14)) {
            nanCell(ACOSH, 2, 6);
            nanCell(ACOSH, 3, 6);
            for (int row = 2; row <= 3; row++) for (int col : new int[]{0, 5, 6}) nanCell(TANH, row, col);
        }
    }
}
