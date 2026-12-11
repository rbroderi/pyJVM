// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.PyRuntime.*;
import java.math.BigInteger;
import java.lang.ref.ReferenceQueue;
import java.lang.ref.WeakReference;
import java.util.HashMap;
import java.nio.charset.Charset;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Locale;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.NoSuchElementException;
import java.util.Objects;
import java.util.Set;
/**
 * Base for lazy builtin iterators (map, zip, enumerate, filter, array, deque, itertools, ...): subclasses produce items
 * via compute().
 *
 * <p>Compiled loops call {@link #step} (through {@code PyRuntime.iterStep}): the end test and the fetch are one step,
 * as CPython's {@code tp_iternext}. Java callers that use the {@link #hasNext}/{@link #next} pair get the element
 * {@code hasNext} computed as the calling thread's claim, which only that thread's {@code next} (or {@code step})
 * returns, so threads sharing one iterator each get distinct elements and a clean end (Q1b T2; the claim of Q1 T5's
 * {@link PyListIterator}, which keeps its own steps and uses the claim fields below). Once a second thread exists,
 * every state change and every {@code compute()} runs under {@link #lock}; before that no monitor is taken.
 * Once the end is reported the iterator stays exhausted.
 */
abstract class PyLazyIterator implements Iterator<Object>, Iterable<Object> {
    private static final Object NO_CLAIM = new Object();
    /**
     * The monitor of every multi-threaded step: the iterator itself, or the container whose monitor compute() takes
     * anyway (so the container's own methods, which hold it while they iterate an argument, never meet a second lock).
     */
    private final Object lock;
    Thread owner;                       // the thread holding the claim below
    Object claimed;
    HashMap<Thread, Object> moreClaims; // claims of further threads sharing this iterator
    private boolean done;
    PyLazyIterator() { lock = this; }
    PyLazyIterator(Object lock) { this.lock = lock; }
    /** Next item, or throw NoSuchElementException when exhausted. */
    abstract Object compute();
    abstract String pyTypeName();
    /** Whether the type has {@code __length_hint__} (CPython's: the sequence and container iterators, not map/zip/filter/...). */
    boolean hasLengthHint() { return false; }
    /** {@code __length_hint__()}: the elements left (0 once exhausted); only called when {@link #hasLengthHint} is true. */
    Object lengthHint() { throw new UnsupportedOperationException(); }
    /** The end was reported through this class's own steps (subclasses with fast paths keep their own end state too). */
    final boolean finished() { return done; }
    public Iterator<Object> iterator(){return this;}
    public boolean hasNext() {
        if(SyncSupport.MT) synchronized(lock) { return hasNext0(); }
        return hasNext0();
    }
    public Object next() {
        if(SyncSupport.MT) synchronized(lock) { return next0(); }
        return next0();
    }
    /** The next element, or {@code PyRuntime.ITER_END} once exhausted (a compiled loop's one call per element). */
    Object step() {
        if(SyncSupport.MT) synchronized(lock) { return step0(); }
        return step0();
    }
    private boolean hasNext0() {
        Thread t=Thread.currentThread();
        if(owner==t || moreClaims!=null && moreClaims.containsKey(t)) return true;
        if(done) return false;
        Object item;
        try { item=compute(); }
        catch(NoSuchElementException end){done=true;return false;}
        catch(PyException end){if(end.typeName.equals("StopIteration")){done=true;return false;}throw end;}
        if(owner==null){owner=t;claimed=item;}
        else{
            if(moreClaims==null) moreClaims=new HashMap<>();
            moreClaims.put(t,item);
        }
        return true;
    }
    /** Removes and returns the calling thread's claimed element, or NO_CLAIM when it holds none. */
    private Object takeClaim() {
        if(owner==null && moreClaims==null) return NO_CLAIM;   // the usual case: no thread lookup
        Thread t=Thread.currentThread();
        if(owner==t){Object out=claimed;owner=null;claimed=null;return out;}
        if(moreClaims!=null && moreClaims.containsKey(t)) return moreClaims.remove(t);
        return NO_CLAIM;
    }
    private Object next0() {
        Object out=takeClaim();
        if(out!=NO_CLAIM) return out;
        if(done) throw new NoSuchElementException();
        try { return compute(); }
        catch(NoSuchElementException end){done=true;throw end;}
    }
    private Object step0() {
        Object out=takeClaim();
        if(out!=NO_CLAIM) return out;
        if(done) return ITER_END;
        try { return compute(); }
        catch(NoSuchElementException end){done=true;return ITER_END;}
        catch(PyException end){if(end.typeName.equals("StopIteration")){done=true;return ITER_END;}throw end;}
    }
    /** next_() on a source iterator, mapping StopIteration to exhaustion. */
    static Object pull(Object iterator) {
        try { return next_(iterator); }
        catch(PyException end) {if(end.typeName.equals("StopIteration"))throw new NoSuchElementException();throw end;}
    }
}
