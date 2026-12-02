// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_SHORT;
import static pyjvm315.runtime.NativeTypes.define;
import static pyjvm315.runtime.NativeTypes.finish;
import static pyjvm315.runtime.NativeTypes.fn;
import static pyjvm315.runtime.NativeTypes.methodVarKw;
import static pyjvm315.runtime.PosixSockets.EAGAIN;
import static pyjvm315.runtime.PosixSockets.EBADF;
import static pyjvm315.runtime.PosixSockets.EINTR;
import static pyjvm315.runtime.PosixSockets.SOCK_CLOEXEC;
import static pyjvm315.runtime.PosixSockets.SOCK_NONBLOCK;

import java.lang.foreign.MemorySegment;
import java.lang.ref.Cleaner;
import java.math.BigInteger;
import java.util.List;
import java.util.Map;

/**
 * The {@code _socket} module on kernel descriptors (n3_plan 1.1): POSIX only, never loaded on Windows (which has
 * {@link WindowsSocketModule}). This class holds the module object, the generated integer constants
 * ({@link PosixSocketConsts}), the exception classes ({@code error} is {@code OSError}, {@code timeout} is
 * {@code TimeoutError}, {@code gaierror} and {@code herror} are classes named for module {@code socket} with base
 * {@code OSError}), {@code has_ipv6}, and the socket object itself (ticket 3; plan 1.5, 1.6, 1.8): the type
 * {@code _socket.socket} with its state {@link Sock}, creation (also from {@code fileno=}), {@code close},
 * {@code detach}, {@code fileno}, timeouts and blocking mode, the call rule {@link #call} that every blocking method
 * goes through, the finalizer, and the module functions {@code close}, {@code dup}, {@code socketpair},
 * {@code getdefaulttimeout} and {@code setdefaulttimeout}. The other methods and functions are installed by their own
 * classes through the {@code install} calls of {@link #create}; what is not installed is absent.
 *
 * <p>A socket is an ordinary kernel descriptor: every descriptor this class creates is close-on-exec and adopted
 * ({@link PosixFds#adopt}), every close goes through {@link PosixFds#close}, and a socket dropped without
 * {@code close()} is closed by a {@link Cleaner} only while the number still has the generation recorded when the
 * socket took it (1.8). Unlike CPython no {@code ResourceWarning} is emitted, and the close happens at a collection,
 * not at the last reference.
 */
final class PosixSocketModule {
    private PosixSocketModule() {}

    private static final Class<?> ME = PosixSocketModule.class;
    private static final int AF_INET = 2, AF_UNIX = 1, SOCK_STREAM = 1;
    private static final Cleaner CLEANER = Cleaner.create(r -> {
        Thread t = new Thread(r, "pyjvm-posix-socket-cleaner");
        t.setDaemon(true);
        return t;
    });
    private static final String[] INIT_KW = {"family", "type", "proto", "fileno"};

    /** Set by {@link #create}; ticket 7 (resolver) builds {@code gaierror} and {@code herror} instances from these. */
    static PyClass gaierror, herror;
    /** The {@code _socket.socket} type, set by {@link #create}. */
    static PyClass sockClass;
    /** {@code setdefaulttimeout}'s value in nanoseconds: -1 for None (blocking), 0 non-blocking, else a timeout. */
    private static volatile long defaultTimeout = -1;

    /**
     * The Java state of one socket object; never refers to the Python object (the {@link Cleaner} holds it). {@code fd}
     * is -1 when closed, detached or never initialised; {@code timeoutNs} is -1 for blocking, 0 for non-blocking and
     * the timeout otherwise (the descriptor is {@code O_NONBLOCK} whenever it is {@code >= 0}); {@code gen} is the
     * descriptor's generation ({@link PosixFds#gen}) when the socket took it. {@code fd}, {@code family}, {@code type},
     * {@code proto} and {@code gen} change together under the object's lock.
     */
    static final class Sock {
        volatile int fd = -1;
        int family, type, proto;
        volatile long timeoutNs = -1;
        long gen;
    }

    /** The finalizer: closes the descriptor only if its generation is still the one the socket recorded. */
    private static final class Reaper implements Runnable {
        private final Sock s;
        Reaper(Sock s) { this.s = s; }
        @Override public void run() {
            int fd;
            long g;
            synchronized (s) { fd = s.fd; g = s.gen; s.fd = -1; }
            if (fd < 0 || g == 0 || PosixFds.gen(fd) != g) return;    // closed by number (os.close) and maybe reused
            try { PosixFds.close(fd); } catch (Throwable ignored) { /* a finalizer has nobody to report to */ }
        }
    }

    static synchronized PyModule create() {
        PyModule m = new PyModule("_socket", ME.getName());
        PosixSocketConsts.install(m);
        PyClass sock = define("_socket", "socket", null);
        for (String[] e : new String[][]{{"__init__", "sockInit"}, {"__repr__", "sockRepr"}, {"close", "sockClose"},
                {"detach", "sockDetach"}, {"fileno", "sockFileno"}, {"getblocking", "sockGetblocking"},
                {"setblocking", "sockSetblocking"}, {"gettimeout", "sockGettimeout"}, {"settimeout", "sockSettimeout"}})
            methodVarKw(sock, ME, e[0], e[1], "self", "args", "kwargs", new PyDict());
        // class-dict properties, not PyClass.properties: those win over a subclass's own property (socket.socket's
        // family/type, which convert to the enums through super().family), these follow the MRO
        attribute(sock, "family", s -> (long) s.family, "readonly attribute");
        attribute(sock, "type", s -> (long) s.type, "readonly attribute");
        attribute(sock, "proto", s -> (long) s.proto, "readonly attribute");
        attribute(sock, "timeout", s -> seconds(s.timeoutNs), "attribute 'timeout' of '_socket.socket' objects is not writable");
        PosixSocketIo.install(sock);
        PosixSocketOpts.install(sock);
        PosixSocketMsg.install(sock, m);
        NativeTypes.method(sock, PosixSocketModule.class, "__reduce_ex__", "reduceEx", "self,protocol");   // pickle/copy
        NativeTypes.method(sock, PosixSocketModule.class, "__reduce__", "reduce", "self");
        finish(sock);
        sock.instanceDictAllowed = false;      // as CPython's type: no __dict__ (subclasses without __slots__ get one)
        NativeTypes.immutable(sock);           // C1 ticket 15: _socket.socket.foo = 1 raises; socket.socket (a subclass) stays mutable
        sockClass = sock;
        m.attrs.put("socket", sock);
        m.attrs.put("SocketType", sock);
        m.attrs.put("error", PyRuntime.builtinType("OSError"));
        m.attrs.put("timeout", PyRuntime.builtinType("TimeoutError"));
        for (String n : new String[]{"herror", "gaierror"}) {
            PyClass c = (PyClass) PyRuntime.classCreate(n, "socket");
            PyRuntime.classAddBase(c, PyRuntime.builtinType("OSError"));
            finish(c);
            m.attrs.put(n, c);
            if (n.equals("gaierror")) gaierror = c; else herror = c;
        }
        m.attrs.put("has_ipv6", true);
        fn(m, "close", PosixSocketModule::moduleClose);
        fn(m, "dup", PosixSocketModule::moduleDup);
        fn(m, "socketpair", PosixSocketModule::socketpair);
        fn(m, "getdefaulttimeout", (a, k) -> { noArgs("_socket.getdefaulttimeout()", a, k); return seconds(defaultTimeout); });
        fn(m, "setdefaulttimeout", (a, k) -> { defaultTimeout = SocketCommon.parseTimeout(oneArg("_socket.setdefaulttimeout()", a, k)); return null; });
        PosixSockAddr.install(m);
        PosixNetDb.install(m);
        PosixResolver.install(m);
        return m;
    }

    /**
     * {@code object.__reduce_ex__} as CPython reaches it for a socket (measured on 3.13-3.15): below protocol 2,
     * copyreg's {@code _reduce_ex} raises {@code cannot pickle 'socket' object} for {@code _socket.socket} itself and,
     * for a subclass, calls {@code _socket.socket(obj)}, which fails with {@code 'Name' object cannot be interpreted as
     * an integer}; from protocol 2, a subclass that defines {@code __getstate__} reduces normally
     * ({@code copyreg.__newobj__}, its {@code __getnewargs__} or no arguments, the state), anything else raises
     * {@code cannot pickle 'tp_name' object} ({@code _socket.socket}, else the subclass's bare name).
     */
    public static Object reduceEx(Object self, Object protocol) {
        PyClass c = ((PyInstance) self).cls;
        boolean exact = c == sockClass;
        if (protocol instanceof Long p && p < 2) {
            if (exact) throw new PyException("TypeError", "cannot pickle 'socket' object");
            throw new PyException("TypeError", "'" + c.name + "' object cannot be interpreted as an integer");
        }
        if (!exact && ownsGetstate(c)) {
            PyTuple args = new PyTuple();
            args.items.add(c);
            Object getnewargs = PyRuntime.getattrDefault(self, "__getnewargs__", NO_ATTR);
            if (getnewargs != NO_ATTR)
                for (Object o : PyRuntime.iterable(PyRuntime.callFunction(getnewargs, new java.util.ArrayList<>(), new java.util.LinkedHashMap<>()))) args.items.add(o);
            PyTuple r = new PyTuple();
            r.items.add(PyRuntime.getattr(PyRuntime.importModule("copyreg", null), "__newobj__"));
            r.items.add(args);
            r.items.add(PyRuntime.callMethod(self, "__getstate__", new Object[0]));
            r.items.add(null);
            r.items.add(null);
            return r;
        }
        throw new PyException("TypeError", "cannot pickle '" + (exact ? "_socket.socket" : c.name) + "' object");
    }

    private static final Object NO_ATTR = new Object();

    /** {@code object.__reduce__}: copyreg's {@code _reduce_ex(self, 0)}. */
    public static Object reduce(Object self) { return reduceEx(self, 0L); }

    /** A class between {@code type(obj)} and {@code _socket.socket} in the MRO defines {@code __getstate__}. */
    private static boolean ownsGetstate(PyClass c) {
        for (PyClass k : c.mro) {
            if (k == sockClass) return false;
            if (k.methods.containsKey("__getstate__") || k.attrs.containsKey("__getstate__")) return true;
        }
        return false;
    }

    // ---- argument helpers ---------------------------------------------------------------------------------------

    private static void noArgs(String name, List<Object> a, Map<Object, Object> k) {
        if (!k.isEmpty()) throw SocketCommon.takesNoKeywords(name);
        if (!a.isEmpty()) throw SocketCommon.takesNoArguments(name, a.size());
    }

    private static Object oneArg(String name, List<Object> a, Map<Object, Object> k) {
        if (!k.isEmpty()) throw SocketCommon.takesNoKeywords(name);
        if (a.size() != 1) throw SocketCommon.takesExactlyOne(name, a.size());
        return a.get(0);
    }

    private static List<Object> items(Object args) { return ((PyTuple) args).items; }

    @SuppressWarnings("unchecked")
    private static Map<Object, Object> kw(Object kwargs) { return (Map<Object, Object>) kwargs; }

    /** {@code PyLong_AsLong}: an int (or an object with {@code __index__}) as a long; beyond 64 bits OverflowError. */
    static long cLong(Object o) {
        Object u = NativeSubclass.unwrap(o);
        if (u instanceof Long l) return l;
        if (u instanceof Boolean b) return b ? 1 : 0;
        // rangeIndex: the "cannot be interpreted as an integer" TypeError; an exception raised by __index__ propagates
        BigInteger v = BuiltinsExtra.rangeIndex(u);
        if (v.bitLength() > 63) throw new PyException("OverflowError", "Python int too large to convert to C long");
        return v.longValue();
    }

    /** The {@code i} format of {@code PyArg_ParseTuple} (used by {@code socketpair}): a C int with its range texts. */
    private static int parseTupleInt(Object o) {
        long v = cLong(o);
        if (v > Integer.MAX_VALUE) throw new PyException("OverflowError", "signed integer is greater than maximum");
        if (v < Integer.MIN_VALUE) throw new PyException("OverflowError", "signed integer is less than minimum");
        return (int) v;
    }

    /**
     * A descriptor argument of {@code close}, {@code dup} and {@code fileno=}: CPython reads a C long and keeps its low
     * 32 bits (measured in {@code work/n3/measure/t3m.py}: {@code 2**31} becomes negative, {@code 2**32 + n} is
     * {@code n}).
     */
    private static int fdArg(Object o) { return (int) cLong(o); }

    static PyException osError(int errno) { return PosixNative.osError(errno, null); }

    /** The errno of an {@code OSError} built by {@link PosixNative#osError}, or 0. */
    private static int errnoOf(PyException e) {
        return e.value instanceof PyExcArgs a && a.attrs.get("errno") instanceof Long l ? l.intValue() : 0;
    }

    /** {@link PosixFds#close}, with {@code ECONNRESET} ignored as CPython ignores it. */
    private static void closeFd(int fd) {
        try { PosixFds.close(fd); } catch (PyException e) { if (errnoOf(e) != PosixSockets.ECONNRESET) throw e; }
    }

    /** {@link PosixFds#close} on a failure or replacement path: errors are not reported (the operation already has its result). */
    private static void closeQuietly(int fd) {
        try { PosixFds.close(fd); } catch (RuntimeException ignored) { /* nothing to report it to */ }
    }

    private static Object seconds(long ns) { return ns < 0 ? null : ns / 1e9; }

    // ---- the socket state -------------------------------------------------------------------------------------------

    /**
     * The state of a {@code _socket.socket} (or subclass) instance. An object made by {@code __new__} without
     * {@code __init__} gets a fresh state on first use: fd -1, family/type/proto 0, blocking (as CPython's
     * {@code sock_new}). Each state is registered with the {@link Cleaner} exactly once.
     */
    static Sock sock(Object self) {
        if (self instanceof PyInstance i) {
            Object st = i.slotValues.get(NativeTypes.STATE);
            if (st instanceof Sock s) return s;
            if (st == null && PyRuntime.truth(PyRuntime.isInstance(self, sockClass))) {
                synchronized (i) {
                    st = i.slotValues.get(NativeTypes.STATE);
                    if (st instanceof Sock s) return s;
                    Sock s = new Sock();
                    NativeTypes.setState(i, s);
                    CLEANER.register(i, new Reaper(s));
                    return s;
                }
            }
        }
        throw new PyException("TypeError", "descriptor requires a '_socket.socket' object but received '" + PyRuntime.typeName(self) + "'");
    }

    /** A new {@code _socket.socket} owning {@code fd} (already adopted) with the given fields (for {@code socketpair}). */
    private static PyInstance newSocket(int fd, int family, int type, int proto, long timeoutNs) {
        Sock s = new Sock();
        s.family = family;
        s.type = type;
        s.proto = proto;
        s.timeoutNs = timeoutNs;
        s.gen = PosixFds.gen(fd);
        s.fd = fd;
        PyInstance i = NativeTypes.newInstance(sockClass, s);
        CLEANER.register(i, new Reaper(s));
        return i;
    }

    /**
     * {@code init_sockobject}'s timeout rule: {@code SOCK_NONBLOCK} in the type gives 0.0 (the kernel already set
     * {@code O_NONBLOCK} when it created the descriptor); otherwise the default timeout, and {@code O_NONBLOCK} is set
     * when that is not None. Returns the timeout.
     */
    private static long initialTimeout(int fd, int type) {
        if ((type & SOCK_NONBLOCK) != 0) return 0;
        long t = defaultTimeout;
        if (t >= 0) PosixFds.setBlocking(fd, false);
        return t;
    }

    /** The {@code type} attribute: {@code SOCK_NONBLOCK} and {@code SOCK_CLOEXEC} masked off (measured). */
    private static int typeAttr(int type) { return type & ~(SOCK_NONBLOCK | SOCK_CLOEXEC); }

    // ---- __init__ ---------------------------------------------------------------------------------------------------

    /**
     * {@code socket(family=-1, type=-1, proto=-1, fileno=None)}. The audit event {@code socket.__new__} gets the
     * arguments as passed, after their conversion and before {@code fileno} is looked at. Without {@code fileno} a new
     * descriptor is made ({@code AF_INET}, {@code SOCK_STREAM}, 0 for omitted values; always {@code SOCK_CLOEXEC}) and
     * adopted. With {@code fileno} the descriptor is taken as it is (its inheritable flag untouched), adopted only if
     * this runtime did not create it, and the omitted family/type/proto are read from the kernel (1.6).
     *
     * <p>A second {@code __init__} on a live object closes the descriptor it replaces once the new one is set up
     * (plan 1.6; CPython leaks it, measured in {@code t3m.py}); a failing second {@code __init__} leaves the object as it
     * was, as in CPython.
     */
    public static Object sockInit(Object self, Object args, Object kwargs) {
        Object[] v = initArgs(items(args), kw(kwargs));
        int family = PosixOsProc.cInt(v[0]), type = PosixOsProc.cInt(v[1]), proto = PosixOsProc.cInt(v[2]);
        Sock s = sock(self);
        if (SysExtras.auditing()) SysExtras.audit("socket.__new__", self, (long) family, (long) type, (long) proto);
        Object fileno = v[3];
        int fd;
        boolean created = fileno == null;
        if (created) {
            if (family == -1) family = AF_INET;
            if (type == -1) type = SOCK_STREAM;
            if (proto == -1) proto = 0;
            long r = PosixSockets.socket(family, type | SOCK_CLOEXEC, proto);
            if (r < 0) throw osError((int) -r);
            fd = (int) r;
            PosixFds.adopt(fd);
        } else {
            fd = fdArg(fileno);
            if (fd < 0) throw new PyException("ValueError", "negative file descriptor");
            int[] fields = detect(fd, family, type, proto);
            family = fields[0];
            type = fields[1];
            proto = fields[2];
            if (PosixFds.gen(fd) == 0) PosixFds.adopt(fd);
        }
        long timeout;
        try {
            timeout = initialTimeout(fd, type);
        } catch (RuntimeException e) {
            if (created) closeQuietly(fd);
            throw e;
        }
        install(s, fd, family, typeAttr(type), proto, timeout);
        return null;
    }

    /** Positional and keyword arguments of {@code socket()} in parameter order, with CPython's texts for bad calls. */
    private static Object[] initArgs(List<Object> a, Map<Object, Object> k) {
        int n = a.size() + k.size();
        if (n > 4) throw new PyException("TypeError", "socket() takes at most 4 arguments (" + n + " given)");
        Object[] v = {-1L, -1L, -1L, null};
        for (int i = 0; i < a.size(); i++) v[i] = a.get(i);
        for (Map.Entry<Object, Object> e : k.entrySet()) {
            int i = List.of(INIT_KW).indexOf(e.getKey());
            if (i < 0) throw new PyException("TypeError", "socket() got an unexpected keyword argument '" + e.getKey() + "'");
            if (i < a.size()) throw new PyException("TypeError", "argument for socket() given by name ('" + e.getKey() + "') and position (" + (i + 1) + ")");
            v[i] = e.getValue();
        }
        return v;
    }

    /**
     * Family, type and protocol of a descriptor given by {@code fileno=} (1.6): {@code getsockname} gives the family when
     * it was not passed; its failure with {@code EBADF} or {@code ENOTSOCK} always raises, any other failure only when
     * the family was not passed. The type comes from {@code SO_TYPE} and the protocol from {@code SO_PROTOCOL} when not
     * passed. Explicit arguments win.
     */
    private static int[] detect(int fd, int family, int type, int proto) {
        PosixSockets.Tl t = PosixSockets.tl();
        t.addr.set(JAVA_SHORT, 0, (short) 0);
        t.len.set(JAVA_INT, 0, PosixSockets.ADDR_SIZE);
        long r = PosixSockets.getsockname(fd, t.addr, t.len);
        if (r < 0) {
            int e = (int) -r;
            if (family == -1 || e == EBADF || e == PosixSockets.ENOTSOCK) throw osError(e);
        } else if (family == -1) family = t.addr.get(JAVA_SHORT, 0) & 0xffff;
        int[] out = new int[1];
        if (type == -1) {
            r = PosixSockets.intOption(fd, PosixSockets.SOL_SOCKET, PosixSockets.SO_TYPE, out);
            if (r < 0) throw osError((int) -r);
            type = out[0];
        }
        if (proto == -1) {
            r = PosixSockets.intOption(fd, PosixSockets.SOL_SOCKET, PosixSockets.SO_PROTOCOL, out);
            if (r < 0) throw osError((int) -r);
            proto = out[0];
        }
        return new int[]{family, type, proto};
    }

    /** Puts the new descriptor into {@code s}; a different descriptor it replaces is closed if it is still the one {@code s} took. */
    private static void install(Sock s, int fd, int family, int type, int proto, long timeout) {
        int old;
        long oldGen;
        synchronized (s) {
            old = s.fd;
            oldGen = s.gen;
            s.family = family;
            s.type = type;
            s.proto = proto;
            s.timeoutNs = timeout;
            s.gen = PosixFds.gen(fd);
            s.fd = fd;
        }
        if (old >= 0 && old != fd && oldGen != 0 && PosixFds.gen(old) == oldGen) closeQuietly(old);
    }

    // ---- methods ----------------------------------------------------------------------------------------------------

    public static Object sockRepr(Object self, Object args, Object kwargs) {
        noArgs("socket.__repr__()", items(args), kw(kwargs));
        Sock s = sock(self);
        return "<socket object, fd=" + s.fd + ", family=" + s.family + ", type=" + s.type + ", proto=" + s.proto + ">";
    }

    /** {@code close()}: -1 is published before {@code close(2)}; idempotent; {@code ECONNRESET} is ignored. */
    public static Object sockClose(Object self, Object args, Object kwargs) {
        noArgs("socket.close()", items(args), kw(kwargs));
        Sock s = sock(self);
        int fd;
        synchronized (s) { fd = s.fd; s.fd = -1; }
        if (fd >= 0) closeFd(fd);
        return null;
    }

    /** {@code detach()}: the number, now the caller's (it stays adopted); the object is closed without closing it. */
    public static Object sockDetach(Object self, Object args, Object kwargs) {
        noArgs("socket.detach()", items(args), kw(kwargs));
        Sock s = sock(self);
        synchronized (s) {
            int fd = s.fd;
            s.fd = -1;
            return (long) fd;
        }
    }

    public static Object sockFileno(Object self, Object args, Object kwargs) {
        noArgs("socket.fileno()", items(args), kw(kwargs));
        return (long) sock(self).fd;
    }

    public static Object sockGetblocking(Object self, Object args, Object kwargs) {
        noArgs("socket.getblocking()", items(args), kw(kwargs));
        return sock(self).timeoutNs != 0;
    }

    /** {@code setblocking(flag)}: {@code settimeout(None if flag else 0.0)}, {@code flag} by truth value. */
    public static Object sockSetblocking(Object self, Object args, Object kwargs) {
        boolean blocking = PyRuntime.truth(oneArg("socket.setblocking()", items(args), kw(kwargs)));
        setMode(sock(self), blocking ? -1 : 0);
        return null;
    }

    public static Object sockGettimeout(Object self, Object args, Object kwargs) {
        noArgs("socket.gettimeout()", items(args), kw(kwargs));
        return seconds(sock(self).timeoutNs);
    }

    /** {@code settimeout(value)}: a failed parse leaves the old timeout; the new one is stored before the descriptor is switched. */
    public static Object sockSettimeout(Object self, Object args, Object kwargs) {
        long t = SocketCommon.parseTimeout(oneArg("socket.settimeout()", items(args), kw(kwargs)));
        setMode(sock(self), t);
        return null;
    }

    /**
     * Stores the timeout, then {@code internal_setblocking}: {@code O_NONBLOCK} off for blocking, on otherwise. Both under
     * the lock {@code close} takes, so the fcntl never reaches a number the socket gave up meanwhile. A closed socket
     * keeps the stored value and raises {@code EBADF} without a system call (as CPython, whose fcntl on -1 fails so).
     */
    private static void setMode(Sock s, long timeoutNs) {
        synchronized (s) {
            s.timeoutNs = timeoutNs;
            int fd = s.fd;
            if (fd < 0) throw osError(EBADF);
            PosixFds.setBlocking(fd, timeoutNs < 0);
        }
    }

    /**
     * A read-only member of the type ({@code family}, {@code type}, {@code proto}, {@code timeout}): a {@code property}
     * in the class dict whose setter and deleter raise CPython's text for that member.
     */
    private static void attribute(PyClass cls, String name, java.util.function.Function<Sock, Object> get, String readonly) {
        NativeFunction getter = new NativeFunction(name, (a, k) -> get.apply(sock(a.get(0))));
        NativeFunction refuse = new NativeFunction(name, (a, k) -> { throw new PyException("AttributeError", readonly); });
        cls.attrs.put(name, new PyManagedProperty(getter, refuse, refuse, null));
    }

    // ---- module functions ------------------------------------------------------------------------------------------

    /** {@code close(fd)}: {@link PosixFds#close} of any number ({@code ECONNRESET} ignored). */
    private static Object moduleClose(List<Object> a, Map<Object, Object> k) {
        closeFd(fdArg(oneArg("_socket.close()", a, k)));
        return null;
    }

    /** {@code dup(fd)}: {@link PosixFds#dup} (close-on-exec, adopted). */
    private static Object moduleDup(List<Object> a, Map<Object, Object> k) {
        return PosixFds.dup(fdArg(oneArg("_socket.dup()", a, k)));
    }

    /**
     * {@code socketpair(family=AF_UNIX, type=SOCK_STREAM, proto=0)}: positional only; {@code socketpair(2)} with
     * {@code SOCK_CLOEXEC}, both descriptors adopted, two {@code _socket.socket} objects with the default timeout. Both
     * descriptors are closed if the objects cannot be set up.
     */
    private static Object socketpair(List<Object> a, Map<Object, Object> k) {
        if (!k.isEmpty()) throw SocketCommon.takesNoKeywords("socketpair()");
        if (a.size() > 3) throw new PyException("TypeError", "socketpair() takes at most 3 arguments (" + a.size() + " given)");
        int family = a.size() > 0 ? parseTupleInt(a.get(0)) : AF_UNIX;
        int type = a.size() > 1 ? parseTupleInt(a.get(1)) : SOCK_STREAM;
        int proto = a.size() > 2 ? parseTupleInt(a.get(2)) : 0;
        MemorySegment sv = PosixSockets.tl().opt;
        long r = PosixSockets.socketpair(family, type | SOCK_CLOEXEC, proto, sv);
        if (r < 0) throw osError((int) -r);
        int fa = sv.get(JAVA_INT, 0), fb = sv.get(JAVA_INT, 4);
        PosixFds.adopt(fa);
        PosixFds.adopt(fb);
        try {
            long ta = initialTimeout(fa, type), tb = initialTimeout(fb, type);
            return NativeTypes.tuple(newSocket(fa, family, typeAttr(type), proto, ta), newSocket(fb, family, typeAttr(type), proto, tb));
        } catch (RuntimeException | Error e) {
            closeQuietly(fa);
            closeQuietly(fb);
            throw e;
        }
    }

    // ---- the call rule (1.5) ----------------------------------------------------------------------------------------

    /**
     * One raw socket call for {@link #call}: returns the result ({@code >= 0}) or {@code -errno}. {@code extraFlags} is
     * {@code MSG_DONTWAIT} when the call is made on the main thread after the signal pre-wait on a blocking socket and
     * the caller allowed it, else 0; an operation with a flags argument ORs it in.
     *
     * <p>For the I/O methods (ticket 6): {@link PosixFds#awaitReady} writes its {@code pollfd} into
     * {@code PosixNative.tl().buf}, the buffer {@link PosixSockets#ioBuf} returns, so payload is copied into and out of
     * that buffer inside {@code run}, never around {@link #call}. A caller that was passed {@code MSG_DONTWAIT} itself
     * must pass {@code dontwaitOk = false}, and must not take the main-thread pre-wait at all: on a blocking socket
     * CPython raises {@code BlockingIOError} at once for {@code MSG_DONTWAIT}, while the pre-wait would block. That
     * caller skips {@link #call}'s pre-wait (one direct try, then the same EINTR handling).
     */
    interface Op { long run(int fd, int extraFlags); }

    /**
     * The call rule of plan 1.5, which every method that can block goes through. {@code events} is {@code POLLIN} for
     * receiving and accepting, {@code POLLOUT} for sending and connecting; {@code deadline} is 0, or a
     * {@link System#nanoTime()} deadline the caller computed for a call made of several (sendall); {@code dontwaitOk}
     * lets the operation add {@code MSG_DONTWAIT} after the pre-wait (receives without {@code MSG_WAITALL}). Handlers
     * of earlier signals run first on the main thread. A timeout socket waits in {@link PosixSockets#waitFd} (sliced on
     * the main thread with signals active) with one deadline for the whole call; a blocking socket on that main thread
     * pre-waits in {@link PosixFds#awaitReady}; elsewhere a blocking socket makes one blocking call. {@code EINTR} runs
     * pending handlers and retries without restarting the deadline (PEP 475); {@code EAGAIN} retries only on a timeout
     * socket or after an added {@code MSG_DONTWAIT} (someone else took the readiness). The socket's mode is read once,
     * so a concurrent {@code settimeout} affects the next call, not this one; the descriptor is read once per try and a
     * closed socket raises {@code EBADF} without a system call. Amendment to the 1.5 pseudo-code: after the wait the
     * descriptor is read again, and if the socket was closed (or re-initialised) meanwhile the call raises {@code EBADF}
     * instead of running the operation on a number that may now belong to someone else.
     */
    static long call(Sock s, short events, long deadline, boolean dontwaitOk, Op op) {
        boolean main = SignalModule.active && SignalModule.isMain();
        if (main) SignalModule.dispatchPending();
        long timeout = s.timeoutNs;
        if (timeout > 0 && deadline == 0) deadline = System.nanoTime() + timeout;
        int extra = timeout < 0 && main && dontwaitOk ? PosixSockets.MSG_DONTWAIT : 0;
        while (true) {
            int fd = s.fd;
            if (fd < 0) throw osError(EBADF);
            if (timeout > 0) {
                int w = PosixSockets.waitFd(fd, events, deadline, main);
                if (w == 0) throw SocketCommon.timedOut();
                if (w < 0) throw osError(-w);
            } else if (timeout < 0 && main) PosixFds.awaitReady(fd, events);
            if (s.fd != fd) throw osError(EBADF);     // closed (and maybe reused) during the wait: never run op on it
            long r = op.run(fd, extra);
            if (r >= 0) return r;
            if (r == -EINTR) { SignalModule.dispatchPending(); continue; }
            if (r == -EAGAIN && (timeout > 0 || extra != 0)) continue;
            throw osError((int) -r);
        }
    }
}
