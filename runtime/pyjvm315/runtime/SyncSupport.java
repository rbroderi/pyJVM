// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * Free-threaded model: there is no GIL. Every shared mutable structure protects itself with its own monitor
 * ({@code synchronized (this)} on the Java object), but only once a second thread exists. Until the first
 * {@code _thread.start_*} call {@link #MT} is false and every container takes its lock-free single-thread path, so
 * single-threaded programs pay one volatile read (a plain load on x86/ARMv8) per operation and nothing else.
 *
 * The flag only ever goes false -> true, before the new thread starts (Thread.start happens-before the thread's
 * first action), so no operation of the starting thread is in flight on a structure the new thread can reach
 * except through that start.
 *
 * <p>Three places set it, each on a thread that is already running Python code:
 * <ul>
 * <li>{@code _thread.start_new_thread} / {@code start_joinable_thread}, before {@code Thread.start}.</li>
 * <li>{@code CtypesCallback.make}, when the first ctypes callback object is created: from then on C may call Python
 * code on a thread it made itself, at any time (Q1c C1). The flag is set before the closure (and so any code address
 * C could call) exists, so the guarantee above holds. A program that only ever calls its callbacks synchronously
 * ({@code qsort}) pays the multi-threaded cost from then on too; {@code import ctypes}, loading a library and calling C
 * functions do not set it.</li>
 * <li>{@code AtexitModule.orderedShutdown}, as the shutdown-hook thread starts running Python callbacks. This is the
 * weaker guarantee: a main thread that is still running may be inside one container operation it entered unlocked.
 * Setting it at the first {@code atexit.register} instead would put most programs into multi-threaded mode.</li>
 * </ul>
 * The flag is never cleared. No container can go from locked back to unlocked while an operation is in flight, and the
 * runtime cannot know that a C thread holding a callback's address will not call again.
 */
final class SyncSupport {
    private SyncSupport() {}

    /** True once a second thread can run Python code (a started thread, a ctypes callback, the atexit hook). */
    static volatile boolean MT;

    /** Sets {@link #MT}; it only ever goes false -> true. */
    static void enterMultiThreaded() { MT = true; }

    /** Per-thread cleanup when a Python thread finishes. */
    static void threadExit() {
        PyRuntime.threadFinished();
        Tracing.threadFinished();
    }
}
