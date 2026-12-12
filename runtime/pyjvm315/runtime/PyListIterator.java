// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.NoSuchElementException;

/**
 * {@code list_iterator}: index based like CPython's, so a list that is mutated while it is being iterated (by the
 * loop body or by another thread) is followed rather than failing with ConcurrentModificationException. Elements
 * appended meanwhile are seen; once the end is reached the iterator stays exhausted.
 *
 * <p>Once a second thread exists, {@link #hasNext} takes the element it reports for the calling thread (a claim), and
 * that thread's {@link #next} returns it, so a compiled loop's {@code hasNext}/{@code next} pair is one atomic step, as
 * CPython's {@code listiter_next} is. Another thread shrinking the list between the two can only end the loop (Q1 T5: a
 * leaked NoSuchElementException became {@code KeyError('')} in importlib's {@code _has_deadlocked}), and threads
 * sharing one iterator each get distinct elements and a clean end. All of the iterator's state is read and written
 * under the list's monitor (the one {@code ListMethods} takes), so there is a single lock and no lock order.
 */
final class PyListIterator extends PyLazyIterator {
    private final ArrayList<Object> src;        // the monitor of every multi-threaded step
    private ArrayList<Object> list;             // null once exhausted
    private int at;
    // owner, claimed, moreClaims: the claim fields of PyLazyIterator (used here under the list's monitor only)

    @SuppressWarnings("unchecked")
    PyListIterator(ArrayList<?> list) { this.src = (ArrayList<Object>) list; this.list = src; }

    @Override String pyTypeName() { return "list_iterator"; }

    @Override boolean hasLengthHint() { return true; }
    @Override Object lengthHint() {   // CPython's listiter_len: the list's size less the index, 0 once exhausted
        if (SyncSupport.MT) synchronized (src) { return lengthHint0(); }
        return lengthHint0();
    }
    private Object lengthHint0() { return list == null ? 0L : (long) Math.max(0, src.size() - at); }

    @Override public boolean hasNext() {
        if (SyncSupport.MT) synchronized (src) { return claim(Thread.currentThread()); }
        ArrayList<Object> l = list;
        if (l == null) return false;
        if (at < l.size()) return true;
        list = null;
        return false;
    }

    @Override public Object next() {
        if (SyncSupport.MT) synchronized (src) { return take(Thread.currentThread()); }
        ArrayList<Object> l = list;
        if (l == null) throw new NoSuchElementException();
        if (at >= l.size()) { list = null; throw new NoSuchElementException(); }
        return l.get(at++);
    }

    /**
     * A compiled loop's one call per element: the next element or {@code PyRuntime.ITER_END}. Under {@code MT} the
     * calling thread's own claim (left by a Java {@code hasNext}) comes first, then a direct fetch, in one monitor entry.
     */
    @Override Object step() {
        if (SyncSupport.MT) return stepShared();   // out of line: PyRuntime.iterStep inlines this body (Q1b T4)
        ArrayList<Object> l = list;
        if (l == null) return PyRuntime.ITER_END;
        if (at >= l.size()) { list = null; return PyRuntime.ITER_END; }
        return l.get(at++);
    }
    private Object stepShared() {
        synchronized (src) {
            if (owner != null || moreClaims != null) {   // claims are rare (Java hasNext callers): no thread lookup without one
                Thread t = Thread.currentThread();
                if (owner == t) { Object out = claimed; owner = null; claimed = null; return out; }
                if (moreClaims != null && moreClaims.containsKey(t)) return moreClaims.remove(t);
            }
            if (list == null) return PyRuntime.ITER_END;
            if (at >= src.size()) { list = null; return PyRuntime.ITER_END; }
            return src.get(at++);
        }
    }

    /** Whether {@code t} holds a claim, taking the next element for it if not (caller holds the list's monitor). */
    private boolean claim(Thread t) {
        if (owner == t || moreClaims != null && moreClaims.containsKey(t)) return true;
        if (list == null) return false;
        if (at >= src.size()) { list = null; return false; }
        Object item = src.get(at++);
        if (owner == null) { owner = t; claimed = item; }
        else {
            if (moreClaims == null) moreClaims = new HashMap<>();
            moreClaims.put(t, item);
        }
        return true;
    }

    /** {@code t}'s claimed element, or the next one taken directly (caller holds the list's monitor). */
    private Object take(Thread t) {
        if (owner == t) { Object out = claimed; owner = null; claimed = null; return out; }
        if (moreClaims != null && moreClaims.containsKey(t)) return moreClaims.remove(t);
        if (list == null) throw new NoSuchElementException();
        if (at >= src.size()) { list = null; throw new NoSuchElementException(); }
        return src.get(at++);
    }

    @Override Object compute() { return next(); }
}
