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

/** Method-call slot for PyMemoryView receivers (split out of PyRuntime.callMethod). */
final class PyMemoryViewMethods {
    static Object call(Object obj, String name, Object[] args) {
        PyMemoryView view=(PyMemoryView)obj;
        if(view.released()&&refusedWhenReleased(name))view.checkReleased();   // C1 ticket 9
        return switch(name) {
            case "tobytes" -> { requireArgs(name,args,0); yield new PyBytes(view.toByteArray()); }
            case "tolist" -> {
                requireArgs(name,args,0); ArrayList<Object> out=new ArrayList<>();
                if(view.multiDim())yield view.tolistMulti();   // pyJVM: ticket 20a, nested lists
                if(view.opaque()&&view.unionScalar())yield (long)view.unsignedAt(0);   // pyJVM: ticket 16, a union: format B on a 0-dim item
                if(view.opaque()&&view.narrow()){for(Object x:view)out.add(x);yield out;}   // pyJVM: ticket 16, an array of unions: the first byte of each item
                if(view.opaque())throw new PyException("NotImplementedError","memoryview: unsupported format "+view.format);   // pyJVM: ticket 16, a ctypes format
                if(view.itemsize==1&&view.fmt=='c'){for(Object x:view)out.add(new PyBytes(new byte[]{(byte)(long)(Long)x})); yield out;}   // pyJVM: ticket 16, format c gives bytes of length 1
                if(view.itemsize==1&&view.fmt=='b'){for(Object x:view){long v=(Long)x; out.add(v>127?v-256:v);} yield out;}   // pyJVM: ticket 16, format b is signed
                if(view.itemsize==1){for(Object x:view)out.add(x); yield out;}
                for(int i=0;i+view.itemsize<=view.length;i+=view.itemsize){
                    long v=0; for(int k=view.itemsize-1;k>=0;k--) v=(v<<8)|view.unsignedAt(i+k);
                    boolean signed=Character.isLowerCase(view.fmt);
                    if(signed&&view.itemsize<8){long sign=1L<<(8*view.itemsize-1); if((v&sign)!=0) v-=sign<<1;}
                    out.add(!signed&&view.itemsize==8&&v<0?new BigInteger(Long.toUnsignedString(v)):(Object)v);
                }
                yield out;
            }
            case "cast" -> {
                // only the integer formats of the struct module, in native (little endian) layout; one dimension
                if(args.length<1||args.length>2||!(args[0] instanceof String f))throw new PyException("TypeError","memoryview: format argument must be a string");
                int size=switch(f){case "b","B","c" -> 1; case "h","H" -> 2; case "i","I" -> 4; case "l","L","q","Q","n","N" -> 8;
                    default -> throw new PyException("ValueError","memoryview: destination format must be a native single character format prefixed with an optional '@'");};
                // pyJVM: ticket 16, region begins: CPython's order (contiguous, zeros with a shape, byte formats, then the multiple) and a shape argument
                if(!view.contiguous())throw new PyException("TypeError","memoryview: casts are restricted to C-contiguous views");
                // pyJVM: ticket 20a, region begins: CPython's memory_cast checks zeros, then the shape's type and rank, before the formats
                boolean zeros=view.shape==null&&view.length==0;   // zero_in_shape: a zero among the dimensions (a 0-dim view has none)
                if(view.shape!=null)for(int n:view.shape)if(n==0)zeros=true;
                if((args.length==2||view.ndim()!=1)&&zeros)throw new PyException("TypeError","memoryview: cannot cast view with zeros in shape or strides");
                List<?> given=null;
                if(args.length==2){
                    if(!(args[1] instanceof PyTuple||args[1] instanceof List<?>))throw new PyException("TypeError","shape must be a list or a tuple");
                    given=args[1] instanceof PyTuple t?t.items:(List<?>)args[1];
                    if(given.size()>64)throw new PyException("ValueError","memoryview: number of dimensions must not exceed 64");
                    if(view.ndim()!=1&&given.size()!=1)throw new PyException("TypeError","memoryview: cast must be 1D -> ND or ND -> 1D");
                }
                // pyJVM: ticket 20a, region ends
                boolean srcByte=view.unionScalar()||!view.opaque()&&(view.fmt=='b'||view.fmt=='B'||view.fmt=='c')&&view.itemsize==1;
                boolean dstByte=f.charAt(0)=='b'||f.charAt(0)=='B'||f.charAt(0)=='c';
                if(!srcByte&&!dstByte)throw new PyException("TypeError","memoryview: cannot cast between two non-byte formats");
                if(view.length%size!=0)throw new PyException("TypeError","memoryview: length is not a multiple of itemsize");
                int[] dims=null;
                if(given!=null){
                    dims=new int[given.size()];long product=size;   // pyJVM: ticket 20a, copy_shape starts the product at the itemsize (bytes)
                    for(int i=0;i<dims.length;i++){
                        if(!isIntLike(given.get(i)))throw new PyException("TypeError","memoryview.cast(): elements of shape must be integers");
                        BigInteger big=bigInt(given.get(i));   // pyJVM: ticket 20a (was a Number cast: True is an int too)
                        if(big.bitLength()>63)throw new PyException("OverflowError","Python int too large to convert to C ssize_t");   // pyJVM: ticket 20a, copy_shape's PyLong_AsSsize_t
                        if(big.signum()<=0)throw new PyException("ValueError","memoryview.cast(): elements of shape must be integers > 0");
                        long d=big.longValue();
                        if(d>Long.MAX_VALUE/product)throw new PyException("ValueError","memoryview.cast(): product(shape) > SSIZE_MAX");
                        dims[i]=(int)Math.min(d,Integer.MAX_VALUE);
                        product*=d;
                    }
                    if(product!=view.length)throw new PyException("TypeError","memoryview: product(shape) * itemsize != buffer size");
                    if(dims.length==0)throw new PyException("NotImplementedError","pyJVM: a cast to a zero-dimensional memoryview is not supported");   // pyJVM: ticket 20a, two or more dimensions are supported
                }
                PyMemoryView out=new PyMemoryView(view.source,view.start,view.length).derivedFrom(view).inheritReadOnly(view);   // pyJVM: ticket 16, inheritReadOnly
                out.fmt=f.charAt(0); out.itemsize=size; out.format=null; out.shape=dims!=null&&dims.length>1?dims:null; yield out;   // pyJVM: ticket 20a, a shape of two or more dimensions
                // pyJVM: ticket 16, region ends
            }
            case "toreadonly" -> {   // pyJVM: ticket 16 (3.13+): CPython's memory_toreadonly, a view of the same buffer that refuses writes
                if(args.length!=0)throw new PyException("TypeError","memoryview.toreadonly() takes no arguments ("+args.length+" given)");
                yield new PyMemoryView(view.source,view.start,view.length,view.step).derivedFrom(view).layoutFrom(view).markReadOnly();
            }
            case "__getitem__" -> { requireArgs(name,args,1); yield getitem(view,args[0]); }   // pyJVM: ticket 16 (probe F row 17), the dunder spellings of the operators
            case "__setitem__" -> { requireArgs(name,args,2); setitem(view,args[0],args[1]); yield null; }
            case "__len__" -> { requireArgs(name,args,0); yield len(view); }
            case "__enter__" -> { requireArgs(name,args,0); yield view; }
            case "__exit__" -> { view.release(); yield null; }
            case "release" -> { requireArgs(name,args,0); view.release(); yield null; }
            case "__buffer__" -> BufferProtocol.exportSelf(view,args);
            case "__release_buffer__" -> BufferProtocol.releaseSelf(view,args);
            case "hex" -> callMethod(new PyBytes(view.toByteArray()),"hex",args);
            default -> throw new PyException("AttributeError","'memoryview' object has no attribute '"+name+"'");
        };
    }

    /**
     * The methods CPython refuses on a released view (ValueError): those memoryview has on this lane, except release,
     * __exit__ and __release_buffer__. Any other name stays the AttributeError (count and index arrive in 3.14).
     */
    private static boolean refusedWhenReleased(String name){
        return switch(name){
            case "tobytes","tolist","cast","toreadonly","hex","__enter__","__buffer__","__getitem__","__setitem__","__len__" -> true;
            case "count","index" -> LangVersion.atLeast(3,14);
            default -> false;
        };
    }
}
