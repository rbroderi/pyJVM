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

final class PyByteArray implements PyWritableBytes {
    final ArrayList<Byte> data=new ArrayList<>();
    PyByteArray(){}
    PyByteArray(byte[] raw){for(byte b:raw)data.add(b);}
    public int byteSize(){if(!SyncSupport.MT)return data.size();synchronized(this){return data.size();}}
    public int unsignedAt(int index){if(!SyncSupport.MT)return data.get(index)&0xff;synchronized(this){return data.get(index)&0xff;}}
    public byte[] toByteArray(){if(!SyncSupport.MT)return toByteArray0();synchronized(this){return toByteArray0();}}
    private byte[] toByteArray0(){byte[] out=new byte[data.size()];for(int i=0;i<data.size();i++)out[i]=data.get(i);return out;}
    public void setUnsigned(int index,int value){checkByte(value);if(!SyncSupport.MT){data.set(index,(byte)value);return;}synchronized(this){data.set(index,(byte)value);}}
    void appendUnsigned(int value){checkByte(value);if(!SyncSupport.MT){checkResize();data.add((byte)value);return;}synchronized(this){checkResize();data.add((byte)value);}}   // Q1b T12: the export check
    public Iterator<Object> iterator(){return new PyByteArrayIterator(this);}

    // ---- exports (Q1b T12, ArrayData's design from Q1 T4) ----------------------------------------------------
    /**
     * The buffer exports of this bytearray: one record per {@code memoryview(ba)} or {@code ba.__buffer__()}, shared by the
     * views derived from it, closed when the last of them is released. Held weakly: pyJVM has no reference counts, so an
     * export whose views were all dropped without {@code release()} ends when the collector clears it. Null until the first
     * export, then kept (empty while nothing is exported), so a resize of an unexported bytearray costs one volatile read
     * and a size test ({@link #checkResize}).
     *
     * <p>Guarded by {@code this} while threads run (with one thread no monitor is taken): a new export (with its length snapshot, PyMemoryView.ofByteArray) and every resize (the
     * check and the change of {@code data}) are one step each. A resize converts its arguments first, then calls
     * {@link #prepareResize} outside the monitor, then checks and mutates under it; no Python code runs between the
     * check and the change.
     */
    private volatile ArrayList<Export> exports;

    private static final class Export extends WeakReference<PyMemoryView.Managed> {
        Export(PyMemoryView.Managed m){super(m);}
        boolean live(){PyMemoryView.Managed m=get();return m!=null&&!m.closed;}
    }

    /** Records a new export (purging the ended ones first). Callers hold the monitor while threads run (no monitor otherwise: T12 round 1). */
    void register(PyMemoryView.Managed m){
        if(!SyncSupport.MT){register0(m);return;}
        synchronized(this){register0(m);}
    }
    private void register0(PyMemoryView.Managed m){
        ArrayList<Export> list=exports;
        if(list==null)exports=list=new ArrayList<>();   // kept once allocated: a create and release of a view allocates no list
        else list.removeIf(e->!e.live());
        list.add(new Export(m));
    }

    /** Drops the ended exports (released, or cleared by the collector); true when one remains. */
    private boolean purge(){
        if(!SyncSupport.MT)return purge0();
        synchronized(this){return purge0();}
    }
    private boolean purge0(){
        ArrayList<Export> list=exports;
        if(list==null||list.isEmpty())return false;
        list.removeIf(e->!e.live());
        return !list.isEmpty();
    }

    /** Whether an export record may remain (one volatile read, no purge; a hint outside the monitor). */
    boolean exported(){ArrayList<Export> list=exports;return list!=null&&!list.isEmpty();}

    /**
     * ArrayData.prepareResize: whenever an unreleased export remains, one {@code System.gc()} clears the records of views
     * nobody can reach any more, so a resize never raises BufferError for a dropped view. Runs no Python code and never
     * collects under the monitor: a resize reached from PyByteArrayMethods.call while it holds the monitor (threads
     * running) was prepared there, before the monitor was taken.
     */
    void prepareResize(){
        if(!exported()||Thread.holdsLock(this)||!purge())return;
        System.gc();
        purge();
    }

    /**
     * CPython's _canresize: a BufferError while an export lives. Called under the monitor while threads run, or with no
     * other thread. Without the monitor it collects first ({@link #prepareResize}); under it, it never collects: the
     * caller prepared before taking the monitor. The no-export path is one volatile read.
     */
    void checkResize(){if(exported())checkLive();}
    private void checkLive(){
        prepareResize();   // nothing under the monitor (holdsLock)
        if(purge())throw new PyException("BufferError","Existing exports of data: object cannot be re-sized");
    }

    /** {@code ba.extend(raw)} / {@code ba += raw} after the conversion: no check for an empty growth (CPython resizes nothing). */
    void appendAll(byte[] raw){
        if(raw.length==0)return;
        if(SyncSupport.MT){appendAllLocked(raw);return;}
        checkResize();
        for(byte b:raw)data.add(b);
    }
    private void appendAllLocked(byte[] raw){
        prepareResize();
        synchronized(this){checkResize();for(byte b:raw)data.add(b);}
    }

    /** The contents become {@code raw} ({@code ba *= n}): checked when the size changes. */
    void replaceAll(byte[] raw){
        if(!SyncSupport.MT){replaceAll0(raw);return;}
        prepareResize();
        synchronized(this){replaceAll0(raw);}
    }
    private void replaceAll0(byte[] raw){
        if(raw.length!=data.size())checkResize();
        data.clear();data.ensureCapacity(raw.length);for(byte b:raw)data.add(b);
    }
    // a released memoryview equals only itself (C1 ticket 9)
    @Override public boolean equals(Object other){return other instanceof PyByteSequence seq && !(seq instanceof PyMemoryView v && v.released()) && Arrays.equals(toByteArray(),seq.toByteArray());}
    @Override public int hashCode(){return Arrays.hashCode(toByteArray());}
    @Override public String toString(){return "bytearray("+bytesRepr(toByteArray())+")";}
}
