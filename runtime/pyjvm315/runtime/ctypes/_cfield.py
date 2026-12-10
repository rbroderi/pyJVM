# SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
"""CField, the field descriptor of the structures and unions, and buffer_info (plan 1.6, ticket 13).

The rules follow CPython's cfield.c (PyCField_new, PyCField_get / PyCField_set) and _ctypes.c (PyCData_get,
_PyCData_set, KeepRef) per lane: on 3.13 the type is '_ctypes.CField' with the offset and size getsets only and no
constructor; on 3.14+ it is 'ctypes.CField' with the members, getsets and the internal constructor of cfield.c.
"""
import sys as _sys
import operator as _operator
import _pyjvm_rawffi as _rawffi
from _ctypes._lane import V313, GE314
from _ctypes.basics import _CData, store_reference, ensure_objects, text_tp_name, text_bad_argument, \
    text_s_type, text_s_long

_STG = '_pyjvm_stginfo_'          # the key of a structure or union type's storage info in its own __dict__
_MODULE = 'ctypes' if GE314 else '_ctypes'
_TPNAME = _MODULE + '.CField'
_WCHAR = _rawffi.sizeof('u')
_WCHAR_CODEC = 'utf-16-le' if _WCHAR == 2 else 'utf-32-le'
_PSIZE = _rawffi.sizeof('P')
_BIG = _sys.byteorder == 'big'
_BIT_CODES = 'bBhHiIlLqQ?v'       # the codes whose ffi type allows a bit field (cfield.c PyCField_new / stgdict.c)
_SIGNED = 'bhilq'
_SSIZE_MAX = _sys.maxsize


def _has_stginfo(tp):
    "True for a type that has CPython's StgInfo: a complete simple, array, pointer, function or struct/union type."
    if not isinstance(tp, type):
        return False
    if _STG in tp.__dict__:
        return True
    from _ctypes.primitive import PyCSimpleType
    from _ctypes.array import PyCArrayType
    from _ctypes.pointer import PyCPointerType, _Pointer
    from _ctypes.function import PyCFuncPtrType, CFuncPtr
    if isinstance(tp, PyCSimpleType):
        return getattr(tp, '_type_', 'abstract') != 'abstract'
    if isinstance(tp, PyCArrayType):
        return getattr(tp, '_ffiarray', None) is not None
    if isinstance(tp, PyCPointerType):
        return tp is not _Pointer
    if isinstance(tp, PyCFuncPtrType):
        return tp is not CFuncPtr
    return False


def _extent(tp):
    """The bytes an instance of tp may reach from its start: its size, except that a union subclass keeps its base's
    wider fields while CPython gives it the subclass' smaller size (CPython reaches them inside its 16-byte inline
    buffer).  Owned blocks are allocated with at least this many bytes; sizeof is unchanged."""
    from _ctypes.array import PyCArrayType
    last = 0                      # the offset of the last innermost item
    while isinstance(tp, PyCArrayType) and getattr(tp, '_ffiarray', None) is not None:
        if tp._length_ <= 0:
            return last
        item = tp._type_
        last += (tp._length_ - 1) * item._sizeofinstances()
        tp = item
    stg = tp.__dict__.get(_STG) if isinstance(tp, type) else None
    if stg is None:
        return last + tp._sizeofinstances()
    return last + max(stg.size, stg.extent)


def _bitfield_allowed(tp):
    "stgdict.c / cfield.c: a bit field needs an integer ffi type that is not c_char's or c_wchar's."
    from _ctypes.primitive import PyCSimpleType
    return isinstance(tp, PyCSimpleType) and getattr(tp, '_type_', None) in _BIT_CODES


def _format_and_shape(tp):
    "The StgInfo format and shape: an array type has its innermost item's format and the lengths as its shape."
    from _ctypes.array import PyCArrayType
    shape = []
    while isinstance(tp, PyCArrayType) and getattr(tp, '_ffiarray', None) is not None:
        shape.append(tp._length_)
        tp = tp._type_
    try:
        fmt = tp._getformat()
    except (ValueError, AttributeError):
        fmt = None
    return fmt, shape


def buffer_info(obj):
    "Return buffer interface information (format, ndim, shape) of a ctypes type or instance."
    tp = obj if isinstance(obj, type) else type(obj)
    if (not isinstance(obj, type) and not isinstance(obj, _CData)) or not _has_stginfo(tp):
        raise TypeError("not a ctypes type or object")
    fmt, shape = _format_and_shape(tp)
    return (fmt, len(shape), tuple(shape))


buffer_info.__module__ = '_ctypes'


def _read_uint(addr, n, big, avail=None):
    """n bytes as an unsigned int; with avail < n (a 3.13 bit field whose type reaches past the instance) only the bytes
    inside the instance are read and the others count as zero."""
    if avail is not None and avail < n:
        data = _rawffi.charp2rawstring(addr, max(avail, 0)) + b'\0' * (n - max(avail, 0))
    else:
        data = _rawffi.charp2rawstring(addr, n)
    return int.from_bytes(data, 'big' if big else 'little')


def _write_uint(addr, n, value, big, avail=None):
    "The inverse of _read_uint: with avail < n only the bytes inside the instance are written."
    data = (value & ((1 << (8 * n)) - 1)).to_bytes(n, 'big' if big else 'little')
    if avail is not None and avail < n:
        data = data[:max(avail, 0)]
    if data:
        _rawffi.rawstring2charp(addr, data)


def _avail(f, inst):
    "3.13 only: the bytes of the instance from the field's access offset (None on 3.14+, where every field fits)."
    if not V313:
        return None
    return type(inst)._sizeofinstances() - f._access


def _root_objects(value):
    "GetKeepedObjects: the b_objects of the object that owns the memory (the end of the _base chain)."
    root = value
    while True:
        base = root.__dict__.get('_base')
        if base is None:
            break
        root = base
    return ensure_objects(root)


def _cdata_check(inst):
    return isinstance(inst, _CData)  # pyJVM: T1, a CArgObject is no _CData (byref's result is no longer marked)


def _address(obj):
    return obj._buffer.buffer


# The kinds of field access (the getfunc / setfunc CPython picks).
_K_OTHER, _K_SIMPLE, _K_BITS, _K_CHARS, _K_WCHARS = range(5)


class CField(object):
    "Structure/Union member"
    __slots__ = ('_name', '_type', '_byte_offset', '_byte_size', '_bit_size', '_bit_offset', '_index',
                 '_anonymous', '_kind', '_access', '_code', '_big', '_arr')

    def __new__(cls, *args, **kwargs):
        if V313:
            raise TypeError("cannot create '%s' instances" % _TPNAME)
        return _cfield_new(cls, args, kwargs)

    def __init__(self, *args, **kwargs):
        pass

    def __setattr__(self, name, value):
        raise AttributeError(_text_not_writable(name))

    def __delattr__(self, name):
        raise AttributeError(_text_not_writable(name))

    def __repr__(self):
        tp_name = self._type.__name__
        if V313:
            size = _legacy_size(self)
            if size >> 16:
                return "<Field type=%s, ofs=%d:%d, bits=%d>" % (tp_name, self._byte_offset, size & 0xFFFF, size >> 16)
            return "<Field type=%s, ofs=%d, size=%d>" % (tp_name, self._byte_offset, size & 0xFFFF)
        if self._bit_size:
            return "<%s %r type=%s, ofs=%d, bit_size=%d, bit_offset=%d>" % (
                _TPNAME, self._name, tp_name, self._byte_offset, self._bit_size, self._bit_offset)
        return "<%s %r type=%s, ofs=%d, size=%d>" % (_TPNAME, self._name, tp_name, self._byte_offset, self._byte_size)

    def __get__(self, inst, owner=None):
        if inst is None:
            if owner is None:
                raise TypeError("__get__(None, None) is invalid")
            return self
        if not _cdata_check(inst):
            raise TypeError("not a ctype instance")
        return _field_get(self, inst)

    def __set__(self, inst, value):
        if not _cdata_check(inst):
            raise TypeError("not a ctype instance")
        _field_set(self, inst, value)

    def __delete__(self, inst):
        if not _cdata_check(inst):
            raise TypeError("not a ctype instance")
        raise TypeError("can't delete attribute")

    offset = property(lambda self: self._byte_offset)
    size = property(lambda self: _legacy_size(self))
    if GE314:
        name = property(lambda self: self._name)
        type = property(lambda self: self._type)
        byte_offset = property(lambda self: self._byte_offset)
        byte_size = property(lambda self: self._byte_size)
        bit_offset = property(lambda self: self._bit_offset)
        bit_size = property(lambda self: self._bit_size if self._bit_size else self._byte_size * 8)
        is_bitfield = property(lambda self: bool(self._bit_size))
        is_anonymous = property(lambda self: bool(self._anonymous))


CField.__module__ = _MODULE

if GE314:
    _MEMBERS = ('name', 'type', 'offset', 'byte_offset', 'byte_size', 'bit_offset')
    _GETSETS = ('size', 'bit_size', 'is_bitfield', 'is_anonymous')
else:
    _MEMBERS = ()
    _GETSETS = ('offset', 'size')


def _text_not_writable(name):
    if name in _MEMBERS:
        return "readonly attribute"
    if name in _GETSETS:
        return "attribute '%s' of '%s' objects is not writable" % (name, _TPNAME)
    return "'%s' object has no attribute '%s' and no __dict__ for setting new attributes" % (_TPNAME, name)


def _legacy_size(f):
    "cfield.c _pack_legacy_size: (bit size << 16) | bit offset for a bit field, else the byte size."
    if f._bit_size:
        return (f._bit_size << 16) | f._bit_offset
    return f._byte_size


def _new_field(name, ftype, byte_size, byte_offset, index, bit_size=0, bit_offset=0, anonymous=False):
    "Make a CField without the constructor's checks (the layouts and MakeFields make fields this way)."
    from _ctypes.primitive import PyCSimpleType, _SimpleCData
    from _ctypes.array import PyCArrayType
    f = object.__new__(CField)
    s = object.__setattr__
    s(f, '_name', name)
    s(f, '_type', ftype)
    s(f, '_byte_offset', byte_offset)
    s(f, '_byte_size', byte_size)
    s(f, '_bit_size', bit_size)
    s(f, '_bit_offset', bit_offset)
    s(f, '_index', index)
    s(f, '_anonymous', anonymous)
    s(f, '_access', byte_offset if byte_offset > 0 else 0)
    code = getattr(ftype, '_type_', None)
    kind = _K_OTHER
    if isinstance(ftype, PyCArrayType):
        item = getattr(ftype, '_type_', None)
        icode = getattr(item, '_type_', None) if isinstance(item, PyCSimpleType) else None
        if icode == 'c':
            kind = _K_CHARS
        elif icode == 'u':
            kind = _K_WCHARS
    elif isinstance(ftype, PyCSimpleType) and code != 'abstract':
        kind = _K_BITS if bit_size else _K_SIMPLE
        if kind == _K_BITS and ftype.__bases__[0] is not _SimpleCData:
            kind = _K_OTHER  # PyCData_get: a subclass of a simple type is returned as an instance (FromBaseObj)
    s(f, '_kind', kind)
    s(f, '_code', code if isinstance(code, str) else None)
    fmt = getattr(ftype, '_format', None)
    s(f, '_big', isinstance(fmt, str) and fmt[:1] == ('<' if _BIG else '>'))  # a swapped type (__ctype_be__ / __ctype_le__)
    s(f, '_arr', None)
    return f


def _copy_field(f, offset, index):
    "MakeFields: the field of an anonymous member, moved by its offset and index."
    if V313:
        return _new_field(f._name, f._type, f._byte_size, f._byte_offset + offset, f._index + index,
                          f._bit_size, f._bit_offset)
    return _new_field(f._name, f._type, f._byte_size, f._byte_offset + offset, f._index + index,
                      f._bit_size, f._bit_offset, f._anonymous)


def _raw_array(f):
    arr = f._arr
    if arr is None:
        arr = _rawffi.Array(f._type._ffishape_)
        object.__setattr__(f, '_arr', arr)
    return arr


# ---- PyCData_get ----------------------------------------------------------------------------------------------------

def _field_get(f, inst):
    addr = _address(inst) + f._access
    kind = f._kind
    if kind == _K_CHARS:
        return _rawffi.charp2string(addr, f._byte_size)
    if kind == _K_WCHARS:
        return _rawffi.wcharp2unicode(addr, f._byte_size // _WCHAR)
    if kind == _K_BITS:
        return _bits_get(f, addr, _avail(f, inst))
    return f._type._CData_output(_raw_array(f).fromaddress(addr, 1), inst, f._index)


def _bits_get(f, addr, avail=None):
    code = f._code
    if code == '?':
        return bool(_read_uint(addr, 1, False, avail))
    if code == 'v':
        return bool(_read_uint(addr, 2, False, avail))
    low, bits, n = f._bit_offset, f._bit_size, f._byte_size
    if low + bits > 8 * n:  # 3.13 only: a bit field past its own type's size
        return _bits_get_past(f, addr, low, bits, n, avail)
    v = (_read_uint(addr, n, f._big, avail) >> low) & ((1 << bits) - 1)
    if code in _SIGNED and v >> (bits - 1):
        v -= 1 << bits
    return v


def _bits_get_past(f, addr, low, bits, n, avail):
    """3.13's GET_BITFIELD when LOW_BIT + NUM_BITS exceeds the type's width: the left shift count is negative, which
    x86-64 masks to the operand width (32 for the int-promoted char and short); the value is truncated to the type."""
    w = 8 * n
    v = (_read_uint(addr, n, f._big, avail) << ((w - low - bits) % max(w, 32))) & ((1 << w) - 1)
    if f._code in _SIGNED and v >> (w - 1):
        v -= 1 << w
    return v >> (w - bits)


# ---- _PyCData_set ---------------------------------------------------------------------------------------------------

def _field_set(f, inst, value):
    addr = _address(inst) + f._access
    keep = _set_value(f, f._type, value, addr, _avail(f, inst))
    if keep is not None:
        store_reference(inst, '%x' % f._index, keep)  # KeepRef: unique_key writes the index in hex


def _set_value(f, ftype, value, addr, avail=None):
    kind = f._kind
    if kind == _K_CHARS:
        return _s_set(addr, value, f._byte_size)
    if kind == _K_WCHARS:
        return _U_set(addr, value, f._byte_size // _WCHAR)
    if not _cdata_check(value):
        if kind == _K_BITS or (kind == _K_OTHER and f._bit_size and _bitfield_allowed(ftype)):
            _bits_set(f, addr, value, avail)
            return None
        if kind == _K_SIMPLE:
            from _ctypes.array import _item_cobj
            cobj = _item_cobj(ftype, value)
            ftype._ffiarray.fromaddress(addr, 1)[0] = cobj._get_buffer_value()
            return ensure_objects(cobj)
        from _ctypes.pointer import PyCPointerType
        if isinstance(value, tuple):
            try:
                ob = ftype(*value)
            except Exception as e:
                raise RuntimeError("(%s) %s: %s" % (ftype.__name__, type(e).__name__, e)) from None
            return _set_value(f, ftype, ob, addr, avail)
        if value is None and isinstance(ftype, PyCPointerType):
            _write_uint(addr, _PSIZE, 0, False)
            return None
        raise TypeError("expected %s instance, got %s" % (ftype.__name__, text_tp_name(value)))
    if isinstance(value, ftype):
        if kind == _K_BITS:
            _bits_set(f, addr, value.value, avail)
            return None
        n = f._byte_size
        if n:
            _rawffi.rawstring2charp(addr, _rawffi.charp2rawstring(_address(value), n))
        return _root_objects(value)
    from _ctypes.pointer import PyCPointerType
    from _ctypes.array import Array
    if isinstance(ftype, PyCPointerType) and isinstance(value, Array):
        if getattr(value, '_type_', None) is not getattr(ftype, '_type_', None):  # p1->proto != p2->proto
            raise TypeError("incompatible types, %s instance instead of %s instance"
                            % (text_tp_name(value), ftype.__name__))
        _rawffi.Array('P').fromaddress(addr, 1)[0] = _address(value)
        return (_root_objects(value), value)
    raise TypeError("incompatible types, %s instance instead of %s instance" % (text_tp_name(value), ftype.__name__))


def _bits_set(f, addr, value, avail=None):
    from _ctypes.array import _item_cobj
    v = _item_cobj(f._type, value).value
    code = f._code
    if code == '?':
        _write_uint(addr, 1, 1 if v else 0, False, avail)
        return
    if code == 'v':
        _write_uint(addr, 2, 0xFFFF if v else 0, False, avail)
        return
    low, bits, n = f._bit_offset, f._bit_size, f._byte_size
    # 3.13 only, past the type's width (as in _bits_get_past): SET computes in the type (or int) and the bits above the
    # type are lost; a shift count at or above the width is masked as x86-64 does
    low = low % max(8 * n, 32)
    mask = (1 << bits) - 1
    unit = _read_uint(addr, n, f._big, avail)
    unit = (unit & ~(mask << low)) | ((_operator.index(v) & mask) << low)
    _write_uint(addr, n, unit, f._big, avail)


def _s_set(addr, value, length):
    "cfield.c s_set: the bytes up to the first NUL, and the NUL when it fits; nothing is kept."
    if not isinstance(value, bytes):
        raise TypeError(text_s_type(value))
    nul = value.find(b'\0')
    size = len(value) if nul < 0 else nul
    if size < length:
        size += 1
    elif size > length:
        raise ValueError(text_s_long(size, length))
    data = value[:size]
    if len(data) < size:
        data += b'\0'
    _rawffi.rawstring2charp(addr, data)
    return None


def _U_set(addr, value, length):
    "cfield.c U_set: the wide characters, and a NUL when it fits; the string is kept."
    if not isinstance(value, str):
        raise TypeError("unicode string expected instead of %s instance" % text_tp_name(value))
    data = value.encode(_WCHAR_CODEC, 'surrogatepass')
    size = len(data) // _WCHAR
    if size > length:
        raise ValueError("string too long (%d, maximum length %d)" % (size, length))
    if size < length:
        data += b'\0' * _WCHAR
    _rawffi.rawstring2charp(addr, data)
    return value


# ---- the 3.14+ constructor (cfield.c PyCField_new, its clinic argument parsing) ---------------------------------------

_NEW_ARGS = ('name', 'type', 'byte_size', 'byte_offset', 'index', '_internal_use', 'bit_size', 'bit_offset')
_MISSING = object()


def _ssize(value):
    v = _operator.index(value)
    if not -_SSIZE_MAX - 1 <= v <= _SSIZE_MAX:
        raise OverflowError("Python int too large to convert to C ssize_t")
    return v


def _as_ssize_strict(value):
    "PyLong_AsSsize_t: an int (no __index__)."
    if not isinstance(value, int):
        raise TypeError("an integer is required")
    if not -_SSIZE_MAX - 1 <= value <= _SSIZE_MAX:
        raise OverflowError("Python int too large to convert to C ssize_t")
    return int(value)


def _cfield_new(cls, args, kwargs):
    if len(args) > 8:
        raise TypeError("CField() takes at most 8 positional arguments (%d given)" % len(args))
    vals = list(args) + [_MISSING] * (8 - len(args))
    for k, v in kwargs.items():
        if k not in _NEW_ARGS:
            raise TypeError("'%s' is an invalid keyword argument for CField()" % k)
        i = _NEW_ARGS.index(k)
        if i < len(args):
            raise TypeError("argument for CField() given by name ('%s') and position (%d)" % (k, i + 1))
        vals[i] = v
    for i in range(6):
        if vals[i] is _MISSING:
            raise TypeError("CField() missing required argument '%s' (pos %d)" % (_NEW_ARGS[i], i + 1))
    name, proto, byte_size, byte_offset, index, internal, bit_size, bit_offset = vals
    if not isinstance(name, str):
        raise TypeError("CField() argument 'name' must be str, not %s" % text_bad_argument('CField', name))
    byte_size = _ssize(byte_size)
    byte_offset = _ssize(byte_offset)
    index = _ssize(index)
    internal = bool(internal)
    if bit_size is _MISSING:
        bit_size = None
    if bit_offset is _MISSING:
        bit_offset = None
    if not internal:
        raise TypeError("cannot create %s object" % type(cls).__name__)
    if byte_size < 0:
        raise ValueError("byte size of field %r must not be negative, got %d" % (name, byte_size))
    if not _has_stginfo(proto):
        raise TypeError("type of field %r must be a C type" % (name,))
    tsize = proto._sizeofinstances()
    if byte_size != tsize:
        raise ValueError("byte size of field %r (%d) does not match type size (%d)" % (name, byte_size, tsize))
    bits = offs = 0
    if bit_size is not None:
        if not _bitfield_allowed(proto):
            raise TypeError("bit fields not allowed for type %s" % proto.__name__)
        if byte_size > 100:
            raise ValueError("bit field %r size too large, got %d" % (name, byte_size))
        bits = _as_ssize_strict(bit_size)
        if bits <= 0 or bits > 255:
            raise ValueError("bit size of field %r out of range, got %d" % (name, bits))
        offs = _as_ssize_strict(bit_offset)
        if offs < 0 or offs > 255:
            raise ValueError("bit offset of field %r out of range, got %d" % (name, offs))
        if bits + offs > byte_size * 8:
            raise ValueError("bit field %r overflows its type (%d + %d > %d)" % (name, offs, bits, byte_size * 8))
    elif bit_offset is not None:
        raise ValueError("field %r: bit_offset must be specified if bit_size is" % (name,))
    return _new_field(str(name), proto, byte_size, byte_offset, index, bits, offs)
