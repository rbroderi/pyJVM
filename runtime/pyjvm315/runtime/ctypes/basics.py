# SPDX-License-Identifier: MIT
# From PyPy release-pypy3.12-v8.1.1, lib_pypy/_ctypes/basics.py; modified for pyJVM, see PATCHES.md
import _pyjvm_rawffi as _rawffi  # pyJVM: _rawffi is the primitive module _pyjvm_rawffi (plan 1.5)
from _pyjvm_rawffi import alt as _ffi  # pyJVM: same
import sys
import operator  # pyJVM: index conversions
# pyJVM: no __pypy__ module: newmemoryview, builtinify and bufferable come from _compat (plan 1.9 B2); bufferable is object
from _ctypes._compat import newmemoryview, builtinify, bufferable
from _ctypes.dll import _lib  # pyJVM: B6, dll._handle is an int

keepalive_key = str # XXX fix this when provided with test

def ensure_objects(where):
    try:
        ensure = where._ensure_objects
    except AttributeError:
        return None
    return ensure()

def store_reference(where, base_key, target):
    if '_index' not in where.__dict__:
        # shortcut
        where._ensure_objects()[str(base_key)] = target
        return
    key = [base_key]
    while '_index' in where.__dict__:
        key.append(where.__dict__['_index'])
        where = where.__dict__['_base']
    real_key = ":".join([str(i) for i in key])
    where._ensure_objects()[real_key] = target

class ArgumentError(Exception):
    __module__ = 'ctypes'  # pyJVM: CPython's ArgumentError reports module 'ctypes'

# pyJVM: ticket 11, region begins: the class _ctypes_property below (to "region ends") is rewritten
class _ctypes_property(object):  # pyJVM: a plain data descriptor; a property subclass' __delete__ is not used by pyJVM's delattr
    """A data descriptor that raises TypeError (not AttributeError) on delete,
    matching CPython ctypes behaviour."""
    def __init__(self, fget, fset=None, delmsg="cannot delete attribute"):  # pyJVM: delmsg, the simple types' text differs
        self.fget = fget
        self.fset = fset
        self.delmsg = delmsg

    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        return self.fget(obj)

    def __set__(self, obj, value):
        if self.fset is None:
            raise AttributeError("attribute is read-only")
        self.fset(obj, value)

    def __delete__(self, obj):
        if callable(self.delmsg):  # pyJVM: array.py (ticket 12) passes a deleter function
            return self.delmsg(obj)
        raise TypeError(self.delmsg)
# pyJVM: ticket 11, region ends

class COMError(Exception):
    "Raised when a COM method call failed."
    __module__ = '_ctypes'  # pyJVM: __module__ as CPython's _ctypes types report it
    def __init__(self, hresult, text, details):
        self.args = (hresult, text, details)
        self.hresult = hresult
        self.text = text
        self.details = details

class CType_Type(type):  # pyJVM: CPython's name for the common metaclass base (alias _CDataMeta below, for the other package files)
    __module__ = '_ctypes'  # pyJVM: __module__ as CPython's _ctypes types report it
    def _is_abstract(self):
        return getattr(self, '_type_', 'abstract') == 'abstract'

    def from_param(self, value):
        if isinstance(value, self):
            return value
        try:
            as_parameter = value._as_parameter_
        except AttributeError:
            if '_is_byref' in getattr(value, '__dict__', ()):  # pyJVM: ticket 11, CPython's text for a byref of another type
                raise TypeError("expected %s instance instead of pointer to %s" % (  # pyJVM: ticket 11
                    self.__name__, type(value)._type_.__name__))  # pyJVM: ticket 11
            raise TypeError("expected %s instance instead of %s" % (
                self.__name__, type(value).__name__))
        else:
            return self.from_param(as_parameter)

    def _build_ffiargtype(self):
        return _shape_to_ffi_type(self._ffiargshape_)

    def get_ffi_argtype(self):
        if self._ffiargtype:
            return self._ffiargtype
        self._ffiargtype = self._build_ffiargtype()
        return self._ffiargtype

    def _CData_output(self, resbuffer, base=None, index=-1):
        #assert isinstance(resbuffer, _rawffi.ArrayInstance)
        """Used when data exits ctypes and goes into user code.
        'resbuffer' is a _rawffi array of length 1 containing the value,
        and this returns a general Python object that corresponds.
        """
        res = bufferable.__new__(self)
        res.__class__ = self
        res.__dict__['_buffer'] = resbuffer
        if base is not None:
            res.__dict__['_base'] = base
            res.__dict__['_index'] = index
        return res

    def _CData_retval(self, resbuffer):
        return self._CData_output(resbuffer)

    def __mul__(self, other):
        from _ctypes.array import create_array_type
        # pyJVM: ticket 11, region begins: the index conversion below
        try:  # pyJVM: CPython's repeat takes an index; the text is its sequence-repeat text
            other = operator.index(other)
        except TypeError:  # pyJVM: ticket 11
            if hasattr(type(other), '__index__'):  # pyJVM: a bad __index__ keeps its own text (ticket 12's helper)
                from _ctypes.array import _as_index  # pyJVM: ticket 12's helper
                other = _as_index(other)  # pyJVM: ticket 12's helper
            else:  # pyJVM: ticket 11
                raise TypeError(text_mul_type(other)) from None  # pyJVM: ticket 11
        # pyJVM: ticket 11, region ends
        return create_array_type(self, other)

    __rmul__ = __mul__

    def _is_pointer_like(self):
        return False

    def _has_pointer(self):
        return False

    def in_dll(self, dll, name):
        sys.audit("ctypes.dlsym", dll, name)  # pyJVM: ticket 16, CPython raises it before it reads dll._handle
        try:
            addr = _lib(dll._handle).getaddressindll(name)  # pyJVM: B6, _handle is an int
        except ValueError:
            raise ValueError("symbol %r not found" % (name,))
        sys.audit("ctypes.cdata", addr)  # pyJVM: ticket 16, CPython's PyCData_AtAddress
        return self.from_address(addr)

    def from_buffer(self, obj, offset=0):
        # pyJVM: ticket 16, region begins: CPython's order per lane (3.15 checks the offset first, 3.13 and 3.14 after the
        # buffer), its texts, the audit events, and plan 1.7's text for a buffer whose memory pyJVM cannot share
        offset = operator.index(offset)
        if GE315 and offset < 0:
            raise ValueError("offset cannot be negative")
        if self._is_abstract():
            raise TypeError('abstract class')
        size = self._sizeofinstances()
        try:
            buf = memoryview(obj)
        except TypeError:
            raise TypeError("memoryview: a bytes-like object is required, not '%s'" % type(obj).__name__) from None
        owner = buf.obj if isinstance(obj, memoryview) else obj
        if type(owner).__module__ in ('array', 'mmap') and not (isinstance(obj, memoryview) and obj.readonly):
            # pyJVM's array.array exports a read-only buffer, and neither it nor mmap has memory ctypes can share (plan 1.7)
            raise TypeError("pyJVM cannot share the memory of '%s' with ctypes; use from_buffer_copy()" % type(owner).__name__)
        if buf.readonly:
            raise TypeError("underlying buffer is not writable")
        if not buf.c_contiguous:
            raise TypeError("underlying buffer is not C contiguous")
        if offset < 0:
            raise ValueError("offset cannot be negative")
        if buf.nbytes < offset + size:
            raise ValueError(
                "Buffer size too small (%d instead of at least %d bytes)"
                % (buf.nbytes, offset + size))
        from _ctypes._cfield import _extent  # pyJVM: ticket 13, a type whose fields reach past its size
        if buf.nbytes < offset + _extent(self):  # pyJVM: ticket 13, refused where CPython reaches past the buffer
            raise ValueError("Buffer size too small (%d instead of at least %d bytes)"  # pyJVM: ticket 13
                             % (buf.nbytes, offset + _extent(self)))  # pyJVM: ticket 13
        try:
            base_addr = _rawffi.raw_address(buf)  # pyJVM: B1, was buf._pypy_raw_address()
        except ValueError:
            owner = buf.obj if isinstance(obj, memoryview) else obj
            raise TypeError("pyJVM cannot share the memory of '%s' with ctypes; use from_buffer_copy()"
                            % type(owner).__name__) from None
        sys.audit("ctypes.cdata/buffer", base_addr, buf.nbytes, offset)
        raw_addr = base_addr + offset
        sys.audit("ctypes.cdata", raw_addr)  # CPython's PyCData_AtAddress
        result = self.from_address(raw_addr)
        # pyJVM: ticket 16, region ends
        # Keep the export alive as long as the result, as CPython does by
        # storing the memoryview.  A memoryview of a memoryview does not
        # hold the export itself, so keep the argument in that case.
        if isinstance(obj, memoryview):
            buf = obj
        objects = result._ensure_objects()
        if objects is not None:
            objects['ffffffff'] = buf
        else:   # case e.g. of a primitive type like c_int
            result._objects = buf
        return result

    def from_buffer_copy(self, obj, offset=0):
        offset = operator.index(offset)  # pyJVM: ticket 16
        if GE315 and offset < 0:  # pyJVM: ticket 16, 3.15 checks the offset before the abstract class
            raise ValueError("offset cannot be negative")
        if self._is_abstract():
            raise TypeError('abstract class')
        if offset < 0:
            raise ValueError("offset cannot be negative")
        size = self._sizeofinstances()
        try:  # pyJVM: ticket 11, CPython's text for a non-buffer argument
            buf = memoryview(obj)
        except TypeError:  # pyJVM: ticket 11
            raise TypeError("a bytes-like object is required, not '%s'"  # pyJVM: ticket 11
                            % type(obj).__name__)  # pyJVM: ticket 11
        if not buf.c_contiguous:
            raise BufferError("memoryview: underlying buffer is not C-contiguous")  # pyJVM: ticket 16, CPython's text (its y* converter)
        if buf.nbytes < offset + size:
            raise ValueError(
                "Buffer size too small (%d instead of at least %d bytes)"
                % (buf.nbytes, offset + size))
        try:  # pyJVM: ticket 16, the audit event carries the address when the source has one
            audit_addr = _rawffi.raw_address(buf)
        except ValueError:
            audit_addr = 0
        sys.audit("ctypes.cdata/buffer", audit_addr, buf.nbytes, offset)
        result = self._newowninstance_()
        dest = result._buffer.buffer
        try:
            try:
                raw_addr = _rawffi.raw_address(buf) + offset  # pyJVM: B1, was buf._pypy_raw_address()
            except ValueError:
                _rawffi.rawstring2charp(dest, buf, offset, size)
            else:
                from ctypes import memmove
                memmove(dest, raw_addr, size)
        finally:
            # from_buffer_copy makes a copy, so the source buffer must not
            # stay exported (else it blocks e.g. array.append until gc)
            buf.release()
        return result

    def _newowninstance_(self):
        result = self.__new__(self)
        result._init_no_arg_()
        return result

    def _getformat(self):
        raise ValueError('cannot get format string for %r' % self)


_CDataMeta = CType_Type  # pyJVM: the in-package name used by the other files


class CArgObject(object):
    """ simple wrapper around buffer, just for the case of freeing
    it afterwards
    """
    __module__ = '_ctypes'  # pyJVM: __module__ as CPython's _ctypes types report it
    def __init__(self, obj, buffer):
        self._obj = obj
        self._buffer = buffer

    def __del__(self):
        self._buffer.free()
        self._buffer = None

    def __repr__(self):
        return repr(self._obj)

    def __eq__(self, other):
        return self._obj == other

    def __ne__(self, other):
        return self._obj != other

class _CData(bufferable, metaclass=_CDataMeta):
    """ The most basic object for all ctypes types
    """
    __module__ = '_ctypes'  # pyJVM: __module__ as CPython's _ctypes types report it
    _objects = None
    _ffiargtype = None

    def __init__(self, *args, **kwds):
        raise TypeError("%s has no type" % (type(self),))
    _init_no_arg_ = __init__

    def _ensure_objects(self):
        if '_objects' not in self.__dict__:
            if '_index' in self.__dict__:
                return None
            self.__dict__['_objects'] = {}
        return self._objects

    def __ctypes_from_outparam__(self):
        return self

    def __hash__(self):  # pyJVM: CPython's ctypes objects are unhashable (PyCData_nohash)
        raise TypeError("unhashable type")  # pyJVM: ticket 11

    def _get_buffer_for_param(self):
        return self

    def _get_buffer_value(self):
        return self._buffer[0]

    def _copy_to(self, addr):
        target = type(self).from_address(addr)._buffer
        target[0] = self._get_buffer_value()

    def _to_ffi_param(self):
        if self.__class__._is_pointer_like():
            return self._get_buffer_value()
        else:
            return self.value

    def __buffer__(self, flags):
        rawview = memoryview(self._buffer)
        fmt = type(self)._getformat()
        itemsize = sizeof(type(self))
        return newmemoryview(rawview, itemsize, fmt, ())

    def _get_b_base(self):
        try:
            return self._base
        except AttributeError:
            return None
    _b_base_ = property(_get_b_base)
    # pyJVM: ticket 16, region begins: CPython's b_needsfree is 1 for an object that owns its memory (an autofree raw
    # structure or array), else 0; the pickle protocol follows CPython's texts and argument rules
    def _get_needsfree(self):
        buf = self.__dict__.get('_buffer')
        return 1 if isinstance(buf, (_rawffi.ArrayInstanceAutoFree, _rawffi.StructureInstanceAutoFree)) else 0
    _b_needsfree_ = property(_get_needsfree)

    def __reduce__(self, *args):
        if args:
            raise TypeError("__reduce__() takes no arguments")
        if type(self)._is_pointer_like() or type(self)._has_pointer():
            raise ValueError("ctypes objects containing pointers cannot be pickled")
        d = {k: v for k, v in self.__dict__.items() if k not in _INTERNAL_ATTRS}
        return (_unpickle, (type(self), (d, bytes(self))))

    def __setstate__(self, *args, **kwds):
        if kwds:
            raise TypeError("_CData.__setstate__() takes no keyword arguments")
        pre = "" if V313 else "__setstate__() "
        if len(args) != 2:
            raise TypeError("%s takes exactly 2 arguments (%d given)" % ("function" if V313 else "__setstate__()", len(args)))
        state, data = args
        if not isinstance(state, dict):
            raise TypeError("%sargument 1 must be dict, not %s" % (pre, type(state).__name__))
        if isinstance(data, str):
            data = data.encode('utf-8')
        elif isinstance(data, _CData):   # pyJVM: ticket 16, a ctypes instance is accepted (CPython takes its buffer)
            data = bytes(memoryview(data))
        elif isinstance(data, (bytearray, memoryview)) or type(data).__module__ == 'array':
            raise TypeError("%sargument 2 must be read-only bytes-like object, not %s" % (pre, 'array.array' if type(data).__module__ == 'array' else type(data).__name__))
        elif not isinstance(data, bytes):
            raise TypeError("a bytes-like object is required, not '%s'" % type(data).__name__)
        size = min(len(data), _instance_size(self))
        if size:
            _rawffi.rawstring2charp(self._buffer.buffer, memoryview(data), 0, size)
        self.__dict__.update(state)
        return None
    # pyJVM: ticket 16, region ends

_INTERNAL_ATTRS = ('_buffer', '_objects', '_base', '_index', '_is_byref')  # pyJVM: ticket 16, the package's own instance attributes

@builtinify
def _unpickle(*args):
    # pyJVM: ticket 16, CPython's _unpickle: type.__new__(cls), then obj.__setstate__(*state)
    if len(args) != 2:
        raise TypeError("function takes exactly 2 arguments (%d given)" % len(args))
    cls, tup = args
    if not isinstance(tup, tuple):
        raise TypeError("argument 2 must be tuple, not %s" % type(tup).__name__)
    if isinstance(cls, _CDataMeta):
        if cls._is_abstract():
            raise TypeError('abstract class')
        res = cls._newowninstance_()
    else:
        res = cls.__new__(cls)
    res.__setstate__(*tup)
    return res

_unpickle.__module__ = '_ctypes'  # pyJVM: ticket 16, pickle finds the function by this module and name (_ctypes._unpickle)

@builtinify
def sizeof(tp):
    if not isinstance(tp, _CDataMeta):
        if isinstance(tp, _CData) and '_is_byref' not in tp.__dict__:  # pyJVM: byref's result is no CDataObject in CPython
            return _instance_size(tp)
        raise TypeError(text_sizeof_type())  # pyJVM: CPython's text
    return tp._sizeofinstances()

# pyJVM: ticket 11, region begins: _instance_size is added
def _instance_size(obj):
    "pyJVM: CPython's sizeof(instance) is the instance's own buffer size, which resize() changes"
    base = type(obj)._sizeofinstances()
    buf = obj.__dict__.get('_buffer')
    if buf is None:
        return base
    try:
        return memoryview(buf).nbytes  # the block's current size: resize() changes it
    except (TypeError, ValueError):
        return base
# pyJVM: ticket 11, region ends

@builtinify
def alignment(tp):
    if not isinstance(tp, _CDataMeta):
        if isinstance(tp, _CData) and '_is_byref' not in tp.__dict__:  # pyJVM: byref's result is no CDataObject in CPython
            tp = type(tp)
        else:
            raise TypeError(text_alignment_type())  # pyJVM: CPython's text
    return tp._alignmentofinstances()

# pyJVM: ticket 11, region begins: _byref_classes and _byref_class are added (byref's result type)
_byref_classes = {}

def _byref_class(P):
    try:
        return _byref_classes[P]
    except KeyError:
        pass
    def __repr__(self):
        p = self._buffer[0] & ((1 << (8 * _rawffi.sizeof('P'))) - 1)
        return "<cparam 'P' (%s)>" % (('0x%016X' if sys.platform == 'win32' else '0x%x') % p)
    # pyJVM: CPython's CArgObject is not a pointer: no contents, no indexing, no length
    def _no_contents(self):
        raise AttributeError("'_ctypes.CArgObject' object has no attribute 'contents'")
    def __getitem__(self, index):
        raise TypeError("'_ctypes.CArgObject' object is not subscriptable")
    def __setitem__(self, index, value):
        raise TypeError("'_ctypes.CArgObject' object does not support item assignment")
    def __len__(self):
        raise TypeError("object of type '_ctypes.CArgObject' has no len()")
    sub = type(P)('CArgObject', (P,), {'_type_': P._type_, '__module__': '_ctypes', '__repr__': __repr__,
                                       'contents': property(_no_contents, P.contents.fset),
                                       '__getitem__': __getitem__, '__setitem__': __setitem__, '__len__': __len__})
    _byref_classes[P] = sub
    return sub
# pyJVM: ticket 11, region ends

@builtinify
def byref(cdata, offset=0):
    if not isinstance(cdata, _CData):  # pyJVM: CPython's argument check and text (a class is not an instance)
        raise TypeError(text_byref_type(cdata))  # pyJVM: ticket 11
    offset = operator.index(offset)  # pyJVM: CPython reads the offset as an index
    from _ctypes.pointer import _POINTER
    ptr = _byref_class(_POINTER(type(cdata)))(cdata)  # pyJVM: a pointer subclass named like CPython's CArgObject
    ptr.__dict__['_is_byref'] = True  # pyJVM: addressof refuses it as CPython's CArgObject
    if offset != 0:
        ptr._buffer[0] += offset
    return ptr

def cdata_from_address(self, address):
    # fix the address: turn it into as unsigned, in case it's a negative number
    if not isinstance(address, int):  # pyJVM: CPython's text for a non-integer address
        try:  # pyJVM: ticket 11
            address = operator.index(address)  # pyJVM: ticket 11
        except TypeError:  # pyJVM: ticket 11
            raise TypeError("integer expected") from None  # pyJVM: ticket 11
    address = address & (sys.maxsize * 2 + 1)
    # pyJVM: ticket 16, CPython's PyCData_AtAddress raises ctypes.cdata with the signed address for the public from_address,
    # not for the package's own reads (a pointer's contents and items), which CPython does not do through it
    try:
        caller = sys._getframe(1).f_globals.get('__name__')
    except (AttributeError, ValueError):
        caller = None
    if not (isinstance(caller, str) and (caller == '_ctypes' or caller.startswith('_ctypes.'))):
        sys.audit("ctypes.cdata", address - (sys.maxsize * 2 + 2) if address > sys.maxsize else address)
    instance = self.__new__(self)
    lgt = getattr(self, '_length_', 1)
    instance._buffer = self._ffiarray.fromaddress(address, lgt)
    return instance

@builtinify
def addressof(tp):
    if not isinstance(tp, _CData):  # pyJVM: CPython's check and text
        raise TypeError(text_addressof_type(tp))  # pyJVM: ticket 11
    if '_is_byref' in tp.__dict__:  # pyJVM: byref's result is a pointer here, CPython's is a CArgObject
        raise TypeError(text_addressof_type(tp, '_ctypes.CArgObject'))  # pyJVM: ticket 11
    sys.audit("ctypes.addressof", tp)  # pyJVM: ticket 16
    return tp._buffer.buffer


# ----------------------------------------------------------------------

def is_struct_shape(shape):
    # see the corresponding code to set the shape in
    # _ctypes.structure._set_shape
    return (isinstance(shape, tuple) and
            len(shape) == 2 and
            isinstance(shape[0], _rawffi.Structure) and
            shape[1] == 1)

# Adding proper longdouble support would require:
# 1. rpython/rlib/libffi.py — add types.longdouble =
#    clibffi.ffi_type_longdouble in _import(), and add elif ffi_type is
#    types.longdouble: return 'L' in getkind(). getkind() needs a new kind.
# 2. rpython/rlib/libffi.py (rest of file) — all dispatch on getkind() result
#    would need an 'L' case. Likely just a handful of places where 'f'/'s' are
#    handled.
# 3. pypy/module/_rawffi/alt/interp_ffitype.py — add W_FFIType('longdouble',
#    libffi.types.longdouble) to the types list, and add is_longdouble() method.
# 4. pypy/module/_rawffi/alt/type_converter.py — add an elif
#    w_ffitype.is_longdouble(): self._longdouble(...) branch, plus
#    handle_longdouble() abstract method and concrete implementations.
# 5. lib_pypy/_ctypes/basics.py — add 'g': _ffi.types.longdouble to the typemap.


def _shape_to_ffi_type(shape):
    try:
        return _shape_to_ffi_type.typemap[shape]
    except KeyError:
        pass
    if is_struct_shape(shape):
        return shape[0].get_ffi_type()
    if shape == 'g':  # c_longdouble exists but FFI calls are not yet implemented
        raise NotImplementedError(
            "c_longdouble is not supported as a ctypes FFI argument or return type in PyPy")
    assert False, 'unknown shape %s' % (shape,)


_shape_to_ffi_type.typemap =  {
    'c' : _ffi.types.char,
    'b' : _ffi.types.sbyte,
    'B' : _ffi.types.ubyte,
    'h' : _ffi.types.sshort,
    'u' : _ffi.types.unichar,
    'H' : _ffi.types.ushort,
    'i' : _ffi.types.sint,
    'I' : _ffi.types.uint,
    'l' : _ffi.types.slong,
    'L' : _ffi.types.ulong,
    'q' : _ffi.types.slonglong,
    'Q' : _ffi.types.ulonglong,
    'f' : _ffi.types.float,
    'd' : _ffi.types.double,
    's' : _ffi.types.void_p,
    'P' : _ffi.types.void_p,
    'z' : _ffi.types.void_p,
    'O' : _ffi.types.void_p,
    'Z' : _ffi.types.void_p,
    'X' : _ffi.types.void_p,
    'v' : _ffi.types.sshort,
    '?' : _ffi.types.ubyte,
    }


# called from primitive.py, pointer.py, array.py
def as_ffi_pointer(value, ffitype):
    my_ffitype = type(value).get_ffi_argtype()
    # for now, we always allow types.pointer, else a lot of tests
    # break. We need to rethink how pointers are represented, though
    if my_ffitype is not ffitype and ffitype is not _ffi.types.void_p:
        raise ArgumentError("expected %s instance, got %s" % (type(value),
                                                              ffitype))
    return value._get_buffer_value()


# ----------------------------------------------------------------------
# pyJVM: ticket 11, region begins (every line to the "text block ends" marker is added): the error texts of the simple types and of sizeof / alignment / addressof / byref, per lane and OS.
# Every text is a row of work/n6/ctypes/measure (probe_A.*.out, errors-*.tsv, lane_rows.tsv) or was measured on the
# lane's CPython by tests/conformance/ctypes_simple_types.py.  They live here, not in a module of their own, because a
# new _ctypes submodule needs a name in ImportSupport.java and CtypesSource.java (not this ticket's files).
from _ctypes._lane import V313, GE314, GE315

_WINDOWS = sys.platform == 'win32'

# The type codes `_type_` may hold, per lane and OS: codes-<os>-31x.tsv ("accepted").  The complex codes (3.14: D F G;
# 3.15: Zf Zd Zg, Linux only) are not supported on pyJVM (plan 1.5) and are absent from these sets.
if V313:
    TEXT_SIMPLE_CODES = "cbB?hHiIlLqQfdgPuvzZOX" if _WINDOWS else "cbB?hHiIlLqQfdgPuvzZO"
else:
    TEXT_SIMPLE_CODES = "cbB?hHiIlLqQfdgPuvzZOXs" if _WINDOWS else "cbB?hHiIlLqQfdgPuvzZOs"

# _ctypes.c: PyCSimpleType_init / PyCSimpleType_new, the "which must be" text of each lane
if V313:
    _TEXT_BAD_TYPE = ("class must define a '_type_' attribute which must be\n"
                 "a single character string containing one of 'cbBhHiIlLdfuzZqQPXOv?g'.")
elif not GE315:
    _TEXT_BAD_TYPE = ("class must define a '_type_' attribute which must be\n"
                 "a single character string containing one of the\n"
                 "supported types: '" + ("cbBhHiIlLdfuzZqQPXOv?g" if _WINDOWS else "cbBhHiIlLdDFGfuzZqQPOv?g") + "'.")
elif _WINDOWS:
    _TEXT_BAD_TYPE = ("class must define a '_type_' attribute which must be\n"
                 "one of these characters: 'cbBhHiIlLdfuzZqQPXOv?g'.\n")
else:
    _TEXT_BAD_TYPE = ("class must define a '_type_' attribute which must be\n"
                 "one of these characters: 'cbBhHiIlLdfuzZqQPOv?g',\n"
                 "or one of these strings: 'Zf', 'Zd', 'Zg'.")


def text_bad_type_code():
    "AttributeError text of a one-character _type_ that is not a supported code."
    return _TEXT_BAD_TYPE


def text_no_type():
    return "class must define a '_type_' attribute"


def text_type_not_str():
    return "class must define a '_type_' string attribute"


def text_type_not_one_char():
    "ValueError text of a _type_ whose length is not 1 (3.13 and 3.14; 3.15 gives text_bad_type_code as an AttributeError)."
    return "class must define a '_type_' attribute which must be a string of length 1"


def text_type_not_supported(code):
    "ValueError text of a code CPython 3.13 lists but has no field descriptor for (Linux: 'X')."
    return "_type_ '%s' not supported" % code


def text_tp_name(obj):
    "C's Py_TYPE(obj)->text_tp_name: the plain name, with the module for the types of _ctypes itself."
    t = type(obj)
    if t.__module__ == '_ctypes':
        return '_ctypes.' + t.__name__
    return t.__name__


def text_full_type_name(obj):
    "PyUnicode_FromFormat's %T: the qualified name, without the module for builtins and __main__."
    t = type(obj)
    mod = t.__module__
    if mod in ('builtins', '__main__'):
        return t.__qualname__
    return mod + '.' + t.__qualname__


def text_bad_argument(fname, value):
    "'_PyArg_BadArgument' tail: None is shown as None, anything else by text_tp_name."
    return 'None' if value is None else text_tp_name(value)


# cfield.c c_set
def text_char_error(value):
    if V313:
        return "one character bytes, bytearray or integer expected"
    if isinstance(value, (bytes, bytearray)):
        return ("one character bytes, bytearray, or an integer in range(256) expected, not %s of length %d"
                % ('bytes' if isinstance(value, bytes) else 'bytearray', len(value)))
    return "one character bytes, bytearray, or an integer in range(256) expected, not %s" % text_full_type_name(value)


def text_char_range():
    if V313:
        return "one character bytes, bytearray or integer expected"
    return "integer not in range(256)"


# cfield.c u_set
def text_wchar_not_str(value):
    if V313:
        return "unicode string expected instead of %s instance" % text_tp_name(value)
    return "a unicode character expected, not instance of %s" % text_full_type_name(value)


def text_wchar_length(value):
    if V313:
        return "one character unicode string expected"
    return "a unicode character expected, not a string of length %d" % len(value)


def text_wchar_unconvertible(value):
    "3.14+ only: one code point that does not fit one wchar_t (Windows, above U+FFFF)."
    if V313:
        return "one character unicode string expected"
    return "the string %s cannot be converted to a single wchar_t character" % ascii(value)


# cfield.c z_set, Z_set, P_set, s_set
def text_z_type(value):
    return "bytes or integer address expected instead of %s instance" % text_tp_name(value)


def text_Z_type(value):
    return "unicode string or integer address expected instead of %s instance" % text_tp_name(value)


def text_P_type():
    return "cannot be converted to pointer"


def text_s_type(value):
    return "expected bytes, %s found" % text_tp_name(value)


def text_s_long(size, length):
    return "bytes too long (%d, maximum length %d)" % (size, length)


# _ctypes.c: the from_param of c_char_p, c_wchar_p, c_void_p
def text_from_param_cannot(value, typename):
    return "'%s' object cannot be interpreted as ctypes.%s" % (text_tp_name(value), typename)


# _ctypes.c Simple_init
def text_init_args(n):
    return "__init__ expected at most 1 argument, got %d" % n


def text_abstract_class():
    return "abstract class"


def text_del_value():
    return "can't delete attribute"


def text_mul_type(other):
    return "can't multiply sequence by non-int of type '%s'" % type(other).__name__


# callproc.c: sizeof, alignment, addressof, byref
def text_sizeof_type():
    return "this type has no size"


def text_alignment_type():
    return "no alignment info"


def text_addressof_type(value, name=None):
    if V313:
        return "invalid type"
    return "addressof() argument must be _ctypes._CData, not %s" % (name or text_bad_argument('addressof', value))


def text_byref_type(value):
    if V313:
        return "byref() argument must be a ctypes instance, not '%s'" % text_tp_name(value)
    return "byref() argument 1 must be _ctypes._CData, not %s" % text_bad_argument('byref', value)
# pyJVM: ticket 11, region ends: the text block ends (every line from the "ticket 11, the error texts" comment to here is added)
