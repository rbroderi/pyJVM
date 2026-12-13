// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.BitSet;
import java.util.HashMap;
import java.util.Map;
import java.util.zip.DataFormatException;
import java.util.zip.Inflater;

/**
 * The Unicode Character Database tables of {@code unicodedata} (Q2 G2-7), read from the resource
 * {@code ucd/ucd-<version>.bin} that {@code tools/unicodedata_gen.py} writes from the lane's own CPython: 3.13 uses
 * Unicode 15.1.0, 3.14 16.0.0 and 3.15 17.0.0. The JDK's {@code Character} data and ICU are not used. The file is a header
 * and zlib sections (see the generator's docstring); sections are inflated on first use: the property tables with the
 * first property call ({@link #props}), the names with the first {@code name}/{@code lookup} ({@link #names}).
 *
 * <p>Every value is stored as the string the host's {@code unicodedata} gives for it (an int or float as its repr, "no
 * value" as ""), so the 3.2.0 view is the same string table with the generator's per-property difference runs on top.
 */
final class UnicodeTables {
    private UnicodeTables() {}

    static final String VERSION = LangVersion.atLeast(3, 15) ? "17.0.0" : LangVersion.atLeast(3, 14) ? "16.0.0" : "15.1.0";
    static final int SBASE = 0xAC00, LBASE = 0x1100, VBASE = 0x1161, TBASE = 0x11A7;
    static final int LCOUNT = 19, VCOUNT = 21, TCOUNT = 28, NCOUNT = VCOUNT * TCOUNT, SCOUNT = LCOUNT * NCOUNT;

    static boolean isHangul(int cp) { return cp >= SBASE && cp < SBASE + SCOUNT; }

    // ---- the file ----------------------------------------------------------------------------------------------------

    private static byte[] file;
    private static final Map<String, int[]> SECTIONS = new HashMap<>();   // tag -> {offset, compressed length, raw length}

    private static synchronized ByteBuffer section(String tag) {
        if (file == null) {
            String res = "ucd/ucd-" + VERSION + ".bin";
            try (InputStream in = UnicodeTables.class.getResourceAsStream(res)) {
                if (in == null) throw new PyException("SystemError", "unicodedata: resource " + res + " is missing");
                byte[] data = in.readAllBytes();
                ByteBuffer b = ByteBuffer.wrap(data);
                byte[] magic = new byte[8];
                b.get(magic);
                if (!new String(magic, StandardCharsets.ISO_8859_1).equals("PJUCD\0\1\0")) throw new PyException("SystemError", "unicodedata: bad table file");
                String v = str8(b);
                if (!v.equals(VERSION)) throw new PyException("SystemError", "unicodedata: table file is for Unicode " + v);
                int n = b.get() & 0xFF;
                for (int i = 0; i < n; i++) {
                    byte[] t = new byte[4];
                    b.get(t);
                    SECTIONS.put(new String(t, StandardCharsets.ISO_8859_1), new int[]{b.getInt(), b.getInt(), b.getInt()});
                }
                file = data;
            } catch (IOException e) {
                throw new PyException("SystemError", "unicodedata: cannot read " + res + ": " + e.getMessage());
            }
        }
        int[] s = SECTIONS.get(tag);
        if (s == null) throw new PyException("SystemError", "unicodedata: table section " + tag + " is missing");
        Inflater inf = new Inflater();
        try {
            inf.setInput(file, s[0], s[1]);
            byte[] raw = new byte[s[2]];
            int got = 0;
            while (got < raw.length && !inf.finished()) got += inf.inflate(raw, got, raw.length - got);
            if (got != raw.length) throw new PyException("SystemError", "unicodedata: table section " + tag + " is short");
            return ByteBuffer.wrap(raw);
        } catch (DataFormatException e) {
            throw new PyException("SystemError", "unicodedata: table section " + tag + " is corrupt");
        } finally {
            inf.end();
        }
    }

    static String str8(ByteBuffer b) {
        byte[] s = new byte[b.get() & 0xFF];
        b.get(s);
        return new String(s, StandardCharsets.ISO_8859_1);
    }

    private static String str16(ByteBuffer b) {
        byte[] s = new byte[b.getShort() & 0xFFFF];
        b.get(s);
        return new String(s, StandardCharsets.UTF_8);
    }

    private static String[] strings8(ByteBuffer b, int n) {
        String[] out = new String[n];
        for (int i = 0; i < n; i++) out[i] = str8(b);
        return out;
    }

    // ---- properties --------------------------------------------------------------------------------------------------

    /** One property: its value strings and a two-level index from code point to value number. */
    static final class Prop {
        final String[] values;
        private final int shift, mask;
        private final char[] i1, i2;

        Prop(ByteBuffer b) {
            values = new String[b.getShort() & 0xFFFF];
            for (int i = 0; i < values.length; i++) values[i] = str16(b);
            shift = b.get();
            mask = (1 << shift) - 1;
            i1 = new char[b.getInt()];
            b.asCharBuffer().get(i1);
            b.position(b.position() + 2 * i1.length);
            i2 = new char[b.getInt()];
            b.asCharBuffer().get(i2);
            b.position(b.position() + 2 * i2.length);
        }

        int index(int cp) { return i2[(i1[cp >>> shift] << shift) + (cp & mask)]; }
        String get(int cp) { return values[index(cp)]; }
    }

    /** The 3.2.0 values of one property where they differ from the current ones: sorted runs of code points. */
    static final class Runs {
        private final String[] values;
        private final int[] start, length;
        private final char[] value;

        Runs(ByteBuffer b) {
            values = new String[b.getShort() & 0xFFFF];
            for (int i = 0; i < values.length; i++) values[i] = str16(b);
            int n = b.getInt();
            start = new int[n];
            length = new int[n];
            value = new char[n];
            for (int i = 0; i < n; i++) {
                start[i] = b.getInt();
                length[i] = b.getInt();
                value[i] = b.getChar();
            }
        }

        /** The 3.2.0 value of {@code cp}, or null when it is the current one. */
        String get(int cp) {
            int lo = 0, hi = start.length - 1;
            while (lo <= hi) {
                int mid = (lo + hi) >>> 1;
                if (cp < start[mid]) hi = mid - 1;
                else if (cp >= start[mid] + length[mid]) lo = mid + 1;
                else return values[value[mid]];
            }
            return null;
        }
    }

    static final class Props {
        final Map<String, Prop> prop = new HashMap<>();
        final Map<String, Runs> old = new HashMap<>();
        final Prop combining, decomposition, quickcheck;
        final int[] combiningOf, quickcheckOf;        // per value number
        final int[][] decompOf;                        // per value number: the code points, null for none
        final boolean[] compatOf;                      // per value number: a <tag> (compatibility) decomposition
        final Map<Long, Integer> pairs = new HashMap<>();
        final BitSet firsts = new BitSet(), lasts = new BitSet();
        final Map<Integer, Integer> corrections = new HashMap<>();

        Props() {
            ByteBuffer b = section("PROP");
            int n = b.get() & 0xFF;
            for (int i = 0; i < n; i++) {
                String name = str8(b);
                prop.put(name, new Prop(b));
            }
            b = section("OLD ");
            n = b.get() & 0xFF;
            for (int i = 0; i < n; i++) {
                String name = str8(b);
                old.put(name, new Runs(b));
            }
            combining = prop.get("combining");
            combiningOf = new int[combining.values.length];
            for (int i = 0; i < combiningOf.length; i++) combiningOf[i] = Integer.parseInt(combining.values[i]);
            quickcheck = prop.get("quickcheck");
            quickcheckOf = new int[quickcheck.values.length];
            for (int i = 0; i < quickcheckOf.length; i++) quickcheckOf[i] = Integer.parseInt(quickcheck.values[i]);
            decomposition = prop.get("decomposition");
            decompOf = new int[decomposition.values.length][];
            compatOf = new boolean[decompOf.length];
            for (int i = 0; i < decompOf.length; i++) {
                String d = decomposition.values[i];
                compatOf[i] = d.startsWith("<");
                decompOf[i] = parseDecomposition(d);
            }
            b = section("COMP");
            n = b.getInt();
            for (int i = 0; i < n; i++) {
                int first = b.getInt(), last = b.getInt(), composite = b.getInt();
                pairs.put(((long) first << 21) | last, composite);
                firsts.set(first);
                lasts.set(last);
            }
            n = b.getShort() & 0xFFFF;
            for (int i = 0; i < n; i++) corrections.put(b.getInt(), b.getInt());
        }
    }

    /** The code points of a decomposition string ({@code "<compat> 0020 0301"} gives {0x20, 0x301}); null for "". */
    static int[] parseDecomposition(String d) {
        if (d.isEmpty()) return null;
        String[] parts = d.split(" ");
        int skip = parts[0].startsWith("<") ? 1 : 0;
        int[] out = new int[parts.length - skip];
        for (int i = skip; i < parts.length; i++) out[i - skip] = Integer.parseInt(parts[i], 16);
        return out;
    }

    private static volatile Props props;

    static Props props() {
        Props p = props;
        if (p == null) {
            synchronized (UnicodeTables.class) {
                if (props == null) props = new Props();
                p = props;
            }
        }
        return p;
    }

    /** The value string of property {@code name} for {@code cp}, in the 3.2.0 view when {@code old}. */
    static String value(String name, int cp, boolean old) {
        Props p = props();
        if (old) {
            Runs r = p.old.get(name);
            if (r != null) {
                String v = r.get(cp);
                if (v != null) return v;
            }
        }
        return p.prop.get(name).get(cp);
    }

    /** The current canonical combining class (normalization uses it for both views, as CPython does). */
    static int combining(int cp) {
        Props p = props();
        return p.combiningOf[p.combining.index(cp)];
    }

    // ---- names -------------------------------------------------------------------------------------------------------

    static final class Names {
        final String[] jamoL, jamoV, jamoT, prefixes;
        final int[] rangeStart, rangeEnd;
        final byte[] rangePrefix;
        final int[] codes;
        final String[] names;
        final Map<String, Integer> byName, aliases;
        final Map<String, int[]> sequences;

        Names() {
            ByteBuffer b = section("NAME");
            jamoL = strings8(b, b.get() & 0xFF);
            jamoV = strings8(b, b.get() & 0xFF);
            jamoT = strings8(b, b.get() & 0xFF);
            prefixes = strings8(b, b.get() & 0xFF);
            int n = b.getShort() & 0xFFFF;
            rangeStart = new int[n];
            rangeEnd = new int[n];
            rangePrefix = new byte[n];
            for (int i = 0; i < n; i++) {
                rangeStart[i] = b.getInt();
                rangeEnd[i] = b.getInt();
                rangePrefix[i] = b.get();
            }
            n = b.getInt();
            codes = new int[n];
            names = new String[n];
            byName = new HashMap<>(n * 2);
            int cp = 0;
            for (int i = 0; i < n; i++) {
                int delta = 0, shift = 0, x;
                do {
                    x = b.get() & 0xFF;
                    delta |= (x & 0x7F) << shift;
                    shift += 7;
                } while ((x & 0x80) != 0);
                cp += delta;
                codes[i] = cp;
                names[i] = str8(b);
                byName.put(names[i], cp);
            }
            n = b.getShort() & 0xFFFF;
            aliases = new HashMap<>(n * 2);
            for (int i = 0; i < n; i++) {
                int c = b.getInt();
                aliases.put(str8(b), c);
            }
            n = b.getShort() & 0xFFFF;
            sequences = new HashMap<>(n * 2);
            for (int i = 0; i < n; i++) {
                String name = str8(b);
                int[] seq = new int[b.get() & 0xFF];
                for (int j = 0; j < seq.length; j++) seq[j] = b.getInt();
                sequences.put(name, seq);
            }
        }

        /**
         * The number of the derived-name prefix whose range holds {@code cp} (0 is Hangul), or -1. A lookup-only range
         * (3.13 and 3.14 resolve Tangut ideograph names that {@code name()} does not give) has 0x80 added.
         */
        int prefixOf(int cp) {
            int lo = 0, hi = rangeStart.length - 1;
            while (lo <= hi) {
                int mid = (lo + hi) >>> 1;
                if (cp < rangeStart[mid]) hi = mid - 1;
                else if (cp > rangeEnd[mid]) lo = mid + 1;
                else return rangePrefix[mid] & 0xFF;
            }
            return -1;
        }

        String explicit(int cp) {
            int i = java.util.Arrays.binarySearch(codes, cp);
            return i >= 0 ? names[i] : null;
        }
    }

    private static volatile Names namesTable;

    static Names names() {
        Names n = namesTable;
        if (n == null) {
            synchronized (UnicodeTables.class) {
                if (namesTable == null) namesTable = new Names();
                n = namesTable;
            }
        }
        return n;
    }

    // ---- blocks (3.15) -----------------------------------------------------------------------------------------------

    private static volatile Object[] blocks;    // {int[] start, int[] end, String[] name}

    static String block(int cp) {
        Object[] t = blocks;
        if (t == null) {
            synchronized (UnicodeTables.class) {
                if (blocks == null) {
                    ByteBuffer b = section("BLCK");
                    int n = b.getShort() & 0xFFFF;
                    int[] s = new int[n], e = new int[n];
                    String[] names = new String[n];
                    for (int i = 0; i < n; i++) {
                        s[i] = b.getInt();
                        e[i] = b.getInt();
                        names[i] = str8(b);
                    }
                    blocks = new Object[]{s, e, names};
                }
                t = blocks;
            }
        }
        int[] s = (int[]) t[0], e = (int[]) t[1];
        int lo = 0, hi = s.length - 1;
        while (lo <= hi) {
            int mid = (lo + hi) >>> 1;
            if (cp < s[mid]) hi = mid - 1;
            else if (cp > e[mid]) lo = mid + 1;
            else return ((String[]) t[2])[mid];
        }
        return "No_Block";
    }
}
