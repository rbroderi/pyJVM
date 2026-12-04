// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.List;

/**
 * Exhaustive differential check of {@link CjkCodec} (see tools/cjk_check.py, which runs the same sweep on CPython and
 * compares): prints one SHA-256 per sweep ({@code dec}, {@code enc}) over lines identical in format to the Python side;
 * with a second argument the lines themselves are written there so a mismatch can be diffed.
 *
 * <p>Decode domain (final decode, first error reported as start,end,kind): every 1- and 2-byte string; every 3-byte
 * string extending a 2-byte prefix that decodes as incomplete; every 4-byte string extending an incomplete 3-byte
 * prefix with a fourth byte from a fixed set. Encode domain: every code point alone, then the combining-pair strings.
 */
public final class CjkCheck {
    private static final int[] FOURTH = {0x2F, 0x30, 0x31, 0x32, 0x33, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39, 0x3A, 0x7F, 0x80, 0xFF};

    private final CjkCodec codec;
    private final MessageDigest md;
    private final PrintWriter dump;

    private CjkCheck(CjkCodec codec, MessageDigest md, PrintWriter dump) { this.codec = codec; this.md = md; this.dump = dump; }

    private void line(String s) {
        md.update((s + "\n").getBytes(StandardCharsets.UTF_8));
        if (dump != null) dump.println(s);
    }

    private static String hex(byte[] b, int n) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < n; i++) sb.append(String.format("%02x", b[i] & 255));
        return sb.toString();
    }

    private String decodeOne(byte[] d) {
        StringBuilder out = new StringBuilder();
        CjkCodec.Res r = codec.decode(d, 0, true, new long[]{codec.decInit()}, out);
        if (r.reason == null) {
            StringBuilder sb = new StringBuilder("o");
            int[] cps = out.codePoints().toArray();
            for (int i = 0; i < cps.length; i++) sb.append(i > 0 ? "," : "").append(Integer.toHexString(cps[i]));
            return sb.toString();
        }
        return "e" + r.errStart + "," + r.errEnd + "," + (r.reason.equals(CjkCodec.INCOMPLETE) ? "i" : "c");
    }

    private boolean incomplete(byte[] d) {
        return codec.decode(d, 0, true, new long[]{codec.decInit()}, new StringBuilder()).reason == CjkCodec.INCOMPLETE;
    }

    private void seq(byte[] d) { line(hex(d, d.length) + " " + decodeOne(d)); }

    void decodeSweep() {
        for (int a = 0; a < 256; a++) seq(new byte[]{(byte) a});
        for (int a = 0; a < 256; a++) for (int b = 0; b < 256; b++) seq(new byte[]{(byte) a, (byte) b});
        List<int[]> three = new ArrayList<>();
        for (int a = 0; a < 256; a++) for (int b = 0; b < 256; b++) {
            if (!incomplete(new byte[]{(byte) a, (byte) b})) continue;
            for (int c = 0; c < 256; c++) {
                byte[] d = {(byte) a, (byte) b, (byte) c};
                seq(d);
                if (incomplete(d)) three.add(new int[]{a, b, c});
            }
        }
        for (int[] p : three) for (int x : FOURTH) seq(new byte[]{(byte) p[0], (byte) p[1], (byte) p[2], (byte) x});
        if (codec.name.equals("hz")) {
            byte[] pre = {'~', '{'};
            for (int a = 0; a < 256; a++) seq(cat(pre, new byte[]{(byte) a}));
            for (int a = 0; a < 256; a++) for (int b = 0; b < 256; b++) seq(cat(pre, new byte[]{(byte) a, (byte) b}));
        }
        if (codec instanceof CjkCodec.Stateless st && st.jamoLead >= 0) {
            int l = st.jamoLead, f = st.jamoFiller;
            for (int x = 0xA0; x < 256; x++) for (int y = 0xA0; y < 256; y++) for (int z = 0xA0; z < 256; z++)
                seq(new byte[]{(byte) l, (byte) f, (byte) l, (byte) x, (byte) l, (byte) y, (byte) l, (byte) z});
            byte[] base = {(byte) l, (byte) f, (byte) l, (byte) 0xA1, (byte) l, (byte) 0xBF, (byte) l, (byte) 0xA1};
            for (int mark = -1; mark < 3; mark++) {
                byte[] b = base.clone();
                if (mark >= 0) b[2 + 2 * mark] = (byte) 0xA5;
                for (int k = 2; k <= 8; k++) seq(java.util.Arrays.copyOf(b, k));
            }
        }
    }

    private static byte[] cat(byte[] a, byte[] b) {
        byte[] r = java.util.Arrays.copyOf(a, a.length + b.length);
        System.arraycopy(b, 0, r, a.length, b.length);
        return r;
    }

    private String encodeOne(String s) {
        int[] cps = s.codePoints().toArray();
        CjkCodec.Bytes out = new CjkCodec.Bytes();
        CjkCodec.Res r = codec.encode(cps, 0, CjkCodec.FLUSH | CjkCodec.RESET, new long[]{codec.encInit()}, out);
        if (r.reason != null) return "e" + r.errStart + "," + r.errEnd;
        return hex(out.b, out.n);
    }

    // ------------------------------------------------------------------------------------- inputs-file protocol
    // (tools/cjk_check.py defines the domain and the line format; these emulate CPython's MultibyteCodec.decode/encode,
    // MultibyteIncrementalDecoder.decode and MultibyteIncrementalEncoder.encode for one fresh object per input)

    private static final int MAXDECPENDING = 8, MAXENCPENDING = 2;

    private static String cps(StringBuilder sb) {
        StringBuilder r = new StringBuilder();
        int[] c = sb.codePoints().toArray();
        for (int i = 0; i < c.length; i++) r.append(i > 0 ? "," : "").append(Integer.toHexString(c[i]));
        return r.toString();
    }

    private static String err(CjkCodec.Res r) {
        if (r.reason == CjkCodec.INTERNAL_REASON) return "x";
        return "e" + r.errStart + "," + r.errEnd + "," + (r.reason == CjkCodec.INCOMPLETE ? "i" : "c");
    }

    private String modeD(byte[] d) {
        StringBuilder out = new StringBuilder();
        CjkCodec.Res r = codec.decode(d, 0, true, new long[]{codec.decInit()}, out);
        return r.reason == null ? "o" + cps(out) : err(r);
    }

    private String modeR(byte[] d) {
        StringBuilder out = new StringBuilder();
        long[] st = {codec.decInit()};
        int pos = 0;
        while (true) {
            CjkCodec.Res r = codec.decode(d, pos, true, st, out);
            if (r.reason == null) return "o" + cps(out);
            if (r.reason == CjkCodec.INTERNAL_REASON) return "x";
            out.append('�');
            pos = r.errEnd;
        }
    }

    private String modeN(byte[] d) {
        StringBuilder out = new StringBuilder();
        long[] st = {codec.decInit()};
        CjkCodec.Res r = codec.decode(d, 0, false, st, out);
        if (r.reason != null) return err(r);
        int pend = d.length - r.pos;
        if (pend > MAXDECPENDING) return "e0," + d.length + ",p";
        return "o" + cps(out) + "|" + hex(java.util.Arrays.copyOfRange(d, r.pos, d.length), pend) + "|" + Long.toHexString(st[0]);
    }

    private String modeE(int[] c) {
        CjkCodec.Bytes out = new CjkCodec.Bytes();
        CjkCodec.Res r = codec.encode(c, 0, CjkCodec.FLUSH | CjkCodec.RESET, new long[]{codec.encInit()}, out);
        return r.reason == null ? hex(out.b, out.n) : err(r);
    }

    /** The {@code replace} path of CjkModule.encode: {@code "?"} encoded with no flags, else a raw {@code ?}. */
    private String modeQ(int[] c) {
        CjkCodec.Bytes out = new CjkCodec.Bytes();
        long[] st = {codec.encInit()};
        int pos = 0;
        while (true) {
            CjkCodec.Res r = codec.encode(c, pos, CjkCodec.FLUSH | CjkCodec.RESET, st, out);
            if (r.reason == null) return hex(out.b, out.n);
            if (r.reason == CjkCodec.INTERNAL_REASON) return "x";
            CjkCodec.Res q = codec.encode(new int[]{'?'}, 0, 0, st, out);
            if (q.reason != null || q.pos != 1) out.put('?');
            pos = r.errEnd;
        }
    }

    private String modeF(int[] c) {
        CjkCodec.Bytes out = new CjkCodec.Bytes();
        long[] st = {codec.encInit()};
        CjkCodec.Res r = codec.encode(c, 0, 0, st, out);
        if (r.reason != null) return err(r);
        if (c.length - r.pos > MAXENCPENDING) return "e" + r.pos + "," + c.length + ",p";
        byte[] pend = new String(c, r.pos, c.length - r.pos).getBytes(StandardCharsets.UTF_8);
        byte[] le = new byte[1 + pend.length + 8];
        le[0] = (byte) pend.length;
        System.arraycopy(pend, 0, le, 1, pend.length);
        for (int i = 0; i < 8; i++) le[1 + pend.length + i] = (byte) (st[0] >>> (8 * i));
        byte[] be = new byte[le.length + 1];     // big-endian with a leading 0: non-negative
        for (int i = 0; i < le.length; i++) be[be.length - 1 - i] = le[i];
        return hex(out.b, out.n) + "|" + new java.math.BigInteger(be).toString(16);
    }

    private static byte[] unhex(String s) {
        byte[] b = new byte[s.length() / 2];
        for (int i = 0; i < b.length; i++) b[i] = (byte) Integer.parseInt(s, 2 * i, 2 * i + 2, 16);
        return b;
    }

    private static int[] uncps(String s) {
        String[] p = s.split("\\.");
        int[] c = new int[p.length];
        for (int i = 0; i < p.length; i++) c[i] = Integer.parseInt(p[i], 16);
        return c;
    }

    /** Reads the inputs file line by line; prints {@code dec <sha>} and {@code enc <sha>}. */
    static void inputs(CjkCodec codec, String file, String dumpFile) throws Exception {
        MessageDigest dec = MessageDigest.getInstance("SHA-256"), enc = MessageDigest.getInstance("SHA-256");
        PrintWriter dump = dumpFile != null ? new PrintWriter(dumpFile, StandardCharsets.UTF_8) : null;
        CjkCheck c = new CjkCheck(codec, null, dump);
        try (java.io.BufferedReader in = java.nio.file.Files.newBufferedReader(java.nio.file.Path.of(file), StandardCharsets.US_ASCII)) {
            String l;
            while ((l = in.readLine()) != null) {
                char mode = l.charAt(0);
                String payload = l.substring(2);
                String res = switch (mode) {
                    case 'd' -> c.modeD(unhex(payload));
                    case 'r' -> c.modeR(unhex(payload));
                    case 'n' -> c.modeN(unhex(payload));
                    case 'e' -> c.modeE(uncps(payload));
                    case 'q' -> c.modeQ(uncps(payload));
                    case 'f' -> c.modeF(uncps(payload));
                    default -> throw new IllegalArgumentException("bad inputs line " + l);
                };
                String line = l + " " + res + "\n";
                (mode == 'd' || mode == 'r' || mode == 'n' ? dec : enc).update(line.getBytes(StandardCharsets.UTF_8));
                if (dump != null) dump.print(line);
            }
        }
        if (dump != null) dump.close();
        for (String which : new String[]{"dec", "enc"}) {
            StringBuilder sb = new StringBuilder();
            for (byte b : (which.equals("dec") ? dec : enc).digest()) sb.append(String.format("%02x", b & 255));
            System.out.println(which + " " + sb);
        }
    }

    void encodeSweep() {
        for (int cp = 0; cp < 0x110000; cp++) line(Integer.toHexString(cp) + " " + encodeOne(new String(Character.toChars(cp))));
        if (codec.name.equals("hz")) {
            for (int cp = 0; cp < 0x110000; cp++) {
                String c = new String(Character.toChars(cp));
                pairLine(c + "a"); pairLine("a" + c); pairLine(c + c);
            }
        }
        if (codec instanceof CjkCodec.Stateless st) {
            List<Integer> firsts = new ArrayList<>(), seconds = new ArrayList<>();
            for (int[] p : st.pairs) { if (!firsts.contains(p[0])) firsts.add(p[0]); if (!seconds.contains(p[1])) seconds.add(p[1]); }
            for (int a : firsts) {
                List<Integer> bs = new ArrayList<>(seconds);
                bs.add(0x41); bs.add(0x3042); bs.add(a);
                for (int b : seconds) bs.add(b + 0x10000);      // followers above U+FFFF (the 3.13 truncation, plan 3.5)
                bs.add(0x10000); bs.add(0x20000);
                String A = new String(Character.toChars(a));
                for (int b : bs) pairLine(A + new String(Character.toChars(b)));
                pairLine(A);
                pairLine("A" + A);
                pairLine(A + "ÿ");
            }
        }
    }

    private void pairLine(String s) {
        StringBuilder k = new StringBuilder();
        s.codePoints().forEach(c -> k.append(Integer.toHexString(c)).append('.'));
        line("s" + k + " " + encodeOne(s));
    }

    /** {@code CjkCheck <codec> [DUMP]} (enumerated sweeps) or {@code CjkCheck <codec> --inputs FILE [--trunc16] [DUMP]}. */
    public static void main(String[] argv) throws Exception {
        List<String> rest = new ArrayList<>(List.of(argv));
        if (rest.remove("--trunc16")) CjkCodec.pairTrunc16 = true;      // the running CPython is 3.13 (plan 3.5)
        String[] args = rest.toArray(new String[0]);
        CjkCodec codec = CjkCodec.forName(args[0]);
        if (codec == null) throw new IllegalArgumentException("no codec " + args[0]);
        if (args.length > 2 && args[1].equals("--inputs")) {
            inputs(codec, args[2], args.length > 3 ? args[3] : null);
            return;
        }
        for (String which : new String[]{"dec", "enc"}) {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            PrintWriter dump = args.length > 1 ? new PrintWriter(args[1] + "." + which + ".txt", StandardCharsets.UTF_8) : null;
            CjkCheck c = new CjkCheck(codec, md, dump);
            if (which.equals("dec")) c.decodeSweep(); else c.encodeSweep();
            if (dump != null) dump.close();
            StringBuilder sb = new StringBuilder();
            for (byte b : md.digest()) sb.append(String.format("%02x", b & 255));
            System.out.println(which + " " + sb);
        }
    }
}
