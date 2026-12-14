// SPDX-License-Identifier: 0BSD
// SPDX-FileCopyrightText: The XZ for Java authors and contributors
// SPDX-FileContributor: Lasse Collin <lasse.collin@tukaani.org>
// Changed for pyJVM from XZ for Java 1.13 by tools/vendor_java.py: its package is renamed (see VERSION) and the patches in PATCHES, if any, are applied.

package pyjvm315.vendor.xz.lz;

// See the version in the src9 directory for documentation.
final class MatchLength {
    static int getExtraSize() {
        return 0;
    }

    static int getLen(byte[] buf, int off, int delta, int len, int lenLimit) {
        assert off >= 0;
        assert delta > 0;
        assert len >= 0;
        assert lenLimit >= len;

        lenLimit += off;
        int i = off + len;

        while (i < lenLimit && buf[i] == buf[i - delta])
            ++i;

        return i - off;
    }
}
