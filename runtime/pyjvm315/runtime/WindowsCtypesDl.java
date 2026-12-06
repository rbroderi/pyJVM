// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static java.lang.foreign.ValueLayout.ADDRESS;
import static java.lang.foreign.ValueLayout.JAVA_BYTE;
import static java.lang.foreign.ValueLayout.JAVA_INT;

import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.MemorySegment;
import java.lang.invoke.MethodHandle;
import java.nio.charset.StandardCharsets;

/**
 * The Windows half of {@link CtypesDl} (N6 ticket 6): {@code LoadLibraryExW}, {@code GetProcAddress},
 * {@code FreeLibrary}, {@code FormatMessageW} (through {@link WindowsNative}). Only touched on Windows, by
 * {@code CtypesDl} behind {@code ImportSupport.WINDOWS}. Every call captures {@code GetLastError} in its own call-state
 * segment ({@code WindowsNative.k32}), so the error reported is the one of that call; nothing here reads or writes the
 * last-error copy that ctypes' {@code use_last_error} flag swaps (plan 1.10 C2).
 */
final class WindowsCtypesDl {
    private WindowsCtypesDl() {}

    static final int ERROR_MOD_NOT_FOUND = 126;

    // HMODULE LoadLibraryExW(LPCWSTR name, HANDLE file, DWORD flags); FARPROC GetProcAddress(HMODULE, LPCSTR);
    // BOOL FreeLibrary(HMODULE)
    private static final MethodHandle LOAD = WindowsNative.k32("LoadLibraryExW", FunctionDescriptor.of(ADDRESS, ADDRESS, ADDRESS, JAVA_INT));
    private static final MethodHandle PROC = WindowsNative.k32("GetProcAddress", FunctionDescriptor.of(ADDRESS, ADDRESS, ADDRESS));
    private static final MethodHandle FREE = WindowsNative.k32("FreeLibrary", FunctionDescriptor.of(JAVA_INT, ADDRESS));

    // DWORD FormatMessageW(DWORD flags, LPCVOID source, DWORD id, DWORD language, LPWSTR buffer, DWORD size, va_list *args)
    private static final MethodHandle FORMAT = WindowsNative.LINKER.downcallHandle(WindowsNative.KERNEL32.findOrThrow("FormatMessageW"),
        FunctionDescriptor.of(JAVA_INT, JAVA_INT, ADDRESS, JAVA_INT, JAVA_INT, ADDRESS, JAVA_INT, ADDRESS));

    /**
     * {@code _ctypes.FormatError(code)}: FormatMessageW with FROM_SYSTEM | IGNORE_INSERTS and
     * MAKELANGID(LANG_NEUTRAL, SUBLANG_DEFAULT), trailing white space removed (not the dot: "Access is denied.");
     * {@code <no description>} when the system has no text.
     */
    static String formatError(int code) {
        try (Arena a = Arena.ofConfined()) {
            MemorySegment buf = a.allocate(4096 * 2L, 2);
            int n = (int) FORMAT.invokeExact(0x1000 | 0x200, MemorySegment.NULL, code, 0x400, buf, 4096, MemorySegment.NULL);
            if (n <= 0) return "<no description>";
            String s = WindowsNative.wideString(buf, n);
            int end = s.length();
            while (end > 0 && Character.isWhitespace(s.charAt(end - 1))) end--;
            return s.substring(0, end);
        } catch (Throwable t) { throw WindowsNative.rethrow(t); }
    }

    /**
     * {@code LoadLibraryExW(name, NULL, flags)} with the name as UTF-16 and a terminating NUL (CPython's load_library).
     * A missing module is {@code FileNotFoundError} with CPython's text (no errno); any other failure is
     * {@code OSError} through {@code winError}.
     */
    static long loadLibrary(String name, int flags) {
        if (name.indexOf('\0') >= 0) throw new PyException("ValueError", "embedded null character");
        try (Arena a = Arena.ofConfined()) {
            MemorySegment state = a.allocate(WindowsNative.CALL_STATE);
            MemorySegment h = (MemorySegment) LOAD.invokeExact(state, WindowsNative.wide(a, name), MemorySegment.NULL, flags);
            if (h.address() != 0) return h.address();
            int err = WindowsNative.lastError(state);
            if (err == ERROR_MOD_NOT_FOUND) {
                String shown = name.length() > 500 ? name.substring(0, 500) : name;
                throw new PyException("FileNotFoundError", "Could not find module '" + shown
                    + "' (or one of its dependencies). Try using the full path with constructor syntax.");
            }
            throw WindowsNative.winError(err, null);
        } catch (Throwable t) { throw WindowsNative.rethrow(t); }
    }

    /** {@code FreeLibrary(handle)}; OSError through winError when it fails. */
    static void freeLibrary(long handle) {
        try (Arena a = Arena.ofConfined()) {
            MemorySegment state = a.allocate(WindowsNative.CALL_STATE);
            int ok = (int) FREE.invokeExact(state, MemorySegment.ofAddress(handle));
            if (ok == 0) throw WindowsNative.winError(WindowsNative.lastError(state), null);
        } catch (Throwable t) { throw WindowsNative.rethrow(t); }
    }

    /**
     * {@code GetProcAddress(handle, name)} by name (ANSI bytes) or, when {@code name} is a Long, by ordinal (the low word
     * of the pointer, as MAKEINTRESOURCE). 0 when the symbol is missing; {@code err[0]} then holds the Win32 error code
     * as text.
     */
    static long getProcAddress(long handle, Object name, String[] err) {
        try (Arena a = Arena.ofConfined()) {
            MemorySegment state = a.allocate(WindowsNative.CALL_STATE);
            MemorySegment what;
            if (name instanceof Long ordinal) {
                // the caller has masked the ordinal to the low word; 0 is no ordinal (ERROR_PROC_NOT_FOUND)
                if (ordinal <= 0 || ordinal > 0xFFFF) { err[0] = "127"; return 0; }
                what = MemorySegment.ofAddress(ordinal);
            } else {
                byte[] b = ((String) name).getBytes(StandardCharsets.UTF_8);
                what = a.allocate(b.length + 1L);              // zero-filled: the last byte is the NUL
                MemorySegment.copy(b, 0, what, JAVA_BYTE, 0, b.length);
            }
            MemorySegment p = (MemorySegment) PROC.invokeExact(state, MemorySegment.ofAddress(handle), what);
            if (p.address() != 0) return p.address();
            err[0] = Integer.toString(WindowsNative.lastError(state));
            return 0;
        } catch (Throwable t) { throw WindowsNative.rethrow(t); }
    }
}
