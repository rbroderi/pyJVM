// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;

import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.util.List;
import java.util.Map;

/**
 * The Linux half of {@code mmap} (CPython's {@code UNIX} branches of {@code Modules/mmapmodule.c}): {@code mmap(2)},
 * {@code munmap}, {@code msync}, {@code mremap} and {@code madvise} through FFM, with the descriptor duplicated by
 * {@link PosixFds#dup}. Reached only from {@link MmapModule#OS} on POSIX.
 */
final class PosixMmap implements MmapOs {
    static final int MAP_SHARED = 1, MAP_PRIVATE = 2, MAP_ANONYMOUS = 32, PROT_READ = 1, PROT_WRITE = 2, MS_SYNC = 4;
    private static final int MREMAP_MAYMOVE = 1, SC_PAGESIZE = 30, EINTR = 4;

    private static final MethodHandle MMAP = PosixNative.fn("mmap",
        FunctionDescriptor.of(ADDRESS, ADDRESS, JAVA_LONG, JAVA_INT, JAVA_INT, JAVA_INT, JAVA_LONG));
    private static final MethodHandle MUNMAP = PosixNative.fn("munmap", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_LONG));
    private static final MethodHandle MSYNC = PosixNative.fn("msync", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_LONG, JAVA_INT));
    /** {@code mremap} is variadic after {@code flags}; only the four fixed arguments are passed (no MREMAP_FIXED). */
    private static final MethodHandle MREMAP = PosixNative.fn("mremap",
        FunctionDescriptor.of(ADDRESS, ADDRESS, JAVA_LONG, JAVA_LONG, JAVA_INT));
    private static final MethodHandle MADVISE = PosixNative.fn("madvise", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_LONG, JAVA_INT));
    /** Own handles: {@code _Py_fstat_noraise} and the error-ignoring {@code close} of CPython's mmap. */
    private static final MethodHandle FSTAT = PosixNative.fn("fstat", FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS));
    private static final MethodHandle CLOSE = PosixNative.fn("close", FunctionDescriptor.of(JAVA_INT, JAVA_INT));

    private static final String[] NAMES = {"fileno", "length", "flags", "prot", "access", "offset", "trackfd"};

    @Override public long pageSize() { return PosixProc.sysconf(SC_PAGESIZE); }

    @Override public long granularity() { return PosixProc.sysconf(SC_PAGESIZE); }

    @Override public void constants(PyModule m) {
        Object[] c = {
            "MADV_NORMAL", 0L, "MADV_RANDOM", 1L, "MADV_SEQUENTIAL", 2L, "MADV_WILLNEED", 3L, "MADV_DONTNEED", 4L,
            "MADV_REMOVE", 9L, "MADV_DONTFORK", 10L, "MADV_DOFORK", 11L, "MADV_MERGEABLE", 12L, "MADV_UNMERGEABLE", 13L,
            "MADV_HUGEPAGE", 14L, "MADV_NOHUGEPAGE", 15L, "MADV_DONTDUMP", 16L, "MADV_DODUMP", 17L, "MADV_HWPOISON", 100L,
            "MAP_32BIT", 64L, "MAP_ANON", 32L, "MAP_ANONYMOUS", 32L, "MAP_DENYWRITE", 2048L, "MAP_EXECUTABLE", 4096L,
            "MAP_NORESERVE", 16384L, "MAP_POPULATE", 32768L, "MAP_PRIVATE", 2L, "MAP_SHARED", 1L, "MAP_STACK", 131072L,
            "PROT_EXEC", 4L, "PROT_READ", 1L, "PROT_WRITE", 2L};
        for (int i = 0; i < c.length; i += 2) m.attrs.put((String) c[i], c[i + 1]);
        if (LangVersion.atLeast(3, 15)) {
            m.attrs.put("MS_ASYNC", 1L);
            m.attrs.put("MS_INVALIDATE", 2L);
            m.attrs.put("MS_SYNC", 4L);
        }
    }

    @Override public boolean hasMadvise() { return true; }

    @Override public boolean valid(MmapModule.Res r) { return true; }

    /** {@code _Py_fstat_noraise}: the stat buffer, or null when fstat failed (the error is left to mmap). */
    private static MemorySegment fstatNoRaise(int fd) {
        PosixNative.Tl t = PosixNative.tl();
        try {
            while (true) {
                int r = (int) FSTAT.invokeExact(t.cs, fd, t.buf);
                if (r == 0) return t.buf;
                if (PosixNative.errno(t.cs) != EINTR) return null;
            }
        } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    /** {@code close(fd)} with the error ignored, as CPython's mmap does; the descriptor is forgotten first. */
    private static void closeQuietly(int fd) {
        PosixFds.forget(fd);
        try {
            int r = (int) CLOSE.invokeExact(PosixNative.tl().cs, fd);
        } catch (Throwable x) { throw PosixNative.rethrow(x); }
    }

    @Override public MmapModule.State open(List<Object> a, Map<Object, Object> k) {
        Object[] v = MmapModule.parseNew(NAMES, "iniiiLp", 6, a, k);
        int fd = (Integer) v[0];
        long mapSize = (Long) v[1];
        int flags = MmapModule.given(v[2]) ? (Integer) v[2] : MAP_SHARED;
        int prot = MmapModule.given(v[3]) ? (Integer) v[3] : PROT_READ | PROT_WRITE;
        int access = MmapModule.given(v[4]) ? (Integer) v[4] : MmapModule.ACCESS_DEFAULT;
        long offset = MmapModule.given(v[5]) ? (Long) v[5] : 0;
        boolean trackfd = !MmapModule.given(v[6]) || (Boolean) v[6];
        if (mapSize < 0) throw new PyException("OverflowError", "memory mapped length must be positive");
        if (offset < 0) throw new PyException("OverflowError", "memory mapped offset must be positive");
        if (access != MmapModule.ACCESS_DEFAULT && (flags != MAP_SHARED || prot != (PROT_READ | PROT_WRITE))) {
            throw new PyException("ValueError", "mmap can't specify both access and flags, prot.");
        }
        switch (access) {
            case MmapModule.ACCESS_READ -> { flags = MAP_SHARED; prot = PROT_READ; }
            case MmapModule.ACCESS_WRITE -> { flags = MAP_SHARED; prot = PROT_READ | PROT_WRITE; }
            case MmapModule.ACCESS_COPY -> { flags = MAP_PRIVATE; prot = PROT_READ | PROT_WRITE; }
            case MmapModule.ACCESS_DEFAULT -> {
                if ((prot & PROT_READ) != 0 && (prot & PROT_WRITE) != 0) {
                    // ACCESS_DEFAULT
                } else if ((prot & PROT_WRITE) != 0) {
                    access = MmapModule.ACCESS_WRITE;
                } else {
                    access = MmapModule.ACCESS_READ;
                }
            }
            default -> throw new PyException("ValueError", "mmap invalid access parameter.");
        }
        SysExtras.audit("mmap.__new__", (long) fd, mapSize, (long) access, offset);
        if (fd != -1) {
            MemorySegment st = fstatNoRaise(fd);
            if (st != null && (st.get(JAVA_INT, 24) & PosixFds.S_IFMT) == 0100000) {
                long stSize = st.get(JAVA_LONG, 48);
                if (mapSize == 0) {
                    if (stSize == 0) throw new PyException("ValueError", "cannot mmap an empty file");
                    if (offset >= stSize) throw new PyException("ValueError", "mmap offset is greater than file size");
                    mapSize = stSize - offset;
                } else if (offset > stSize || stSize - offset < mapSize) {
                    throw new PyException("ValueError", "mmap length is greater than file size");
                }
            }
        }
        MmapModule.Res res = new MmapModule.Res(this);
        if (fd == -1) {
            flags |= MAP_ANONYMOUS;
        } else if (trackfd) {
            res.fd = (int) PosixFds.dup(fd);
        }
        PosixNative.Tl t = PosixNative.tl();
        MemorySegment p;
        try {
            p = (MemorySegment) MMAP.invokeExact(t.cs, MemorySegment.NULL, mapSize, prot, flags, fd, offset);
        } catch (Throwable x) { throw PosixNative.rethrow(x); }
        if (p.address() == -1L) {
            int e = PosixNative.errno(t.cs);
            if (res.fd != -1) closeQuietly(res.fd);
            res.fd = -1;
            throw PosixNative.osError(e, null);
        }
        res.seg = p.reinterpret(mapSize);
        res.size = mapSize;
        return new MmapModule.State(res, offset, access, trackfd, flags, null);
    }

    @Override public Object fileSize(MmapModule.State s) {
        if (!LangVersion.atLeast(3, 15)) return PosixFds.size(s.res.fd);   // 3.13/3.14: fstat(fd), EBADF without one
        if (s.res.fd != -1) return PosixFds.size(s.res.fd);
        if (s.trackfd) return s.res.size;
        throw new PyException("ValueError", "can't get size with trackfd=False");
    }

    @Override public void flush(MmapModule.State s, long offset, long size, int flags) {
        PosixNative.Tl t = PosixNative.tl();
        int r;
        try {
            r = (int) MSYNC.invokeExact(t.cs, s.res.seg.asSlice(offset, size), size, flags == 0 ? MS_SYNC : flags);
        } catch (Throwable x) { throw PosixNative.rethrow(x); }
        if (r == -1) throw PosixNative.osError(PosixNative.errno(t.cs), null);
    }

    @Override public void resize(MmapModule.State s, long newSize) {
        MmapModule.Res r = s.res;
        // Linux mremap refuses to grow a shared anonymous mapping (CPython checks first)
        if (r.fd == -1 && (s.flags & MAP_PRIVATE) == 0 && newSize > r.size) {
            throw new PyException("ValueError", "mmap: can't expand a shared anonymous mapping");
        }
        if (r.fd != -1) PosixFds.ftruncate(r.fd, s.offset + newSize);
        PosixNative.Tl t = PosixNative.tl();
        MemorySegment p;
        try {
            p = (MemorySegment) MREMAP.invokeExact(t.cs, r.seg, r.size, newSize, MREMAP_MAYMOVE);
        } catch (Throwable x) { throw PosixNative.rethrow(x); }
        if (p.address() == -1L) throw PosixNative.osError(PosixNative.errno(t.cs), null);
        r.seg = p.reinterpret(newSize);
        r.size = newSize;
    }

    @Override public void madvise(MmapModule.State s, int option, long start, long length) {
        PosixNative.Tl t = PosixNative.tl();
        int r;
        try {
            r = (int) MADVISE.invokeExact(t.cs, s.res.seg.asSlice(start, length), length, option);
        } catch (Throwable x) { throw PosixNative.rethrow(x); }
        if (r != 0) throw PosixNative.osError(PosixNative.errno(t.cs), null);
    }

    /**
     * {@code set_name} (3.15): the length and anonymity checks of CPython. Naming the mapping
     * ({@code _PyAnnotateMemoryMap}, {@code prctl(PR_SET_VMA)}) is done by CPython only in its dev mode, so nothing is set.
     */
    @Override public void setName(MmapModule.State s, byte[] utf8) {
        if (utf8.length + "cpython:mmap:".length() > 79) throw new PyException("ValueError", "name is too long");
        if ((s.flags & MAP_ANONYMOUS) == 0) throw new PyException("ValueError", "Cannot set annotation on non-anonymous mappings");
    }

    @Override public void release(MmapModule.Res r) {
        if (r.fd != -1) {
            closeQuietly(r.fd);
            r.fd = -1;
        }
        if (r.seg != null) {
            MemorySegment seg = r.seg;
            r.seg = null;
            try {
                int ignored = (int) MUNMAP.invokeExact(PosixNative.tl().cs, seg, r.size);
            } catch (Throwable x) { throw PosixNative.rethrow(x); }
        }
    }
}
