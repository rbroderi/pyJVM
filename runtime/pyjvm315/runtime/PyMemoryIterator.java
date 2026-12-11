// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.NoSuchElementException;

/**
 * {@code memory_iterator} (Q1b T4): Python's {@code iter(view)} and {@code for x in view}. It reads the items by the
 * view's format (a plain view: the bytes; an array's view or a cast: the values; a narrow ctypes view: the first byte
 * of each item) and, as CPython's {@code memoryiter_next}, checks that the view was not released only while items are
 * left (a view released after its last item still ends with StopIteration); once exhausted it stays exhausted.
 * {@code PyMemoryView.iterator()} stays the raw bytes every Java buffer consumer reads. No {@code __length_hint__}
 * (CPython's type has none). Without {@code MT} each entry point is an index test and a fetch; under {@code MT} they
 * are {@link PyLazyIterator}'s steps (the iterator's own monitor and per-thread claims).
 */
final class PyMemoryIterator extends PyLazyIterator {
    private static final int PLAIN = 0, TYPED = 1, NARROW = 2;
    private final PyMemoryView view;
    private final int kind, count, itemsize;
    private int at;
    private boolean ended;

    PyMemoryIterator(PyMemoryView view) {
        view.checkReleased();
        this.view = view;
        this.itemsize = view.itemsize;
        if (view.narrow()) { kind = NARROW; count = view.shape[0]; }            // pyJVM: ticket 16, the first byte of each wide item
        else if (view.typed()) { kind = TYPED; count = view.length / itemsize; } // Q1 T3: the items by format
        else { kind = PLAIN; count = view.length; }
    }

    @Override String pyTypeName() { return "memory_iterator"; }

    private Object fetch() {
        int i = at++;
        switch (kind) {
            case PLAIN: return (long) view.unsignedAt(i);
            case TYPED: return view.itemAt(i * itemsize);
            default: return (long) view.unsignedAt(i * itemsize);
        }
    }

    @Override Object compute() {
        if (ended || at >= count) { ended = true; throw new NoSuchElementException(); }
        view.checkReleased();
        return fetch();
    }
    @Override public boolean hasNext() {
        if (SyncSupport.MT) return super.hasNext();
        if (ended || at >= count) { ended = true; return false; }
        view.checkReleased();
        return true;
    }
    @Override public Object next() {
        if (SyncSupport.MT) return super.next();
        return compute();
    }
    @Override Object step() {
        if (SyncSupport.MT) return super.step();
        if (ended || at >= count) { ended = true; return PyRuntime.ITER_END; }
        view.checkReleased();
        return fetch();
    }
}
