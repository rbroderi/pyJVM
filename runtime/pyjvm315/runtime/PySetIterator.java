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
 * {@code set_iterator}. Once a second thread exists every step runs under the set's monitor (the one the set's
 * mutators take) and a {@link #hasNext} fetches the element it reports as the calling thread's claim, which only that
 * thread's {@link #next} or {@link #step} returns (Q1b T2, as {@link PyListIterator}): threads sharing one iterator
 * each get distinct elements and a clean end. Compiled loops call {@link #step}, one monitor entry per element.
 */
final class PySetIterator implements Iterator<Object> {
    private final PySet set;            // the monitor of every multi-threaded step (source becomes null at the end)
    PySet source;
    Iterator<Object> cursor;
    final int expectedSize;
    int position;                       // elements fetched, claimed ones included
    boolean invalid;
    private Thread owner;               // the thread holding the claim below (multi-threaded only)
    private Object claimed;
    private HashMap<Thread, Object> moreClaims; // claims of further threads sharing this iterator
    PySetIterator(PySet source){this.set=source;this.source=source;expectedSize=source.size();cursor=source.entries.values().iterator();}
    void checkSize(){
        if(invalid || source.size()!=expectedSize){invalid=true;throw new PyException("RuntimeError","Set changed size during iteration");}
    }
    long lengthHint(){return source==null || invalid || source.size()!=expectedSize?0:Math.max(0,expectedSize-position);}
    public boolean hasNext(){
        if(SyncSupport.MT) synchronized(set){
            Thread t=Thread.currentThread();
            if(owner==t || moreClaims!=null && moreClaims.containsKey(t))return true;
            Object item=fetch();
            if(item==ITER_END)return false;
            if(owner==null){owner=t;claimed=item;}
            else{
                if(moreClaims==null)moreClaims=new HashMap<>();
                moreClaims.put(t,item);
            }
            return true;
        }
        return hasNext0();
    }
    private boolean hasNext0(){
        if(source==null)return false;
        checkSize();
        if(cursor.hasNext())return true;
        source=null;cursor=null;return false;
    }
    public Object next(){
        if(SyncSupport.MT) synchronized(set){
            Object out=claimOrFetch();
            if(out==ITER_END)throw new NoSuchElementException();
            return out;
        }
        return next0();
    }
    /** The next element or {@code PyRuntime.ITER_END} (a compiled loop's one call per element). */
    Object step(){
        if(SyncSupport.MT) synchronized(set){return claimOrFetch();}
        return fetch();
    }
    /** The calling thread's claim, else a direct fetch (caller holds the set's monitor). */
    private Object claimOrFetch(){
        Thread t=Thread.currentThread();
        if(owner==t){Object out=claimed;owner=null;claimed=null;return out;}
        if(moreClaims!=null && moreClaims.containsKey(t))return moreClaims.remove(t);
        return fetch();
    }
    /** One element, or {@code PyRuntime.ITER_END} once exhausted; RuntimeError after a size change. */
    private Object fetch(){
        if(!hasNext0())return ITER_END;
        Object result;
        try{result=cursor.next();}
        catch(java.util.ConcurrentModificationException changed){
            // Python checks size, not Java's structural modification count.
            // Resume in the live contents after a same-size mutation. Set
            // traversal order across such mutations is unspecified.
            cursor=source.entries.values().iterator();
            for(int i=0;i<position && cursor.hasNext();i++)cursor.next();
            if(!cursor.hasNext()){source=null;cursor=null;return ITER_END;}
            result=cursor.next();
        }
        position++;return result;
    }
    private Object next0(){
        Object out=fetch();
        if(out==ITER_END)throw new NoSuchElementException();
        return out;
    }
}
