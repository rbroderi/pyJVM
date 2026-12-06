// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

/**
 * {@code _pyjvm_rawffi.Structure} and its instances, {@code alt._StructDescr} and {@code alt.Field} (N6 ticket 5).
 * Ticket 4 leaves this a shell: {@link #install} registers nothing yet.
 */
final class CtypesRawStruct {
    private CtypesRawStruct() {}

    static void install(PyModule m) {
        // ticket 5 registers Structure, StructureInstance and the alt names here
    }
}
