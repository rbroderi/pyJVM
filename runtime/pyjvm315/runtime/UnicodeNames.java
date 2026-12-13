// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.nio.charset.StandardCharsets;

/**
 * {@code unicodedata.name} and {@code lookup}: ports of {@code _getucname} and {@code _getcode} of CPython's
 * {@code Modules/unicodedata.c} over {@link UnicodeTables.Names}. Hangul syllable names are built from the jamo short
 * names; names {@code <PREFIX><HEX>} (CJK ideographs, Tangut, ...) come from the prefix ranges; every other name is
 * stored. Lookup is ASCII case-insensitive; aliases and named sequences are found by the current view only. (The C API
 * capsule {@code _ucnhash_CAPI} does not exist in pyJVM: {@code \N{...}} in the compiler has its own table.)
 */
final class UnicodeNames {
    private UnicodeNames() {}

    static final int NAME_MAXLEN = 256;

    /** The name of {@code cp}, or null; in the 3.2.0 view a character unassigned in 3.2.0 has none. */
    static String name(int cp, boolean old) {
        if (old && UnicodeTables.value("category", cp, true).equals("Cn")) return null;
        UnicodeTables.Names t = UnicodeTables.names();
        int pid = t.prefixOf(cp);
        if (pid == 0) {
            int s = cp - UnicodeTables.SBASE;
            return t.prefixes[0] + t.jamoL[s / UnicodeTables.NCOUNT] + t.jamoV[(s % UnicodeTables.NCOUNT) / UnicodeTables.TCOUNT]
                + t.jamoT[s % UnicodeTables.TCOUNT];
        }
        if (pid > 0 && pid < 0x80) return t.prefixes[pid] + String.format("%04X", cp);
        return pid >= 0x80 ? null : t.explicit(cp);
    }

    /** {@code PyOS_strnicmp(name + at, s, len(s)) == 0}. */
    private static boolean startsWithIgnoreCase(byte[] name, int at, String s) {
        if (name.length - at < s.length()) return false;
        for (int i = 0; i < s.length(); i++) if (upper(name[at + i]) != upper((byte) s.charAt(i))) return false;
        return true;
    }

    private static int upper(byte b) {
        int c = b & 0xFF;
        return c >= 'a' && c <= 'z' ? c - 32 : c;
    }

    /** {@code find_syllable}: the longest jamo short name of {@code column} at {@code at}; {len, index} (index -1 for none). */
    private static int[] syllable(byte[] name, int at, String[] column) {
        int len = -1, pos = -1;
        for (int i = 0; i < column.length; i++) {
            String s = column[i];
            if (s.length() <= len) continue;
            if (startsWithIgnoreCase(name, at, s)) {
                len = s.length();
                pos = i;
            }
        }
        return new int[]{Math.max(len, 0), pos};
    }

    /** {@code parse_hex_code}: 4 to 6 hex digits, no leading 0, at most 10FFFF; else -1. */
    private static int hex(byte[] name, int at) {
        int n = name.length - at;
        if (n < 4 || n > 6 || name[at] == '0') return -1;
        int v = 0;
        for (int i = at; i < name.length; i++) {
            int c = upper(name[i]);
            if (c >= '0' && c <= '9') v = v * 16 + c - '0';
            else if (c >= 'A' && c <= 'F') v = v * 16 + c - 'A' + 10;
            else return -1;
        }
        return v > 0x10FFFF ? -1 : v;
    }

    /**
     * {@code lookup(name)}: the character (or named sequence) as a String; KeyError otherwise. {@code name} is the UTF-8 of a
     * str, or a bytes object's bytes.
     */
    static String lookup(byte[] name, boolean old) {
        if (name.length > NAME_MAXLEN) throw new PyException("KeyError", "name too long");
        UnicodeTables.Names t = UnicodeTables.names();
        int i = 0;
        while (i < t.prefixes.length && !startsWithIgnoreCase(name, 0, t.prefixes[i])) i++;
        if (i == 0) {
            int at = t.prefixes[0].length();
            int[] l = syllable(name, at, t.jamoL);
            at += l[0];
            int[] v = syllable(name, at, t.jamoV);
            at += v[0];
            int[] tt = syllable(name, at, t.jamoT);
            at += tt[0];
            if (l[1] < 0 || v[1] < 0 || tt[1] < 0 || at != name.length) throw undefined(name);
            return Character.toString(UnicodeTables.SBASE + (l[1] * UnicodeTables.VCOUNT + v[1]) * UnicodeTables.TCOUNT + tt[1]);
        }
        if (i < t.prefixes.length) {
            int v = hex(name, t.prefixes[i].length());
            int pid = v < 0 ? -1 : t.prefixOf(v);
            if (pid < 0 || (pid & 0x7F) != i) throw undefined(name);
            return Character.toString(v);
        }
        byte[] up = new byte[name.length];
        for (int j = 0; j < name.length; j++) up[j] = (byte) upper(name[j]);
        String key = new String(up, StandardCharsets.ISO_8859_1);
        Integer cp = t.byName.get(key);
        if (cp != null) return Character.toString(cp);
        if (!old) {
            cp = t.aliases.get(key);
            if (cp != null) return Character.toString(cp);
            int[] seq = t.sequences.get(key);
            if (seq != null) return new String(seq, 0, seq.length);
        }
        throw undefined(name);
    }

    /** {@code KeyError: undefined character name '%s'}: the text stops at a NUL, as C's {@code %s} does. */
    private static PyException undefined(byte[] name) {
        int n = 0;
        while (n < name.length && name[n] != 0) n++;
        return new PyException("KeyError", "undefined character name '" + new String(name, 0, n, StandardCharsets.UTF_8) + "'");
    }
}
