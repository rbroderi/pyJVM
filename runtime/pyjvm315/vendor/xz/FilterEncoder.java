// SPDX-License-Identifier: 0BSD
// SPDX-FileCopyrightText: The XZ for Java authors and contributors
// SPDX-FileContributor: Lasse Collin <lasse.collin@tukaani.org>
// Changed for pyJVM from XZ for Java 1.13 by tools/vendor_java.py: its package is renamed (see VERSION) and the patches in PATCHES, if any, are applied.

package pyjvm315.vendor.xz;

interface FilterEncoder extends FilterCoder {
    long getFilterID();
    byte[] getFilterProps();
    boolean supportsFlushing();
    FinishableOutputStream getOutputStream(FinishableOutputStream out,
                                           ArrayCache arrayCache);
}
