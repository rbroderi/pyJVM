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

/** Method-call slot for PyByteArray receivers (split out of PyRuntime.callMethod). */
final class PyByteArrayMethods {
    static Object call(Object obj, String name, Object[] args) {
        if (!SyncSupport.MT) return call0(obj, name, args);   // Q1b T12: with no other thread, the export check collects where it runs (PyByteArray.checkResize)
        PyByteArray bytes = (PyByteArray) obj;
        switch (name) {   // Q1b T12 round 1: the Python code an argument runs (__index__, an iterator, __buffer__) runs before the monitor, as CPython converts first; a view it drops is then collected by prepareResize
            case "append" -> { requireArgs(name, args, 1); int v = item(BufferProtocol.unwrapBytesArgs(name, args)[0]); bytes.prepareResize(); bytes.appendUnsigned(v); return null; }
            case "extend" -> { requireArgs(name, args, 1); bytes.appendAll(extendBytes(args[0])); return null; }   // appendAll prepares, then checks and appends under the monitor
            case "insert" -> {
                requireArgs(name, args, 2); args = BufferProtocol.unwrapBytesArgs(name, args);
                int index = asIndex(args[0]); int v = item(args[1]);
                bytes.prepareResize();
                synchronized (bytes) { insert(bytes, index, v); }
                return null;
            }
            // round 2: the dunder forms go to the operators without the outer monitor (they convert, prepare, then lock themselves), as the operator forms do
            case "__iadd__" -> { args = BufferProtocol.unwrapBytesArgs(name, args); BufferProtocol.slotArity(args,1,"",""); return iadd(bytes, args[0]); }
            case "__imul__" -> { args = BufferProtocol.unwrapBytesArgs(name, args); BufferProtocol.slotArity(args,1," ",""); return imul(bytes, BufferProtocol.countArg(args[0])); }
            case "__setitem__" -> { args = BufferProtocol.unwrapBytesArgs(name, args); BufferProtocol.slotArity(args,2," ","__setitem__ "); setitem(bytes, args[0], args[1]); return null; }
            case "__delitem__" -> { args = BufferProtocol.unwrapBytesArgs(name, args); BufferProtocol.slotArity(args,1,"",""); delitem(bytes, args[0]); return null; }
            default -> { }
        }
        if (bytes.exported() && resizes(name, args)) bytes.prepareResize();   // Q1b T12: the collection runs before the monitor is taken
        synchronized (obj) { return call0(obj, name, args); }
    }

    /** {@code ba.insert(index, value)} after the conversion: CPython clamps the index, then checks the exports. */
    private static void insert(PyByteArray bytes, int index, int value) {
        int size = bytes.data.size();
        if (index < 0) index = Math.max(0, index + size);
        else index = Math.min(index, size);
        bytes.checkResize();
        bytes.data.add(index, (byte) value);
    }

    /** Q1b T12: the methods that may change the size (their export check is in call0 or the PyRuntime operator they forward to). */
    private static boolean resizes(String name, Object[] args) {
        return switch (name) {
            case "append", "extend", "clear", "take_bytes", "pop", "remove", "insert", "__iadd__", "__imul__", "__delitem__" -> true;
            case "__setitem__" -> args.length > 0 && args[0] instanceof PySlice;
            default -> false;
        };
    }

    private static Object call0(Object obj, String name, Object[] args) {
        PyByteArray bytes=(PyByteArray)obj;
        if(!name.equals("join") && !name.equals("extend")) args=BufferProtocol.unwrapBytesArgs(name,args);   // PEP 688 exporters stay themselves (C1 ticket 9)
        return switch(name) {
            case "append" -> { requireArgs(name,args,1); bytes.appendUnsigned(item(args[0])); yield null; }
            case "extend" -> { requireArgs(name,args,1); if(!extendInPlace(bytes,args[0]))bytes.appendAll(extendBytes(args[0])); yield null; }   // Q1b T12: every item converted first, then one export check
            case "clear" -> { requireArgs(name,args,0); if(!bytes.data.isEmpty())bytes.checkResize(); bytes.data.clear(); yield null; }
            case "take_bytes" -> {
                if(!LangVersion.atLeast(3,15)) throw new PyException("AttributeError","'bytearray' object has no attribute 'take_bytes'");
                if(args.length>1)throw new PyException("TypeError","take_bytes expected at most 1 argument, got "+args.length);
                int size=bytes.data.size(), n=size;
                if(args.length==1&&args[0]!=null){
                    long k=asIndex(args[0]); if(k<0)k+=size;
                    if(k<0||k>size)throw new PyException("IndexError","index out of range");
                    n=(int)k;
                }
                bytes.checkResize();   // Q1b T12: measured on 3.15, also take_bytes(0)
                byte[] taken=new byte[n]; for(int i=0;i<n;i++)taken[i]=bytes.data.get(i);
                bytes.data.subList(0,n).clear();
                yield new PyBytes(taken);
            }
            case "copy" -> { requireArgs(name,args,0); yield new PyByteArray(bytes.toByteArray()); }
            case "reverse" -> { requireArgs(name,args,0); Collections.reverse(bytes.data); yield null; }
            case "pop" -> {
                if(args.length>1)throw new PyException("TypeError","pop expected at most 1 argument");
                if(bytes.data.isEmpty())throw new PyException("IndexError","pop from empty bytearray");
                int index=args.length==0?bytes.data.size()-1:normalizeIndex(asIndex(args[0]),bytes.data.size());
                bytes.checkResize();
                yield (long)(bytes.data.remove(index)&0xff);
            }
            case "remove" -> {
                requireArgs(name,args,1); int value=byteValue(args[0]); int found=-1;
                for(int i=0;i<bytes.data.size();i++)if((bytes.data.get(i)&0xff)==value){found=i;break;}
                if(found<0)throw new PyException("ValueError","value not found in bytearray");
                bytes.checkResize(); bytes.data.remove(found); yield null;
            }
            case "insert" -> {
                requireArgs(name,args,2); int index=asIndex(args[0]); int value=item(args[1]);
                insert(bytes,index,value); yield null;
            }
            case "decode" -> {
                if(args.length>2) throw new PyException("TypeError","decode() takes at most 2 arguments");
                String enc=args.length==0||args[0]==null?"utf-8":(String)args[0];
                String err=args.length<2||args[1]==null?"strict":(String)args[1];
                yield Codecs.decode(bytes.toByteArray(),enc,err);
            }
            case "hex" -> { requireArgs(name,args,0); yield bytesHex(bytes.toByteArray()); }
            case "find" -> binaryFind(bytes,args);
            case "rfind" -> binarySearch(bytes,args,true,false);
            case "index" -> binarySearch(bytes,args,false,true);
            case "rindex" -> binarySearch(bytes,args,true,true);
            case "partition" -> binaryPartition(bytes,args,false);
            case "rpartition" -> binaryPartition(bytes,args,true);
            case "count" -> binaryCount(bytes,args);
            case "startswith" -> binaryStartsEnds(bytes,args,true);
            case "endswith" -> binaryStartsEnds(bytes,args,false);
            case "replace" -> binaryReplace(bytes,args);
            case "split" -> binarySplit(bytes,args);
            case "join" -> { requireArgs(name,args,1); yield binaryJoin(bytes,args[0]); }
            case "translate" -> binaryTranslate(bytes,args);
            case "strip" -> binaryStrip(bytes,args,0);
            case "lstrip" -> binaryStrip(bytes,args,-1);
            case "rstrip" -> binaryStrip(bytes,args,1);
            case "lower" -> { requireArgs(name,args,0); yield binaryCase(bytes,"lower"); }
            case "upper" -> { requireArgs(name,args,0); yield binaryCase(bytes,"upper"); }
            case "capitalize" -> { requireArgs(name,args,0); yield binaryCase(bytes,"capitalize"); }
            case "title" -> { requireArgs(name,args,0); yield binaryCase(bytes,"title"); }
            case "swapcase" -> { requireArgs(name,args,0); yield binaryCase(bytes,"swapcase"); }
            case "__buffer__" -> BufferProtocol.exportSelf(bytes,args);   // PEP 688 (C1 ticket 9)
            case "__release_buffer__" -> BufferProtocol.releaseSelf(bytes,args);
            case "__iadd__" -> { BufferProtocol.slotArity(args,1,"",""); yield iadd(bytes,args[0]); }   // Q1b T6: in-place and item special methods as attributes
            case "__imul__" -> { BufferProtocol.slotArity(args,1," ",""); yield imul(bytes,BufferProtocol.countArg(args[0])); }
            case "__getitem__" -> { BufferProtocol.slotArity(args,1,"",""); yield getitem(bytes,args[0]); }
            case "__setitem__" -> { BufferProtocol.slotArity(args,2," ","__setitem__ "); setitem(bytes,args[0],args[1]); yield null; }
            case "__delitem__" -> { BufferProtocol.slotArity(args,1,"",""); delitem(bytes,args[0]); yield null; }
            default -> { Object seq=SeqDunders.call(bytes,name,args); yield seq!=MISSING?seq:BinaryMethods.call(bytes,name,args); }   // Q1b T6
        };
    }

    /**
     * Q1b T12: {@code ba.extend(list or tuple)} with no export: the items go straight in and a bad one undoes them, as
     * CPython converts every item before it resizes. False (nothing changed) for any other argument, an export, or an
     * item that could run Python code ({@code __index__}); {@link #extendBytes} then converts first.
     */
    private static boolean extendInPlace(PyByteArray bytes, Object arg) {
        List<?> items=arg instanceof List<?> l?l:arg instanceof PyTuple t?t.items:null;
        if(items==null||bytes.exported())return false;
        ArrayList<Byte> data=bytes.data;
        int n0=data.size(),n=items.size();
        try{
            for(int i=0;i<n;i++){
                Object x=items.get(i);
                if(x instanceof PyInstance){data.subList(n0,data.size()).clear();return false;}
                data.add((byte)item(x));
            }
        }catch(RuntimeException e){data.subList(n0,data.size()).clear();throw e;}
        return true;
    }

    /** Q1b T12: the bytes {@code extend} appends, all converted before the export check (CPython builds them first, so a bad item or an exhausted iterator comes before the BufferError, and a bad item appends nothing). */
    private static byte[] extendBytes(Object arg) {
        byte[] ex=BufferProtocol.copyOr(arg,"can't set bytearray slice from ","");   // PEP 688 (C1 ticket 9)
        if(ex!=null)return ex;
        Object raw=NativeSubclass.unwrap(arg);
        if(raw instanceof PyBytes||raw instanceof PyByteArray)return ((PyByteSequence)raw).toByteArray();   // a buffer, as in CPython (not the items a subclass's __iter__ gives)
        if(raw instanceof PyMemoryView||ArrayModule.asArray(raw)!=null){   // Q1 T3: a memoryview or an array is a buffer: its bytes, not the items iteration gives
            try{return IoUtil.bytesLike(raw);}catch(PyException e){if(e.typeName.equals("BufferError"))throw new PyException("TypeError","can't set bytearray slice from "+typeName(raw));throw e;}
        }
        Iterable<?> items;
        try{items=iterable(arg);}catch(PyException e){if(e.typeName.equals("TypeError")&&!(arg instanceof PyInstance))throw new PyException("TypeError","can't extend bytearray with "+typeName(arg));throw e;}
        int hint=arg instanceof List<?> l?l.size():arg instanceof PyTuple t?t.items.size():16;   // a list or tuple: one buffer of its size
        byte[] out=new byte[hint];int n=0;
        for(Object x:items){int v=item(x);if(n==out.length)out=Arrays.copyOf(out,Math.max(16,n*2));out[n++]=(byte)v;}
        return n==out.length?out:Arrays.copyOf(out,n);
    }

    /** An item of append, insert and extend: bytearray's own range text ({@code byte}, not {@code bytes}). */
    private static int item(Object v) {
        try{return byteValue(v);}
        catch(PyException e){if(e.typeName.equals("ValueError")&&"bytes must be in range(0, 256)".equals(e.getMessage()))throw new PyException("ValueError","byte must be in range(0, 256)");throw e;}
    }
}
