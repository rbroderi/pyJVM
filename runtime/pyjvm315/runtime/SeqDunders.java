// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import static pyjvm315.runtime.PyRuntime.*;

import java.util.List;

/**
 * Q1b T6: the sequence special methods of list and bytearray called as attributes ({@code l.__len__()},
 * {@code ba.__add__(b'x')}), each forwarding to the operator that already works. {@code call} answers MISSING for any other name.
 */
final class SeqDunders {
    private SeqDunders() {}

    static Object call(Object self, String name, Object[] args) {
        switch (name) {
            case "__len__": case "__iter__": BufferProtocol.slotArity(args, 0, "", ""); return name.equals("__len__") ? len(self) : iter(self);
            case "__contains__": BufferProtocol.slotArity(args, 1, "", ""); return contains(self, args[0]);
            case "__add__": {   // a slot wrapper never tries the other operand's __radd__
                BufferProtocol.slotArity(args, 1, "", "");
                Object other = NativeSubclass.unwrap(args[0]);
                if (self instanceof List<?>) {
                    if (!(other instanceof List<?>)) throw new PyException("TypeError", "can only concatenate list (not \"" + typeName(other) + "\") to list");
                } else if (!(other instanceof PyByteSequence) && ArrayModule.asArray(other) == null) {
                    throw new PyException("TypeError", "can't concat " + typeName(other) + " to bytearray");
                }
                return add(self, other);
            }
            case "__mul__": BufferProtocol.slotArity(args, 1, "", ""); return mul(self, BufferProtocol.countArg(args[0]));
            case "__rmul__": BufferProtocol.slotArity(args, 1, "", ""); return mul(BufferProtocol.countArg(args[0]), self);
            case "__reversed__": if (!(self instanceof List<?>)) return MISSING; BufferProtocol.slotArity(args, 0, "", ""); return reversed(self);
            case "__eq__": case "__ne__": case "__lt__": case "__le__": case "__gt__": case "__ge__": {
                BufferProtocol.slotArity(args, 1, "", "");
                Object other = NativeSubclass.unwrap(args[0]);   // a list or bytes subclass instance compares by its payload
                boolean same = self instanceof List<?> ? other instanceof List<?> : other instanceof PyByteSequence || ArrayModule.asArray(other) != null;
                if (!same || other instanceof PyMemoryView released && released.released()) return NOT_IMPLEMENTED;
                if (!(self instanceof List<?>) && !(other instanceof PyByteSequence)) other = new PyBytes(ArrayModule.asArray(other).toByteArray());   // an array compares by its buffer
                return switch (name) {
                    case "__eq__" -> eq(self, other);
                    case "__ne__" -> ne(self, other);
                    case "__lt__" -> lt(self, other);
                    case "__le__" -> le(self, other);
                    case "__gt__" -> gt(self, other);
                    default -> ge(self, other);
                };
            }
            default: return MISSING;
        }
    }
}
