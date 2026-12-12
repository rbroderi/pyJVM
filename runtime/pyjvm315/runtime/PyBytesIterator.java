// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.NoSuchElementException;

/**
 * {@code bytes_iterator} (Q1b T4): index based over the immutable {@code byte[]} of a bytes object. Without {@code MT}
 * each entry point is an index test and a fetch; under {@code MT} they are {@link PyLazyIterator}'s steps (the
 * iterator's own monitor and per-thread claims).
 */
final class PyBytesIterator extends PyLazyIterator {
    private final byte[] data;
    private int at;

    PyBytesIterator(byte[] data) { this.data = data; }

    @Override String pyTypeName() { return "bytes_iterator"; }
    @Override boolean hasLengthHint() { return true; }
    @Override Object lengthHint() { return (long) Math.max(0, data.length - at); }

    @Override Object compute() {
        if (at >= data.length) throw new NoSuchElementException();
        return (long) (data[at++] & 0xff);
    }
    @Override public boolean hasNext() {
        if (SyncSupport.MT) return super.hasNext();
        return at < data.length;
    }
    @Override public Object next() {
        if (SyncSupport.MT) return super.next();
        return compute();
    }
    @Override Object step() {
        if (SyncSupport.MT) return super.step();
        return at < data.length ? (Object) (long) (data[at++] & 0xff) : PyRuntime.ITER_END;
    }
}
