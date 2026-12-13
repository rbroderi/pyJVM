// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.math.BigInteger;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;

import pyjvm315.runtime.HashlibHmac.Hm;
import pyjvm315.runtime.HashlibModule.Algo;

/**
 * {@code _hashlib.pbkdf2_hmac} (RFC 8018, a loop over {@link HashlibHmac}) and {@code _hashlib.scrypt} (RFC 7914: Salsa20/8,
 * BlockMix, ROMix over PBKDF2-HMAC-SHA256). Both are written here over the digests of {@link HashlibModule}; the argument checks,
 * their order and their texts follow CPython's {@code _hashopenssl.c} per lane (3.13, 3.14 and 3.15 differ). The memory scrypt
 * would need ({@code 128 * r * (n + p + 2)} bytes) is compared with {@code maxmem} (32 MiB when 0, as OpenSSL does) and with a
 * hard cap of 1 GiB before anything is allocated.
 */
final class HashlibKdf {
    private HashlibKdf() {}

    private static final BigInteger INT_MAX = BigInteger.valueOf(Integer.MAX_VALUE);
    private static final BigInteger UINT32_MAX = BigInteger.valueOf(0xFFFFFFFFL);
    private static final BigInteger CAP = BigInteger.valueOf(1L << 30);
    private static final BigInteger DEFAULT_MAXMEM = BigInteger.valueOf(32L << 20);

    private static PyException err(String type, String msg) { return HashlibModule.err(type, msg); }

    private static int lane() { return LangVersion.atLeast(3, 15) ? 2 : LangVersion.atLeast(3, 14) ? 1 : 0; }

    // ------------------------------------------------------------------------------------------------ PBKDF2

    static byte[] pbkdf2(Algo a, byte[] password, byte[] salt, int iterations, int dklen) {
        Hm base = Hm.key(a, password);
        int hlen = a.digestSize;
        byte[] out = new byte[dklen];
        int blocks = (dklen + hlen - 1) / hlen;
        for (int i = 1; i <= blocks; i++) {
            Hm h = base.copy();
            h.inner.update(salt);
            h.inner.update(new byte[]{(byte) (i >>> 24), (byte) (i >>> 16), (byte) (i >>> 8), (byte) i});
            byte[] u = h.digest();
            byte[] t = u.clone();
            for (int j = 1; j < iterations; j++) {
                Hm g = base.copy();
                g.inner.update(u);
                u = g.digest();
                for (int k = 0; k < t.length; k++) t[k] ^= u[k];
            }
            int off = (i - 1) * hlen;
            System.arraycopy(t, 0, out, off, Math.min(hlen, dklen - off));
        }
        return out;
    }

    /** {@code pbkdf2_hmac(hash_name, password, salt, iterations, dklen=None)}. */
    static Object pbkdf2(HashlibModule.Mod mod, List<Object> args, Map<Object, Object> kw) {
        Object[] p = HashlibModule.clinic("pbkdf2_hmac", args, kw, new String[]{"hash_name", "password", "salt", "iterations", "dklen"}, 4);
        if (!(p[0] instanceof String name)) {
            throw err("TypeError", "pbkdf2_hmac() argument 'hash_name' must be str, not " + (p[0] == null ? "None" : PyRuntime.typeName(p[0])));
        }
        byte[] password = HashlibModule.buffer(p[1]);
        byte[] salt = HashlibModule.buffer(p[2]);
        long iterations = HashlibModule.clong(p[3]);
        Algo a = HashlibModule.find(mod, name);
        if (iterations < 1) throw err("ValueError", "iteration value must be greater than 0.");
        if (iterations > Integer.MAX_VALUE) throw err("OverflowError", "iteration value is too great.");
        long dklen;
        if (p[4] == NativeArgs.MISSING || p[4] == null) dklen = a.digestSize;
        else dklen = HashlibModule.clong(p[4]);
        if (dklen < 1) throw err("ValueError", "key length must be greater than 0.");
        if (dklen > Integer.MAX_VALUE) throw err("OverflowError", "key length is too great.");
        if (a.xof()) throw HashlibModule.xofHmac(mod, name);
        return new PyBytes(pbkdf2(a, password, salt, (int) iterations, (int) dklen));
    }

    // ------------------------------------------------------------------------------------------------ scrypt

    private static int rotl(int v, int s) { return (v << s) | (v >>> (32 - s)); }

    /** Salsa20/8 core over 16 words, in place. */
    private static void salsa8(int[] b, int[] x) {
        System.arraycopy(b, 0, x, 0, 16);
        for (int i = 0; i < 4; i++) {
            x[4] ^= rotl(x[0] + x[12], 7);   x[8] ^= rotl(x[4] + x[0], 9);
            x[12] ^= rotl(x[8] + x[4], 13);  x[0] ^= rotl(x[12] + x[8], 18);
            x[9] ^= rotl(x[5] + x[1], 7);    x[13] ^= rotl(x[9] + x[5], 9);
            x[1] ^= rotl(x[13] + x[9], 13);  x[5] ^= rotl(x[1] + x[13], 18);
            x[14] ^= rotl(x[10] + x[6], 7);  x[2] ^= rotl(x[14] + x[10], 9);
            x[6] ^= rotl(x[2] + x[14], 13);  x[10] ^= rotl(x[6] + x[2], 18);
            x[3] ^= rotl(x[15] + x[11], 7);  x[7] ^= rotl(x[3] + x[15], 9);
            x[11] ^= rotl(x[7] + x[3], 13);  x[15] ^= rotl(x[11] + x[7], 18);
            x[1] ^= rotl(x[0] + x[3], 7);    x[2] ^= rotl(x[1] + x[0], 9);
            x[3] ^= rotl(x[2] + x[1], 13);   x[0] ^= rotl(x[3] + x[2], 18);
            x[6] ^= rotl(x[5] + x[4], 7);    x[7] ^= rotl(x[6] + x[5], 9);
            x[4] ^= rotl(x[7] + x[6], 13);   x[5] ^= rotl(x[4] + x[7], 18);
            x[11] ^= rotl(x[10] + x[9], 7);  x[8] ^= rotl(x[11] + x[10], 9);
            x[9] ^= rotl(x[8] + x[11], 13);  x[10] ^= rotl(x[9] + x[8], 18);
            x[12] ^= rotl(x[15] + x[14], 7); x[13] ^= rotl(x[12] + x[15], 9);
            x[14] ^= rotl(x[13] + x[12], 13); x[15] ^= rotl(x[14] + x[13], 18);
        }
        for (int i = 0; i < 16; i++) b[i] += x[i];
    }

    /** BlockMix over {@code 2 * r} blocks of 16 words, in place ({@code y} is scratch of the same size). */
    private static void blockMix(int[] b, int[] y, int r, int[] x, int[] tmp) {
        System.arraycopy(b, (2 * r - 1) * 16, x, 0, 16);
        for (int i = 0; i < 2 * r; i++) {
            for (int k = 0; k < 16; k++) x[k] ^= b[i * 16 + k];
            salsa8(x, tmp);
            System.arraycopy(x, 0, y, i * 16, 16);
        }
        for (int i = 0; i < 2 * r; i++) {
            int dest = (i % 2 == 0 ? i / 2 : r + i / 2) * 16;
            System.arraycopy(y, i * 16, b, dest, 16);
        }
    }

    private static void roMix(int[] x, int r, int n, int[] v, int[] y, int[] t1, int[] t2) {
        int w = 32 * r;
        for (int i = 0; i < n; i++) {
            System.arraycopy(x, 0, v, i * w, w);
            blockMix(x, y, r, t1, t2);
        }
        for (int i = 0; i < n; i++) {
            int j = x[(2 * r - 1) * 16] & (n - 1);
            for (int k = 0; k < w; k++) x[k] ^= v[j * w + k];
            blockMix(x, y, r, t1, t2);
        }
    }

    /** RFC 7914 scrypt; the caller has checked that the parameters and the memory they need are acceptable. */
    static byte[] scrypt(byte[] password, byte[] salt, int n, int r, int p, int dklen) {
        Algo sha256 = HashlibModule.algo("sha256");
        int w = 32 * r;
        byte[] b = pbkdf2(sha256, password, salt, 1, p * 128 * r);
        int[] v = new int[w * n], x = new int[w], y = new int[w], t1 = new int[16], t2 = new int[16];
        for (int c = 0; c < p; c++) {
            int base = c * 128 * r;
            for (int i = 0; i < w; i++) {
                int o = base + i * 4;
                x[i] = (b[o] & 0xff) | (b[o + 1] & 0xff) << 8 | (b[o + 2] & 0xff) << 16 | (b[o + 3] & 0xff) << 24;
            }
            roMix(x, r, n, v, y, t1, t2);
            for (int i = 0; i < w; i++) {
                int o = base + i * 4;
                b[o] = (byte) x[i]; b[o + 1] = (byte) (x[i] >>> 8); b[o + 2] = (byte) (x[i] >>> 16); b[o + 3] = (byte) (x[i] >>> 24);
            }
        }
        return pbkdf2(sha256, password, b, 1, dklen);
    }

    /** An {@code unsigned long} parameter: 3.14 and later convert through {@code __index__}, 3.13 has its own texts. */
    private static BigInteger unsigned(String name, Object o) {
        int lane = lane();
        int bits = HashlibModule.WINDOWS ? 32 : 64;
        if (lane == 0) {
            if (o == NativeArgs.MISSING) throw err("TypeError", name + " is required and must be an unsigned int");
            BigInteger b;
            try { b = HashlibModule.index(o); }
            catch (PyException e) {
                if (!"TypeError".equals(e.typeName)) throw e;
                throw err("TypeError", "scrypt() argument '" + name + "' must be int, not " + (o == null ? "None" : PyRuntime.typeName(o)));
            }
            if (b.signum() < 0 || b.bitLength() > bits) throw err("TypeError", name + " is required and must be an unsigned int");
            return b;
        }
        BigInteger b = HashlibModule.index(o);
        if (b.signum() < 0) throw err("ValueError", "Cannot convert negative int");
        if (b.bitLength() > bits) throw err("OverflowError", "Python int too large for C unsigned long");
        return b;
    }

    /** {@code scrypt(password, *, salt, n, r, p, maxmem=0, dklen=64)}. */
    static Object scrypt(List<Object> args, Map<Object, Object> kw) {
        int lane = lane();
        if (args.size() > 1) throw err("TypeError", "scrypt() takes exactly 1 positional argument (" + args.size() + " given)");
        Object[] p = HashlibModule.clinic("scrypt", args, kw, new String[]{"password", "salt", "n", "r", "p", "maxmem", "dklen"}, lane == 0 ? 1 : 5);
        byte[] password = HashlibModule.buffer(p[0]);
        if (lane == 0 && p[1] == NativeArgs.MISSING) throw err("TypeError", "salt is required");
        byte[] salt = HashlibModule.buffer(p[1]);
        BigInteger n = unsigned("n", p[2]), r = unsigned("r", p[3]), par = unsigned("p", p[4]);
        long maxmem = p[5] == NativeArgs.MISSING ? 0 : HashlibModule.clong(p[5]);
        long dklen = p[6] == NativeArgs.MISSING ? 64 : HashlibModule.clong(p[6]);
        if (n.compareTo(BigInteger.TWO) < 0 || n.and(n.subtract(BigInteger.ONE)).signum() != 0) {
            throw err("ValueError", lane == 2 ? "n must be a power of 2" : "n must be a power of 2.");
        }
        if (maxmem < 0 || maxmem > Integer.MAX_VALUE) {
            throw err("ValueError", lane == 2 ? "maxmem must be positive and at most 2147483647" : "maxmem must be positive and smaller than 2147483647");
        }
        if (dklen < 1 || dklen > Integer.MAX_VALUE) {
            throw err("ValueError", lane == 2 ? "dklen must be at least 1 and at most 2147483647" : "dklen must be greater than 0 and smaller than 2147483647");
        }
        String combo = lane == 2 ? "invalid parameter combination for n, r, p, and maxmem" : "Invalid parameter combination for n, r, p, maxmem.";
        // what OpenSSL's EVP_PBE_scrypt validates, in its order
        if (r.compareTo(UINT32_MAX) > 0 || par.compareTo(UINT32_MAX) > 0) throw err("ValueError", "[digital envelope routines] parameter too large");
        if (r.signum() == 0 || par.signum() == 0) throw err("ValueError", combo);
        // OpenSSL: n must be below 2^(16r)
        if (r.compareTo(BigInteger.valueOf(3)) <= 0 && n.compareTo(BigInteger.ONE.shiftLeft(16 * r.intValue())) >= 0) {
            throw err("ValueError", "[digital envelope routines] memory limit exceeded");
        }
        BigInteger need = BigInteger.valueOf(128).multiply(r).multiply(n.add(par).add(BigInteger.TWO));
        BigInteger limit = maxmem == 0 ? DEFAULT_MAXMEM : BigInteger.valueOf(maxmem);
        if (need.compareTo(limit) > 0 || need.compareTo(CAP) > 0) throw err("ValueError", "[digital envelope routines] memory limit exceeded");
        return new PyBytes(scrypt(password, salt, n.intValueExact(), r.intValueExact(), par.intValueExact(), (int) dklen));
    }
}
