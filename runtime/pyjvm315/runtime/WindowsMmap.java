// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_LONG;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.util.List;
import java.util.Map;

/**
 * The Windows half of {@code mmap} (CPython's {@code MS_WINDOWS} branches of {@code Modules/mmapmodule.c}): a file
 * mapping object ({@code CreateFileMappingW}) and one view of it ({@code MapViewOfFile}) through FFM. The file handle
 * is the descriptor's OS handle ({@link IoFd#osHandle}), duplicated when {@code trackfd} is true. Reached only from
 * {@link MmapModule#OS} on Windows.
 */
final class WindowsMmap implements MmapOs {
    private static final int PAGE_READONLY = 2, PAGE_READWRITE = 4, PAGE_WRITECOPY = 8;
    private static final int FILE_MAP_COPY = 1, FILE_MAP_WRITE = 2, FILE_MAP_READ = 4;
    private static final int DUPLICATE_SAME_ACCESS = 2, FILE_BEGIN = 0;
    private static final int ERROR_ALREADY_EXISTS = 183, ERROR_USER_MAPPED_FILE = 1224;

    private static final MethodHandle CREATE_MAPPING = WindowsNative.k32("CreateFileMappingW",
        FunctionDescriptor.of(ADDRESS, ADDRESS, ADDRESS, JAVA_INT, JAVA_INT, JAVA_INT, ADDRESS));
    private static final MethodHandle OPEN_MAPPING = WindowsNative.k32("OpenFileMappingW", FunctionDescriptor.of(ADDRESS, JAVA_INT, JAVA_INT, ADDRESS));
    private static final MethodHandle MAP_VIEW = WindowsNative.k32("MapViewOfFile",
        FunctionDescriptor.of(ADDRESS, ADDRESS, JAVA_INT, JAVA_INT, JAVA_INT, JAVA_LONG));
    private static final MethodHandle UNMAP_VIEW = WindowsNative.k32("UnmapViewOfFile", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle FLUSH_VIEW = WindowsNative.k32("FlushViewOfFile", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_LONG));
    private static final MethodHandle FILE_SIZE = WindowsNative.k32("GetFileSizeEx", FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS));
    private static final MethodHandle SET_POINTER = WindowsNative.k32("SetFilePointerEx", FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_LONG, ADDRESS, JAVA_INT));
    private static final MethodHandle SET_END = WindowsNative.k32("SetEndOfFile", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    /** Own handle: CPython's mmap ignores CloseHandle's result. */
    private static final MethodHandle CLOSE = WindowsNative.k32("CloseHandle", FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final MethodHandle SYSTEM_INFO = WindowsNative.k32("GetSystemInfo", FunctionDescriptor.ofVoid(ADDRESS));

    private static final String[] NAMES15 = {"fileno", "length", "tagname", "access", "offset", "trackfd"};
    private static final String[] NAMES = {"fileno", "length", "tagname", "access", "offset"};

    private static MemorySegment h(long handle) { return MemorySegment.ofAddress(handle); }

    /** GetSystemInfo's DWORD at {@code at}: dwPageSize (4) or dwAllocationGranularity (40) of the 48-byte SYSTEM_INFO. */
    private static long systemInfo(long at) {
        try (Arena a = Arena.ofConfined()) {
            MemorySegment info = a.allocate(48, 8);
            SYSTEM_INFO.invokeExact(a.allocate(WindowsNative.CALL_STATE), info);
            return info.get(JAVA_INT, at) & 0xffffffffL;
        } catch (Throwable t) { throw WindowsNative.rethrow(t); }
    }

    @Override public long pageSize() { return systemInfo(4); }

    @Override public long granularity() { return systemInfo(40); }

    @Override public void constants(PyModule m) {}

    @Override public boolean hasMadvise() { return false; }

    /** CHECK_VALID on Windows: the mapping handle. */
    @Override public boolean valid(MmapModule.Res r) { return r.map != 0; }

    private static void closeQuietly(long handle) {
        try (Arena a = Arena.ofConfined()) {
            int ignored = (int) CLOSE.invokeExact(a.allocate(WindowsNative.CALL_STATE), h(handle));
        } catch (Throwable t) { throw WindowsNative.rethrow(t); }
    }

    private static boolean unmap(MemorySegment st, MemorySegment view) throws Throwable {
        return (int) UNMAP_VIEW.invokeExact(st, view) != 0;
    }

    /** GetFileSizeEx; a failure raises the Windows error. */
    private static long fileSizeOf(long handle) {
        try (Arena a = Arena.ofConfined()) {
            MemorySegment st = a.allocate(WindowsNative.CALL_STATE), out = a.allocate(8, 8);
            if ((int) FILE_SIZE.invokeExact(st, h(handle), out) == 0) throw WindowsNative.winError(WindowsNative.lastError(st), null);
            return out.get(JAVA_LONG, 0);
        } catch (Throwable t) { throw WindowsNative.rethrow(t); }
    }

    @Override public MmapModule.State open(List<Object> a, Map<Object, Object> k) {
        boolean v15 = LangVersion.atLeast(3, 15);
        Object[] v = v15 ? MmapModule.parseNew(NAMES15, "inOiLp", 5, a, k) : MmapModule.parseNew(NAMES, "inOiL", 5, a, k);
        int fileno = (Integer) v[0];
        long mapSize = (Long) v[1];
        Object tagname = MmapModule.given(v[2]) ? v[2] : null;
        int access = MmapModule.given(v[3]) ? (Integer) v[3] : MmapModule.ACCESS_DEFAULT;
        long offset = MmapModule.given(v[4]) ? (Long) v[4] : 0;
        boolean trackfd = !v15 || !MmapModule.given(v[5]) || (Boolean) v[5];
        SysExtras.audit("mmap.__new__", (long) fileno, mapSize, (long) access, offset);
        int protect, desired;
        switch (access) {
            case MmapModule.ACCESS_READ -> { protect = PAGE_READONLY; desired = FILE_MAP_READ; }
            case MmapModule.ACCESS_DEFAULT, MmapModule.ACCESS_WRITE -> { protect = PAGE_READWRITE; desired = FILE_MAP_WRITE; }
            case MmapModule.ACCESS_COPY -> { protect = PAGE_WRITECOPY; desired = FILE_MAP_COPY; }
            default -> throw new PyException("ValueError", "mmap invalid access parameter.");
        }
        if (mapSize < 0) throw new PyException("OverflowError", "memory mapped length must be positive");
        if (offset < 0) throw new PyException("OverflowError", "memory mapped offset must be positive");
        long fh = WindowsNative.INVALID_HANDLE;
        if (fileno != -1 && fileno != 0) {
            fh = IoFd.osHandle(fileno);
            if (IoFd.get(fileno).ch != null) IoFd.seek(fileno, 0, 0);   // CPython's lseek(fileno, 0, SEEK_SET)
        }
        MmapModule.Res res = new MmapModule.Res(this);
        long size, viewSize;
        if (fh != WindowsNative.INVALID_HANDLE) {
            if (trackfd) {
                fh = WindowsHandles.duplicateHandle(WindowsHandles.currentProcess(), fh, WindowsHandles.currentProcess(), 0, false, DUPLICATE_SAME_ACCESS);
                res.file = fh;
            }
            try {
                if (mapSize == 0) {
                    size = fileSizeOf(fh);
                    if (size == 0) throw new PyException("ValueError", "cannot mmap an empty file");
                    if (offset >= size) throw new PyException("ValueError", "mmap offset is greater than file size");
                    viewSize = size - offset;
                } else {
                    viewSize = mapSize;
                    size = offset + mapSize;
                }
            } catch (PyException e) {
                release(res);
                throw e;
            }
        } else {
            viewSize = mapSize;
            size = offset + mapSize;
        }
        String tag = null;
        if (tagname != null) {
            if (!(NativeSubclass.unwrap(tagname) instanceof String s)) {
                release(res);
                throw new PyException("TypeError", "expected str or None for 'tagname', not " + PyRuntime.typeName(tagname));
            }
            if (s.indexOf('\0') >= 0) {
                release(res);
                throw new PyException("ValueError", "embedded null character");
            }
            tag = s;
        }
        int err;
        try (Arena ar = Arena.ofConfined()) {
            MemorySegment st = ar.allocate(WindowsNative.CALL_STATE);
            MemorySegment name = tag == null ? MemorySegment.NULL : WindowsNative.wide(ar, tag);
            MemorySegment map = (MemorySegment) CREATE_MAPPING.invokeExact(st, h(fh), MemorySegment.NULL, protect,
                (int) (size >>> 32), (int) size, name);
            if (map.address() != 0) {
                res.map = map.address();
                MemorySegment view = (MemorySegment) MAP_VIEW.invokeExact(st, map, desired, (int) (offset >>> 32), (int) offset, viewSize);
                if (view.address() != 0) {
                    res.seg = view.reinterpret(viewSize);
                    res.size = viewSize;
                    return new MmapModule.State(res, offset, access, trackfd, 0, tag);
                }
            }
            err = WindowsNative.lastError(st);
        } catch (Throwable t) { throw WindowsNative.rethrow(t); }
        release(res);
        throw WindowsNative.winError(err, null);
    }

    @Override public Object fileSize(MmapModule.State s) {
        if (s.res.file != WindowsNative.INVALID_HANDLE) return fileSizeOf(s.res.file);
        if (!LangVersion.atLeast(3, 15) || s.trackfd) return s.res.size;
        throw new PyException("ValueError", "can't get size with trackfd=False");
    }

    @Override public void flush(MmapModule.State s, long offset, long size, int flags) {
        try (Arena a = Arena.ofConfined()) {
            MemorySegment st = a.allocate(WindowsNative.CALL_STATE);
            if ((int) FLUSH_VIEW.invokeExact(st, s.res.seg.asSlice(offset, size), size) == 0) {
                throw WindowsNative.winError(WindowsNative.lastError(st), null);
            }
        } catch (Throwable t) { throw WindowsNative.rethrow(t); }
    }

    /** CPython's Windows resize, step for step: the mapping is closed and remade, the file resized through its handle. */
    @Override public void resize(MmapModule.State s, long newSize) {
        MmapModule.Res r = s.res;
        int error = 0, fileResizeError = 0;
        MemorySegment oldData = r.seg;
        long maxSize = s.offset + newSize;
        try (Arena a = Arena.ofConfined()) {
            MemorySegment st = a.allocate(WindowsNative.CALL_STATE);
            MemorySegment name = s.tagname == null ? MemorySegment.NULL : WindowsNative.wide(a, s.tagname);
            closeQuietly(r.map);
            r.map = 0;
            if (s.tagname != null) {
                MemorySegment still = (MemorySegment) OPEN_MAPPING.invokeExact(st, FILE_MAP_WRITE, 0, name);
                if (still.address() != 0) {
                    r.map = still.address();   // the mapping still exists: it cannot be resized
                    throw WindowsNative.winError(ERROR_USER_MAPPED_FILE, null);
                }
            }
            if (r.file != WindowsNative.INVALID_HANDLE) {
                if (!unmap(st, r.seg)) throw WindowsNative.winError(WindowsNative.lastError(st), null);
                r.seg = null;
                if ((int) SET_POINTER.invokeExact(st, h(r.file), maxSize, MemorySegment.NULL, FILE_BEGIN) == 0
                    || (int) SET_END.invokeExact(st, h(r.file)) == 0) {
                    fileResizeError = WindowsNative.lastError(st);   // resizing failed: remap the file as it was
                    maxSize = r.size;
                    newSize = r.size;
                }
            }
            MemorySegment map = (MemorySegment) CREATE_MAPPING.invokeExact(st, h(r.file), MemorySegment.NULL, PAGE_READWRITE,
                (int) (maxSize >>> 32), (int) maxSize, name);
            error = WindowsNative.lastError(st);
            if (error == ERROR_ALREADY_EXISTS) {
                if (map.address() != 0) closeQuietly(map.address());
            } else if (map.address() != 0) {
                r.map = map.address();
                MemorySegment view = (MemorySegment) MAP_VIEW.invokeExact(st, map, FILE_MAP_WRITE, (int) (s.offset >>> 32), (int) s.offset, newSize);
                if (view.address() != 0) {
                    MemorySegment data = view.reinterpret(newSize);
                    if (r.file == WindowsNative.INVALID_HANDLE) {
                        // the paging file: copy the old view, then drop it
                        MemorySegment.copy(oldData, 0, data, 0, Math.min(r.size, newSize));
                        if (!unmap(st, oldData)) error = WindowsNative.lastError(st);
                    }
                    r.seg = data;
                    r.size = newSize;
                } else {
                    error = WindowsNative.lastError(st);
                    closeQuietly(r.map);
                    r.map = 0;
                }
            }
        } catch (Throwable t) { throw WindowsNative.rethrow(t); }
        if (error != 0) throw WindowsNative.winError(error, null);
        if (fileResizeError != 0) throw WindowsNative.winError(fileResizeError, null);
    }

    @Override public void madvise(MmapModule.State s, int option, long start, long length) {
        throw new IllegalStateException("mmap.madvise is not defined on Windows");
    }

    @Override public void setName(MmapModule.State s, byte[] utf8) {
        throw new PyException("NotImplementedError", "Annotation of mmap is not supported on this platform");
    }

    @Override public void release(MmapModule.Res r) {
        if (r.seg != null) {
            MemorySegment seg = r.seg;
            r.seg = null;
            try (Arena a = Arena.ofConfined()) {
                unmap(a.allocate(WindowsNative.CALL_STATE), seg);
            } catch (Throwable t) { throw WindowsNative.rethrow(t); }
        }
        if (r.map != 0) {
            closeQuietly(r.map);
            r.map = 0;
        }
        if (r.file != WindowsNative.INVALID_HANDLE) {
            closeQuietly(r.file);
            r.file = WindowsNative.INVALID_HANDLE;
        }
    }
}
