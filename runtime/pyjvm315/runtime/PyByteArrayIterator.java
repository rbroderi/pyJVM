// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.NoSuchElementException;

/**
 * {@code bytearray_iterator}: index based, like CPython's, so bytes appended during iteration are seen and removals end
 * the loop early; once exhausted it stays exhausted. The claims, the end state and the one-step {@code step()} of
 * compiled loops come from {@link PyLazyIterator} (Q1b T2), under the bytearray's monitor, the one its methods take.
 */
final class PyByteArrayIterator extends PyLazyIterator {
    private final PyByteArray src;
    private int at;

    // the bytearray's monitor is also the iterator's: bytearray.extend(iter(itself)) holds it while it pulls
    PyByteArrayIterator(PyByteArray src) { super(src); this.src = src; }

    @Override String pyTypeName() { return "bytearray_iterator"; }

    @Override boolean hasLengthHint() { return true; }
    @Override Object lengthHint() {   // CPython's bytearrayiter_length_hint: the size less the index, never negative
        if (SyncSupport.MT) synchronized (src) { return lengthHint0(); }
        return lengthHint0();
    }
    private Object lengthHint0() { return finished() ? 0L : (long) Math.max(0, src.data.size() - at); }

    @Override Object compute() {
        if (SyncSupport.MT) synchronized (src) { return compute0(); }   // the monitor PyByteArray's own methods take
        return compute0();
    }

    private Object compute0() {
        if (at >= src.data.size()) throw new NoSuchElementException();
        return (long) (src.data.get(at++) & 0xff);
    }
}
