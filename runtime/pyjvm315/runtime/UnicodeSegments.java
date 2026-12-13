// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.NativeTypes.*;

/**
 * 3.15's grapheme cluster segmentation: {@code unicodedata.iter_graphemes}, its {@code GraphemeBreakIterator} and
 * {@code Segment} types, a port of the TR29 state machines ({@code _Py_NextGraphemeBreak}, GB3 to GB999 with the
 * Extended_Pictographic, Indic_Conjunct_Break and Regional_Indicator states) of CPython's {@code Modules/unicodedata.c}.
 * Positions are code point indices, as in Python.
 */
final class UnicodeSegments {
    private UnicodeSegments() {}

    private static final Class<?> C = UnicodeSegments.class;
    private static final String ME = C.getName();

    // Grapheme_Cluster_Break values (0 is Other)
    static final int OTHER = 0, CR = 1, LF = 2, CONTROL = 3, EXTEND = 4, ZWJ = 5, RI = 6, PREPEND = 7, SPACING_MARK = 8,
        L = 9, V = 10, T = 11, LV = 12, LVT = 13;
    private static final String[] GCB_NAMES = {"Other", "CR", "LF", "Control", "Extend", "ZWJ", "Regional_Indicator", "Prepend",
        "SpacingMark", "L", "V", "T", "LV", "LVT"};
    static final int INCB_NONE = 0, INCB_LINKER = 1, INCB_CONSONANT = 2, INCB_EXTEND = 3;
    private static final String[] INCB_NAMES = {"None", "Linker", "Consonant", "Extend"};
    private static final int EP_INIT = 0, EP_STARTED = 1, EP_ZWJ = 2, EP_MATCHED = 3;
    private static final int IN_INIT = 0, IN_STARTED = 1, IN_LINKER = 2, IN_MATCHED = 3;

    /** Per-value-number codes of the gcb / incb / extpict properties, built on first use. */
    private static volatile int[][] codes;

    private static int[][] codes() {
        int[][] c = codes;
        if (c == null) {
            UnicodeTables.Props p = UnicodeTables.props();
            c = new int[][]{map(p.prop.get("grapheme_cluster_break").values, GCB_NAMES), map(p.prop.get("indic_conjunct_break").values, INCB_NAMES),
                map(p.prop.get("extended_pictographic").values, new String[]{"0", "1"})};
            codes = c;
        }
        return c;
    }

    private static int[] map(String[] values, String[] names) {
        int[] out = new int[values.length];
        for (int i = 0; i < values.length; i++) {
            out[i] = java.util.Arrays.asList(names).indexOf(values[i]);
            if (out[i] < 0) throw new PyException("SystemError", "unicodedata: unknown property value " + values[i]);
        }
        return out;
    }

    static final class Iter {
        final String str;
        final int[] cps;
        int start, pos, end, gcb, ep, incb;
        boolean ri;

        Iter(String str, int start, int end) {
            this.str = str;
            this.cps = str.codePoints().toArray();
            this.start = this.pos = start;
            this.end = end;
        }

        /** {@code _Py_NextGraphemeBreak}: the end of the next cluster, or -1 at the end. */
        int next() {
            if (start >= end) return -1;
            UnicodeTables.Props p = UnicodeTables.props();
            int[][] c = codes();
            UnicodeTables.Prop pg = p.prop.get("grapheme_cluster_break"), pi = p.prop.get("indic_conjunct_break"),
                pe = p.prop.get("extended_pictographic");
            while (pos < end) {
                int ch = cps[pos];
                int g = c[0][pg.index(ch)];
                ep = extPict(ep, g, c[2][pe.index(ch)] == 1);
                ri = g == RI ? !ri : false;
                incb = incb(incb, c[1][pi.index(ch)]);
                int prev = gcb;
                gcb = g;
                if (pos != start && breaks(prev, g, ep, ri, incb)) {
                    start = pos;
                    return pos++;
                }
                pos++;
            }
            start = pos;
            return pos;
        }
    }

    private static int extPict(int state, int gcb, boolean extPict) {
        if (extPict) return state == EP_ZWJ ? EP_MATCHED : EP_STARTED;
        if (state == EP_STARTED || state == EP_MATCHED) {
            if (gcb == EXTEND) return EP_STARTED;
            if (gcb == ZWJ) return EP_ZWJ;
        }
        return EP_INIT;
    }

    private static int incb(int state, int incb) {
        if (incb == INCB_CONSONANT) return state == IN_LINKER ? IN_MATCHED : IN_STARTED;
        if (state != IN_INIT) {
            if (incb == INCB_EXTEND) return state == IN_LINKER ? IN_LINKER : IN_STARTED;
            if (incb == INCB_LINKER) return IN_LINKER;
        }
        return IN_INIT;
    }

    private static boolean breaks(int prev, int curr, int ep, boolean ri, int incb) {
        if (prev == CR && curr == LF) return false;                                              // GB3
        if (prev == CR || prev == LF || prev == CONTROL) return true;                            // GB4
        if (curr == CR || curr == LF || curr == CONTROL) return true;                            // GB5
        if (prev == L && (curr == L || curr == V || curr == LV || curr == LVT)) return false;    // GB6
        if ((prev == LV || prev == V) && (curr == V || curr == T)) return false;                 // GB7
        if ((prev == LVT || prev == T) && curr == T) return false;                               // GB8
        if (curr == EXTEND || curr == ZWJ) return false;                                         // GB9
        if (curr == SPACING_MARK) return false;                                                  // GB9a
        if (prev == PREPEND) return false;                                                       // GB9b
        if (incb == IN_MATCHED) return false;                                                    // GB9c
        if (ep == EP_MATCHED) return false;                                                      // GB11
        if (prev == RI && curr == RI) return ri;                                                 // GB12, GB13
        return true;                                                                             // GB999
    }

    // ---- the types ---------------------------------------------------------------------------------------------------

    static final class Seg {
        final Iter src;
        final long start, end;
        Seg(Iter src, long start, long end) { this.src = src; this.start = start; this.end = end; }
    }

    /** {@code [GraphemeBreakIterator, Segment]}: fresh types for each module object, as CPython's are per-module heap types. */
    static PyClass[] createTypes() {
        PyClass it = define("unicodedata", "GraphemeBreakIterator", null);
        refuseNew(it);
        method(it, C, "__iter__", "iterSelf", "self");
        method(it, C, "__next__", "iterNext", "self");
        closeType(it);
        PyClass seg = define("unicodedata", "Segment", null);
        refuseNew(seg);
        method(seg, C, "__str__", "segStr", "self");
        method(seg, C, "__repr__", "segRepr", "self");
        PyRuntime.classAddProperty(seg, "start", ME, "segStart", "readonly");
        PyRuntime.classAddProperty(seg, "end", ME, "segEnd", "readonly");
        closeType(seg);
        return new PyClass[]{it, seg};
    }

    static void refuseNew(PyClass cls) {
        PyRuntime.classAddMethodEx(cls, "__new__", C, "refusedNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(cls, "__new__", cls.methods.get("__new__").function);
    }

    static void closeType(PyClass cls) {
        noPickle(cls, false);
        finish(cls);
        seal(cls);
        cls.tpName = "unicodedata." + cls.name;
        immutable(cls);
    }

    public static Object refusedNew(Object cls, Object args, Object kwargs) {
        throw new PyException("TypeError", "cannot create '" + qualName((PyClass) cls) + "' instances");
    }

    static Object iterGraphemes(PyClass[] types, String s, long start, long end) {
        long len = s.codePointCount(0, s.length());
        if (end > len) end = len;
        else if (end < 0) end = Math.max(0, end + len);
        if (start < 0) start = Math.max(0, start + len);
        PyInstance it = newInstance(types[0], new Iter(s, (int) Math.min(start, len + 1), (int) end));
        it.slotValues.put("\u0000segment", types[1]);
        return it;
    }

    private static Iter iter(Object self) { return state(self, Iter.class, "unicodedata.GraphemeBreakIterator"); }
    private static Seg seg(Object self) { return state(self, Seg.class, "unicodedata.Segment"); }

    public static Object iterSelf(Object self) { return self; }

    public static Object iterNext(Object self) {
        Iter it = iter(self);
        int start = it.start, pos = it.next();
        if (pos < 0) throw new PyException("StopIteration", "");
        return newInstance((PyClass) ((PyInstance) self).slotValues.get("\u0000segment"), new Seg(it, start, pos));
    }

    public static Object segStr(Object self) {
        Seg s = seg(self);
        return new String(s.src.cps, (int) s.start, (int) (s.end - s.start));
    }

    public static Object segRepr(Object self) {
        Seg s = seg(self);
        return "<Segment " + s.start + ":" + s.end + ">";
    }

    public static Object readonly(Object self, Object value) { throw new PyException("AttributeError", "readonly attribute"); }

    public static Object segStart(Object self) { return seg(self).start; }
    public static Object segEnd(Object self) { return seg(self).end; }

    static String gcbName(int cp) { return UnicodeTables.value("grapheme_cluster_break", cp, false); }
    static String incbName(int cp) { return UnicodeTables.value("indic_conjunct_break", cp, false); }
}
