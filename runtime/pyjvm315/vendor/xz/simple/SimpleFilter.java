// SPDX-License-Identifier: 0BSD
// SPDX-FileCopyrightText: The XZ for Java authors and contributors
// SPDX-FileContributor: Lasse Collin <lasse.collin@tukaani.org>
// Changed for pyJVM from XZ for Java 1.13 by tools/vendor_java.py: its package is renamed (see VERSION) and the patches in PATCHES, if any, are applied.

package pyjvm315.vendor.xz.simple;

import pyjvm315.vendor.xz.UnsupportedOptionsException;

public interface SimpleFilter {
    static void validateStartOffset(int startOffset, int alignment)
            throws UnsupportedOptionsException {
        if ((startOffset & (alignment - 1)) != 0)
            throw new UnsupportedOptionsException(
                    "BCJ filter start offset (" + startOffset +
                    ") must be a multiple of " + alignment);
    }

    int code(byte[] buf, int off, int len);
}
