// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * {@code unicodedata.normalize} and {@code is_normalized}: a port of {@code nfd_nfkd}, {@code nfc_nfkc} and
 * {@code is_normalized_quickcheck} of CPython's {@code Modules/unicodedata.c}, over {@link UnicodeTables}. The 3.2.0 view
 * ({@code old}) uses the 3.2.0 decompositions and the normalization corrections, and, as CPython does, the current
 * combining classes and composition pairs; its quick check always answers MAYBE. Strings are worked on as code points
 * (a lone surrogate is one code point, as in CPython).
 */
final class UnicodeNormalizer {
    private UnicodeNormalizer() {}

    static final int YES = 0, MAYBE = 1, NO = 2;

    private static int[] codePoints(String s) { return s.codePoints().toArray(); }

    /** NFD ({@code k} false) or NFKD of the code points {@code in}. */
    static int[] decompose(int[] in, boolean k, boolean old) {
        UnicodeTables.Props p = UnicodeTables.props();
        int[] out = new int[Math.max(16, in.length + in.length / 2)];
        int n = 0;
        int[] stack = new int[32];
        for (int ch : in) {
            int sp = 0;
            stack[sp++] = ch;
            while (sp > 0) {
                int code = stack[--sp];
                if (n + 3 > out.length) out = java.util.Arrays.copyOf(out, out.length * 2);
                if (UnicodeTables.isHangul(code)) {
                    int si = code - UnicodeTables.SBASE;
                    out[n++] = UnicodeTables.LBASE + si / UnicodeTables.NCOUNT;
                    out[n++] = UnicodeTables.VBASE + (si % UnicodeTables.NCOUNT) / UnicodeTables.TCOUNT;
                    int t = si % UnicodeTables.TCOUNT;
                    if (t != 0) out[n++] = UnicodeTables.TBASE + t;
                    continue;
                }
                if (old) {
                    Integer c = p.corrections.get(code);
                    if (c != null) {
                        stack[sp++] = c;
                        continue;
                    }
                }
                int[] d;
                boolean compat;
                if (old) {
                    String s = UnicodeTables.value("decomposition", code, true);
                    d = UnicodeTables.parseDecomposition(s);
                    compat = s.startsWith("<");
                } else {
                    int vi = p.decomposition.index(code);
                    d = p.decompOf[vi];
                    compat = p.compatOf[vi];
                }
                if (d == null || (compat && !k)) {
                    out[n++] = code;
                    continue;
                }
                if (sp + d.length > stack.length) stack = java.util.Arrays.copyOf(stack, stack.length * 2 + d.length);
                for (int i = d.length - 1; i >= 0; i--) stack[sp++] = d[i];
            }
        }
        sortCanonically(out, n);
        return java.util.Arrays.copyOf(out, n);
    }

    /** The canonical ordering: a stable sort, by combining class, of each run of non-starters. */
    private static void sortCanonically(int[] a, int n) {
        int i = 0;
        while (i < n) {
            if (UnicodeTables.combining(a[i]) == 0) {
                i++;
                continue;
            }
            int j = i + 1;
            while (j < n && UnicodeTables.combining(a[j]) != 0) j++;
            if (j - i > 1) sortRun(a, i, j);
            i = j;
        }
    }

    private static void sortRun(int[] a, int from, int to) {
        if (to - from < 20) {
            for (int x = from + 1; x < to; x++) {
                int v = a[x], cv = UnicodeTables.combining(v), y = x - 1;
                while (y >= from && UnicodeTables.combining(a[y]) > cv) {
                    a[y + 1] = a[y];
                    y--;
                }
                a[y + 1] = v;
            }
            return;
        }
        int[] count = new int[257];
        for (int x = from; x < to; x++) count[UnicodeTables.combining(a[x]) + 1]++;
        for (int c = 1; c < 257; c++) count[c] += count[c - 1];
        int[] tmp = new int[to - from];
        for (int x = from; x < to; x++) tmp[count[UnicodeTables.combining(a[x])]++] = a[x];
        System.arraycopy(tmp, 0, a, from, tmp.length);
    }

    /** NFC ({@code k} false) or NFKC of the code points {@code in}. */
    static int[] compose(int[] in, boolean k, boolean old) {
        UnicodeTables.Props p = UnicodeTables.props();
        int[] d = decompose(in, k, old);
        int n = d.length;
        boolean[] skipped = new boolean[n];
        int[] out = new int[n];
        int o = 0, i = 0;
        while (i < n) {
            if (skipped[i]) {
                i++;
                continue;
            }
            int code = d[i];
            if (code >= UnicodeTables.LBASE && code < UnicodeTables.LBASE + UnicodeTables.LCOUNT && i + 1 < n
                    && d[i + 1] >= UnicodeTables.VBASE && d[i + 1] < UnicodeTables.VBASE + UnicodeTables.VCOUNT) {
                code = UnicodeTables.SBASE + ((code - UnicodeTables.LBASE) * UnicodeTables.VCOUNT + d[i + 1] - UnicodeTables.VBASE) * UnicodeTables.TCOUNT;
                i += 2;
                if (i < n && d[i] > UnicodeTables.TBASE && d[i] < UnicodeTables.TBASE + UnicodeTables.TCOUNT) code += d[i++] - UnicodeTables.TBASE;
                out[o++] = code;
                continue;
            }
            if (!p.firsts.get(code)) {
                out[o++] = code;
                i++;
                continue;
            }
            int cur = code, comb = 0;
            for (int i1 = i + 1; i1 < n; i1++) {
                int code1 = d[i1], comb1 = UnicodeTables.combining(code1);
                if (comb != 0) {
                    if (comb1 == 0) break;
                    if (comb >= comb1) continue;      // blocked
                }
                Integer composite = p.lasts.get(code1) ? p.pairs.get(((long) cur << 21) | code1) : null;
                if (composite == null) {
                    if (comb1 == 0) break;
                    comb = comb1;
                    continue;
                }
                cur = composite;
                skipped[i1] = true;
                if (!p.firsts.get(cur)) break;
            }
            out[o++] = cur;
            i++;
        }
        return java.util.Arrays.copyOf(out, o);
    }

    /** {@code is_normalized_quickcheck}: YES, NO or MAYBE; with {@code yesOnly} a MAYBE stops the scan. */
    static int quickcheck(String s, boolean nfc, boolean k, boolean yesOnly, boolean old) {
        if (old) return MAYBE;
        boolean ascii = true;
        for (int i = 0; i < s.length() && ascii; i++) ascii = s.charAt(i) < 128;
        if (ascii) return YES;
        UnicodeTables.Props p = UnicodeTables.props();
        int shift = (nfc ? 4 : 0) + (k ? 2 : 0);
        int prev = 0, result = YES;
        for (int i = 0; i < s.length(); ) {
            int cp = s.codePointAt(i);
            i += Character.charCount(cp);
            int comb = UnicodeTables.combining(cp);
            if (comb != 0 && prev > comb) return NO;
            prev = comb;
            int q = (p.quickcheckOf[p.quickcheck.index(cp)] >> shift) & 3;
            if (q == NO) return NO;
            if (q == MAYBE) {
                if (yesOnly) return MAYBE;
                result = MAYBE;
            }
        }
        return result;
    }

    /** The normal form {@code form} ("NFC", "NFKC", "NFD" or "NFKD") of {@code s}, or null when {@code form} is none of them. */
    static String normalize(String form, String s, boolean old) {
        int[] r;
        switch (form) {
            case "NFC": r = compose(codePoints(s), false, old); break;
            case "NFKC": r = compose(codePoints(s), true, old); break;
            case "NFD": r = decompose(codePoints(s), false, old); break;
            case "NFKD": r = decompose(codePoints(s), true, old); break;
            default: return null;
        }
        return new String(r, 0, r.length);
    }

    static boolean isNfc(String form) { return form.equals("NFC") || form.equals("NFKC"); }
    static boolean isK(String form) { return form.equals("NFKC") || form.equals("NFKD"); }
    static boolean isForm(String form) { return form.equals("NFC") || form.equals("NFKC") || form.equals("NFD") || form.equals("NFKD"); }
}
