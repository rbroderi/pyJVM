// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.NativeTypes.*;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import pyjvm315.runtime.HashlibModule.Algo;
import pyjvm315.runtime.HashlibModule.Dig;

/**
 * {@code _hashlib.HMAC}, {@code hmac_new} and {@code hmac_digest}: RFC 2104 over the digests of {@link HashlibModule} (the JDK's
 * {@code javax.crypto.Mac} refuses an empty key and has no HMAC over the project's sha3 and blake2 engines, so one loop serves all).
 * Key material lives only in the {@link Hm} instance (never in a static field).
 */
final class HashlibHmac {
    private HashlibHmac() {}

    private static final Class<?> C = HashlibHmac.class;
    private static final String ME = C.getName();

    /** A keyed HMAC state: the inner digest already holds the ipad block, {@code outer} the opad block (never updated, only copied). */
    static final class Hm {
        final Algo algo; final Dig inner, outer;
        Hm(Algo algo, Dig inner, Dig outer) { this.algo = algo; this.inner = inner; this.outer = outer; }

        static Hm key(Algo algo, byte[] key) {
            int block = algo.blockSize;
            byte[] k = key;
            if (k.length > block) {
                Dig h = algo.newDig();
                h.update(k);
                k = h.digest();
            }
            byte[] ipad = new byte[block], opad = new byte[block];
            Arrays.fill(ipad, (byte) 0x36);
            Arrays.fill(opad, (byte) 0x5c);
            for (int i = 0; i < k.length; i++) { ipad[i] ^= k[i]; opad[i] ^= k[i]; }
            Dig inner = algo.newDig();
            inner.update(ipad);
            Dig outer = algo.newDig();
            outer.update(opad);
            Arrays.fill(ipad, (byte) 0);
            Arrays.fill(opad, (byte) 0);
            return new Hm(algo, inner, outer);
        }

        byte[] digest() {
            Dig o = outer.copy();
            o.update(inner.digest());
            return o.digest();
        }

        Hm copy() { return new Hm(algo, inner.copy(), outer); }
    }

    /** The HMAC of {@code msg}; a fresh keyed state is cheaper to reuse (pbkdf2) through {@link Hm#copy}. */
    static byte[] mac(Algo algo, byte[] key, byte[] msg) {
        Hm h = Hm.key(algo, key);
        h.inner.update(msg);
        return h.digest();
    }

    private static final String DOC = "The object used to calculate HMAC of a message.\n\n"
        + "Methods:\n\n"
        + "update() -- updates the current digest with an additional string\n"
        + "digest() -- return the current digest value\n"
        + "hexdigest() -- return the current digest as a string of hexadecimal digits\n"
        + "copy() -- return a copy of the current hash object\n\n"
        + "Attributes:\n\n"
        + "name -- the name, including the hash algorithm used by this object\n"
        + "digest_size -- number of bytes in digest() output\n";

    static PyClass createType(PyModule m) {
        PyClass cls = define("_hashlib", "HMAC", null);
        PyRuntime.classAddMethodEx(cls, "__new__", C, "mNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(cls, "__new__", cls.methods.get("__new__").function);
        for (String mn : new String[]{"update", "digest", "hexdigest", "copy"}) {
            methodVarKw(cls, C, mn, "m" + mn, "self", "args", "kwargs", new PyDict());
        }
        PyRuntime.classAddProperty(cls, "name", ME, "mNameOf", null);
        PyRuntime.classAddProperty(cls, "digest_size", ME, "mDigestSizeOf", null);
        PyRuntime.classAddProperty(cls, "block_size", ME, "mBlockSizeOf", null);
        method(cls, C, "__repr__", "mRepr", "self");
        PyRuntime.classAddAttr(cls, "__doc__", DOC);
        noPickle(cls, false);
        finish(cls);
        seal(cls);
        cls.tpName = "_hashlib.HMAC";
        m.attrs.put("HMAC", cls);
        return cls;
    }

    public static Object mNew(Object cls, Object args, Object kwargs) {
        PyClass c = (PyClass) cls;
        throw HashlibModule.err("TypeError", "cannot create '" + (c.tpName != null && c.tpName.startsWith("_hashlib.") ? c.tpName : c.name) + "' instances");
    }

    private static Hm hm(Object self) { return state(self, Hm.class, "_hashlib.HMAC"); }

    /** {@code hmac_new(key, msg=b'', digestmod=None)}. */
    static Object hmacNew(HashlibModule.Mod mod, PyClass hmacC, List<Object> args, Map<Object, Object> kw) {
        Object[] p = HashlibModule.clinic("hmac_new", args, kw, new String[]{"key", "msg", "digestmod"}, 1);
        byte[] key = HashlibModule.buffer(p[0]);
        if (p[2] == NativeArgs.MISSING) throw HashlibModule.err("TypeError", "Missing required parameter 'digestmod'.");
        Algo a = HashlibModule.byDigestmod(mod, p[2]);
        if (a.xof()) throw HashlibModule.xofHmac(mod, p[2]);
        byte[] msg = p[1] == NativeArgs.MISSING || p[1] == null ? null : HashlibModule.hashData(p[1]);
        Hm h = Hm.key(a, key);
        if (msg != null) h.inner.update(msg);
        return newInstance(hmacC, h);
    }

    /** {@code hmac_digest(key, msg, digest)}. */
    static Object hmacDigest(HashlibModule.Mod mod, List<Object> args, Map<Object, Object> kw) {
        Object[] p = HashlibModule.clinic("hmac_digest", args, kw, new String[]{"key", "msg", "digest"}, 3);
        byte[] key = HashlibModule.buffer(p[0]);
        byte[] msg = HashlibModule.buffer(p[1]);
        Algo a = HashlibModule.byDigestmod(mod, p[2]);
        if (a.xof()) throw HashlibModule.xofHmac(mod, p[2]);
        return new PyBytes(mac(a, key, msg));
    }

    public static Object mupdate(Object self, Object args, Object kwargs) {
        Hm h = hm(self);
        Object[] p = HashlibModule.clinic("update", new ArrayList<>(((PyTuple) args).items), new LinkedHashMap<>((PyDict) kwargs), new String[]{"msg"}, 1);
        h.inner.update(HashlibModule.hashData(p[0]));
        return null;
    }

    public static Object mdigest(Object self, Object args, Object kwargs) {
        Hm h = hm(self);
        HashlibModule.noArgs("HMAC.digest", (PyTuple) args, (PyDict) kwargs);
        return new PyBytes(h.digest());
    }

    public static Object mhexdigest(Object self, Object args, Object kwargs) {
        Hm h = hm(self);
        HashlibModule.noArgs("HMAC.hexdigest", (PyTuple) args, (PyDict) kwargs);
        return HashArgs.hex(h.digest());
    }

    public static Object mcopy(Object self, Object args, Object kwargs) {
        Hm h = hm(self);
        HashlibModule.noArgs("HMAC.copy", (PyTuple) args, (PyDict) kwargs);
        return newInstance(((PyInstance) self).cls, h.copy());
    }

    public static Object mNameOf(Object self) { return "hmac-" + hm(self).algo.name; }
    public static Object mDigestSizeOf(Object self) { return (long) hm(self).algo.digestSize; }
    public static Object mBlockSizeOf(Object self) { return (long) hm(self).algo.blockSize; }

    public static Object mRepr(Object self) {
        return "<" + hm(self).algo.name + " HMAC object @ " + HashlibModule.addr(self) + ">";
    }
}
