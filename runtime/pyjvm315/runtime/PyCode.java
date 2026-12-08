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

final class PyCode {
    final String coName, coFilename; final long coFirstlineno;
    /** Class file for code created by compile(); null for function code objects. */
    byte[] classBytes; String mode="exec";
    /** The traceback entry this code object was made for (tb.tb_frame.f_code): co_positions() answers for that entry only. */
    PyTraceback shown;
    /** The function this code object is the __code__ of (argument counts, co_flags, co_varnames come from it); null otherwise. */
    PyFunction function;
    /** co_flags given to code.replace(co_flags=...) (types.coroutine); null when the flags come from the function. */
    Long flagsOverride;
    /** The constants of the code made from classBytes (ticket 14c): every exec of this code object loads the same objects, as CPython's co_consts. */
    private volatile java.util.concurrent.ConcurrentHashMap<String,Object> constants;
    java.util.concurrent.ConcurrentHashMap<String,Object> constants(){
        java.util.concurrent.ConcurrentHashMap<String,Object> c=constants;
        if(c==null){synchronized(this){c=constants;if(c==null)constants=c=new java.util.concurrent.ConcurrentHashMap<>();}}
        return c;
    }
    PyCode(String name,String filename,long firstlineno){this.coName=name;this.coFilename=filename;this.coFirstlineno=firstlineno;}
    /** Equal when made from the same function with the same name, position and flags (a replace() copy equals its original). */
    @Override public boolean equals(Object other){
        return other instanceof PyCode c && c.function==function && Objects.equals(c.flagsOverride,flagsOverride)
            && Objects.equals(c.coName,coName) && Objects.equals(c.coFilename,coFilename) && c.coFirstlineno==coFirstlineno && c.classBytes==classBytes;
    }
    @Override public int hashCode(){return Objects.hash(coName,coFilename,coFirstlineno,flagsOverride);}
    @Override public String toString(){return "<code object "+coName+">";}
}
