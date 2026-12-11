// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.List;
import java.util.NoSuchElementException;

/**
 * {@code tuple_iterator}, {@code str_ascii_iterator} and {@code str_iterator} (Q1b T4): index based over the immutable
 * list a tuple holds or the list of one-code-point strings {@code PyRuntime.iterable} makes of a str. Without
 * {@code MT} each entry point is an index test and a fetch; under {@code MT} they are {@link PyLazyIterator}'s steps
 * (the iterator's own monitor and per-thread claims), so threads sharing one iterator each get distinct elements.
 */
final class PySeqIterator extends PyLazyIterator {
    private final String name;
    private final List<?> items;
    private int at;

    PySeqIterator(String name, List<?> items) { this.name = name; this.items = items; }

    /** The iterator of a str: its code points as one-character strings, named as CPython names it. */
    static PySeqIterator ofStr(String s) {
        boolean ascii = true;
        for (int i = 0, n = s.length(); i < n; i++) if (s.charAt(i) >= 128) { ascii = false; break; }
        return new PySeqIterator(ascii ? "str_ascii_iterator" : "str_iterator", PyRuntime.strChars(s));
    }

    @Override String pyTypeName() { return name; }
    @Override boolean hasLengthHint() { return true; }
    @Override Object lengthHint() { return (long) Math.max(0, items.size() - at); }

    @Override Object compute() {
        if (at >= items.size()) throw new NoSuchElementException();
        return items.get(at++);
    }
    @Override public boolean hasNext() {
        if (SyncSupport.MT) return super.hasNext();
        return at < items.size();
    }
    @Override public Object next() {
        if (SyncSupport.MT) return super.next();
        return compute();
    }
    @Override Object step() {
        if (SyncSupport.MT) return stepShared();   // out of line: PyRuntime.iterStep inlines this body
        return at < items.size() ? items.get(at++) : PyRuntime.ITER_END;
    }
    /** MT: the base class's monitor (this); with no claim pending the index fetch is direct (no virtual compute()). */
    private Object stepShared() {
        synchronized (this) {
            if (owner != null || moreClaims != null) return super.step();
            return at < items.size() ? items.get(at++) : PyRuntime.ITER_END;
        }
    }
}
