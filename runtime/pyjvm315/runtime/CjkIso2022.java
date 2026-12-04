// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.HashMap;
import java.util.Map;

/**
 * The ISO-2022 codecs of CPython's {@code _codecs_iso2022.c}: one engine, parametrised by the codec record of the
 * generated table {@code cjk/iso2022.bin} (tools/cjk_gen.py {@code --iso2022}; layout documented there). The decoder and
 * encoder are a line-for-line port of {@code ENCODER_INIT}, {@code ENCODER_RESET}, {@code ENCODER},
 * {@code DECODER_INIT}, {@code DECODER_RESET}, {@code iso2022processesc} and {@code DECODER}; only the designations'
 * decoder and encoder functions are table lookups.
 *
 * <p>State ({@code c[8]} little-endian in a {@code long}): {@code G0 = st & 0xFF}, {@code G1 = st >> 8 & 0xFF},
 * {@code G2 = st >> 16 & 0xFF}, flags {@code = st >> 32 & 0xFF} ({@link #F_SHIFTED}, {@link #F_ESCTHROUGHOUT}); a
 * charset is the escape's final byte, with bit 0x80 set for a double-byte set.
 */
final class CjkIso2022 extends CjkCodec {
    static final int ESC = 0x1B, SO = 0x0E, SI = 0x0F, LF = 0x0A, MAX_ESCSEQLEN = 16;
    static final int CHARSET_ASCII = 'B', CHARSET_DBCS = 0x80, CHARSET_JISX0208 = 'B' | CHARSET_DBCS;
    static final int CHARSET_ISO8859_1 = 'A', CHARSET_ISO8859_7 = 'F';
    static final int F_SHIFTED = 1, F_ESCTHROUGHOUT = 2;
    static final int NO_SHIFT = 1, USE_G2 = 2, USE_JISX0208_EXT = 4;
    static final int COMBO = 0x200000;

    /** One designation record of iso2022.bin: {@code (mark, plane, width, grid, pair_only)}. */
    record Designation(int mark, int plane, int width, int[] grid, boolean pairOnly) {}

    /** One codec record: flags, designations in the encoder's order, the single and pair encode maps. */
    static final class Config {
        int flags;
        Designation[] des;
        /** BMP code point -> {@code designation index << 16 | code}, -1 when unmapped. */
        int[] encBmp = new int[0x10000];
        final Map<Integer, Integer> encHigh = new HashMap<>();
        /** {@code (body, modifier, designation index, code)}: the pair encode map (jp_2004, jp_3; empty otherwise). */
        int[][] pairEnc;
        /**
         * The pair bodies' own entries {@code (body, 0)} of CPython's pair map, which iso2022.bin does not hold: body ->
         * {@code designation index << 16 | code}, taken from the inverse of the pairs-only designation's grid. Reached
         * only on 3.13, where a follower truncating to 0 (U+10000) selects it (plan 3.5).
         */
        final Map<Integer, Integer> bodyCode = new HashMap<>();
        /** charset -> index of the first designation with that mark (the decoder's lookup), -1 when none. */
        int[] byMark = new int[256];
    }

    /** iso2022.bin, read once on first use. */
    static final class Tables {
        static final int[][] PAIRS;
        static final Map<String, Config> CODECS = new HashMap<>();

        private static byte[] buf;
        private static int at;

        private static int u() {
            int v = 0, shift = 0;
            while (true) {
                int c = buf[at++] & 255;
                v |= (c & 0x7F) << shift;
                if (c < 0x80) return v;
                shift += 7;
            }
        }

        private static int s() {
            int v = u();
            return (v >>> 1) ^ -(v & 1);
        }

        static {
            buf = readAll(resource("iso2022.bin"));
            at = 0;
            if (u() != 1) throw new IllegalStateException("bad codec table iso2022.bin");
            PAIRS = new int[u()][];
            for (int k = 0; k < PAIRS.length; k++) PAIRS[k] = new int[]{u(), u()};
            int[][] grids = new int[u()][];
            for (int g = 0; g < grids.length; g++) {
                int width = u();
                int[] cells = new int[width == 1 ? 96 : 94 * 94];
                int prev = 0;
                for (int i = 0; i < cells.length; i++) cells[i] = prev += s();
                grids[g] = cells;
            }
            for (int k = u(); k > 0; k--) {
                int len = u();
                String name = new String(buf, at, len, java.nio.charset.StandardCharsets.UTF_8);
                at += len;
                Config c = new Config();
                c.flags = u();
                c.des = new Designation[u()];
                java.util.Arrays.fill(c.byMark, -1);
                for (int i = 0; i < c.des.length; i++) {
                    int mark = u(), plane = u(), width = u(), grid = u(), po = u();
                    c.des[i] = new Designation(mark, plane, width, grids[grid], po != 0);
                    if (c.byMark[mark] < 0) c.byMark[mark] = i;
                }
                java.util.Arrays.fill(c.encBmp, -1);
                int cp = 0;
                for (int n = u(); n > 0; n--) {
                    cp += u();
                    int idx = u(), code = u(), v = idx << 16 | code;
                    if (cp < 0x10000) c.encBmp[cp] = v; else c.encHigh.put(cp, v);
                }
                c.pairEnc = new int[u()][];
                for (int i = 0; i < c.pairEnc.length; i++) c.pairEnc[i] = new int[]{u(), u(), u(), u()};
                for (int[] p : c.pairEnc) {
                    if (c.bodyCode.containsKey(p[0])) continue;
                    int[] cells = c.des[p[2]].grid();
                    for (int j = 0; j < cells.length; j++) {
                        if (cells[j] == p[0]) { c.bodyCode.put(p[0], p[2] << 16 | (j / 94 + 0x21) << 8 | (j % 94 + 0x21)); break; }
                    }
                }
                CODECS.put(name, c);
            }
            if (at != buf.length) throw new IllegalStateException("bad codec table iso2022.bin (trailing data)");
            buf = null;
        }
    }

    final Config cfg;

    CjkIso2022(String name) {
        super(name);
        cfg = Tables.CODECS.get(name);
        if (cfg == null) throw new IllegalStateException("no iso2022 table for " + name);
    }

    private boolean isset(int flag) { return (cfg.flags & flag) != 0; }

    private static int g(long st, int dn) { return (int) (st >>> (8 * dn)) & 0xFF; }

    private static long setg(long st, int dn, int v) { return (st & ~(0xFFL << (8 * dn))) | ((long) v << (8 * dn)); }

    private static boolean getflag(long st, int f) { return ((st >>> 32) & f) != 0; }

    private static long setflag(long st, int f) { return st | ((long) f << 32); }

    private static long clearflag(long st, int f) { return st & ~((long) f << 32); }

    // ---------------------------------------------------------------------------------------------- encoder

    /** {@code ENCODER_INIT(iso2022)}: flags cleared, G0 = G1 = ASCII. */
    @Override
    long encInit() { return setg(setg(0, 0, CHARSET_ASCII), 1, CHARSET_ASCII); }

    /** {@code ENCODER_RESET(iso2022)}: {@code SI} first, then {@code ESC ( B}. */
    @Override
    void encReset(Bytes out, long[] st) {
        if (getflag(st[0], F_SHIFTED)) {
            out.put(SI);
            st[0] = clearflag(st[0], F_SHIFTED);
        }
        if (g(st[0], 0) != CHARSET_ASCII) {
            out.put(ESC); out.put('('); out.put('B');
            st[0] = setg(st[0], 0, CHARSET_ASCII);
        }
    }

    /** The single encode map: {@code designation index << 16 | code}, or -1. */
    private int single(int cp) {
        if (cp < 0x10000) return cfg.encBmp[cp];
        Integer v = cfg.encHigh.get(cp);
        return v == null ? -1 : v;
    }

    /**
     * The pairs-only designation's answer for {@code body} followed by {@code follower}: {@code designation index << 16 |
     * code}, or -1 for no match. A NUL follower is never a modifier; the follower is then truncated to 16 bits on 3.13
     * ({@link #pairTrunc16}) or must fit in 16 bits (3.14+), and a modifier of 0 is the body's own entry.
     */
    private int pairCode(int body, int follower) {
        if (follower == 0) return -1;
        int m = pairTrunc16 ? follower & 0xFFFF : follower;
        if (m > 0xFFFF) return -1;
        if (m == 0) return cfg.bodyCode.getOrDefault(body, -1);
        for (int[] p : cfg.pairEnc) {
            if (p[0] == body && p[1] == m) return p[2] << 16 | p[3];
        }
        return -1;
    }

    /** One step of {@code ENCODER(iso2022)}: the character at {@code c[i]}; a pair body may consume two characters. */
    @Override
    int enc(int[] c, int i, int n, boolean flush, Bytes out, long[] st) {
        int cp = c[i];
        long s = st[0];
        if (cp < 0x80) {
            if (g(s, 0) != CHARSET_ASCII) {
                out.put(ESC); out.put('('); out.put('B');
                s = setg(s, 0, CHARSET_ASCII);
            }
            if (getflag(s, F_SHIFTED)) {
                out.put(SI);
                s = clearflag(s, F_SHIFTED);
            }
            out.put(cp);
            st[0] = s;
            return 1;
        }
        int v = -1, insize = 1;
        if (cfg.pairEnc.length > 0 && cfg.bodyCode.containsKey(cp)) {
            // the pairs-only designation answers MULTIPLE_AVAIL for a body: it needs the next character (or the flush)
            if (i + 1 >= n) {
                if (!flush) return 0;
            } else {
                v = pairCode(cp, c[i + 1]);
                if (v >= 0) insize = 2;
            }
        }
        if (v < 0) v = single(cp);
        if (v < 0) return -1;
        Designation dsg = cfg.des[v >>> 16];
        int encoded = v & 0xFFFF;
        switch (dsg.plane()) {
            case 0 -> {
                if (getflag(s, F_SHIFTED)) {
                    out.put(SI);
                    s = clearflag(s, F_SHIFTED);
                }
                if (g(s, 0) != dsg.mark()) {
                    if (dsg.width() == 1) {
                        out.put(ESC); out.put('('); out.put(dsg.mark() & 0x7F);
                    } else if (dsg.mark() == CHARSET_JISX0208) {
                        out.put(ESC); out.put('$'); out.put(dsg.mark() & 0x7F);
                    } else {
                        out.put(ESC); out.put('$'); out.put('('); out.put(dsg.mark() & 0x7F);
                    }
                    s = setg(s, 0, dsg.mark());
                }
            }
            case 1 -> {
                if (g(s, 1) != dsg.mark()) {
                    if (dsg.width() == 1) {
                        out.put(ESC); out.put(')'); out.put(dsg.mark() & 0x7F);
                    } else {
                        out.put(ESC); out.put('$'); out.put(')'); out.put(dsg.mark() & 0x7F);
                    }
                    s = setg(s, 1, dsg.mark());
                }
                if (!getflag(s, F_SHIFTED)) {
                    out.put(SO);
                    s = setflag(s, F_SHIFTED);
                }
            }
            default -> {
                return INTERNAL;        // G2 and G3: the encoder never designates them
            }
        }
        if (dsg.width() == 1) out.put(encoded);
        else { out.put(encoded >> 8); out.put(encoded & 0xFF); }
        st[0] = s;
        return insize;
    }

    // ---------------------------------------------------------------------------------------------- decoder

    /** {@code DECODER_INIT(iso2022)}: flags cleared, G0 = G1 = G2 = ASCII. */
    @Override
    long decInit() { return setg(setg(setg(0, 0, CHARSET_ASCII), 1, CHARSET_ASCII), 2, CHARSET_ASCII); }

    /** {@code DECODER_RESET(iso2022)}: G0 = ASCII, {@code F_SHIFTED} cleared; G1, G2 and {@code F_ESCTHROUGHOUT} kept. */
    @Override
    long decReset(long st) { return clearflag(setg(st, 0, CHARSET_ASCII), F_SHIFTED); }

    private static boolean isEscEnd(int c) { return (c >= 'A' && c <= 'Z') || c == '@'; }

    private static boolean isIso2022Esc(int c2) { return c2 == '(' || c2 == ')' || c2 == '$' || c2 == '.' || c2 == '&'; }

    /**
     * {@code iso2022processesc}: the escape at {@code d[pos]}. Returns its length when it designated a charset, 0 for
     * "too few" ({@code MBERR_TOOFEW}), or minus the length of an illegal sequence.
     */
    private int processEsc(byte[] d, int pos, int n, long[] st) {
        int inleft = n - pos, esclen = 0;
        for (int i = 1; i < MAX_ESCSEQLEN; i++) {
            if (i >= inleft) return 0;
            int b = d[pos + i] & 255;
            if (isEscEnd(b)) {
                esclen = i + 1;
                break;
            } else if (isset(USE_JISX0208_EXT) && i + 1 < inleft && b == '&' && (d[pos + i + 1] & 255) == '@') {
                i += 2;
            }
        }
        int charset, designation;
        int b2 = inleft > 1 ? d[pos + 1] & 255 : -1, b3 = inleft > 2 ? d[pos + 2] & 255 : -1;
        switch (esclen) {
            case 0:
                return -1;      // unterminated escape sequence
            case 3:
                if (b2 == '$') {
                    charset = b3 | CHARSET_DBCS;
                    designation = 0;
                } else {
                    charset = b3;
                    if (b2 == '(') designation = 0;
                    else if (b2 == ')') designation = 1;
                    else if (isset(USE_G2) && b2 == '.') designation = 2;
                    else return -3;
                }
                break;
            case 4:
                if (b2 != '$') return -4;
                charset = (d[pos + 3] & 255) | CHARSET_DBCS;
                if (b3 == '(') designation = 0;
                else if (b3 == ')') designation = 1;
                else return -4;
                break;
            case 6:     // designation with prefix
                if (isset(USE_JISX0208_EXT) && (d[pos + 3] & 255) == ESC && (d[pos + 4] & 255) == '$' && (d[pos + 5] & 255) == 'B') {
                    charset = 'B' | CHARSET_DBCS;
                    designation = 0;
                } else {
                    return -6;
                }
                break;
            default:
                return -esclen;
        }
        // raise error when the charset is not designated for this encoding
        if (charset != CHARSET_ASCII && cfg.byMark[charset] < 0) return -esclen;
        st[0] = setg(st[0], designation, charset);
        return esclen;
    }

    /**
     * {@code iso2022processg2}: {@code ESC N x} (three bytes available) through the charset held in G2: ASCII, ISO 8859-1
     * (high half, {@code x + 0x80}) or ISO 8859-7 ({@code ISO8859_7_DECODE}, long masks); any other charset is
     * {@link #INTERNAL}. Returns 3, or -3 for an illegal sequence.
     */
    private int processG2(byte[] d, int pos, StringBuilder out, long[] st) {
        int g2 = g(st[0], 2), b3 = d[pos + 2] & 255;
        if (g2 == CHARSET_ISO8859_1) {
            if (b3 < 0x80) out.append((char) (b3 + 0x80));
            else return -3;
        } else if (g2 == CHARSET_ISO8859_7) {
            int c = b3 ^ 0x80;
            if (c < 0xa0) out.append((char) c);
            else if (c < 0xc0 && (0x288f3bc9L & (1L << (c - 0xa0))) != 0) out.append((char) c);
            else if (c >= 0xb4 && c <= 0xfe && (c >= 0xd4 || (0xbffffd77L & (1L << (c - 0xb4))) != 0)) out.append((char) (0x02d0 + c));
            else if (c == 0xa1) out.append((char) 0x2018);
            else if (c == 0xa2) out.append((char) 0x2019);
            else if (c == 0xaf) out.append((char) 0x2015);
            else return -3;
        } else if (g2 == CHARSET_ASCII) {
            if ((b3 & 0x80) != 0) return -3;
            out.append((char) b3);
        } else {
            return INTERNAL;
        }
        return 3;
    }

    /** One step of {@code DECODER(iso2022)} at {@code d[pos]}. */
    @Override
    int dec(byte[] d, int pos, int n, StringBuilder out, long[] st) {
        int c = d[pos] & 255;
        if (getflag(st[0], F_ESCTHROUGHOUT)) {
            // ESC throughout mode: for non-iso2022 escape sequences
            out.append((char) c);       // assume as ISO-8859-1
            if (isEscEnd(c)) st[0] = clearflag(st[0], F_ESCTHROUGHOUT);
            return 1;
        }
        switch (c) {
            case ESC: {
                if (n - pos < 2) return 0;
                int c2 = d[pos + 1] & 255;
                if (isIso2022Esc(c2)) return processEsc(d, pos, n, st);
                if (isset(USE_G2) && c2 == 'N') {       // SS2
                    if (n - pos < 3) return 0;
                    return processG2(d, pos, out, st);
                }
                out.append((char) ESC);
                st[0] = setflag(st[0], F_ESCTHROUGHOUT);
                return 1;
            }
            case SI:
                if (isset(NO_SHIFT)) break;
                st[0] = clearflag(st[0], F_SHIFTED);
                return 1;
            case SO:
                if (isset(NO_SHIFT)) break;
                st[0] = setflag(st[0], F_SHIFTED);
                return 1;
            case LF:
                st[0] = clearflag(st[0], F_SHIFTED);
                out.append((char) LF);
                return 1;
            default:
                if (c < 0x20) break;        // C0
                if (c >= 0x80) return -1;
                int charset = getflag(st[0], F_SHIFTED) ? g(st[0], 1) : g(st[0], 0);
                if (charset == CHARSET_ASCII) break;
                int di = cfg.byMark[charset];
                if (di < 0) return -1;      // a charset forced by setstate that the codec lacks (plan U5)
                Designation dsg = cfg.des[di];
                if (n - pos < dsg.width()) return 0;
                int decoded;
                if (dsg.width() == 1) {
                    decoded = dsg.grid()[c - 0x20];
                } else {
                    int c2 = d[pos + 1] & 255;
                    decoded = c >= 0x21 && c <= 0x7E && c2 >= 0x21 && c2 <= 0x7E ? dsg.grid()[(c - 0x21) * 94 + c2 - 0x21] : -1;
                }
                if (decoded < 0) return -dsg.width();
                if (decoded >= COMBO) {     // JIS X 0213 pairs
                    int[] p = Tables.PAIRS[decoded - COMBO];
                    out.appendCodePoint(p[0]).appendCodePoint(p[1]);
                } else {
                    out.appendCodePoint(decoded);
                }
                return dsg.width();
        }
        // bypass
        out.append((char) c);
        return 1;
    }
}
