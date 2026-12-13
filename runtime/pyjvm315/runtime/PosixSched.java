// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;
import static pyjvm315.runtime.NativeTypes.*;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.math.BigInteger;
import java.util.List;
import java.util.Map;

/**
 * The {@code os.sched_*} family on libc's {@code sched.h} (Q2 G2-3): the priority range, the policy and parameter of a
 * process, the round-robin quantum, {@code sched_yield} and the CPU affinity mask, plus the {@code SCHED_*} constants and
 * the {@code posix.sched_param} structseq. Linux x86-64 glibc only (the POSIX runtime's one host, {@link
 * PosixNative#requireSupportedHost}); never loaded on Windows. Layouts, for x86-64 Linux: {@code pid_t} and {@code int} are
 * 4 bytes; {@code struct sched_param} is one {@code int sched_priority} (4 bytes); {@code struct timespec} is
 * {@code tv_sec}, {@code tv_nsec}, two 8-byte longs (16 bytes); a {@code cpu_set_t} of n CPUs is {@code ceil(n / 64)}
 * 8-byte words, CPU c being bit {@code c % 64} of word {@code c / 64} ({@code CPU_ALLOC_SIZE}, {@code __CPUELT}).
 *
 * <p>Argument handling and error texts follow CPython's {@code posixmodule.c}, measured on 3.13.18, 3.14.10 and 3.15.2:
 * the pid and policy arguments of the positional-only functions use the lane's {@code PyArg} int texts; the
 * {@code policy} of {@code sched_get_priority_min/max} gives "C int" on every lane. Every call that returns -1 raises the
 * captured errno through {@link PosixNative#osError} (so ESRCH is ProcessLookupError); an EINTR runs the pending Python
 * handlers and the call is made again, as the other Posix* calls do (none of these calls blocks, so Linux does not return
 * it in practice). {@code sched_getaffinity} starts with a 1024-bit set and doubles it on EINVAL up to 65536 bits, then
 * raises that EINVAL (CPython starts at 64 bits and goes on until an OverflowError). The {@code scheduler=} argument of
 * {@code os.posix_spawn} is not handled here.
 */
final class PosixSched {
    private PosixSched() {}

    private static final int EINTR = 4, EINVAL = 22;
    private static final int AFFINITY_START_BITS = 1024, AFFINITY_MAX_BITS = 65536;

    private static final MethodHandle PRIO_MAX = PosixNative.fn("sched_get_priority_max", FunctionDescriptor.of(JAVA_INT, JAVA_INT));
    private static final MethodHandle PRIO_MIN = PosixNative.fn("sched_get_priority_min", FunctionDescriptor.of(JAVA_INT, JAVA_INT));
    private static final MethodHandle GETSCHEDULER = PosixNative.fn("sched_getscheduler", FunctionDescriptor.of(JAVA_INT, JAVA_INT));
    private static final MethodHandle SETSCHEDULER = PosixNative.fn("sched_setscheduler", FunctionDescriptor.of(JAVA_INT, JAVA_INT, JAVA_INT, ADDRESS));
    private static final MethodHandle GETPARAM = PosixNative.fn("sched_getparam", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS));
    private static final MethodHandle SETPARAM = PosixNative.fn("sched_setparam", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS));
    private static final MethodHandle RR_INTERVAL = PosixNative.fn("sched_rr_get_interval", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS));
    private static final MethodHandle YIELD = PosixNative.fn("sched_yield", FunctionDescriptor.of(JAVA_INT));
    private static final MethodHandle GETAFFINITY = PosixNative.fn("sched_getaffinity", FunctionDescriptor.of(JAVA_INT, JAVA_INT, JAVA_LONG, ADDRESS));
    private static final MethodHandle SETAFFINITY = PosixNative.fn("sched_setaffinity", FunctionDescriptor.of(JAVA_INT, JAVA_INT, JAVA_LONG, ADDRESS));

    private static PyClass schedParam;

    static void install(PyModule m) {
        m.attrs.put("SCHED_OTHER", 0L);
        m.attrs.put("SCHED_FIFO", 1L);
        m.attrs.put("SCHED_RR", 2L);
        m.attrs.put("SCHED_BATCH", 3L);
        m.attrs.put("SCHED_IDLE", 5L);
        m.attrs.put("SCHED_RESET_ON_FORK", 0x40000000L);
        if (LangVersion.atLeast(3, 14)) {     // measured: present on 3.14 and 3.15, absent on 3.13
            m.attrs.put("SCHED_DEADLINE", 6L);
            m.attrs.put("SCHED_NORMAL", 0L);
        }
        m.attrs.put("sched_param", schedParam());
        fn(m, "sched_get_priority_max", (a, k) -> priority("sched_get_priority_max", PRIO_MAX, a, k));
        fn(m, "sched_get_priority_min", (a, k) -> priority("sched_get_priority_min", PRIO_MIN, a, k));
        fn(m, "sched_getscheduler", (a, k) -> {
            int pid = pid(one("sched_getscheduler", a, k));
            return (long) call(cs -> (int) GETSCHEDULER.invokeExact(cs, pid));
        });
        fn(m, "sched_setscheduler", (a, k) -> {
            fixed("sched_setscheduler", a, k, 3);
            int pid = pid(a.get(0)), policy = pid(a.get(1));
            int prio = priorityOf(a.get(2));
            try (Arena ar = Arena.ofConfined()) {
                MemorySegment p = ar.allocate(4, 4);
                p.set(JAVA_INT, 0, prio);
                call(cs -> (int) SETSCHEDULER.invokeExact(cs, pid, policy, p));
            }
            return null;
        });
        fn(m, "sched_getparam", (a, k) -> {
            int pid = pid(one("sched_getparam", a, k));
            try (Arena ar = Arena.ofConfined()) {
                MemorySegment p = ar.allocate(4, 4);
                call(cs -> (int) GETPARAM.invokeExact(cs, pid, p));
                return PosixStructSeq.make(schedParam(), (long) p.get(JAVA_INT, 0));
            }
        });
        fn(m, "sched_setparam", (a, k) -> {
            fixed("sched_setparam", a, k, 2);
            int pid = pid(a.get(0));
            int prio = priorityOf(a.get(1));
            try (Arena ar = Arena.ofConfined()) {
                MemorySegment p = ar.allocate(4, 4);
                p.set(JAVA_INT, 0, prio);
                call(cs -> (int) SETPARAM.invokeExact(cs, pid, p));
            }
            return null;
        });
        fn(m, "sched_rr_get_interval", (a, k) -> {
            int pid = pid(one("sched_rr_get_interval", a, k));
            try (Arena ar = Arena.ofConfined()) {
                MemorySegment ts = ar.allocate(16, 8);
                call(cs -> (int) RR_INTERVAL.invokeExact(cs, pid, ts));
                return (double) ts.get(JAVA_LONG, 0) + 1e-9 * ts.get(JAVA_LONG, 8);
            }
        });
        fn(m, "sched_yield", (a, k) -> {
            if (!k.isEmpty()) throw new PyException("TypeError", "posix.sched_yield() takes no keyword arguments");
            if (!a.isEmpty()) throw new PyException("TypeError", "posix.sched_yield() takes no arguments (" + a.size() + " given)");
            call(cs -> (int) YIELD.invokeExact(cs));
            return null;
        });
        fn(m, "sched_getaffinity", (a, k) -> getaffinity(pid(one("sched_getaffinity", a, k))));
        fn(m, "sched_setaffinity", (a, k) -> {
            fixed("sched_setaffinity", a, k, 2);
            setaffinity(pid(a.get(0)), a.get(1));
            return null;
        });
    }

    // ---------------------------------------------------------------- native calls

    @FunctionalInterface
    private interface Call { int run(MemorySegment cs) throws Throwable; }

    /** One call that returns -1 with errno on failure; EINTR runs the pending handlers and calls again; other errors return {@code -errno}. */
    private static int callRaw(Call c) {
        MemorySegment cs = PosixNative.tl().cs;
        while (true) {
            int r;
            try { r = c.run(cs); } catch (Throwable x) { throw PosixNative.rethrow(x); }
            if (r != -1) return r;
            int e = PosixNative.errno(cs);
            if (e != EINTR) return -e;
            SignalModule.dispatchPending();
        }
    }

    /** {@link #callRaw}, an error raised as the OSError of its errno. */
    private static int call(Call c) {
        int r = callRaw(c);
        if (r < 0) throw PosixNative.osError(-r, null);
        return r;
    }

    private static Object priority(String name, MethodHandle h, List<Object> a, Map<Object, Object> k) {
        // _PyArg_UnpackKeywords with one parameter: too many is counted first ("keyword argument" when no positional was
        // given), so a lone unknown keyword reads as the missing 'policy' (measured on 3.13/3.14/3.15)
        int given = a.size() + k.size();
        if (given > 1) {
            throw new PyException("TypeError", name + "() takes at most 1 " + (a.isEmpty() ? "keyword argument" : "argument") + " (" + given + " given)");
        }
        Object v;
        if (!a.isEmpty()) v = a.get(0);
        else if (k.containsKey("policy")) v = k.get("policy");
        else throw new PyException("TypeError", name + "() missing required argument 'policy' (pos 1)");
        BigInteger b = BuiltinsExtra.rangeIndex(v);
        if (b.bitLength() > 31) throw new PyException("OverflowError", "Python int too large to convert to C int");
        int policy = b.intValue();
        return (long) call(cs -> (int) h.invokeExact(cs, policy));
    }

    /** {@code sched_getaffinity(pid, size, mask)} with 1024, 2048, ... 65536 bits until the kernel takes the size. */
    private static Object getaffinity(int pid) {
        for (int bits = AFFINITY_START_BITS; ; bits *= 2) {
            long size = bits / 8;
            try (Arena ar = Arena.ofConfined()) {
                MemorySegment mask = ar.allocate(size, 8);
                int r = callRaw(cs -> (int) GETAFFINITY.invokeExact(cs, pid, size, mask));
                if (r == 0) {
                    PySet out = new PySet();
                    for (long w = 0; w < size / 8; w++) {
                        long word = mask.get(JAVA_LONG, w * 8);
                        while (word != 0) {
                            int bit = Long.numberOfTrailingZeros(word);
                            out.add(w * 64 + bit);
                            word &= word - 1;
                        }
                    }
                    return out;
                }
                if (-r != EINVAL || bits >= AFFINITY_MAX_BITS) throw PosixNative.osError(-r, null);
            }
        }
    }

    /**
     * CPython's mask building: 64 CPUs first, the set doubled (or, past {@code INT_MAX / 2}, sized to the CPU) whenever an
     * item does not fit; each item an int (3.13: {@code PyLong_Check}; 3.14 on: anything with {@code __index__}).
     */
    private static void setaffinity(int pid, Object maskObj) {
        int ncpus = 64;
        long[] words = new long[1];
        for (Object item : PyRuntime.iterable(maskObj)) {
            Object u = NativeSubclass.unwrap(item);
            boolean index = PyRuntime.isIntLike(u)
                || LangVersion.atLeast(3, 14) && u instanceof PyInstance i && i.cls.lookupMethod("__index__") != null;
            if (!index) {
                throw new PyException("TypeError", "expected an iterator of ints, but iterator yielded " + PyRuntime.pyRepr(PyRuntime.typeOf(item)));
            }
            long cpu = cLong(item);
            if (cpu < 0) throw new PyException("ValueError", "negative CPU number");
            if (cpu > Integer.MAX_VALUE - 1) throw new PyException("OverflowError", "CPU number too large");
            if (cpu >= ncpus) {
                int n = ncpus;
                while (n <= cpu) n = n > Integer.MAX_VALUE / 2 ? (int) cpu + 1 : n * 2;
                words = java.util.Arrays.copyOf(words, (n + 63) / 64);
                ncpus = n;
            }
            words[(int) (cpu / 64)] |= 1L << (cpu % 64);
        }
        long size = (long) words.length * 8;
        long[] bits = words;
        try (Arena ar = Arena.ofConfined()) {
            MemorySegment mask = ar.allocate(size, 8);
            for (int w = 0; w < bits.length; w++) mask.set(JAVA_LONG, (long) w * 8, bits[w]);
            call(cs -> (int) SETAFFINITY.invokeExact(cs, pid, size, mask));
        }
    }

    // ---------------------------------------------------------------- argument conversion

    /** {@code PyLong_AsLong}: an int or {@code __index__} value, OverflowError beyond 64 bits. */
    private static long cLong(Object o) {
        BigInteger b = BuiltinsExtra.rangeIndex(o);
        if (b.bitLength() > 63) throw new PyException("OverflowError", "Python int too large to convert to C long");
        return b.longValue();
    }

    /** A pid_t (or int) argument of a positional-only function, with the lane's overflow text. */
    private static int pid(Object o) {
        BigInteger b = BuiltinsExtra.rangeIndex(o);
        if (b.bitLength() > 63) throw overflow(b.signum() < 0, true);
        long v = b.longValue();
        if (v != (int) v) throw overflow(v < 0, false);
        return (int) v;
    }

    private static PyException overflow(boolean negative, boolean beyondLong) {
        if (LangVersion.atLeast(3, 14)) return new PyException("OverflowError", "Python int too large to convert to C int");
        if (beyondLong) return new PyException("OverflowError", "Python int too large to convert to C long");
        return new PyException("OverflowError", negative ? "signed integer is less than minimum" : "signed integer is greater than maximum");
    }

    /** {@code convert_sched_param}: exactly a {@code posix.sched_param}, its priority a C int. */
    private static int priorityOf(Object param) {
        if (!(param instanceof PyInstance p) || p.cls != schedParam()) throw new PyException("TypeError", "must have a sched_param object");
        long v = cLong(((PyTuple) p.payload).items.get(0));
        if (v > Integer.MAX_VALUE || v < Integer.MIN_VALUE) throw new PyException("OverflowError", "sched_priority out of range");
        return (int) v;
    }

    /** The one positional argument of a METH_O function. */
    private static Object one(String name, List<Object> a, Map<Object, Object> k) {
        if (!k.isEmpty()) throw new PyException("TypeError", "posix." + name + "() takes no keyword arguments");
        if (a.size() != 1) throw new PyException("TypeError", "posix." + name + "() takes exactly one argument (" + a.size() + " given)");
        return a.get(0);
    }

    /** Exactly {@code n} positional arguments, no keywords, with the lane's argument-count text. */
    private static void fixed(String name, List<Object> a, Map<Object, Object> k, int n) {
        if (!k.isEmpty()) throw new PyException("TypeError", "posix." + name + "() takes no keyword arguments");
        if (a.size() == n) return;
        throw new PyException("TypeError", LangVersion.atLeast(3, 14)
            ? name + " expected " + n + " arguments, got " + a.size()
            : name + "() takes exactly " + n + " arguments (" + a.size() + " given)");
    }

    // ---------------------------------------------------------------- posix.sched_param

    /**
     * {@code posix.sched_param}: a {@link PosixStructSeq} with one field, built as CPython's {@code os_sched_param}: its
     * {@code __new__} takes the priority itself ({@code sched_param(3)}, keyword {@code sched_priority}), {@code __reduce__}
     * gives {@code (cls, (priority,))}, and {@code __replace__} takes keywords only (texts measured on all three lanes).
     */
    static synchronized PyClass schedParam() {
        if (schedParam == null) {
            PyClass cls = PosixStructSeq.define("posix", "sched_param", new String[]{"sched_priority"});
            // __new__(*args, **kwargs): the type is args[0], checked by spNew with tp_new_wrapper's texts
            PyRuntime.classAddMethodEx(cls, "__new__", PosixSched.class, "spNew", "static", "", "", "", "args", "kwargs",
                new PyDict(), "<native>", 0L);
            PyRuntime.classAddAttr(cls, "__new__", cls.methods.get("__new__").function);
            // os_sched_param__doc__ of Modules/clinic/posixmodule.c.h (3.15), without its signature lines, as __doc__ shows it
            PyRuntime.classAddAttr(cls, "__doc__", "Currently has only one field: sched_priority\n\n  sched_priority\n    A scheduling parameter.");
            method(cls, PosixSched.class, "__reduce__", "spReduce", "self");
            methodVarKw(cls, PosixSched.class, "__replace__", "spReplace", "self", "args", "kwargs", new PyDict());
            schedParam = cls;
        }
        return schedParam;
    }

    @SuppressWarnings("unchecked")
    public static Object spNew(Object argsObj, Object kwargsObj) {
        PyClass cls = schedParam();
        List<Object> all = ((PyTuple) argsObj).items;
        if (all.isEmpty()) throw new PyException("TypeError", "posix.sched_param.__new__(): not enough arguments");
        Object clsObj = all.get(0);
        if (!(clsObj instanceof PyClass) && !(clsObj instanceof PyBuiltinType)) {
            throw new PyException("TypeError", "posix.sched_param.__new__(X): X is not a type object (" + PyRuntime.typeName(clsObj) + ")");
        }
        if (clsObj != cls) {
            String n = clsObj instanceof PyClass c ? c.name : ((PyBuiltinType) clsObj).name;
            throw new PyException("TypeError", "posix.sched_param.__new__(" + n + "): " + n + " is not a subtype of posix.sched_param");
        }
        List<Object> args = all.subList(1, all.size());
        Map<Object, Object> kw = (Map<Object, Object>) kwargsObj;
        int given = args.size() + kw.size();
        if (given > 1) {
            throw new PyException("TypeError", args.isEmpty()
                ? "sched_param() takes at most 1 keyword argument (" + given + " given)"
                : "sched_param() takes at most 1 argument (" + given + " given)");
        }
        Object v;
        if (!args.isEmpty()) v = args.get(0);
        else if (kw.containsKey("sched_priority")) v = kw.get("sched_priority");
        else throw new PyException("TypeError", "sched_param() missing required argument 'sched_priority' (pos 1)");
        return PosixStructSeq.make(cls, v);
    }

    public static Object spReduce(Object self) {
        PyTuple inner = new PyTuple();
        inner.items.add(((PyTuple) ((PyInstance) self).payload).items.get(0));
        PyTuple out = new PyTuple();
        out.items.add(((PyInstance) self).cls);
        out.items.add(inner);
        return out;
    }

    @SuppressWarnings("unchecked")
    public static Object spReplace(Object self, Object argsObj, Object kwargsObj) {
        if (!((PyTuple) argsObj).items.isEmpty()) throw new PyException("TypeError", "__replace__() takes no positional arguments");
        Map<Object, Object> kw = (Map<Object, Object>) kwargsObj;
        Object v = ((PyTuple) ((PyInstance) self).payload).items.get(0);
        java.util.ArrayList<Object> rest = new java.util.ArrayList<>();
        for (Map.Entry<Object, Object> e : kw.entrySet()) {
            if ("sched_priority".equals(e.getKey())) v = e.getValue();
            else rest.add(e.getKey());
        }
        if (!rest.isEmpty()) throw new PyException("TypeError", "Got unexpected field name(s): " + PyRuntime.pyRepr(rest));
        return PosixStructSeq.make(((PyInstance) self).cls, v);
    }
}
