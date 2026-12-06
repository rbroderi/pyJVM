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

final class PyMemoryView implements PyByteSequence {
    final PyByteSequence source;
    final int start, length;
    final int step;      // stride in bytes over the source; anything but 1 makes the view non-contiguous
    char fmt='B';        // item format set by cast() (native sizes, little endian)
    int itemsize=1;
    PyMemoryView(PyByteSequence source){this(source,0,source.byteSize());}
    PyMemoryView(PyByteSequence source,int start,int length){this(source,start,length,1);}
    PyMemoryView(PyByteSequence source,int start,int length,int step){this.source=source;this.start=start;this.length=length;this.step=step;}
    // PEP 688 (C1 ticket 9): CPython's managed buffer. memoryview(obj) over obj.__buffer__'s view and every view derived
    // from it share one record; the release of the last live one gives the buffer back (BufferProtocol.release).
    private static final class Managed {
        final Object exporter;          // the instance whose class defines __buffer__
        final PyMemoryView exported;    // the view its __buffer__ returned
        int views=1;
        Managed(Object exporter,PyMemoryView exported){this.exporter=exporter;this.exported=exported;}
    }
    private Managed managed;
    private boolean released;
    /** hash() of a read-only view, kept as CPython does: a released view still answers with it. */
    Object hashCache;
    boolean released(){return released;}
    void exportedBy(Object obj,PyMemoryView view){managed=new Managed(obj,view);}
    /** A view made from {@code parent} (memoryview(m), a slice, cast) joins its managed buffer; a released parent is CPython's ValueError. */
    PyMemoryView derivedFrom(PyMemoryView parent){
        parent.checkReleased();
        Managed m=parent.managed;
        if(m!=null){synchronized(m){m.views++;}managed=m;}
        return this;
    }
    void checkReleased(){if(released)throw new PyException("ValueError","operation forbidden on released memoryview object");}
    /** The attributes CPython refuses on a released view (all but {@code released}): its ValueError. */
    void checkAttr(String name){
        switch(name){
            case "readonly": case "nbytes": case "itemsize": case "ndim": case "format": case "shape": case "strides":
            case "suboffsets": case "obj": case "c_contiguous": case "f_contiguous": case "contiguous": checkReleased(); break;
            default: break;
        }
    }
    /** memoryview.release() and __exit__: the first call drops this view; the last view of a managed buffer gives it back. Later calls do nothing. */
    void release(){
        Managed m;
        synchronized(this){if(released)return;released=true;m=managed;managed=null;}
        if(m==null)return;
        boolean last;
        synchronized(m){last=--m.views==0;}
        if(last)BufferProtocol.release(m.exporter,m.exported);
    }
    public int byteSize(){checkReleased();return length;}
    /** CPython's flag for one dimension: unit stride or exactly one item (an empty strided view is not contiguous). */
    boolean contiguous(){return step==1||length==1;}
    public int unsignedAt(int index){return source.unsignedAt(start+index*step);}
    public byte[] toByteArray(){checkReleased();byte[] out=new byte[length];for(int i=0;i<length;i++)out[i]=(byte)unsignedAt(i);return out;}
    void setUnsigned(int index,int value){
        if(!(source instanceof PyWritableBytes target)) throw new PyException("TypeError","cannot modify read-only memory");
        target.setUnsigned(start+index*step,value);
    }
    boolean readonly(){return !(source instanceof PyWritableBytes);}
    public Iterator<Object> iterator(){
        checkReleased();
        return new Iterator<>() {
            int i=0;
            public boolean hasNext(){return i<length;}
            public Object next(){if(!hasNext())throw new NoSuchElementException();return (long)unsignedAt(i++);}
        };
    }
    // memoryview == bytes-like compares contents (the reflected comparison already did)
    // a released view equals only itself, either way round (C1 ticket 9)
    @Override public boolean equals(Object other){
        if(released||other instanceof PyMemoryView m&&m.released)return other==this;
        return other instanceof PyByteSequence seq && Arrays.equals(toByteArray(),seq.toByteArray());
    }
    @Override public int hashCode(){return Arrays.hashCode(toByteArray());}
    @Override public String toString(){return released?"<released memory at 0x0>":"<memory at 0x0>";}
}
