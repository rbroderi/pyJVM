# SPDX-License-Identifier: MIT
# From PyPy release-pypy3.12-v8.1.1, lib_pypy/_ctypes/array.py; modified for pyJVM, see PATCHES.md
from _pyjvm_rawffi import alt as _ffi  # pyJVM: _rawffi is _pyjvm_rawffi (plan 1.5)
import _pyjvm_rawffi as _rawffi  # pyJVM: same

from _ctypes.basics import _CData, cdata_from_address, _CDataMeta, sizeof, _ctypes_property
from _ctypes.basics import keepalive_key, store_reference, ensure_objects
from _ctypes.basics import CArgObject, as_ffi_pointer
from _ctypes._compat import GenericAlias  # pyJVM: B4, types.GenericAlias
import sys, struct
from _ctypes import _compat as __pypy__  # pyJVM: B2, __pypy__.newmemoryview is _compat.newmemoryview
from _ctypes._lane import V313, GE315  # pyJVM: the language lanes

def _caller_module():  # pyJVM: C4, the module a type created by this package belongs to
    # CPython's type_new takes __module__ from the nearest Python frame, which is the user's; here the package's own
    # frames come first, so skip them.
    try:
        frame = sys._getframe(1)
    except (AttributeError, ValueError):
        return None
    while frame is not None:
        name = frame.f_globals.get('__name__')
        if name != '_ctypes' and not (isinstance(name, str) and name.startswith('_ctypes.')):
            return name
        frame = frame.f_back
    return None

def _needsfree(self):  # pyJVM: _b_needsfree_ is 1 for an object that owns its memory (an autofree raw array), else 0
    return 1 if isinstance(self._buffer, _rawffi.ArrayInstanceAutoFree) else 0

_PLAIN_CODES = 'cbBhHiIlLqQfdgu?zZP'  # pyJVM: the simple type codes whose values are stored by the type's own setfunc in CPython (zZP: ticket 11)
from _ctypes.basics import text_tp_name  # pyJVM: ticket 11

def _item_cobj(itemtype, value):  # pyJVM: CPython stores an array or pointer item through the item type's setfunc
    code = getattr(itemtype, '_type_', None)
    if isinstance(code, str) and code in _PLAIN_CODES and not isinstance(value, itemtype):
        if isinstance(value, _CData):  # pyJVM: ticket 11, CPython's text for a ctypes instance of another type (T1: a CArgObject is no _CData)
            raise TypeError("incompatible types, %s instance instead of %s instance" % (type(value).__name__, itemtype.__name__))
        return itemtype(value)
    if type(value) is CArgObject:  # pyJVM: ticket 11 / T1, CPython's CArgObject is stored by no field or item
        raise TypeError("expected %s instance, got %s" % (itemtype.__name__, text_tp_name(value)))
    if isinstance(itemtype, PyCArrayType):  # pyJVM: T1, an array item or field takes bytes / str / tuple (store only)
        return itemtype._array_store(value)  # pyJVM: T1
    if value is None:  # pyJVM: T1
        from _ctypes.pointer import PyCPointerType  # pyJVM: T1 (pointer.py imports this module)
        if isinstance(itemtype, PyCPointerType):  # pyJVM: T1
            return itemtype()  # pyJVM: T1, a pointer item or field set to None is NULL (from_param(None) is None, as CPython)
    cobj = itemtype.from_param(value)  # pyJVM: T1
    if type(cobj) is CArgObject:  # pyJVM: T1, a pointer item given an instance of its target (from_param's byref): _PyCData_set's text
        raise TypeError("incompatible types, %s instance instead of %s instance" % (text_tp_name(value), itemtype.__name__))  # pyJVM: T1
    return cobj  # pyJVM: T1

def _nbytes(self):  # pyJVM: the size of the object's own block (CPython's b_size), which resize() changes
    return memoryview(self._buffer).nbytes

def _as_index(index):  # pyJVM: PyNumber_Index of an object that has __index__: the result must be an int
    result = index.__index__()
    if not isinstance(result, int):
        if GE315:
            raise TypeError("%s.__index__() must return an int, not %s" % (type(index).__name__, type(result).__name__))
        raise TypeError("__index__ returned non-int (type %s)" % type(result).__name__)
    return int(result)

def _index_of(index, text):  # pyJVM: PyIndex_Check + PyNumber_AsSsize_t(item, IndexError)
    if isinstance(index, int):  # the runtime's bool has no __index__ on its type
        index = int(index)
    elif hasattr(type(index), '__index__'):
        index = _as_index(index)
    else:
        raise TypeError(text)
    if not -sys.maxsize - 1 <= index <= sys.maxsize:
        raise IndexError("cannot fit 'int' into an index-sized integer")
    return index

class PyCArrayType(_CDataMeta):  # pyJVM: CPython's metaclass name (alias ArrayMeta below)
    __module__ = '_ctypes'  # pyJVM: __module__ as CPython's _ctypes types report it
    def __new__(self, name, cls, typedict):
        res = type.__new__(self, name, cls, typedict)

        if cls == (_CData,): # this is the Array class defined below
            res._ffiarray = None
            return res
        if not hasattr(res, '_length_'):
            raise AttributeError("class must define a '_length_' attribute")  # pyJVM: CPython's text
        if not isinstance(res._length_, int):
            raise TypeError("The '_length_' attribute must be an integer")
        if res._length_ < 0:
            raise ValueError("The '_length_' attribute must not be negative")
        if res._length_ > sys.maxsize:  # pyJVM: CPython's PyLong_AsSsize_t overflow text
            raise OverflowError("The '_length_' attribute is too large")
        if not hasattr(res, '_type_'):  # pyJVM: CPython's text
            raise AttributeError("class must define a '_type_' attribute")
        if not isinstance(res._type_, _CDataMeta):  # pyJVM: CPython's text
            raise TypeError("_type_ must have storage info")
        if res._length_ * res._type_._sizeofinstances() > sys.maxsize:  # pyJVM: CPython's text
            raise OverflowError("array too large")
        ffiarray = res._ffiarray = _rawffi.Array(res._type_._ffishape_)
        subletter = getattr(res._type_, '_type_', None)
        if subletter == 'c':
            # pyJVM: CPython's char array accessors use the object's own buffer size (b_size), which resize() changes
            def getvalue(self):
                return _rawffi.charp2string(self._buffer.buffer,
                                            _nbytes(self))
            def setvalue(self, val):
                # pyJVM: CPython's CharArray_set_value rules and texts
                if not isinstance(val, bytes):
                    raise TypeError("bytes expected instead of %s instance" % type(val).__name__)
                size = _nbytes(self)
                if len(val) > size:
                    raise ValueError("byte string too long")
                _rawffi.rawstring2charp(self._buffer.buffer, val)
                if len(val) < size:
                    _rawffi.rawstring2charp(self._buffer.buffer + len(val), b'\x00')
            res.value = _ctypes_property(getvalue, setvalue, _nodelete)  # pyJVM: explicit deleter (CPython's text)

            def getraw(self):
                return _rawffi.charp2rawstring(self._buffer.buffer,
                                               _nbytes(self))

            def setraw(self, buffer):
                # pyJVM: CPython's CharArray_set_raw: any bytes-like object, its text when it is not one
                try:
                    data = bytes(memoryview(buffer))
                except TypeError:
                    raise TypeError("a bytes-like object is required, not '%s'" % type(buffer).__name__) from None
                if len(data) > _nbytes(self):
                    raise ValueError("byte string too long")
                _rawffi.rawstring2charp(self._buffer.buffer, data)
            res.raw = property(getraw, setraw, _nodelete)  # pyJVM: explicit deleter
        elif subletter == 'u':
            def getvalue(self):
                return _rawffi.wcharp2unicode(self._buffer.buffer,
                                              _nbytes(self) // self._type_._sizeofinstances())

            def setvalue(self, val):
                # pyJVM: CPython's WCharArray_set_value rules and texts (the size is the buffer's, as resize() changes it)
                if not isinstance(val, str):
                    raise TypeError("unicode string expected instead of %s instance" % type(val).__name__)
                size = _nbytes(self) // self._type_._sizeofinstances()
                if len(val) > size:
                    raise ValueError("string too long")
                target = self._buffer
                if size > self._length_:  # the grown tail is not an item of the raw array: write it by address
                    target = _rawffi.Array('u').fromaddress(self._buffer.buffer, size)
                for i in range(len(val)):
                    target[i] = val[i]
                if len(val) < size:
                    target[len(val)] = u'\x00'
            res.value = _ctypes_property(getvalue, setvalue, _nodelete)  # pyJVM: explicit deleter

        res._ffishape_ = (ffiarray, res._length_)
        res._fficompositesize_ = res._sizeofinstances()
        return res

    from_address = cdata_from_address

    def _sizeofinstances(self):
        if self._ffiarray is None:
            raise TypeError("abstract class")
        size, alignment = self._ffiarray.size_alignment(self._length_)
        return size

    def _alignmentofinstances(self):
        return self._type_._alignmentofinstances()

    def _CData_output(self, resarray, base=None, index=-1):
        types = _ffi.types  # pyJVM: was 'from _rawffi.alt import types' (_pyjvm_rawffi.alt is not a registered submodule)
        # If a char_p or unichar_p is received, skip the string interpretation
        try:
            deref = type(base)._deref_ffiargtype()
        except AttributeError:
            deref = None
        if deref != types.char_p and deref != types.unichar_p:
            # this seems to be a string if we're array of char, surprise!
            from ctypes import c_char, c_wchar
            if self._type_ is c_char:
                return _rawffi.charp2string(resarray.buffer, self._length_)
            if self._type_ is c_wchar:
                return _rawffi.wcharp2unicode(resarray.buffer, self._length_)
        res = self.__new__(self)
        ffiarray = self._ffiarray.fromaddress(resarray.buffer, self._length_)
        res._buffer = ffiarray
        if base is not None:
            res._base = base
            res._index = index
        return res

    def _CData_retval(self, resbuffer):
        raise NotImplementedError

    # pyJVM: T1, from_param is CDataType_from_param (the metaclass's): an instance, a CArgObject of an item, or
    # _as_parameter_; PyPy's conversions of bytes / str / tuple moved to _array_store (stores only, as CPython's setfunc)
    def _array_store(self, value):  # pyJVM: T1, PyPy's from_param body: a field or item store of an array type
        # array accepts very strange parameters as part of structure
        # or function argument...
        from ctypes import c_char, c_wchar
        if isinstance(value, self):
            return value
        if hasattr(self, '_type_'):
            if issubclass(self._type_, c_char):
                if isinstance(value, bytes):
                    if len(value) > self._length_:
                        raise ValueError("Invalid length")
                    value = self(*value)
                elif not isinstance(value, self):
                    raise TypeError("expected bytes, %s found"
                                    % (value.__class__.__name__,))
            elif issubclass(self._type_, c_wchar):
                if isinstance(value, str):
                    if len(value) > self._length_:
                        raise ValueError("Invalid length")
                    value = self(*value)
                elif not isinstance(value, self):
                    raise TypeError("expected unicode string, %s found"
                                    % (value.__class__.__name__,))
        if isinstance(value, tuple):
            if len(value) > self._length_:
                raise RuntimeError("Invalid length")
            value = self(*value)
        return _CDataMeta.from_param(self, value)

    def _build_ffiargtype(self):
        return _ffi.types.Pointer(self._type_.get_ffi_argtype())

    def _deref_ffiargtype(self):
        return self._type_.get_ffi_argtype()

    def _getformat(self):
        shape = []
        tp = self
        while hasattr(tp, '_length_'):
            shape.append(tp._length_)
            tp = tp._type_
        return "(%s)%s" % (','.join([str(n) for n in shape]), tp._getformat())

    def _has_pointer(self):
        return self._type_._is_pointer_like() or self._type_._has_pointer()


ArrayMeta = PyCArrayType  # pyJVM: the in-package name


def array_get_slice_params(self, index):
    # pyJVM: only arrays use this now; a pointer slices through _Pointer._slice_getitem (pointer.py, CPython's Pointer_subscript)
    return index.indices(self._length_)

def array_slice_setitem(self, index, value):
    start, stop, step = self._get_slice_params(index)
    positions = range(start, stop, step)
    try:  # pyJVM: CPython's PySequence_Length failure ends in the same ValueError as a length mismatch
        otherlen = len(value)
    except TypeError:
        otherlen = -1
    if otherlen != len(positions):
        raise ValueError("Can only assign sequence of same size")  # pyJVM: CPython's text (PyPy: "... slices of the same length")
    for i, j in enumerate(positions):
        self[j] = value[i]

def array_slice_getitem(self, index):
    start, stop, step = self._get_slice_params(index)
    l = [self[i] for i in range(start, stop, step)]
    letter = getattr(self._type_, '_type_', None)
    if letter == 'c':
        return b"".join(l)
    if letter == 'u':
        return u"".join(l)
    return l

class Array(_CData, metaclass=ArrayMeta):
    __module__ = '_ctypes'  # pyJVM: __module__ as CPython's _ctypes types report it
    _ffiargshape_ = 'P'

    def __init__(self, *args):
        if self._ffiarray is None:  # pyJVM: CPython's text for the abstract Array class
            raise TypeError("abstract class")
        if not hasattr(self, '_buffer'):
            from _ctypes._cfield import _extent  # pyJVM: ticket 13, items whose fields reach past their size
            self._buffer = self._ffiarray(self._length_, autofree=True, minsize=_extent(type(self)))  # pyJVM: ticket 13
        for i, arg in enumerate(args):
            self[i] = arg
    _init_no_arg_ = __init__

    _b_needsfree_ = property(_needsfree)  # pyJVM: 1 when the array owns its memory, else 0 (CPython's int)

    def _fix_index(self, index, text="indices must be integers"):  # pyJVM: CPython's texts ("indices must be integer" for stores)
        index = _index_of(index, text)
        if index < 0:
            index += self._length_
        if 0 <= index < self._length_:
            return index
        else:
            raise IndexError("invalid index")  # pyJVM: CPython's text

    def __delitem__(self, index):  # pyJVM: CPython's text
        raise TypeError("Array does not support item deletion")

    _get_slice_params = array_get_slice_params
    _slice_getitem = array_slice_getitem
    _slice_setitem = array_slice_setitem

    def _subarray(self, index):
        """Return a _rawffi array of length 1 whose address is the same as
        the index'th item of self."""
        address = self._buffer.itemaddress(index)
        return self._ffiarray.fromaddress(address, 1)

    def __setitem__(self, index, value):
        if isinstance(index, slice):
            self._slice_setitem(index, value)
            return
        index = self._fix_index(index, "indices must be integer")  # pyJVM: CPython's store text
        cobj = _item_cobj(self._type_, value)  # pyJVM: the item type's setfunc rule, was self._type_.from_param(value)
        if ensure_objects(cobj) is not None:
            store_reference(self, index, cobj._objects)
        arg = cobj._get_buffer_value()
        if self._type_._fficompositesize_ is None:
            self._buffer[index] = arg
            # something more sophisticated, cannot set field directly
        else:
            from ctypes import memmove
            dest = self._buffer.itemaddress(index)
            memmove(dest, arg, self._type_._fficompositesize_)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return self._slice_getitem(index)
        index = self._fix_index(index)
        return self._type_._CData_output(self._subarray(index), self, index)

    def __len__(self):
        return self._length_

    # pyJVM: T1, _get_buffer_for_param (PyPy's only use of its CArgObject wrapper; nothing called it) is removed
    def _get_buffer_value(self):
        return self._buffer.buffer

    def _to_ffi_param(self):
        return self._get_buffer_value()

    def _as_ffi_pointer_(self, ffitype):
        return as_ffi_pointer(self, ffitype)

    def __buffer__(self, flags):
        shape = []
        tp = type(self)
        while hasattr(tp, '_length_'):
            shape.append(tp._length_)
            tp = tp._type_
        fmt = tp._getformat()
        itemsize = sizeof(tp)
        return __pypy__.newmemoryview(memoryview(self._buffer), itemsize, fmt, shape)

    def __class_getitem__(self, item):
        return GenericAlias(self, item)

ARRAY_CACHE = {}
import _thread  # pyJVM: ticket 18, threads racing create_array_type
_ARRAY_LOCK = _thread.allocate_lock()  # pyJVM: same

def _nodelete(self):  # pyJVM: CPython's text for deleting a getset without a deleter
    raise TypeError("can't delete attribute")

def create_array_type(base, length):
    if not isinstance(length, int) and not hasattr(type(length), '__index__'):  # pyJVM: CPython's sq_repeat text (a bool is an int)
        raise TypeError("can't multiply sequence by non-int of type '%s'" % type(length).__name__)
    length = int(length) if isinstance(length, int) else _as_index(length)
    if length < 0:
        raise ValueError("Array length must be >= 0, not %d" % length)  # pyJVM: CPython's text
    if length * base._sizeofinstances() > sys.maxsize:
        raise OverflowError("array too large")
    key = (base, length)
    try:
        return ARRAY_CACHE[key]
    except KeyError:
        name = "%s_Array_%d" % (base.__name__, length)
        tpdict = dict(
            _length_ = length,
            _type_ = base
        )
        module = _caller_module()  # pyJVM: C4, CPython names the module of the frame that asked for the type
        if module is not None:
            tpdict['__module__'] = module
        cls = ArrayMeta(name, (Array,), tpdict)
        with _ARRAY_LOCK:  # pyJVM: ticket 18, the first type stored wins and every racing thread gets it, as CPython,
            return ARRAY_CACHE.setdefault(key, cls)  # pyJVM: which fills this cache in C under the GIL

byteorder = {'little': '<', 'big': '>'}
swappedorder = {'little': '>', 'big': '<'}

def get_format_str(typ):
    return typ._getformat()
