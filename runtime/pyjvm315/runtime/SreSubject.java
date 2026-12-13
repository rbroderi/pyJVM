// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.Arrays;

/**
 * A str or bytes-like object prepared for the sre engine: its characters as an {@code int[]} of code points (bytes
 * as 0..255), so positions are Python indexes even for strings with characters outside the BMP. Conversions of long
 * immutable subjects are cached by identity so that repeated {@code pattern.match(text, pos)} calls stay linear.
 */
final class SreSubject {
    final Object orig;
    final boolean isBytes;
    final int[] cp;
    final String str;        // the text for str subjects
    final byte[] raw;        // the data for bytes subjects (never mutated after construction)
    final boolean bmp;       // every code point is one UTF-16 unit, so substring offsets equal code point offsets
    private boolean exporter; // Q2 G2-8: orig exports its buffer through __buffer__ (mmap.mmap): slice() reads it again

    private SreSubject(Object orig, boolean isBytes, int[] cp, String str, byte[] raw, boolean bmp) {
        this.orig = orig; this.isBytes = isBytes; this.cp = cp; this.str = str; this.raw = raw; this.bmp = bmp;
    }

    private static volatile SreSubject lastStr, lastBytes;
    private static final int CACHE_MIN = 64;

    int length() { return cp.length; }

    /** Whether slices read the exporter again ({@link #slice}) instead of {@link #raw}. */
    boolean exporter() { return exporter; }

    static SreSubject of(Object o) {
        Object v = o;
        if (v instanceof PyInstance pi && pi.payload != null) v = pi.payload;
        if (v instanceof String s) {
            SreSubject c = lastStr;
            if (c != null && c.str == s) return c;
            SreSubject r = fromString(o, s);
            if (s.length() >= CACHE_MIN) lastStr = r;
            return r;
        }
        if (v instanceof PyBytes b) {
            SreSubject c = lastBytes;
            if (c != null && c.raw == b.data) return c;
            SreSubject r = fromBytes(o, b.data);
            if (b.data.length >= CACHE_MIN) lastBytes = r;
            return r;
        }
        if (v instanceof PyByteSequence bs && !(bs instanceof PyMemoryView mv && !mv.contiguous())) return fromBytes(o, bs.toByteArray());   // Q1b T9: re asks for a simple buffer; a strided view is no subject
        // Q2 G2-8: any other buffer exporter (mmap.mmap, a class with __buffer__), as _sre's getstring takes a PyBUF_SIMPLE
        // buffer; the engine matches a copy, and slice() reads the exporter again, as getslice does
        if (BufferProtocol.exports(o)) {
            PyMemoryView view = exported(o);
            try {
                SreSubject r = fromBytes(o, view.toByteArray());
                r.exporter = true;
                return r;
            } finally {
                BufferProtocol.release(o, view);
            }
        }
        throw notSubject(o);
    }

    private static PyException notSubject(Object o) {
        String name = o instanceof PyInstance pi ? pi.cls.tpName() : PyRuntime.typeName(o);
        return new PyException("TypeError", "expected string or bytes-like object, got '" + name + "'");
    }

    /**
     * getstring's PyObject_GetBuffer(PyBUF_SIMPLE) on an exporting instance; a failed export (a closed mmap) becomes
     * CPython's TypeError, as getstring replaces the error.
     */
    private static PyMemoryView exported(Object o) {
        PyMemoryView view;
        try {
            view = BufferProtocol.acquire(o, BufferProtocol.SIMPLE);
        } catch (PyException e) {
            throw notSubject(o);
        }
        if (view == null) throw notSubject(o);
        if (!view.contiguous()) {   // PyBUF_SIMPLE refused: getstring's TypeError too
            BufferProtocol.release(o, view);
            throw notSubject(o);
        }
        return view;
    }

    private static SreSubject fromString(Object orig, String s) {
        int n = s.length();
        int[] a = new int[n];
        boolean surrogates = false;
        for (int i = 0; i < n; i++) {
            char c = s.charAt(i);
            a[i] = c;
            if (c >= 0xd800 && c <= 0xdfff) surrogates = true;
        }
        if (!surrogates) return new SreSubject(orig, false, a, s, null, true);
        return new SreSubject(orig, false, s.codePoints().toArray(), s, null, false);
    }

    private static SreSubject fromBytes(Object orig, byte[] b) {
        int[] a = new int[b.length];
        for (int i = 0; i < a.length; i++) a[i] = b[i] & 0xff;
        return new SreSubject(orig, true, a, null, b, true);
    }

    /** getslice(): the text between two positions as a new str or bytes object. */
    Object slice(int from, int to) {
        if (isBytes) {
            if (from == 0 && to == raw.length && orig instanceof PyBytes) return orig;
            if (orig instanceof PyByteArray ba) {   // a match keeps the live buffer (bpo-29444): slice what it holds now
                int n = ba.data.size(), a = Math.min(from, n), b = Math.max(a, Math.min(to, n));
                byte[] out = new byte[b - a];
                for (int k = 0; k < out.length; k++) out[k] = ba.data.get(a + k);
                return new PyBytes(out);
            }
            if (exporter) {   // Q2 G2-8: getslice gets the buffer again
                PyMemoryView view = exported(orig);
                try {
                    int n = view.byteSize(), a = Math.min(from, n), b = Math.max(a, Math.min(to, n));
                    byte[] out = new byte[b - a];
                    for (int k = 0; k < out.length; k++) out[k] = (byte) view.unsignedAt(a + k);
                    return new PyBytes(out);
                } finally {
                    BufferProtocol.release(orig, view);
                }
            }
            return new PyBytes(Arrays.copyOfRange(raw, from, to));
        }
        if (bmp) return str.substring(from, to);
        return new String(cp, from, to - from);
    }

    Object empty() { return isBytes ? new PyBytes(new byte[0]) : ""; }
}
