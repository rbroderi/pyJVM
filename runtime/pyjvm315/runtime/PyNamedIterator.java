// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.Iterator;
import java.util.NoSuchElementException;
import java.util.function.ToLongFunction;

/**
 * A builtin iterator without a hot path of its own, under its CPython type name (Q1b T4): the dict key, value, item and
 * reverse iterators, {@code reversed(...)} of a sequence, the sequence-protocol {@code iterator} and
 * {@code callable_iterator}. It wraps a Java iterator, so the source keeps its own checks (a dict's "changed size
 * during iteration"); the claims, the sticky end and the one-step {@code step()} come from {@link PyLazyIterator},
 * whose {@code hasNext} computes the element it reports (the wrapped iterator's own {@code hasNext} may promise an
 * element its {@code next} cannot deliver: a reversed list that shrank).
 */
final class PyNamedIterator extends PyLazyIterator {
    private final String name;
    private final Iterator<?> inner;
    /** {@code __length_hint__}, or null when the type has none; a negative result is CPython's NotImplemented. */
    private final ToLongFunction<PyNamedIterator> hint;
    /** Elements fetched from the wrapped iterator so far (claimed ones included). */
    long taken;
    /** The wrapped iterator reported its end: this iterator stays exhausted even if the source grows again. */
    boolean ended;

    PyNamedIterator(String name, Iterator<?> inner, ToLongFunction<PyNamedIterator> hint) {
        this.name = name; this.inner = inner; this.hint = hint;
    }
    /** As above, with {@code lock} as the monitor of multi-threaded steps (a dict or list: its own methods hold it). */
    PyNamedIterator(Object lock, String name, Iterator<?> inner, ToLongFunction<PyNamedIterator> hint) {
        super(lock); this.name = name; this.inner = inner; this.hint = hint;
    }

    @Override String pyTypeName() { return name; }

    @Override boolean hasLengthHint() { return hint != null; }
    @Override Object lengthHint() {
        long n = hint.applyAsLong(this);
        return n < 0 ? PyRuntime.NOT_IMPLEMENTED : (Object) n;
    }

    /**
     * Without {@code MT} and without a pending claim (a Java {@code hasNext} caller), the step calls the wrapped iterator
     * itself: the base class's {@code compute()} call is shared by every subclass, so it is a virtual call there.
     */
    @Override Object step() {
        if (SyncSupport.MT || owner != null || moreClaims != null) return stepShared();
        if (ended || !inner.hasNext()) { ended = true; return PyRuntime.ITER_END; }
        Object out;
        try { out = inner.next(); }
        catch (NoSuchElementException end) { ended = true; return PyRuntime.ITER_END; }
        taken++;
        return out;
    }
    /** Out of line (PyRuntime.iterStep inlines {@link #step}): the base class's monitor, claims and sticky end. */
    private Object stepShared() { return super.step(); }

    @Override Object compute() {
        if (ended || !inner.hasNext()) { ended = true; throw new NoSuchElementException(); }
        Object out;
        try { out = inner.next(); }
        catch (NoSuchElementException end) { ended = true; throw end; }   // a source that ends inside next() (reversed: IndexError)
        taken++;
        return out;
    }
}
