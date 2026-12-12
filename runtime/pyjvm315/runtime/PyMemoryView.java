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
    final int step;      // stride over the source in items (bytes for a one-byte item); anything but 1 makes the view non-contiguous
    char fmt='B';        // item format set by cast() or by ofArray (native sizes, little endian); 'F' is 'Zf' and 'D' is 'Zd'
    int itemsize=1;
    /** Q1 T3: the array a view of an {@code array.array} came from ({@code view.obj}); null for every other view. */
    private Object arrayExporter;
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
    // Q1 T4: an export of an array.array is a Managed with no exporter; the array holds it weakly (ArrayData.register) and
    // refuses to resize while one that is not closed is reachable.
    static final class Managed {
        volatile Object exporter;          // the instance whose class defines __buffer__; null for an array export (Q1b T7: also an array subclass instance whose Python __release_buffer__ a direct release calls)
        volatile PyMemoryView exported;    // the view its __buffer__ returned; null for an array export
        int views=1;                    // guarded by this
        volatile boolean closed;        // the last view was released (set once, under this)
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
        arrayExporter=parent.arrayExporter;
        Managed m=parent.managed;
        if(m!=null){
            synchronized(m){
                if(m.closed)throw new PyException("ValueError","operation forbidden on released memoryview object");   // Q1 T4: the parent was released by another thread meanwhile
                m.views++;
            }
            managed=m;
        }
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
    private volatile boolean releasing;
    boolean releasing(){return releasing;}
    void releasing(boolean on){releasing=on;}
    void release(){release(true);}
    /**
     * Q1b T7: {@code callback} false is the release a subclass's {@code super().__release_buffer__(view)} does: the buffer
     * is given back without calling the subclass's Python {@code __release_buffer__} again.
     */
    void release(boolean callback){
        Managed m;
        boolean last;
        if(!SyncSupport.MT){   // one thread: no monitors (Q1b T12 round 1)
            if(released)return;released=true;m=managed;managed=null;
            if(m==null)return;
            last=--m.views==0;if(last)m.closed=true;
        }else{
            synchronized(this){if(released)return;released=true;m=managed;managed=null;}
            if(m==null)return;
            synchronized(m){last=--m.views==0;if(last)m.closed=true;}
        }
        Object exporter=m.exporter;
        if(last&&callback&&!releasing&&exporter!=null)BufferProtocol.release(exporter,m.exported);   // Q1 T4: an array export has no exporter to call
    }
    /** Q1b T7: the view {@code __buffer__} of an array subclass instance returned: releasing it calls the instance's Python {@code __release_buffer__}. */
    void releasedThrough(Object obj){Managed m=managed;if(m!=null&&m.exporter==null){m.exported=this;m.exporter=obj;}}
    public int byteSize(){checkReleased();return length;}
    /** CPython's flag for one dimension: unit stride or exactly one item (an empty strided view is not contiguous). */
    boolean contiguous(){return step==1||length==itemsize;}
    /** Q1b T9: the argument conversion of a C function asking for a simple buffer: a strided memoryview (also after {@link NativeSubclass#unwrap}) is a BufferError. */
    static void requireContiguous(Object o){
        o=NativeSubclass.unwrap(o);
        if(!(o instanceof PyMemoryView v))return;
        v.checkReleased();   // a released view is a ValueError for every consumer, whatever its stride
        if(!v.contiguous())throw new PyException("BufferError","memoryview: underlying buffer is not C-contiguous");
    }
    /** The offset in the source of byte {@code index} of the view: the items sit {@code step} items apart, the bytes of one item next to each other. */
    private int sourceAt(int index){return itemsize==1||step==1?start+index*step:start+(index/itemsize)*step*itemsize+index%itemsize;}
    public int unsignedAt(int index){return source.unsignedAt(sourceAt(index));}
    public byte[] toByteArray(){checkReleased();byte[] out=new byte[length];for(int i=0;i<length;i++)out[i]=(byte)unsignedAt(i);return out;}
    void setUnsigned(int index,int value){
        if(readOnlyView||!(source instanceof PyWritableBytes target)) throw new PyException("TypeError","cannot modify read-only memory");   // pyJVM: ticket 16, readOnlyView
        target.setUnsigned(sourceAt(index),value);
    }
    // Q1 T3, region begins: a view of an array.array has the array's format and item size, and every plain view reads and writes items, not bytes
    /**
     * {@code memoryview(a)} and {@code a.__buffer__()} for an {@code array.array}: the array's typecode as format, its item
     * size, writable; {@code exporter} is the array object ({@code view.obj}). Q1 T4: the view is a new export of the
     * array, which refuses to resize until this view and every view derived from it are released (or collected).
     */
    static PyMemoryView ofArray(ArrayData arr,Object exporter){
        Managed m=new Managed(null,null);
        synchronized(arr){   // the length snapshot and the registration are one step against a resize (ArrayData.exports); no Python code runs here
            PyMemoryView view=arrayLayout(arr,exporter);
            view.managed=m;
            arr.register(m);
            return view;
        }
    }
    /** Q1b T12: {@code memoryview(ba)} and {@code ba.__buffer__()}: a new export of the bytearray, which refuses to resize until this view and every view derived from it are released (or collected). */
    static PyMemoryView ofByteArray(PyByteArray ba){
        Managed m=new Managed(null,null);
        if(!SyncSupport.MT){PyMemoryView view=new PyMemoryView(ba);view.managed=m;ba.register(m);return view;}   // one thread: no monitor (T12 round 1)
        synchronized(ba){   // the length snapshot and the registration are one step against a resize; no Python code runs here
            PyMemoryView view=new PyMemoryView(ba);
            view.managed=m;
            ba.register(m);
            return view;
        }
    }
    /** A view with an array's layout that is not an export (the operand of an assignment or a comparison inside the runtime). */
    private static PyMemoryView arrayLayout(ArrayData arr,Object exporter){
        PyMemoryView view=new PyMemoryView(arr);
        view.fmt=arr.tc=='u'&&arr.isz==4?'w':arr.tc;   // a four-byte wchar_t (Linux) is exported as format w, a two-byte one (Windows) as u
        view.itemsize=arr.isz;view.arrayExporter=exporter;
        return view;
    }
    /** An unshaped view of one-byte unsigned items: the layout a view of bytes or bytearray has; its items are the bytes themselves. */
    boolean plainBytes(){return format==null&&shape==null&&itemsize==1&&fmt=='B';}
    /** A view whose items are read as values by format (not a ctypes or multi-dimensional layout) but not plain bytes: an array's view or a cast. */
    boolean typed(){return format==null&&shape==null&&!plainBytes();}
    /** True for the array typecodes whose items memoryview cannot unpack ({@code u}, {@code w}). */
    boolean unsupportedFormat(){return fmt=='u'||fmt=='w';}
    PyException unsupported(){return new PyException("NotImplementedError","memoryview: format "+formatString()+" not supported");}
    private long rawItem(int at,int size){long v=0;for(int k=size-1;k>=0;k--)v=(v<<8)|unsignedAt(at+k);return v;}
    /** {@code view[i]} of a plain (one-dimensional, format-by-character) view: CPython's bounds error, then the item. */
    Object getItem(int i){
        int n=itemCount();
        if(i<0)i+=n;
        if(i<0||i>=n)throw new PyException("IndexError","index out of bounds on dimension 1");
        return itemAt(i*itemsize);
    }
    /** {@code view[i] = item} of a plain view: read-only mark, then bounds, then CPython's type and range checks. */
    void setItem(int i,Object item){
        checkReleased();
        if(readonly())throw new PyException("TypeError","cannot modify read-only memory");
        int n=itemCount();
        if(i<0)i+=n;
        if(i<0||i>=n)throw new PyException("IndexError","index out of bounds on dimension 1");
        packAt(i*itemsize,item);
    }
    /** A view of the items {@code sl} names, over the same source and with the layout of this one (no join of the managed buffer). */
    private PyMemoryView sliceRaw(PySlice sl){
        int n=length/itemsize;
        int stepArg=sl.step==null?1:asIndex(sl.step);
        if(stepArg==0)throw new PyException("ValueError","slice step cannot be zero");
        int first=sl.start==null?(stepArg>0?0:n-1):normalizeSliceIndex(asIndex(sl.start),n,stepArg>0);
        int stop=sl.stop==null?(stepArg>0?n:-1):normalizeSliceStop(asIndex(sl.stop),n,stepArg>0);
        int count=stepArg>0?(stop>first?(stop-first+stepArg-1)/stepArg:0):(first>stop?(first-stop-stepArg-1)/(-stepArg):0);
        PyMemoryView out=new PyMemoryView(source,start+first*step*itemsize,count*itemsize,step*stepArg);
        out.fmt=fmt;out.itemsize=itemsize;out.readOnlyView=readOnlyView;
        return out;
    }
    /** {@code view[sl]}: a view of those items that keeps the format and item size and joins this view's managed buffer. */
    PyMemoryView sliceItems(PySlice sl){
        checkReleased();
        return sliceRaw(sl).derivedFrom(this).layoutFrom(this);
    }
    /** {@code view[sl] = data}: the source must have this view's format and as many items as the slice; its bytes are copied (it may overlap). */
    void setSlice(PySlice sl,Object data){
        checkReleased();
        if(readonly())throw new PyException("TypeError","cannot modify read-only memory");
        PyMemoryView target=sliceRaw(sl);
        Object raw=NativeSubclass.unwrap(data);
        ArrayData arr=ArrayModule.asArray(raw);
        PyByteSequence src=arr!=null?arrayLayout(arr,raw):raw instanceof PyByteSequence s?s:null;
        if(src==null)throw new PyException("TypeError","a bytes-like object is required, not '"+typeName(data)+"'");
        String srcFormat=src instanceof PyMemoryView sv?sv.formatString():"B";
        if(src instanceof PyMemoryView sv&&(sv.shape!=null||sv.format!=null)||!srcFormat.equals(formatString())||src.byteSize()!=target.length)
            throw new PyException("ValueError","memoryview assignment: lvalue and rvalue have different structures");
        byte[] bytes=src.toByteArray();
        // Q1b T8: a unit-stride slice of an array is one bulk write (one check against the switch to native storage, not one per byte)
        if(target.step==1&&source instanceof ArrayData dst&&!readOnlyView&&target.start+bytes.length<=dst.byteSize()){dst.write(bytes,0,target.start,bytes.length);return;}
        for(int i=0;i<bytes.length;i++)target.setUnsigned(i,bytes[i]&0xff);
    }
    // Q1 T3, region ends
    boolean readonly(){return readOnlyView||!(source instanceof PyWritableBytes);}   // pyJVM: ticket 16, readOnlyView
    // pyJVM: N6 ctypes ticket 16, region begins (to "region ends": the layout of a ctypes view)
    /** True for a view with a format string or a shape of its own (a ctypes export): its items cannot be read as Python values. */
    boolean opaque(){return format!=null;}
    String formatString(){return format!=null?format:fmt=='F'?"Zf":fmt=='D'?"Zd":String.valueOf(fmt);}   // Q1 T3: the complex formats of 3.15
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
        if(m.typed()){   // Q1 T3: an array's view or a cast of one-character format: the items as the view reads them; u and w cannot be unpacked
            if(m.unsupportedFormat())return null;
            for(int i=0;i<n;i++)out[i]=m.itemAt(i*m.itemsize);
            return out;
        }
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
    private static Object arrayView(Object o){ArrayData arr=ArrayModule.asArray(o);return arr!=null?arrayLayout(arr,o):o;}
    /** True when {@code ==} between these operands compares items by format: one is a shaped or typed view, or a view meets an array. */
    static boolean itemCompared(Object a,Object b){
        if(a instanceof PyMemoryView m&&(m.shaped()||m.typed())||b instanceof PyMemoryView n&&(n.shaped()||n.typed()))return true;
        return a instanceof PyMemoryView&&ArrayModule.asArray(b)!=null||b instanceof PyMemoryView&&ArrayModule.asArray(a)!=null;
    }
    /** {@code a == b} when one side is a ctypes view: equal shapes, then item by item through the struct unpackers; a format struct cannot unpack is never equal. */
    static boolean opaqueEquals(Object a,Object b){
        a=arrayView(a);b=arrayView(b);   // Q1 T3: an array.array operand is compared as its view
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
    Object exporter(){Managed m=managed;return arrayExporter!=null?arrayExporter:m!=null&&ctypesView?m.exporter:source;}   // Q1 T3: an array's view reports the array   // only a ctypes view reports its exporter; a PEP 688 view keeps the old answer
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
        switch(fmt){   // Q1 T3: the float, complex, bool and unsupported formats (the integer ones are below)
            case 'c': return new PyBytes(new byte[]{(byte)unsignedAt(at)});
            case '?': return unsignedAt(at)!=0;
            case 'f': return (double)Float.intBitsToFloat((int)rawItem(at,4));
            case 'd': return Double.longBitsToDouble(rawItem(at,8));
            case 'e': return StructModule.halfValue((int)rawItem(at,2));
            case 'F': return new PyComplex((double)Float.intBitsToFloat((int)rawItem(at,4)),(double)Float.intBitsToFloat((int)rawItem(at+4,4)));
            case 'D': return new PyComplex(Double.longBitsToDouble(rawItem(at,8)),Double.longBitsToDouble(rawItem(at+8,8)));
            case 'u': case 'w': throw unsupported();
            default: break;
        }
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
        switch(fmt){   // Q1 T3: the float, complex, bool and unsupported formats
            case '?': setUnsigned(at,truth(x)?1:0); return;
            case 'u': case 'w': throw unsupported();
            case 'f': { int bits=Float.floatToRawIntBits((float)realItem(x)); for(int k=0;k<4;k++)setUnsigned(at+k,(bits>>>(8*k))&0xff); return; }
            case 'd': { long bits=Double.doubleToRawLongBits(realItem(x)); for(int k=0;k<8;k++)setUnsigned(at+k,(int)((bits>>>(8*k))&0xff)); return; }
            case 'e': {
                int bits;
                try{bits=StructModule.halfBits(realItem(x));}
                catch(PyException e){if(e.typeName.equals("OverflowError"))throw new PyException("ValueError","memoryview: invalid value for format 'e'");throw e;}
                for(int k=0;k<2;k++)setUnsigned(at+k,(bits>>>(8*k))&0xff);
                return;
            }
            case 'F': case 'D': {
                double re,im;
                Object c=x instanceof PyComplex?x:complexOf(item);
                if(c instanceof PyComplex pc){re=pc.real;im=pc.imag;}else{re=realItem(x);im=0.0;}
                int half=itemsize/2;
                for(int part=0;part<2;part++){
                    double d=part==0?re:im;
                    long bits=half==4?Float.floatToRawIntBits((float)d)&0xffffffffL:Double.doubleToRawLongBits(d);
                    for(int k=0;k<half;k++)setUnsigned(at+part*half+k,(int)((bits>>>(8*k))&0xff));
                }
                return;
            }
            default: break;
        }
        Object index=indexOf(item);   // PyNumber_Index: an int (subclass) or what its __index__ returns
        if(index==null)throw new PyException("TypeError","memoryview: invalid type for format '"+fmt+"'");
        BigInteger v=bigInt(index);
        boolean signed=Character.isLowerCase(fmt);
        int bits=8*itemsize;
        BigInteger lo=signed?BigInteger.ONE.shiftLeft(bits-1).negate():BigInteger.ZERO;
        BigInteger hi=signed?BigInteger.ONE.shiftLeft(bits-1).subtract(BigInteger.ONE):BigInteger.ONE.shiftLeft(bits).subtract(BigInteger.ONE);
        if(v.compareTo(lo)<0||v.compareTo(hi)>0)throw new PyException("ValueError","memoryview: invalid value for format '"+fmt+"'");
        long raw=v.longValue();
        for(int k=0;k<itemsize;k++)setUnsigned(at+k,(int)((raw>>>(8*k))&0xff));
    }
    /** PyNumber_Index of an item written to an integer format: an int (subclass) as it is, else what its {@code __index__} returns; null when it has no index. */
    private static Object indexOf(Object item){
        Object x=NativeSubclass.unwrap(item);
        if(isIntLike(x))return x;
        if(item instanceof PyInstance w){
            PyMethod m=w.cls.lookupMethod("__index__");
            if(m!=null){
                Object r=NativeSubclass.unwrap(invoke(w,m,new Object[0]));
                if(!isIntLike(r))throw new PyException("TypeError","__index__ returned non-int (type "+typeName(r)+")");
                return r;
            }
        }
        return null;
    }
    /** The float a float or complex format stores for {@code item}, as CPython's PyFloat_AsDouble: a float, an int (one too large for a float is the format's ValueError), else its {@code __float__}, else its {@code __index__}; any other type is the format's TypeError. */
    private double realItem(Object item){
        Object x=NativeSubclass.unwrap(item);
        if(x instanceof Double d)return d;
        if(!isIntLike(x)&&item instanceof PyInstance w){
            PyMethod m=w.cls.lookupMethod("__float__");
            if(m!=null){
                Object r=NativeSubclass.unwrap(invoke(w,m,new Object[0]));
                if(!(r instanceof Double d))throw new PyException("TypeError","memoryview: invalid type for format '"+formatString()+"'");
                return d;
            }
            x=indexOf(item);
        }
        if(x==null||!isIntLike(x))throw new PyException("TypeError","memoryview: invalid type for format '"+formatString()+"'");
        double d=bigInt(x).doubleValue();
        if(Double.isInfinite(d))throw new PyException("ValueError","memoryview: invalid value for format '"+formatString()+"'");
        return d;
    }
    /** What a complex format stores for an object with {@code __complex__}: its complex; null when it has none. */
    private static Object complexOf(Object item){
        if(item instanceof PyInstance w){
            PyMethod m=w.cls.lookupMethod("__complex__");
            if(m!=null){Object r=invoke(w,m,new Object[0]);if(r instanceof PyComplex)return r;}
        }
        return null;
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
        return new Iterator<>() {   // Q1 T3: always the bytes, whatever the format: this is what every buffer consumer in Java reads; Python's iter(view) is items()
            int i=0;
            public boolean hasNext(){return i<length;}
            public Object next(){if(!hasNext())throw new NoSuchElementException();return (long)unsignedAt(i++);}
        };
    }
    /** {@code iter(view)} of a typed view (the Python-level iteration, {@code PyRuntime.iterable}): the items by format. The iterator always exists; the first item of a u or w view raises, as CPython's. */
    Iterable<Object> items(){
        checkReleased();
        final int count=length/itemsize;
        return () -> new Iterator<>() {
            int i=0;
            public boolean hasNext(){return i<count;}
            public Object next(){if(!hasNext())throw new NoSuchElementException();return itemAt(i++*itemsize);}
        };
    }
    /** The view {@code array.__buffer__(flags)} gives when PyBUF_FORMAT is not asked for: format B over items of the array's width (a one-byte array: plain bytes), as CPython. */
    PyMemoryView withoutFormat(){
        fmt='B';
        if(itemsize>1){format="B";shape=new int[]{length/itemsize};}
        return this;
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
