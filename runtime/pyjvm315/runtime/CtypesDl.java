// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * Loading libraries for {@code _ctypes} (N6 ticket 6): {@code CDLL}, {@code dlopen}/{@code LoadLibrary},
 * {@code dlsym}, {@code dlclose}/{@code FreeLibrary}, {@code get_libc}, through the OS classes behind
 * {@code ImportSupport.WINDOWS}. Ticket 4 leaves this a shell: {@link #install} registers nothing yet.
 */
final class CtypesDl {
    private CtypesDl() {}

    static void install(PyModule m) {
        // ticket 6 registers the library names here
    }
}
