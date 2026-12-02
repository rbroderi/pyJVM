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

final class BuiltinBoundMethod {
    final Object self;
    final String name;
    BuiltinBoundMethod(Object self, String name){this.self=self;this.name=name;}
    // CPython compares a bound builtin's __self__ by identity: [].append != [].append for two equal lists (C1 ticket 17)
    @Override public boolean equals(Object o){return o instanceof BuiltinBoundMethod r && self==r.self && java.util.Objects.equals(name,r.name);}
    @Override public int hashCode(){return 31*System.identityHashCode(self)+name.hashCode();}
    @Override public String toString(){return "BuiltinBoundMethod["+"self="+self+", "+"name="+name+"]";}
}
