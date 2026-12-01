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

/** Method-call slot for PyBytes receivers (split out of PyRuntime.callMethod). */
final class PyBytesMethods {
    static Object call(Object obj, String name, Object[] args) {
        PyBytes bytes=(PyBytes)obj;
        if(!name.equals("join")) args=BufferProtocol.unwrapBytesArgs(name,args);   // PEP 688 exporters stay themselves (C1 ticket 9)
        return switch(name) {
            case "decode" -> {
                if(args.length>2) throw new PyException("TypeError","decode() takes at most 2 arguments");
                String enc=args.length==0||args[0]==null?"utf-8":(String)args[0];
                String err=args.length<2||args[1]==null?"strict":(String)args[1];
                yield Codecs.decode(bytes.data,enc,err);
            }
            case "hex" -> { requireArgs(name,args,0); yield bytesHex(bytes.data); }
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
            case "translate" -> {   // CPython's bytes.translate reads a bytes-subclass table or delete by type, anything else through its buffer (measured 3.13-3.15, C1 ticket 9)
                Object[] own=args;
                for(int i=0;i<args.length;i++)if(args[i] instanceof PyInstance p&&p.payload instanceof PyBytes raw){if(own==args)own=args.clone();own[i]=raw;}
                args=own;
                yield binaryTranslate(bytes,args);
            }
            case "strip" -> binaryStrip(bytes,args,0);
            case "lstrip" -> binaryStrip(bytes,args,-1);
            case "rstrip" -> binaryStrip(bytes,args,1);
            case "lower" -> { requireArgs(name,args,0); yield binaryCase(bytes,"lower"); }
            case "upper" -> { requireArgs(name,args,0); yield binaryCase(bytes,"upper"); }
            case "capitalize" -> { requireArgs(name,args,0); yield binaryCase(bytes,"capitalize"); }
            case "title" -> { requireArgs(name,args,0); yield binaryCase(bytes,"title"); }
            case "swapcase" -> { requireArgs(name,args,0); yield binaryCase(bytes,"swapcase"); }
            case "__buffer__" -> BufferProtocol.exportSelf(bytes,args);   // PEP 688; bytes has no __release_buffer__ (C1 ticket 9)
            default -> BinaryMethods.call(bytes,name,args);
        };
    }
}
