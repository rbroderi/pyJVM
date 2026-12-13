// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.NativeTypes.*;

import java.math.BigInteger;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.IdentityHashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * {@code _hashlib}: CPython's OpenSSL interface, built on the JDK's {@link MessageDigest} (md5, sha1, sha2 family) and the
 * project's {@link Keccak} (sha3, shake) and {@link Blake2}. HMAC is in {@link HashlibHmac}, PBKDF2 and scrypt in
 * {@link HashlibKdf}. {@code md5-sha1}, {@code ripemd160} and {@code sm3} (listed by CPython's OpenSSL) do not exist here and raise
 * {@code UnsupportedDigestmodError}; texts follow the lane (3.13 and 3.14 share one set, 3.15 has another).
 */
final class HashlibModule {
    private HashlibModule() {}

    private static final Class<?> C = HashlibModule.class;
    static final String ME = C.getName();
    static final boolean WINDOWS = ImportSupport.WINDOWS;

    static boolean l15() { return LangVersion.atLeast(3, 15); }
    static PyException err(String type, String msg) { return new PyException(type, msg); }

    // ------------------------------------------------------------------------------------------------ digests

    /** A running digest; {@link #digest} leaves the state usable. */
    interface Dig {
        void update(byte[] d);
        byte[] digest();
        Dig copy();
    }

    private static final class JdkDig implements Dig {
        private final MessageDigest md;
        JdkDig(MessageDigest md) { this.md = md; }
        public synchronized void update(byte[] d) { md.update(d); }
        public synchronized byte[] digest() { return copy0().md.digest(); }
        public synchronized Dig copy() { return copy0(); }
        private JdkDig copy0() {
            try { return new JdkDig((MessageDigest) md.clone()); }
            catch (CloneNotSupportedException e) { throw err("RuntimeError", "digest state cannot be copied"); }
        }
    }

    static final class KeccakDig implements Dig {
        final Keccak k; final int size;
        KeccakDig(Keccak k, int size) { this.k = k; this.size = size; }
        public synchronized void update(byte[] d) { k.absorb(d); }
        public synchronized byte[] digest() { return k.squeeze(size); }
        public synchronized Dig copy() { return new KeccakDig(k.copy(), size); }
    }

    private static final class B2Dig implements Dig {
        private final Blake2 b;
        B2Dig(Blake2 b) { this.b = b; }
        public synchronized void update(byte[] d) { b.update(d); }
        public synchronized byte[] digest() { return b.digest(); }
        public synchronized Dig copy() { return new B2Dig(b.copy()); }
    }

    /** One supported algorithm. {@code kind}: 0 JDK, 1 sha3, 2 shake, 3 blake2. */
    static final class Algo {
        final String name, javaName; final int digestSize, blockSize, kind, suffix; final String[] aliases;
        Algo(String name, String javaName, int digestSize, int blockSize, int kind, int suffix, String... aliases) {
            this.name = name; this.javaName = javaName; this.digestSize = digestSize; this.blockSize = blockSize;
            this.kind = kind; this.suffix = suffix; this.aliases = aliases;
        }
        boolean xof() { return kind == 2; }
        Dig newDig() {
            switch (kind) {
                case 0:
                    try { return new JdkDig(MessageDigest.getInstance(javaName)); }
                    catch (java.security.NoSuchAlgorithmException e) { throw err("ValueError", "unsupported hash algorithm " + name); }
                case 1: case 2: return new KeccakDig(new Keccak(blockSize, suffix), digestSize);
                default: {
                    boolean big = name.equals("blake2b");
                    byte[] none = new byte[0];
                    return new B2Dig(new Blake2(big, digestSize, none, none, none, 1, 1, 0L, 0L, 0, 0, false));
                }
            }
        }
    }

    static final List<Algo> ALL = new ArrayList<>();
    private static final Map<String, Algo> BY_NAME = new LinkedHashMap<>();

    private static void add(Algo a) {
        ALL.add(a);
        BY_NAME.put(a.name, a);
        for (String al : a.aliases) BY_NAME.put(al, a);
    }

    static {
        add(new Algo("md5", "MD5", 16, 64, 0, 0));
        add(new Algo("sha1", "SHA-1", 20, 64, 0, 0, "sha-1"));
        add(new Algo("sha224", "SHA-224", 28, 64, 0, 0, "sha-224"));
        add(new Algo("sha256", "SHA-256", 32, 64, 0, 0, "sha-256"));
        add(new Algo("sha384", "SHA-384", 48, 128, 0, 0, "sha-384"));
        add(new Algo("sha512", "SHA-512", 64, 128, 0, 0, "sha-512"));
        add(new Algo("sha512_224", "SHA-512/224", 28, 128, 0, 0, "sha512-224", "sha-512/224"));
        add(new Algo("sha512_256", "SHA-512/256", 32, 128, 0, 0, "sha512-256", "sha-512/256"));
        add(new Algo("sha3_224", null, 28, 144, 1, 0x06, "sha3-224"));
        add(new Algo("sha3_256", null, 32, 136, 1, 0x06, "sha3-256"));
        add(new Algo("sha3_384", null, 48, 104, 1, 0x06, "sha3-384"));
        add(new Algo("sha3_512", null, 64, 72, 1, 0x06, "sha3-512"));
        add(new Algo("shake_128", null, 0, 168, 2, 0x1f, "shake128", "shake-128"));
        add(new Algo("shake_256", null, 0, 136, 2, 0x1f, "shake256", "shake-256"));
        add(new Algo("blake2b", null, 64, 128, 3, 0, "blake2b512"));
        add(new Algo("blake2s", null, 32, 64, 3, 0, "blake2s256"));
    }

    // ------------------------------------------------------------------------------------------------ errors

    /** What belongs to one {@code _hashlib} module instance (a fresh import makes a second one): its error type and constructors. */
    static final class Mod {
        PyClass unsupported;
        final Map<Object, Algo> byCtor = new IdentityHashMap<>();
    }

    /** {@code UnsupportedDigestmodError} for a name: 3.15 names the algorithm, 3.13 and 3.14 do not. */
    static PyException unsupported(Mod mod, String name) {
        String msg = l15() ? "[digital envelope routines] unsupported hash algorithm " + name : "[digital envelope routines] unsupported";
        return PyRuntime.userException(PyRuntime.instantiate(mod.unsupported, new Object[]{msg}));
    }

    /** The error of a digestmod that is not a str and not one of the module's constructors. */
    private static PyException unsupportedObject(Mod mod, Object digestmod) {
        String r = PyRuntime.pyRepr(digestmod);
        String msg = l15() ? "[digital envelope routines] unsupported hash algorithm " + r : "Unsupported digestmod " + r;
        return PyRuntime.userException(PyRuntime.instantiate(mod.unsupported, new Object[]{msg}));
    }

    /** An XOF (shake) used as the digest of an HMAC or pbkdf2 with a length: OpenSSL has no HMAC over it. */
    static PyException xofHmac(Mod mod, Object digestmod) {
        if (!l15()) return err("ValueError", "no reason supplied");
        return digestmod instanceof String s ? unsupported(mod, s) : unsupportedObject(mod, digestmod);
    }

    static Algo find(Mod mod, String name) {
        Algo a = BY_NAME.get(name.toLowerCase(Locale.ROOT));
        if (a == null) throw unsupported(mod, name);
        return a;
    }

    /** A built-in algorithm by its own name (never fails for the names the module defines). */
    static Algo algo(String name) { return BY_NAME.get(name); }

    /** The algorithm of a {@code digestmod}/{@code digest} argument: a name or one of this module's constructors. */
    static Algo byDigestmod(Mod mod, Object d) {
        if (d instanceof String s) return find(mod, s);
        Algo a = mod.byCtor.get(d);
        if (a == null) throw unsupportedObject(mod, d);
        return a;
    }

    // ------------------------------------------------------------------------------------------------ argument helpers

    static byte[] hashData(Object o) { return HashArgs.bytes(o); }

    /** A {@code Py_buffer} parameter (the generic bytes-like text, a str is refused). */
    static byte[] buffer(Object o) { return IoUtil.bytesLike(o); }

    static BigInteger index(Object o) { return BuiltinsExtra.rangeIndex(o); }

    /** A C {@code long} parameter (32 bits on Windows). */
    static long clong(Object o) {
        BigInteger b = index(o);
        if (b.bitLength() > (WINDOWS ? 31 : 63)) throw err("OverflowError", "Python int too large to convert to C long");
        return b.longValue();
    }

    /**
     * Argument Clinic's binding order: too many (positional plus keyword) first, then a missing required argument, then
     * {@link NativeArgs#parse} for an unexpected or repeated keyword.
     */
    static Object[] clinic(String fname, List<Object> args, Map<Object, Object> kw, String[] names, int required) {
        int total = args.size() + kw.size();
        if (total > names.length) {
            throw err("TypeError", fname + "() takes at most " + names.length + " argument" + (names.length == 1 ? "" : "s") + " (" + total + " given)");
        }
        for (int i = 0; i < required; i++) {
            if (i >= args.size() && !kw.containsKey(names[i])) {
                throw err("TypeError", fname + "() missing required argument '" + names[i] + "' (pos " + (i + 1) + ")");
            }
        }
        return NativeArgs.parse(fname, args, kw, names, required, 0);
    }

    private static void noKw(String q, PyDict kw) {
        if (!kw.isEmpty()) throw err("TypeError", q + "() takes no keyword arguments");
    }

    static void noArgs(String q, PyTuple args, PyDict kw) {
        noKw(q, kw);
        if (!args.items.isEmpty()) throw err("TypeError", q + "() takes no arguments (" + args.items.size() + " given)");
    }

    static String addr(Object o) {
        long id = ((Number) PyRuntime.id(o)).longValue();
        return WINDOWS ? String.format("0x%016X", id) : "0x" + Long.toHexString(id);
    }

    // ------------------------------------------------------------------------------------------------ HASH / HASHXOF

    static final class HSt {
        final Algo algo; final Dig dig;
        HSt(Algo algo, Dig dig) { this.algo = algo; this.dig = dig; }
    }

    static PyModule create() {
        PyModule m = new PyModule("_hashlib", ME);
        m.attrs.put("__doc__", "OpenSSL interface for hashlib module");

        Object base = PyRuntime.builtinType("ValueError");
        final Mod mod = new Mod();
        mod.unsupported = (PyClass) PyRuntime.classCreate("UnsupportedDigestmodError", "_hashlib");
        PyRuntime.classAddBase(mod.unsupported, base);
        finish(mod.unsupported);
        m.attrs.put("UnsupportedDigestmodError", mod.unsupported);

        // the types belong to this module instance (import_fresh_module makes a second one): its functions capture them
        final PyClass hashC = define("_hashlib", "HASH", null);
        hashClass(hashC, false);
        final PyClass xofC = define("_hashlib", "HASHXOF", hashC);
        hashClass(xofC, true);
        m.attrs.put("HASH", hashC);
        m.attrs.put("HASHXOF", xofC);
        final PyClass hmacC = HashlibHmac.createType(m);

        PyDict constructors = new PyDict();
        List<Object> names = new ArrayList<>();
        for (Algo a : ALL) {
            if (a.name.equals("sha512_224") || a.name.equals("sha512_256") || a.name.equals("blake2b") || a.name.equals("blake2s")) continue;
            String fname = "openssl_" + a.name;
            NativeFunction f = new NativeFunction(fname, (args, kw) -> construct(a.xof() ? xofC : hashC, fname, a, args, kw), m);
            m.attrs.put(fname, f);
            mod.byCtor.put(f, a);
            constructors.put(f, a.name);
        }
        // hashlib.py also hands blake2 and sha512_224/256 names to new(); only the twelve constructors exist as functions
        m.attrs.put("_constructors", constructors);
        names.clear();
        for (Algo a : ALL) names.add(a.name);
        m.attrs.put("openssl_md_meth_names", new PyFrozenSet(names));

        fn(m, "new", (args, kw) -> newFn(mod, hashC, xofC, args, kw));
        fn(m, "compare_digest", (args, kw) -> {
            if (!kw.isEmpty()) throw err("TypeError", "_hashlib.compare_digest() takes no keyword arguments");
            if (args.size() != 2) throw err("TypeError", "compare_digest expected 2 arguments, got " + args.size());
            return OperatorModule.compareDigest(args.get(0), args.get(1));
        });
        fn(m, "get_fips_mode", (args, kw) -> {
            if (!kw.isEmpty()) throw err("TypeError", "_hashlib.get_fips_mode() takes no keyword arguments");
            if (!args.isEmpty()) throw err("TypeError", "_hashlib.get_fips_mode() takes no arguments (" + args.size() + " given)");
            return 0L;
        });
        fn(m, "hmac_new", (args, kw) -> HashlibHmac.hmacNew(mod, hmacC, args, kw));
        fn(m, "hmac_digest", (args, kw) -> HashlibHmac.hmacDigest(mod, args, kw));
        fn(m, "pbkdf2_hmac", (args, kw) -> HashlibKdf.pbkdf2(mod, args, kw));
        fn(m, "scrypt", HashlibKdf::scrypt);
        HashArgs.gilMinsize(m);
        return m;
    }

    private static final String HASH_DOC = "A hash is an object used to calculate a checksum of a string of information.\n\n"
        + "Methods:\n\n"
        + "update() -- updates the current digest with an additional string\n"
        + "digest() -- return the current digest value\n"
        + "hexdigest() -- return the current digest as a string of hexadecimal digits\n"
        + "copy() -- return a copy of the current hash object\n\n"
        + "Attributes:\n\n"
        + "name -- the hash algorithm being used by this object\n"
        + "digest_size -- number of bytes in this hashes output\n";

    private static void hashClass(PyClass cls, boolean xof) {
        PyRuntime.classAddMethodEx(cls, "__new__", C, "hNew", "static", "", "cls", "", "args", "kwargs", new PyDict(), "<native>", 0L);
        PyRuntime.classAddAttr(cls, "__new__", cls.methods.get("__new__").function);
        for (String mn : new String[]{"update", "digest", "hexdigest", "copy"}) {
            if (xof && (mn.equals("update") || mn.equals("copy"))) {
                if (mn.equals("copy")) methodVarKw(cls, C, mn, "hcopy", "self", "args", "kwargs", new PyDict());
                continue;
            }
            methodVarKw(cls, C, mn, (xof ? "x" : "h") + mn, "self", "args", "kwargs", new PyDict());
        }
        if (!xof) {
            PyRuntime.classAddProperty(cls, "name", ME, "hNameOf", null);
            PyRuntime.classAddProperty(cls, "block_size", ME, "hBlockSizeOf", null);
        }
        PyRuntime.classAddProperty(cls, "digest_size", ME, "hDigestSizeOf", null);
        method(cls, C, "__repr__", "hRepr", "self");
        PyRuntime.classAddAttr(cls, "__doc__", xof
            ? HASH_DOC.replace("digest() -- return", "digest(length) -- return").replace("hexdigest() -- return", "hexdigest(length) -- return")
            : HASH_DOC);
        noPickle(cls, false);
        finish(cls);
        cls.instanceDictAllowed = false;
        cls.tpName = "_hashlib." + cls.name;
        immutable(cls);
    }

    public static Object hNew(Object cls, Object args, Object kwargs) {
        PyClass c = (PyClass) cls;
        String n = c.tpName != null && c.tpName.startsWith("_hashlib.") ? c.tpName : c.name;
        throw err("TypeError", "cannot create '" + n + "' instances");
    }

    private static HSt hs(Object self) { return state(self, HSt.class, "_hashlib.HASH"); }

    private static Object make(PyClass cls, Algo a, Dig d) { return newInstance(cls, new HSt(a, d)); }

    private static Object construct(PyClass cls, String fname, Algo a, List<Object> args, Map<Object, Object> kw) {
        Map<Object, Object> rest = new LinkedHashMap<>(kw);
        Object data = HashArgs.dataArg(fname, args, rest);
        HashArgs.noUnknown(fname, rest);
        byte[] bytes = data == NativeArgs.MISSING ? null : hashData(data);
        Dig d = a.newDig();
        if (bytes != null) d.update(bytes);
        return make(cls, a, d);
    }

    private static Object newFn(Mod mod, PyClass hashC, PyClass xofC, List<Object> args, Map<Object, Object> kw) {
        if (args.size() > 2) throw err("TypeError", "new() takes at most 2 positional arguments (" + args.size() + " given)");
        Map<Object, Object> rest = new LinkedHashMap<>(kw);
        Object name = args.isEmpty() ? NativeArgs.MISSING : args.get(0);
        if (rest.containsKey("name")) {
            if (name != NativeArgs.MISSING) throw err("TypeError", "argument for new() given by name ('name') and position (1)");
            name = rest.remove("name");
        }
        if (name == NativeArgs.MISSING) throw err("TypeError", "new() missing required argument 'name' (pos 1)");
        if (!(name instanceof String)) {
            throw err("TypeError", "new() argument 'name' must be str, not " + (name == null ? "None" : PyRuntime.typeName(name)));
        }
        List<Object> rest1 = new ArrayList<>();
        if (args.size() > 1) {
            if (rest.containsKey("data")) throw err("TypeError", "argument for new() given by name ('data') and position (2)");
            rest1.add(args.get(1));
        }
        Object data = HashArgs.dataArg("new", rest1, rest);
        HashArgs.noUnknown("new", rest);
        byte[] bytes = data == NativeArgs.MISSING ? null : hashData(data);
        Algo a = find(mod, (String) name);
        Dig d = a.newDig();
        if (bytes != null) d.update(bytes);
        return make(a.xof() ? xofC : hashC, a, d);
    }

    public static Object hupdate(Object self, Object args, Object kwargs) {
        HSt s = hs(self);
        PyTuple a = (PyTuple) args; PyDict kw = (PyDict) kwargs;
        noKw("HASH.update", kw);
        if (a.items.size() != 1) throw err("TypeError", "HASH.update() takes exactly one argument (" + a.items.size() + " given)");
        s.dig.update(hashData(a.items.get(0)));
        return null;
    }

    public static Object hdigest(Object self, Object args, Object kwargs) {
        HSt s = hs(self);
        noArgs("HASH.digest", (PyTuple) args, (PyDict) kwargs);
        return new PyBytes(s.dig.digest());
    }

    public static Object hhexdigest(Object self, Object args, Object kwargs) {
        HSt s = hs(self);
        noArgs("HASH.hexdigest", (PyTuple) args, (PyDict) kwargs);
        return HashArgs.hex(s.dig.digest());
    }

    public static Object hcopy(Object self, Object args, Object kwargs) {
        HSt s = hs(self);
        noArgs("HASH.copy", (PyTuple) args, (PyDict) kwargs);
        return make(((PyInstance) self).cls, s.algo, s.dig.copy());
    }

    private static byte[] xofOut(Object self, String fn, Object args, Object kwargs) {
        HSt s = hs(self);
        Object[] p = clinic(fn, new ArrayList<>(((PyTuple) args).items), new LinkedHashMap<>((PyDict) kwargs), new String[]{"length"}, 1);
        BigInteger b = index(p[0]);
        if (b.bitLength() > 63) throw err("OverflowError", "Python int too large to convert to C ssize_t");
        if (b.signum() < 0) {
            throw l15() ? err("ValueError", "length cannot be negative") : err("SystemError", "Negative size passed to PyBytes_FromStringAndSize");
        }
        if (b.bitLength() > 30) throw new PyException("MemoryError", null);
        synchronized (s.dig) { return ((KeccakDig) s.dig).k.squeeze(b.intValue()); }
    }

    public static Object xdigest(Object self, Object args, Object kwargs) { return new PyBytes(xofOut(self, "digest", args, kwargs)); }
    public static Object xhexdigest(Object self, Object args, Object kwargs) { return HashArgs.hex(xofOut(self, "hexdigest", args, kwargs)); }

    public static Object hNameOf(Object self) { return hs(self).algo.name; }
    public static Object hBlockSizeOf(Object self) { return (long) hs(self).algo.blockSize; }
    public static Object hDigestSizeOf(Object self) { return (long) hs(self).algo.digestSize; }

    public static Object hRepr(Object self) {
        HSt s = hs(self);
        return "<" + s.algo.name + " " + ((PyInstance) self).cls.tpName() + " object @ " + addr(self) + ">";
    }
}
