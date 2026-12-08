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
    // pyJVM: N6 ctypes ticket 16, region begins. A view made by newmemoryview carries what the ctypes object exports: a format
    // string that is not one native character ('<l', 'T{...}') and a shape. Both null for every other view (one dimension of
    // length/itemsize items, the one-character fmt), except a multi-dimensional cast (ticket 20a: shape set, format null). CPython refuses item access, tolist and iteration for such a format
    // (NotImplementedError "memoryview: unsupported format ...") and reads the bytes only (tobytes, hex, cast to a byte format).
    String format;
    int[] shape;
    private boolean readOnlyView;   // toreadonly(): the view refuses writes whatever its source accepts
    // pyJVM: N6 ctypes ticket 16, region ends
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
        if(readOnlyView||!(source instanceof PyWritableBytes target)) throw new PyException("TypeError","cannot modify read-only memory");   // pyJVM: ticket 16, readOnlyView
        target.setUnsigned(start+index*step,value);
    }
    boolean readonly(){return readOnlyView||!(source instanceof PyWritableBytes);}   // pyJVM: ticket 16, readOnlyView
    // pyJVM: N6 ctypes ticket 16, region begins (to "region ends": the layout of a ctypes view)
    /** True for a view with a format string or a shape of its own (a ctypes export): its items cannot be read as Python values. */
    boolean opaque(){return format!=null;}
    String formatString(){return format!=null?format:String.valueOf(fmt);}
    /** A union exports format B, no dimensions and an item as wide as the union: CPython reads its first byte as the value. */
    boolean unionScalar(){return format!=null&&format.equals("B")&&shape!=null&&shape.length==0;}
    private static int[] dims(PyByteSequence x){
        if(x instanceof PyMemoryView m)return m.shape!=null?m.shape:new int[]{m.length/Math.max(m.itemsize,1)};
        return new int[]{x.byteSize()};
    }
    /** The items of a buffer as Python values, as the struct module reads them; null for a format struct cannot unpack (T{...}, u, s). */
    private static Object[] unpack(PyByteSequence x){
        int n=1;for(int d:dims(x))n*=d;
        Object[] out=new Object[n];
        if(!(x instanceof PyMemoryView m)){for(int i=0;i<n;i++)out[i]=(long)x.unsignedAt(i);return out;}
        String f=m.formatString();
        boolean big=false,standard=false;
        if(!f.isEmpty()&&"@=<>!".indexOf(f.charAt(0))>=0){big=f.charAt(0)=='>'||f.charAt(0)=='!';standard=f.charAt(0)!='@';f=f.substring(1);}
        if(f.length()!=1)return null;
        char c=f.charAt(0);
        int size=m.itemsize;
        if(m.narrow()&&c=='B'&&!standard){for(int i=0;i<n;i++)out[i]=(long)m.unsignedAt(i*size);return out;}   // wide items of one native byte format: the first byte
        if(standard){   // struct's standard sizes: no P, n or N, and the item must be as wide as the format says
            int std=switch(c){case 'b','B','?','c' -> 1; case 'h','H' -> 2; case 'i','I','l','L','f' -> 4; case 'q','Q','d' -> 8; default -> -1;};
            if(std!=size)return null;
        }
        if(size<1||size>8||m.length<n*size)return null;
        for(int i=0;i<n;i++){
            long v=0;
            for(int k=0;k<size;k++){int b=m.unsignedAt(i*size+(big?k:size-1-k));v=(v<<8)|b;}
            switch(c){
                case 'b','h','i','l','q','n' -> {if(size<8){long sign=1L<<(8*size-1);if((v&sign)!=0)v-=sign<<1;}out[i]=v;}
                case 'B','H','I','L','Q','N','P' -> out[i]=size==8&&v<0?new BigInteger(Long.toUnsignedString(v)):(Object)v;
                case '?' -> out[i]=v;
                case 'f' -> {if(size!=4)return null;out[i]=(double)Float.intBitsToFloat((int)v);}
                case 'd' -> {if(size!=8)return null;out[i]=Double.longBitsToDouble(v);}
                case 'c' -> {if(size!=1)return null;out[i]=new PyBytes(new byte[]{(byte)v});}
                default -> {return null;}
            }
        }
        return out;
    }
    /** {@code a == b} when one side is a ctypes view: equal shapes, then item by item through the struct unpackers; a format struct cannot unpack is never equal. */
    static boolean opaqueEquals(Object a,Object b){
        if(!(a instanceof PyByteSequence x&&b instanceof PyByteSequence y))return false;
        if(!Arrays.equals(dims(x),dims(y)))return false;
        Object[] u=unpack(x),v=unpack(y);
        if(u==null||v==null)return false;
        for(int i=0;i<u.length;i++)if(!truth(eq(u[i],v[i])))return false;
        return true;
    }
    int ndim(){return shape==null?1:shape.length;}
    /** A view made from {@code parent} (slice, copy, toreadonly) keeps its layout and its read-only mark. */
    PyMemoryView layoutFrom(PyMemoryView parent){
        fmt=parent.fmt;itemsize=parent.itemsize;format=parent.format;shape=parent.shape;readOnlyView=parent.readOnlyView;ctypesView=parent.ctypesView;
        return this;
    }
    /** {@code view.obj}: the instance whose __buffer__ gave the buffer, else the byte source. */
    Object exporter(){Managed m=managed;return m!=null&&ctypesView?m.exporter:source;}   // only a ctypes view reports its exporter; a PEP 688 view keeps the old answer
    private boolean ctypesView;   // made by newmemoryview (or derived from such a view)
    PyMemoryView inheritReadOnly(PyMemoryView parent){readOnlyView=parent.readOnlyView;ctypesView=parent.ctypesView;return this;}
    PyMemoryView markReadOnly(){readOnlyView=true;return this;}
    /** The layout newmemoryview sets: a plain one-character, one-dimensional layout stays unmarked. */
    void setLayout(int size,String formatText,int[] dims){
        itemsize=size;ctypesView=true;
        boolean plain=formatText.length()==1&&"bBcB?hHiIlLqQnNfdP".indexOf(formatText.charAt(0))>=0&&(dims==null||dims.length==1)
            &&size==switch(formatText.charAt(0)){case 'b','B','c','?' -> 1; case 'h','H' -> 2; case 'i','I','f' -> 4; default -> 8;};   // the item is as wide as the one-character format says
        if(formatText.length()==1)fmt=formatText.charAt(0);
        if(plain){format=null;shape=null;return;}
        format=formatText;shape=dims==null?new int[]{size==0?0:length/size}:dims;
    }
    /** len(view): items along the first dimension; a zero-dimensional view has no length. */
    int itemCount(){
        checkReleased();
        if(shape==null)return length/itemsize;
        if(shape.length==0)throw new PyException("TypeError","0-dim memory has no length");
        return shape[0];
    }
    /** CPython's C-contiguous strides of the shape, in bytes. */
    long[] strides(){
        long[] out=new long[shape.length];
        long stride=(long)itemsize*step;   // a strided one-byte view keeps its stride
        for(int i=shape.length-1;i>=0;i--){out[i]=stride;stride*=Math.max(shape[i],1);}
        return out;
    }
    boolean fContiguous(){
        if(shape==null||shape.length<2)return contiguous();
        int big=0;for(int n:shape){if(n==0)return true;if(n>1)big++;}
        return big<=1;
    }
    /** Item access (get or set) on a view whose items cannot be unpacked: CPython's errors, in its order. */
    PyException refuseItem(Object key){
        checkReleased();
        if(shape.length>0&&key==ELLIPSIS)return new PyException("TypeError","memoryview: invalid slice key");
        if(shape.length==0&&!(key instanceof PyTuple)&&!(key instanceof PySlice))return new PyException("TypeError","invalid indexing of 0-dim memory");
        return new PyException("NotImplementedError","memoryview: unsupported format "+format);
    }
    /** Item or slice assignment on a ctypes view: the format is checked first, then (union only) the read-only mark, then the missing dimension. */
    PyException refuseSet(){
        checkReleased();
        if(!unionScalar())return new PyException("NotImplementedError","memoryview: unsupported format "+format);
        if(readonly())return new PyException("TypeError","cannot modify read-only memory");
        return new PyException("TypeError","invalid indexing of 0-dim memory");
    }
    /** A one-dimensional view whose format is one native character but whose items are wider (an array of unions: format B, items of the union's size): CPython reads the first byte of each item. */
    boolean narrow(){return format!=null&&format.length()==1&&shape!=null&&shape.length==1;}
    /** {@code view[key] = item} for the byte items a union exports (m[()] and m[...] on its 0-dim view, m[i] on an array of unions); false when the key is not one of those. */
    boolean setByteItem(Object key,Object item){
        checkReleased();
        int at;
        if(unionScalar()){
            if(!(key==ELLIPSIS||key instanceof PyTuple t&&t.items.isEmpty()))return false;
            at=0;
        }else if(narrow()&&key!=ELLIPSIS&&!(key instanceof PyTuple))at=narrowAt(key);
        else return false;
        if(readonly())throw new PyException("TypeError","cannot modify read-only memory");
        if(!isIntLike(item))throw new PyException("TypeError","memoryview: invalid type for format '"+format+"'");
        if(item instanceof BigInteger||((Number)item).longValue()<0||((Number)item).longValue()>255)throw new PyException("ValueError","memoryview: invalid value for format '"+format+"'");
        setUnsigned(at,(int)((Number)item).longValue());
        return true;
    }
    /** The byte offset of item {@code key} of a narrow view: CPython's bounds text for a ctypes view. */
    int narrowAt(Object key){
        int i=asIndex(key),n=shape[0];
        if(i<0)i+=n;
        if(i<0||i>=n)throw new PyException("IndexError","index out of bounds on dimension 1");
        return i*itemsize;
    }
    /** iter(view) and everything that iterates it. */
    void refuseIteration(){
        checkReleased();
        if(shape.length==0)throw new PyException("TypeError","invalid indexing of 0-dim memory");
        if(shape.length>1)throw new PyException("NotImplementedError","multi-dimensional sub-views are not implemented");
        throw new PyException("NotImplementedError","memoryview: unsupported format "+format);
    }
    /** {@code view[slice]} on a ctypes view: the first dimension is sliced, the format and the trailing dimensions stay. */
    PyMemoryView sliceOpaque(PySlice sl){
        checkReleased();
        if(shape.length==0)throw new PyException("TypeError","invalid indexing of 0-dim memory");
        int n=shape[0];
        int stepArg=sl.step==null?1:asIndex(sl.step);
        if(stepArg==0)throw new PyException("ValueError","slice step cannot be zero");
        int first=sl.start==null?(stepArg>0?0:n-1):normalizeSliceIndex(asIndex(sl.start),n,stepArg>0);
        int stop=sl.stop==null?(stepArg>0?n:-1):normalizeSliceStop(asIndex(sl.stop),n,stepArg>0);
        int count=stepArg>0?(stop>first?(stop-first+stepArg-1)/stepArg:0):(first>stop?(first-stop-stepArg-1)/(-stepArg):0);
        long row=itemsize;for(int i=1;i<shape.length;i++)row*=shape[i];
        PyMemoryView out;
        boolean bytes1=itemsize==1&&shape.length==1;
        if(count==0)out=new PyMemoryView(source,start,0,1);
        else if(bytes1)out=new PyMemoryView(source,start+first*step,count,step*stepArg);   // composes with the parent's own stride
        else if(step!=1)throw new PyException("NotImplementedError","memoryview: a slice of a strided view with items of more than one byte is not supported by pyJVM");
        else if(stepArg==1||count==1)out=new PyMemoryView(source,start+(int)(first*row),(int)(count*row),1);
        else throw new PyException("NotImplementedError","memoryview: a slice with a step over items of more than one byte is not supported by pyJVM");
        out.derivedFrom(this).layoutFrom(this);
        int[] dims=shape.clone();dims[0]=count;
        out.shape=dims;
        return out;
    }
    // pyJVM: N6 ctypes ticket 16, region ends
    // pyJVM: N6 ctypes ticket 20a, region begins. cast(format, shape) with two or more dimensions: format stays null (the
    // one-character fmt) and shape holds the dimensions. CPython's memory_subscript / memory_ass_sub: a full tuple of indexes
    // reads or writes one item; an integer index, a short tuple, iteration and slice assignment are its NotImplementedErrors.
    boolean multiDim(){return format==null&&shape!=null;}
    /** A view with a shape of its own: a ctypes export or a multi-dimensional cast. */
    boolean shaped(){return shape!=null;}
    private static boolean indexLike(Object x){return isIntLike(x)||x instanceof PyInstance w&&w.payload!=null&&isIntLike(w.payload);}
    private static boolean allIndexes(PyTuple t){for(Object x:t.items)if(!indexLike(x))return false;return true;}
    private static boolean allSlices(PyTuple t){if(t.items.isEmpty())return false;for(Object x:t.items)if(!(x instanceof PySlice))return false;return true;}
    /** CPython's ptr_from_tuple: the byte offset of the item a tuple of indexes names. */
    private int itemOffset(PyTuple t){
        int n=t.items.size();
        if(n>shape.length)throw new PyException("TypeError","cannot index "+shape.length+"-dimension view with "+n+"-element tuple");
        long[] st=strides();
        long at=0;
        for(int d=0;d<n;d++){
            BigInteger big=bigInt(t.items.get(d));
            if(big.bitLength()>63)throw new PyException("IndexError","cannot fit 'int' into an index-sized integer");
            long i=big.longValue();
            if(i<0)i+=shape[d];
            if(i<0||i>=shape[d])throw new PyException("IndexError","index out of bounds on dimension "+(d+1));
            at+=i*st[d];
        }
        return (int)at;
    }
    /** The item at byte offset {@code at}, as struct reads the one-character native format (little endian). */
    Object itemAt(int at){
        if(fmt=='c')return new PyBytes(new byte[]{(byte)unsignedAt(at)});
        long v=0;for(int k=itemsize-1;k>=0;k--)v=(v<<8)|unsignedAt(at+k);
        boolean signed=Character.isLowerCase(fmt);
        if(signed&&itemsize<8){long sign=1L<<(8*itemsize-1);if((v&sign)!=0)v-=sign<<1;}
        return !signed&&itemsize==8&&v<0?new BigInteger(Long.toUnsignedString(v)):(Object)v;
    }
    /** CPython's pack_single for the one-character native formats: the type, then the range, as its texts. */
    private void packAt(int at,Object item){
        Object x=NativeSubclass.unwrap(item);
        if(fmt=='c'){
            if(!(x instanceof PyBytes b))throw new PyException("TypeError","memoryview: invalid type for format 'c'");
            if(b.byteSize()!=1)throw new PyException("ValueError","memoryview: invalid value for format 'c'");
            setUnsigned(at,b.unsignedAt(0));
            return;
        }
        if(!isIntLike(x))throw new PyException("TypeError","memoryview: invalid type for format '"+fmt+"'");
        BigInteger v=bigInt(x);
        boolean signed=Character.isLowerCase(fmt);
        int bits=8*itemsize;
        BigInteger lo=signed?BigInteger.ONE.shiftLeft(bits-1).negate():BigInteger.ZERO;
        BigInteger hi=signed?BigInteger.ONE.shiftLeft(bits-1).subtract(BigInteger.ONE):BigInteger.ONE.shiftLeft(bits).subtract(BigInteger.ONE);
        if(v.compareTo(lo)<0||v.compareTo(hi)>0)throw new PyException("ValueError","memoryview: invalid value for format '"+fmt+"'");
        long raw=v.longValue();
        for(int k=0;k<itemsize;k++)setUnsigned(at+k,(int)((raw>>>(8*k))&0xff));
    }
    /** {@code view[key]} on a multi-dimensional view (slices are taken by sliceOpaque before this). */
    Object getMulti(Object key){
        checkReleased();
        if(indexLike(key)){
            // CPython converts the index (PyNumber_AsSsize_t, IndexError) before memory_item refuses the sub-view
            if(bigInt(NativeSubclass.unwrap(key)).bitLength()>63)throw new PyException("IndexError","cannot fit 'int' into an index-sized integer");
            throw new PyException("NotImplementedError","multi-dimensional sub-views are not implemented");
        }
        if(key instanceof PyTuple t){
            if(allIndexes(t)){
                if(t.items.size()<shape.length)throw new PyException("NotImplementedError","sub-views are not implemented");
                return itemAt(itemOffset(t));
            }
            if(allSlices(t))throw new PyException("NotImplementedError","multi-dimensional slicing is not implemented");
        }
        throw new PyException("TypeError","memoryview: invalid slice key");
    }
    /** {@code view[key] = item} on a multi-dimensional view. */
    void setMulti(Object key,Object item){
        checkReleased();
        if(readonly())throw new PyException("TypeError","cannot modify read-only memory");
        if(indexLike(key))throw new PyException("NotImplementedError","sub-views are not implemented");
        if(key instanceof PyTuple t&&allIndexes(t)){
            if(t.items.size()<shape.length)throw new PyException("NotImplementedError","sub-views are not implemented");
            packAt(itemOffset(t),item);
            return;
        }
        if(key instanceof PySlice||key instanceof PyTuple t2&&allSlices(t2))throw new PyException("NotImplementedError","memoryview slice assignments are currently restricted to ndim = 1");
        throw new PyException("TypeError","memoryview: invalid slice key");
    }
    /** tolist() of a multi-dimensional view: nested lists, one level per dimension. */
    Object tolistMulti(){checkReleased();return nest(0,0,strides());}
    private Object nest(int d,long at,long[] st){
        ArrayList<Object> out=new ArrayList<>();
        for(int i=0;i<shape[d];i++){
            long p=at+i*st[d];
            out.add(d==shape.length-1?itemAt((int)p):nest(d+1,p,st));
        }
        return out;
    }
    // pyJVM: N6 ctypes ticket 20a, region ends
    public Iterator<Object> iterator(){
        checkReleased();
        if(narrow()){   // pyJVM: ticket 16, the first byte of each wide item
            return new Iterator<>() {
                int i=0;
                public boolean hasNext(){return i<shape[0];}
                public Object next(){if(!hasNext())throw new NoSuchElementException();return (long)unsignedAt(i++*itemsize);}
            };
        }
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
