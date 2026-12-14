// SPDX-License-Identifier: 0BSD
// SPDX-FileCopyrightText: The XZ for Java authors and contributors
// SPDX-FileContributor: Lasse Collin <lasse.collin@tukaani.org>
// Changed for pyJVM from XZ for Java 1.13 by tools/vendor_java.py: its package is renamed (see VERSION) and the patches in PATCHES, if any, are applied.

package pyjvm315.vendor.xz;

import java.io.InputStream;
import pyjvm315.vendor.xz.simple.SPARC;

/**
 * BCJ filter for SPARC.
 */
public final class SPARCOptions extends BCJOptions {
    public SPARCOptions() {
        super(SPARC.ALIGNMENT);
    }

    @Override
    public FinishableOutputStream getOutputStream(FinishableOutputStream out,
                                                  ArrayCache arrayCache) {
        return new SimpleOutputStream(out, new SPARC(true, startOffset));
    }

    @Override
    public InputStream getInputStream(InputStream in, ArrayCache arrayCache) {
        return new SimpleInputStream(in, new SPARC(false, startOffset));
    }

    @Override
    FilterEncoder getFilterEncoder() {
        return new BCJEncoder(this, BCJCoder.SPARC_FILTER_ID);
    }
}
