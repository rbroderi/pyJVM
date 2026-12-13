// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.List;
import java.util.Map;

/**
 * The operating-system half of {@code mmap} ({@link MmapModule}): {@link PosixMmap} or {@link WindowsMmap}, chosen once
 * by {@link MmapModule#OS}. Every method but {@link #open}, {@link #constants}, {@link #pageSize} and
 * {@link #granularity} runs with the lock of the map's {@link MmapModule.Res} held, after {@link MmapModule}'s own
 * checks (closed map, bounds, access mode); none runs Python code except where a raised OSError is built.
 */
interface MmapOs {
    /** {@code mmap.PAGESIZE}, read from the OS. */
    long pageSize();

    /** {@code mmap.ALLOCATIONGRANULARITY}, read from the OS. */
    long granularity();

    /** The OS's own module names ({@code MAP_*}, {@code PROT_*}, {@code MADV_*}, {@code MS_*}). */
    void constants(PyModule m);

    /** Whether {@code mmap.mmap} has {@code madvise}. */
    boolean hasMadvise();

    /** {@code mmap.mmap(...)} after the class check: the OS's signature, its checks, and the new mapping. */
    MmapModule.State open(List<Object> a, Map<Object, Object> k);

    /** CPython's {@code CHECK_VALID} beyond a mapped view (Windows: the mapping handle). */
    boolean valid(MmapModule.Res r);

    /** {@code size()} after CHECK_VALID: the size of the file, or of the map where the lane says so. */
    Object fileSize(MmapModule.State s);

    /** {@code flush(offset, size, flags)} of a writable map, the range already checked; {@code flags} 0 is the default. */
    void flush(MmapModule.State s, long offset, long size, int flags);

    /** {@code resize(newsize)} after {@code is_resizeable} and the range check. */
    void resize(MmapModule.State s, long newSize);

    /** {@code madvise(option, start, length)}, the range already checked and clamped (POSIX only). */
    void madvise(MmapModule.State s, int option, long start, long length);

    /** {@code set_name(name)} of 3.15 after the argument conversion; {@code utf8} is the encoded name. */
    void setName(MmapModule.State s, byte[] utf8);

    /** {@code close} and the Cleaner: unmaps and closes whatever {@code r} still holds, each exactly once; errors are ignored as in CPython. */
    void release(MmapModule.Res r);
}
