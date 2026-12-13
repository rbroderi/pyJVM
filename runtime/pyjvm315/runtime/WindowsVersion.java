// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_CHAR;
import static java.lang.foreign.ValueLayout.JAVA_INT;
import static java.lang.foreign.ValueLayout.JAVA_SHORT;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.Linker;
import java.lang.foreign.MemorySegment;
import java.lang.foreign.SymbolLookup;
import java.lang.invoke.MethodHandle;
import java.nio.charset.StandardCharsets;

/**
 * The values of {@code sys.getwindowsversion()} (Windows only; {@code SysExtras} names this class only inside a lambda
 * body behind {@code ImportSupport.WINDOWS}). CPython's {@code sys_getwindowsversion_impl} (Python/sysmodule.c) reads
 * {@code GetVersionExW}; this reads {@code RtlGetVersion}, which the application manifest does not affect, so
 * {@code java.exe} reports the real version. {@code platform_version} is the product version of kernel32.dll's version
 * resource, as {@code _sys_getwindowsversion_from_kernel32} reads it; when any of those calls fails it is
 * {@code (major, minor, build)}, as in CPython.
 *
 * <p>Uses only {@code java.lang.foreign}, so the pure parts ({@link #decode}, {@link #platformVersion}) are unit-tested
 * by compiling this file alone (tests/test_windows_version.py).
 */
final class WindowsVersion {
    private WindowsVersion() {}

    /*
     * OSVERSIONINFOEXW (winnt.h): DWORD dwOSVersionInfoSize, dwMajorVersion, dwMinorVersion, dwBuildNumber, dwPlatformId;
     * WCHAR szCSDVersion[128]; WORD wServicePackMajor, wServicePackMinor, wSuiteMask; BYTE wProductType, wReserved.
     * Natural alignment, no padding: 5 * 4 + 128 * 2 + 3 * 2 + 2 * 1 = 284 bytes.
     */
    static final int OSVERSIONINFOEXW_SIZE = 284;
    static final int OFF_MAJOR = 4, OFF_MINOR = 8, OFF_BUILD = 12, OFF_PLATFORM = 16, OFF_CSD = 20, CSD_CHARS = 128;
    static final int OFF_SP_MAJOR = 276, OFF_SP_MINOR = 278, OFF_SUITE_MASK = 280, OFF_PRODUCT_TYPE = 282;

    /*
     * VS_FIXEDFILEINFO (verrsrc.h): DWORD dwSignature, dwStrucVersion, dwFileVersionMS, dwFileVersionLS,
     * dwProductVersionMS, dwProductVersionLS, dwFileFlagsMask, dwFileFlags, dwFileOS, dwFileType, dwFileSubtype,
     * dwFileDateMS, dwFileDateLS: 13 * 4 = 52 bytes.
     */
    static final int VS_FIXEDFILEINFO_SIZE = 52;
    static final int OFF_PRODUCT_MS = 16, OFF_PRODUCT_LS = 20;
    private static final int MAX_PATH = 260;

    /** {@code status}: RtlGetVersion's NTSTATUS; {@code values} the ten fields when it is 0, else null. */
    record Result(int status, Object[] values) {}

    /** The nine fields read from an OSVERSIONINFOEXW, in the structseq's order; integers as Long. */
    static Object[] decode(MemorySegment ver) {
        int csdLen = 0;
        while (csdLen < CSD_CHARS && ver.get(JAVA_CHAR, OFF_CSD + 2L * csdLen) != 0) csdLen++;
        byte[] csd = new byte[2 * csdLen];
        MemorySegment.copy(ver, JAVA_BYTE, OFF_CSD, csd, 0, csd.length);
        return new Object[]{
            Integer.toUnsignedLong(ver.get(JAVA_INT, OFF_MAJOR)),
            Integer.toUnsignedLong(ver.get(JAVA_INT, OFF_MINOR)),
            Integer.toUnsignedLong(ver.get(JAVA_INT, OFF_BUILD)),
            Integer.toUnsignedLong(ver.get(JAVA_INT, OFF_PLATFORM)),
            new String(csd, StandardCharsets.UTF_16LE),
            (long) Short.toUnsignedInt(ver.get(JAVA_SHORT, OFF_SP_MAJOR)),
            (long) Short.toUnsignedInt(ver.get(JAVA_SHORT, OFF_SP_MINOR)),
            (long) Short.toUnsignedInt(ver.get(JAVA_SHORT, OFF_SUITE_MASK)),
            (long) Byte.toUnsignedInt(ver.get(JAVA_BYTE, OFF_PRODUCT_TYPE)),
        };
    }

    /**
     * {@code platform_version}: (HIWORD, LOWORD) of dwProductVersionMS and HIWORD of dwProductVersionLS of
     * {@code ffi}, a VS_FIXEDFILEINFO; {@code ffi} is null when a call reading it failed, and then the value is
     * {@code (major, minor, build)}.
     */
    static long[] platformVersion(MemorySegment ffi, long major, long minor, long build) {
        if (ffi == null) return new long[]{major, minor, build};
        int ms = ffi.get(JAVA_INT, OFF_PRODUCT_MS), ls = ffi.get(JAVA_INT, OFF_PRODUCT_LS);
        return new long[]{ms >>> 16, ms & 0xFFFF, ls >>> 16};
    }

    // ---- the calls ---------------------------------------------------------------------------------

    private static final Linker LINKER = Linker.nativeLinker();
    private static final MethodHandle RTL_GET_VERSION = LINKER.downcallHandle(
        SymbolLookup.libraryLookup("ntdll", Arena.global()).findOrThrow("RtlGetVersion"), FunctionDescriptor.of(JAVA_INT, ADDRESS));
    private static final SymbolLookup KERNEL32 = SymbolLookup.libraryLookup("kernel32", Arena.global());
    private static final MethodHandle GET_MODULE_HANDLE = LINKER.downcallHandle(
        KERNEL32.findOrThrow("GetModuleHandleW"), FunctionDescriptor.of(ADDRESS, ADDRESS));
    private static final MethodHandle GET_MODULE_FILE_NAME = LINKER.downcallHandle(
        KERNEL32.findOrThrow("GetModuleFileNameW"), FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, JAVA_INT));
    private static final SymbolLookup VERSION = SymbolLookup.libraryLookup("version", Arena.global());
    private static final MethodHandle VERSION_INFO_SIZE = LINKER.downcallHandle(
        VERSION.findOrThrow("GetFileVersionInfoSizeW"), FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS));
    private static final MethodHandle VERSION_INFO = LINKER.downcallHandle(
        VERSION.findOrThrow("GetFileVersionInfoW"), FunctionDescriptor.of(JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS));
    private static final MethodHandle VER_QUERY_VALUE = LINKER.downcallHandle(
        VERSION.findOrThrow("VerQueryValueW"), FunctionDescriptor.of(JAVA_INT, ADDRESS, ADDRESS, ADDRESS, ADDRESS));

    private static MemorySegment wide(Arena a, String s) { return a.allocateFrom(s, StandardCharsets.UTF_16LE); }

    /** RtlGetVersion and kernel32.dll's product version: the ten values, platform_version as a long[3]. */
    static Result query() {
        try (Arena a = Arena.ofConfined()) {
            MemorySegment ver = a.allocate(OSVERSIONINFOEXW_SIZE, 4);
            ver.set(JAVA_INT, 0, OSVERSIONINFOEXW_SIZE);           // dwOSVersionInfoSize first: it selects the EX layout
            int status = (int) RTL_GET_VERSION.invokeExact(ver);
            if (status != 0) return new Result(status, null);
            Object[] nine = decode(ver);
            Object[] ten = new Object[10];
            System.arraycopy(nine, 0, ten, 0, 9);
            ten[9] = platformVersion(kernel32ProductVersion(a), (Long) nine[0], (Long) nine[1], (Long) nine[2]);
            return new Result(0, ten);
        } catch (Throwable t) {
            if (t instanceof RuntimeException r) throw r;
            if (t instanceof Error e) throw e;
            throw new IllegalStateException(t);
        }
    }

    /** kernel32.dll's VS_FIXEDFILEINFO (allocated in {@code a}), or null when one of the calls reading it failed. */
    private static MemorySegment kernel32ProductVersion(Arena a) throws Throwable {
        MemorySegment module = (MemorySegment) GET_MODULE_HANDLE.invokeExact(wide(a, "kernel32.dll"));
        if (module.address() == 0) return null;
        MemorySegment path = a.allocate(2L * MAX_PATH, 2);
        if ((int) GET_MODULE_FILE_NAME.invokeExact(module, path, MAX_PATH) == 0) return null;
        int size = (int) VERSION_INFO_SIZE.invokeExact(path, MemorySegment.NULL);
        if (size == 0) return null;
        MemorySegment block = a.allocate(Integer.toUnsignedLong(size), 8);
        if ((int) VERSION_INFO.invokeExact(path, 0, size, block) == 0) return null;
        MemorySegment out = a.allocate(ADDRESS), outLen = a.allocate(JAVA_INT);
        if ((int) VER_QUERY_VALUE.invokeExact(block, wide(a, "\\"), out, outLen) == 0) return null;
        MemorySegment ffi = out.get(ADDRESS, 0);
        if (ffi.address() == 0 || Integer.toUnsignedLong(outLen.get(JAVA_INT, 0)) < VS_FIXEDFILEINFO_SIZE) return null;
        return ffi.reinterpret(VS_FIXEDFILEINFO_SIZE);
    }
}
