// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * Every FFM handle of the socket calls and one raw wrapper per call (n3_plan 1.2, 3.1), the per-thread scratch and the
 * wait primitive {@code waitFd} (1.5). No Python objects. POSIX only; never loaded on Windows. Filled in by tickets 3
 * (creation, {@code waitFd}), 4, 5, 6, 7, 8 and 9 as each needs its calls; this skeleton has no handles yet.
 */
final class PosixSockets {
    private PosixSockets() {}
}
