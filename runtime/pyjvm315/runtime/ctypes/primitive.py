# SPDX-License-Identifier: MIT
# From PyPy release-pypy3.12-v8.1.1, lib_pypy/_ctypes/primitive.py; modified for pyJVM, see PATCHES.md
from _pyjvm_rawffi import alt as _ffi  # pyJVM: _rawffi is _pyjvm_rawffi (plan 1.5)
import _pyjvm_rawffi as _rawffi  # pyJVM: same
import weakref
import sys

import math
import operator

from _ctypes._lane import GE314, GE315  # pyJVM: the language lanes

SIMPLE_TYPE_CHARS = "cbBhHiIlLdfguzZqQPXOv?"

from _ctypes.basics import (
    _CData, _CDataMeta, cdata_from_address, CArgObject, sizeof,
    _ctypes_property)
from _ctypes import basics as _basics  # pyJVM: the error texts (text_*) are in basics
from _ctypes.builtin import ConvMode
from _ctypes.array import Array, byteorder
from _ctypes.pointer import _Pointer, as_ffi_pointer

class NULL(object):
    pass
NULL = NULL()

TP_TO_DEFAULT = {
        'c': 0,
        'u': 0,
        'b': 0,
        'B': 0,
        'h': 0,
        'H': 0,
        'i': 0,
        'I': 0,
        'l': 0,
        'L': 0,
        'q': 0,
        'Q': 0,
        'f': 0.0,
        'd': 0.0,
        'g': 0.0,
        'P': None,
        # not part of struct
        'O': NULL,
        'z': None,
        'Z': None,
        '?': False,
        'v': 0,
        's': None,  # pyJVM: 3.14+ code 's' (a char* held inline), plan 11
}

if sys.platform == 'win32':
    TP_TO_DEFAULT['X'] = NULL

DEFAULT_VALUE = object()

# pyJVM: py_object values are ids of the primitive module's table (plan 1.5), not a list of weak references here
_PMASK = (1 << (8 * _rawffi.sizeof('P'))) - 1  # pyJVM: an integer address is stored modulo the pointer width, as CPython does

_CPARAM_LITERAL = ''.join(chr(c) for c in range(32, 127) if chr(c) not in "'\\")  # pyJVM: is_literal_char of callproc.c (not the quote and the backslash), for the 'c' cparam repr


# pyJVM: ticket 11, region begins: every line from here to the next "region ends" marker is added (the cparam helpers)
def _mark_cparam(res, tag):
    "pyJVM: from_param returns the instance itself (the package's callers need one); the mark gives it CPython's cparam repr"
    res.__dict__['_cparam'] = tag
    return res


_cparam_classes = {}


def _cparam_class(cls):
    "the class of a from_param result for c_char_p / c_wchar_p: those classes' __repr__ (in Lib/ctypes) would hide the mark"
    try:
        return _cparam_classes[cls]
    except KeyError:
        pass
    def __repr__(self):
        return _cparam_repr(self, self.__dict__['_cparam'])
    sub = type(cls)('CArgObject', (cls,), {'__module__': '_ctypes', '__repr__': __repr__})  # CPython's name for a from_param result
    _cparam_classes[cls] = sub
    return sub


def _cparam_new(cls, tag, *args):
    "an instance of cls (for 'z' and 'Z', of a private subclass) with the mark of a from_param result"
    if cls._type_ in 'zZ':
        cls = _cparam_class(cls)
    return _mark_cparam(cls(*args), tag)


def _cparam_repr(self, tag):
    "callproc.c PyCArg_repr"
    if tag == 'none':
        return 'None'
    if tag in 'bBhHiIlLqQ':
        v = self.value  # pyJVM: the logical value (a byte-swapped type's buffer holds the swapped one)
        bits = 8 * _rawffi.sizeof(tag)
        if v >= 1 << (bits - 1):
            v -= 1 << bits
        return "<cparam '%s' (%d)>" % (tag, v)
    if tag in 'df':
        return "<cparam '%s' (%r)>" % (tag, float(self.value))  # pyJVM: the logical value
    if tag == 'c':
        c = self._buffer[0]
        c = c[0] if isinstance(c, bytes) else c
        if chr(c) in _CPARAM_LITERAL:
            return "<cparam 'c' ('%s')>" % chr(c)
        return "<cparam 'c' ('\\x%02x')>" % c
    if tag in 'zZP':
        p = self._buffer[0] & _PMASK
        return "<cparam '%s' (%s)>" % (tag, _pointer_text(p))
    return "<cparam '%s' at %s>" % (tag, _pointer_text(id(self), True))


def _pointer_text(p, is_id=False):
    "C's %p as PyUnicode_FromFormat prints it: 0x plus the digits the platform's printf gives (an id is shown as a 12-digit user-space address on Linux)"
    if sys.platform == 'win32':
        return '0x%016X' % p
    return '0x%012x' % p if is_id else '0x%x' % p
# pyJVM: ticket 11, region ends

def swap_bytes(value, sizeof, typeof, get_or_set):
    def swap_2():
        return ((value >> 8) & 0x00FF) | ((value << 8) & 0xFF00)

    def swap_4():
        return ((value & 0x000000FF) << 24) | \
               ((value & 0x0000FF00) << 8) | \
               ((value & 0x00FF0000) >> 8) | \
               ((value >> 24) & 0xFF)

    def swap_8():
        return ((value & 0x00000000000000FF) << 56) | \
               ((value & 0x000000000000FF00) << 40) | \
               ((value & 0x0000000000FF0000) << 24) | \
               ((value & 0x00000000FF000000) << 8) | \
               ((value & 0x000000FF00000000) >> 8) | \
               ((value & 0x0000FF0000000000) >> 24) | \
               ((value & 0x00FF000000000000) >> 40) | \
               ((value >> 56) & 0xFF)

    def swap_double_float(typ):
        from struct import pack, unpack
        if get_or_set == 'set':
            if sys.byteorder == 'little':
                st = pack(''.join(['>', typ]), value)
            else:
                st = pack(''.join(['<', typ]), value)
            return unpack(typ, st)[0]
        else:
            packed = pack(typ, value)
            if sys.byteorder == 'little':
                st = unpack(''.join(['>', typ]), packed)
            else:
                st = unpack(''.join(['<', typ]), packed)
            return st[0]

    if typeof in ('c_float', 'c_float_le', 'c_float_be'):
        return swap_double_float('f')
    elif typeof in ('c_double', 'c_double_le', 'c_double_be'):
        return swap_double_float('d')
    else:
        if sizeof == 2:
            return swap_2()
        elif sizeof == 4:
            return swap_4()
        elif sizeof == 8:
            return swap_8()

# pyJVM: ticket 11, region begins: every line from here to the next "region ends" marker is added or rewritten (value helpers and the from_param functions)
def _wrap_int(tp, v):
    "the C cast of a Python int to the integer code tp (b B h H i I l L q Q): modulo the width, signed for the lowercase codes"
    bits = 8 * _rawffi.sizeof(tp)
    v &= (1 << bits) - 1
    if tp in 'bhilq' and v >= 1 << (bits - 1):
        v -= 1 << bits
    return v


class _KeepBytes(bytes):
    "pyJVM: the _objects of a c_char_p: CPython shows the bytes themselves; the NUL-terminated copy rides along as .array"


def _own_bytes(value):
    "an owned NUL-terminated copy of a bytes value (CPython: the keep-alive of z_set); returns (copy, keeper)"
    array = _rawffi.Array('c')(len(value) + 1, value)
    keeper = _KeepBytes(value)
    keeper.array = array
    return array, keeper


def _own_text(value):
    "an owned NUL-terminated copy of a str value (CPython: Z_set); returns the copy, which is also the _objects"
    return _rawffi.Array('u')(len(value) + 1, value)


def _float_arg(value):
    "PyFloat_AsDouble: __float__, then __index__"
    if isinstance(value, float):
        return value
    tp = type(value)
    if isinstance(value, int):
        return _int_to_float(value)  # pyJVM: ticket 21
    f = getattr(tp, '__float__', None)
    if f is not None:
        return f(value)
    i = getattr(tp, '__index__', None)
    if i is not None:
        return _int_to_float(i(value))  # pyJVM: ticket 21
    raise TypeError("must be real number, not %s" % _basics.text_tp_name(value))


def _int_to_float(value):  # pyJVM: ticket 21, PyLong_AsDouble (test_numbers.test_float_overflow)
    "PyLong_AsDouble: an int beyond the double range raises (the runtime's float() of one still gives inf)"  # pyJVM: ticket 21
    result = float(value)  # pyJVM: ticket 21
    if result in (_INF, -_INF):  # pyJVM: ticket 21
        raise OverflowError("int too large to convert to float")  # pyJVM: ticket 21
    return result  # pyJVM: ticket 21


_INF = float('inf')  # pyJVM: ticket 21


_FLT_OVERFLOW = 3.4028235677973366e+38  # the rounding midpoint above FLT_MAX: C's (float) cast gives inf from here


_NO_PARAM = object()


def generic_xxx_p_from_param(cls, value):
    "c_char_p.from_param / c_wchar_p.from_param / c_void_p.from_param: None, an instance, text of the right kind"
    tp = cls._type_
    if value is None:  # pyJVM: ticket 14, None itself, as CPython (function.py passes it as NULL)
        return None
    if isinstance(value, _SimpleCData) and type(value)._type_ in 'zZP':
        return value
    return _NO_PARAM  # pyJVM: ticket 14, not handled here (was None)


def _fallback(cls, value, typename):
    "the end of the from_param of c_char_p, c_wchar_p, c_void_p: _as_parameter_, else the error"
    try:
        param = value._as_parameter_
    except AttributeError:
        raise TypeError(_basics.text_from_param_cannot(value, typename)) from None
    return cls.from_param(param)


def from_param_char_p(cls, value):
    "used by c_char_p and c_wchar_p subclasses"
    tp = cls._type_
    res = generic_xxx_p_from_param(cls, value)
    if res is not _NO_PARAM:  # pyJVM: ticket 14, was 'is not None'
        return res
    if tp == 'z' and isinstance(value, bytes) or tp == 'Z' and isinstance(value, str):
        return _src_bytes(_cparam_new(cls, tp, value), value)  # pyJVM: ticket 14, the call passes the bytes themselves
    if isinstance(value, (Array, _Pointer)) and '_is_byref' not in value.__dict__:  # pyJVM: a byref is no array or pointer for CPython
        from ctypes import c_char, c_byte, c_wchar
        if type(value)._type_ in [c_char, c_byte, c_wchar]:
            return value
    return _fallback(cls, value, 'c_char_p' if tp == 'z' else 'c_wchar_p')


def from_param_void_p(cls, value):
    "used by c_void_p subclasses"
    from _ctypes.function import CFuncPtr
    res = generic_xxx_p_from_param(cls, value)
    if res is not _NO_PARAM:  # pyJVM: ticket 14, was 'is not None'
        return res
    if '_is_byref' in getattr(value, '__dict__', ()):  # pyJVM: byref's result is accepted as it is
        return value
    if isinstance(value, int):
        return _mark_cparam(cls(value), 'P')
    if isinstance(value, bytes):  # pyJVM: amendment C5, an owned NUL-terminated copy that the result keeps alive
        array, keeper = _own_bytes(value)
        res = cls()
        res._buffer[0] = array.buffer
        res._objects = keeper
        return _src_bytes(_mark_cparam(res, 'z'), value)  # pyJVM: ticket 14, the call passes the bytes themselves
    if isinstance(value, str):
        array = _own_text(value)
        res = cls()
        res._buffer[0] = array.buffer
        res._objects = array
        return _mark_cparam(res, 'Z')
    if isinstance(value, Array):
        return value
    if isinstance(value, (_Pointer, CFuncPtr)):
        res = cls.from_address(value._buffer.buffer)  # pyJVM: ticket 14, a view of value's memory
        res.__dict__['_keep_param'] = value  # pyJVM: ticket 14, CPython's cparam holds value (parg->obj)
        return res  # pyJVM: ticket 14
    return _fallback(cls, value, 'c_void_p')


# pyJVM: ticket 14: a 'z' from_param result of a bytes value names it, and the call passes that bytes object with the
# pyJVM: ticket 14: char_p type, so its NUL-terminated copy lives as long as the object (_pyjvm_rawffi ties it to it),
# pyJVM: ticket 14: as CPython's pointer into the object's own buffer stays valid while the caller holds the object
def _src_bytes(res, value):  # pyJVM: ticket 14
    if type(value) is bytes:  # pyJVM: ticket 14
        res.__dict__['_src_bytes_'] = value  # pyJVM: ticket 14
    return res  # pyJVM: ticket 14

FROM_PARAM_BY_TYPE = {
    'z': from_param_char_p,
    'Z': from_param_char_p,
    'P': from_param_void_p,
    }
# pyJVM: ticket 11, region ends

CTYPES_TO_PEP3118_TABLE = {
    'i': {2: 'h', 4: 'i', 8: 'q'},
    'I': {2: 'H', 4: 'I', 8: 'Q'},
    'l': {4: 'l', 8: 'q'},
    'L': {4: 'L', 8: 'Q'},
    '?': {1: '?', 2: 'h', 4: 'l', 8: 'q'},
}

# pyJVM: ticket 11, region begins: every line from here to the next "region ends" marker is added or rewritten (type checks, getters and setters per code)
_INT_CODES = 'bBhHiIlLqQ'
_SWAP_NAMES = {'f': 'c_float', 'd': 'c_double'}  # pyJVM: swap_bytes tells floats by name; a subclass has another name


def _simple_code(name, dct, bases):
    "PyCSimpleType_new: the checks of the _type_ attribute (the texts per lane and OS are basics.text_*)"
    try:
        tp = dct['_type_']
    except KeyError:
        for base in bases:
            if hasattr(base, '_type_'):
                tp = base._type_
                break
        else:
            raise AttributeError(_basics.text_no_type())
    if tp == 'abstract':
        if name == '_SimpleCData' and '_type_' in dct:
            return 'i'
        raise AttributeError(_basics.text_no_type())
    if not isinstance(tp, str):
        raise TypeError(_basics.text_type_not_str())
    if len(tp) != 1:
        if GE315:
            raise AttributeError(_basics.text_bad_type_code())
        raise ValueError(_basics.text_type_not_one_char())
    if tp not in _basics.TEXT_SIMPLE_CODES:
        if not GE314 and tp == 'X':
            raise ValueError(_basics.text_type_not_supported(tp))
        raise AttributeError(_basics.text_bad_type_code())
    return tp


def _value_property(getter, setter):
    return _ctypes_property(getter, setter, _basics.text_del_value())


# pyJVM: ticket 11, region ends (the metaclass below keeps PyPy's structure; its setters and getters per code, the swapped types and from_param are ticket 11's)
class PyCSimpleType(_CDataMeta):  # pyJVM: CPython's metaclass name (alias SimpleType below)
    __module__ = '_ctypes'  # pyJVM: __module__ as CPython's _ctypes types report it
    def __new__(self, name, bases, dct):
        tp = _simple_code(name, dct, bases)
        default = TP_TO_DEFAULT[tp]
        rawtp = 'P' if tp == 's' else tp  # pyJVM: 's' (3.14+) is an inline char buffer of pointer size
        ffiarray = _rawffi.Array(rawtp)
        result = type.__new__(self, name, bases, dct)
        result._ffiargshape_ = rawtp
        result._ffishape_ = rawtp
        result._fficompositesize_ = None
        result._ffiarray = ffiarray
        if tp in CTYPES_TO_PEP3118_TABLE:
            pep_code = CTYPES_TO_PEP3118_TABLE[tp][_rawffi.sizeof(tp)]
        else:
            pep_code = tp
        result._format = byteorder[sys.byteorder] + pep_code
        # pyJVM: ticket 11, region begins: the getter and setter of every code below are rewritten (to "region ends")
        if tp == 'z':
            # c_char_p
            def _getvalue(self):
                addr = self._buffer[0]
                if addr == 0:
                    return None
                else:
                    return _rawffi.charp2string(addr)

            def _setvalue(self, value):
                objects = None
                if isinstance(value, bytes):
                    array, objects = _own_bytes(value)
                    value = array.buffer
                elif value is None:
                    value = 0
                elif isinstance(value, int):
                    value &= _PMASK
                else:
                    raise TypeError(_basics.text_z_type(value))
                self._buffer[0] = value
                self._objects = objects
            result.value = _value_property(_getvalue, _setvalue)
            result._ffiargtype = _ffi.types.Pointer(_ffi.types.char)

        elif tp == 'Z':
            # c_wchar_p
            def _getvalue(self):
                addr = self._buffer[0]
                if addr == 0:
                    return None
                else:
                    return _rawffi.wcharp2unicode(addr)

            def _setvalue(self, value):
                objects = None
                if isinstance(value, str):
                    objects = _own_text(value)
                    value = objects.buffer
                elif value is None:
                    value = 0
                elif isinstance(value, int):
                    value &= _PMASK
                else:
                    raise TypeError(_basics.text_Z_type(value))
                self._buffer[0] = value
                self._objects = objects
            result.value = _value_property(_getvalue, _setvalue)
            result._ffiargtype = _ffi.types.Pointer(_ffi.types.unichar)

        elif tp == 'P':
            # c_void_p

            def _getvalue(self):
                addr = self._buffer[0]
                if addr == 0:
                    return None
                return addr

            def _setvalue(self, value):
                if value is None:
                    value = 0
                elif isinstance(value, int):
                    value &= _PMASK
                else:
                    raise TypeError(_basics.text_P_type())
                self._buffer[0] = value
            result.value = _value_property(_getvalue, _setvalue)

        elif tp == 'u':
            def _setvalue(self, val):
                if not isinstance(val, str):
                    raise TypeError(_basics.text_wchar_not_str(val))
                if len(val) != 1:
                    raise TypeError(_basics.text_wchar_length(val))
                if _basics._WINDOWS and ord(val) > 0xFFFF:
                    raise TypeError(_basics.text_wchar_unconvertible(val))
                self._buffer[0] = val
            def _getvalue(self):
                return self._buffer[0]
            result.value = _value_property(_getvalue, _setvalue)

        elif tp == 'c':
            def _setvalue(self, val):
                if isinstance(val, (bytes, bytearray)):
                    if len(val) != 1:
                        raise TypeError(_basics.text_char_error(val))
                    val = bytes(val)
                elif isinstance(val, int):
                    if not 0 <= val < 256:
                        raise TypeError(_basics.text_char_range())
                    val = bytes([val])
                else:
                    raise TypeError(_basics.text_char_error(val))
                self._buffer[0] = val
            def _getvalue(self):
                return self._buffer[0]
            result.value = _value_property(_getvalue, _setvalue)

        elif tp == 'O':
            def _setvalue(self, val):
                self._buffer[0] = _rawffi.handle_of(val)
                self._objects = val
            def _getvalue(self):
                return _rawffi.object_of(self._buffer[0])
            result.value = _value_property(_getvalue, _setvalue)

        elif tp == 's':
            size = _rawffi.sizeof('P')
            def _chars(self):
                return _rawffi.Array('c').fromaddress(self._buffer.buffer, size)
            def _setvalue(self, val):
                if not isinstance(val, bytes):
                    raise TypeError(_basics.text_s_type(val))
                if len(val) > size:
                    raise ValueError(_basics.text_s_long(len(val), size))
                chars = _chars(self)
                data = val + b'\0' * (size - len(val))
                for i in range(size):
                    chars[i] = data[i:i + 1]
            def _getvalue(self):
                raw = _rawffi.charp2rawstring(self._buffer.buffer, size)
                return raw.split(b'\0', 1)[0]
            result.value = _value_property(_getvalue, _setvalue)

        elif tp == 'X':
            from ctypes import WinDLL
            # Use WinDLL("oleaut32") instead of windll.oleaut32
            # because the latter is a shared (cached) object; and
            # other code may set their own restypes. We need out own
            # restype here.
            oleaut32 = WinDLL("oleaut32")
            import ctypes
            SysAllocStringLen = oleaut32.SysAllocStringLen
            SysStringLen = oleaut32.SysStringLen
            SysFreeString = oleaut32.SysFreeString
            if ctypes.sizeof(ctypes.c_void_p) == 4:
                ptype = ctypes.c_int
            else:
                ptype = ctypes.c_longlong
            SysAllocStringLen.argtypes=[ptype, ctypes.c_uint]
            SysAllocStringLen.restype = ptype
            SysStringLen.argtypes=[ptype]
            SysStringLen.restype = ctypes.c_uint
            SysFreeString.argtypes=[ptype]
            def _getvalue(self):
                addr = self._buffer[0]
                if addr == 0:
                    return None
                else:
                    size = SysStringLen(addr)
                    return _rawffi.wcharp2rawunicode(addr, size)

            def _setvalue(self, value):
                if isinstance(value, (str, bytes)):
                    if isinstance(value, bytes):
                        value = value.decode(ConvMode.encoding,
                                             ConvMode.errors)
                    array = _rawffi.Array('u')(len(value)+1, value)
                    value = SysAllocStringLen(array.buffer, len(value))
                elif value is None:
                    value = 0
                if self._buffer[0]:
                    SysFreeString(self._buffer[0])
                self._buffer[0] = value
            result.value = _value_property(_getvalue, _setvalue)

        elif tp == '?':  # regular bool
            def _getvalue(self):
                return bool(self._buffer[0])
            def _setvalue(self, value):
                self._buffer[0] = bool(value)
            result.value = _value_property(_getvalue, _setvalue)

        elif tp == 'v': # VARIANT_BOOL type
            def _getvalue(self):
                return bool(self._buffer[0])
            def _setvalue(self, value):
                if value:
                    self._buffer[0] = -1 # VARIANT_TRUE
                else:
                    self._buffer[0] = 0  # VARIANT_FALSE
            result.value = _value_property(_getvalue, _setvalue)

        elif tp in _INT_CODES:
            def _getvalue(self):
                return self._buffer[0]
            def _setvalue(self, value, tp=tp):
                try:  # pyJVM: the text names a _ctypes type with its module, as CPython's tp_name does
                    value = operator.index(value)
                except TypeError:
                    if type(value).__module__ == '_ctypes':
                        raise TypeError("'%s' object cannot be interpreted as an integer" % _basics.text_tp_name(value)) from None
                    raise
                self._buffer[0] = _wrap_int(tp, value)
            result.value = _value_property(_getvalue, _setvalue)

        elif tp in 'fdg':
            def _getvalue(self):
                return self._buffer[0]
            def _setvalue(self, value, tp=tp):
                value = _float_arg(value)
                if tp == 'f' and abs(value) >= _FLT_OVERFLOW and value - value == 0:  # a finite float too big for a float: C's cast gives inf
                    value = math.copysign(math.inf, value)
                self._buffer[0] = value
            result.value = _value_property(_getvalue, _setvalue)
        # pyJVM: ticket 11, region ends

        # make pointer-types compatible with the _ffi fast path
        if result._is_pointer_like():
            def _as_ffi_pointer_(self, ffitype):
                return as_ffi_pointer(self, ffitype)
            result._as_ffi_pointer_ = _as_ffi_pointer_
        if tp == 'c' or tp in 'bB' or (tp == '?' and GE314):  # pyJVM: nothing to swap: the type is its own __ctype_be__ and __ctype_le__
            if name[-3:] not in ('_le', '_be'):
                result.__ctype_be__ = result
                result.__ctype_le__ = result
        elif tp in 'hHiIlLqQfd' and name[-3:] not in ('_le', '_be') and name != '_SimpleCData':  # pyJVM: only the codes CPython has swapped accessors for
            if sys.byteorder == 'big':
                name += '_le'
                swapped = self.__new__(self, name, bases, dct)
                result.__ctype_le__ = swapped
                result.__ctype_be__ = result
                swapped.__ctype_be__ = result
                swapped.__ctype_le__ = swapped
                swapped._format = '<' + pep_code
            else:
                name += '_be'
                swapped = self.__new__(self, name, bases, dct)
                result.__ctype_be__ = swapped
                result.__ctype_le__ = result
                swapped.__ctype_le__ = result
                swapped.__ctype_be__ = swapped
                swapped._format = '>' + pep_code
            from _ctypes import sizeof
            # pyJVM: ticket 11, region begins: the swapped accessors wrap signed integers (to "region ends")
            def _getval(self):
                v = swap_bytes(self._buffer[0], sizeof(self), _SWAP_NAMES.get(tp, name), 'get')
                return _wrap_int(tp, v) if tp in _INT_CODES else v
            def _setval(self, value):
                d = result()
                d.value = value
                v = swap_bytes(d.value, sizeof(self), _SWAP_NAMES.get(tp, name), 'set')
                self._buffer[0] = _wrap_int(tp, v) if tp in _INT_CODES else v
            swapped.value = _value_property(_getval, _setval)
            # pyJVM: ticket 11, region ends

        return result

    from_address = cdata_from_address

    # pyJVM: ticket 11, region begins: from_param to the end of the class are changed (cparam marks, _NO_PARAM, abstract text, __init__, __repr__, __bool__)
    def from_param(self, value):
        if isinstance(value, self):
            return value
        tp = self._type_
        if tp == 'abstract':
            raise TypeError(_basics.text_abstract_class())
        from_param_f = FROM_PARAM_BY_TYPE.get(tp)
        if from_param_f:
            return from_param_f(self, value)
        try:
            res = self(value)
        except (TypeError, ValueError):
            param = getattr(value, '_as_parameter_', _NO_PARAM)
            if param is _NO_PARAM:
                raise
            return self.from_param(param)
        return _mark_cparam(res, tp)

    def _CData_output(self, resbuffer, base=None, index=-1):
        output = super(SimpleType, self)._CData_output(resbuffer, base, index)
        if self.__bases__[0] is _SimpleCData:
            return output.value
        return output

    def _sizeofinstances(self):
        return _rawffi.sizeof(self._type_)

    def _alignmentofinstances(self):
        return _rawffi.alignment(self._type_)

    def _is_pointer_like(self):
        return self._type_ in "sPzUZXO"

    def _getformat(self):
        return self._format

SimpleType = PyCSimpleType  # pyJVM: the in-package name


class _SimpleCData(_CData, metaclass=SimpleType):
    __module__ = '_ctypes'  # pyJVM: __module__ as CPython's _ctypes types report it
    _type_ = 'abstract'

    def __init__(self, *args, **kwds):  # pyJVM: Simple_init, any keywords are ignored
        if type(self)._type_ == 'abstract':
            raise TypeError(_basics.text_abstract_class())
        if len(args) > 1:
            raise TypeError(_basics.text_init_args(len(args)))
        if not hasattr(self, '_buffer'):
            self._buffer = self._ffiarray(1, autofree=True)
        if args:
            self.value = args[0]
    _init_no_arg_ = __init__

    def _ensure_objects(self):
        # No '_objects' is the common case for primitives.  Examples
        # where there is an _objects is if _type in 'zZP', or if
        # self comes from 'from_buffer(buf)'.  See module/test_lib_pypy/
        # ctypes_test/test_buffers.py: test_from_buffer_keepalive.
        return getattr(self, '_objects', None)

    def _getvalue(self):
        return self._buffer[0]

    def _setvalue(self, value):
        self._buffer[0] = value
    value = _value_property(_getvalue, _setvalue)
    del _getvalue, _setvalue

    def __ctypes_from_outparam__(self):
        if type(self).__bases__[0] is not _SimpleCData:  # pyJVM: Simple_from_outparm: a subclass of a simple type is returned itself
            return self

        return self.value

    def __repr__(self):
        tag = self.__dict__.get('_cparam')
        if tag is not None:  # pyJVM: a from_param result, CPython's PyCArgObject
            return _cparam_repr(self, tag)
        if type(self).__bases__[0] is _SimpleCData:
            tp = type(self)._type_
            if tp in 'zZP':  # pyJVM: the pointer's number, not the text it points to
                addr = self._buffer[0] & _PMASK
                return "%s(%s)" % (type(self).__name__, addr if addr else None)
            return "%s(%r)" % (type(self).__name__, self.value)
        else:
            return "<%s object at %s>" % (type(self).__name__, _pointer_text(id(self), True))

    def __bool__(self):
        "Simple_bool: any byte of the value nonzero"
        size = _rawffi.sizeof(type(self)._type_)
        return _rawffi.charp2rawstring(self._buffer.buffer, size).strip(b'\0') != b''
# pyJVM: ticket 11, region ends
