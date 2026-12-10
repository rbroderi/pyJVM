# SPDX-License-Identifier: MIT
# From PyPy release-pypy3.12-v8.1.1, lib_pypy/_ctypes/pointer.py; modified for pyJVM, see PATCHES.md

import _pyjvm_rawffi as _rawffi  # pyJVM: _rawffi is _pyjvm_rawffi (plan 1.5)
from _pyjvm_rawffi import alt as _ffi  # pyJVM: same
from _ctypes.basics import _CData, _CDataMeta, cdata_from_address, ArgumentError
from _ctypes.basics import keepalive_key, store_reference, ensure_objects
from _ctypes.basics import sizeof, byref, as_ffi_pointer
from _ctypes.basics import CArgObject, text_tp_name  # pyJVM: T1
from _ctypes.array import Array  # pyJVM: the slice helpers of array.py are not used here any more
from _ctypes.array import _caller_module, _needsfree, _item_cobj, _index_of  # pyJVM: C4 and CPython's item rules
from _ctypes._lane import V313, GE314  # pyJVM: the language lanes

from _ctypes._compat import builtinify  # pyJVM: no __pypy__

# This cache maps types to pointers to them.
_pointer_type_cache = {}

DEFAULT_VALUE = object()


def _set_proto(cls, TP):  # pyJVM: CPython's PyCPointerType_SetProto (checks and texts per lane)
    if not isinstance(TP, type):
        raise TypeError("_type_ must be a type")
    if not isinstance(TP, _CDataMeta):
        if V313:
            raise TypeError("_type_ must have storage info")
        raise TypeError("%r must have storage info" % (TP,))
    if GE314 and '__pointer_type__' not in TP.__dict__:  # pyJVM: the first pointer type made for a type becomes its __pointer_type__
        type.__setattr__(TP, '__pointer_type__', cls)


class PyCPointerType(_CDataMeta):  # pyJVM: CPython's metaclass name (alias PointerType below)
    __module__ = '_ctypes'  # pyJVM: __module__ as CPython's _ctypes types report it
    def __new__(self, name, cls, typedict):
        d = dict(
            size       = _rawffi.sizeof('P'),
            align      = _rawffi.alignment('P'),
            length     = 1,
            _ffiargshape_ = 'P',
            _ffishape_  = 'P',
            _fficompositesize_ = None,
        )
        if '__module__' not in typedict:  # pyJVM: C4, CPython names the module of the frame that asked for the type
            module = _caller_module()
            if module is not None:
                typedict = dict(typedict)
                typedict['__module__'] = module
        # XXX check if typedict['_type_'] is any sane
        # XXX remember about paramfunc
        obj = type.__new__(self, name, cls, typedict)
        for k, v in d.items():
            setattr(obj, k, v)
        if '_type_' in typedict:
            self.set_type(obj, typedict['_type_'])
        else:
            def __init__(self, value=None):
                raise TypeError("Cannot create instance: has no _type_")  # pyJVM: CPython's text (PyPy: "%s has no type")
            obj.__init__ = __init__
        return obj

    def from_param(self, value):
        if value is None:
            return None  # pyJVM: T1, CPython's PyCPointerType_from_param (was self(None): a NULL pointer instance)
        if isinstance(value, self):
            return value
        if hasattr(self, '_type_'):
            # If we expect POINTER(<type>), but receive a <type> instance, accept
            # it by calling byref(<type>).
            if isinstance(value, self._type_):
                return byref(value)
            # Array instances are also pointers when the item types are the same.
            if isinstance(value, (_Pointer, Array)):
                if issubclass(type(value)._type_, self._type_):
                    return value
        return _CDataMeta.from_param(self, value)

    def _sizeofinstances(self):
        return _rawffi.sizeof('P')

    def _alignmentofinstances(self):
        return _rawffi.alignment('P')

    def _is_pointer_like(self):
        return True

    def set_type(self, TP):
        if self is _Pointer:  # pyJVM: CPython's abstract class is the base _Pointer (PyPy tested for a missing _type_)
            raise TypeError('abstract class')
        _set_proto(self, TP)  # pyJVM: CPython's checks
        ffiarray = _rawffi.Array('P')
        def __init__(self, value=None):
            if not hasattr(self, '_buffer'):
                self._buffer = ffiarray(1, autofree=True)
            if value is not None:
                self.contents = value
        def _init_no_arg_(self):
            self._buffer = ffiarray(1, autofree=True)
        self._ffiarray = ffiarray
        self.__init__ = __init__
        self._init_no_arg_ = _init_no_arg_
        self._type_ = TP

    def _build_ffiargtype(self):
        return _ffi.types.Pointer(self._type_.get_ffi_argtype())

    def _deref_ffiargtype(self):
        return self._type_.get_ffi_argtype()

    from_address = cdata_from_address

    def _getformat(self):
        return '&' + self._type_._getformat()

PointerType = PyCPointerType  # pyJVM: the in-package name


if GE314:  # pyJVM: 3.14+ _ctypes.CType_Type.__pointer_type__ (attribute of every ctypes type; not inherited)
    # The value lives in the type's own __dict__ under the name __pointer_type__: that is where the runtime's class setattr
    # puts a user's `S.__pointer_type__ = LP` (and what Lib/ctypes' _pointer_type_cache writes), and a type and its pointer type
    # form an ordinary reference cycle the collector can free. The descriptor below stops subclasses from inheriting it.
    def _get_pointer_type(cls):
        try:
            return cls.__dict__['__pointer_type__']
        except KeyError:
            raise AttributeError("%r has no attribute '__pointer_type__'" % (cls,)) from None

    def _set_pointer_type(cls, value):
        type.__setattr__(cls, '__pointer_type__', value)

    def _del_pointer_type(cls):  # CPython clears the slot and does not complain when it is empty
        if '__pointer_type__' in cls.__dict__:
            type.__delattr__(cls, '__pointer_type__')

    class _PointerTypeSlot(object):  # a data descriptor class: it makes the lookup exact (not inherited)
        def __get__(self, cls, owner=None):
            if cls is None:
                return self
            return _get_pointer_type(cls)
        def __set__(self, cls, value):
            _set_pointer_type(cls, value)
        def __delete__(self, cls):
            _del_pointer_type(cls)

    _CDataMeta.__pointer_type__ = _PointerTypeSlot()


def _cdiv(a, b):  # pyJVM: C integer division (truncates toward zero); CPython's Pointer_subscript computes lengths with it
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q

def _ssize(value, error=ValueError):  # pyJVM: PyNumber_AsSsize_t(value, error)
    import operator
    value = operator.index(value)
    if not -sys.maxsize - 1 <= value <= sys.maxsize:
        raise error("cannot fit 'int' into an index-sized integer")
    return value

import sys  # pyJVM: for _ssize


class _Pointer(_CData, metaclass=PointerType):
    __module__ = '_ctypes'  # pyJVM: __module__ as CPython's _ctypes types report it

    def getcontents(self):
        addr = self._buffer[0]
        if addr == 0:
            raise ValueError("NULL pointer access")
        instance = self._type_.from_address(addr)
        instance.__dict__['_base'] = self
        return instance

    def setcontents(self, value):
        if not (isinstance(value, _CData) or isinstance(value, self._type_)):
            raise TypeError("expected %s instead of %s" % (
                self._type_.__name__, text_tp_name(value)))  # pyJVM: T1, tp_name ('_ctypes.CArgObject')
        self._objects = {keepalive_key(1):value}
        if value._ensure_objects() is not None:
            self._objects[keepalive_key(0)] = value._objects
        value = value._buffer
        self._buffer[0] = value

    def delcontents(self):  # pyJVM: CPython's text
        raise TypeError("Pointer does not support item deletion")

    _b_needsfree_ = property(_needsfree)  # pyJVM: 1 when the pointer owns its cell, else 0 (CPython's int)

    def _slice_getitem(self, index):
        # pyJVM: CPython's Pointer_subscript: a pointer has no length, so the slice is taken apart here, including the
        # C integer division that makes p[2:2:2] one item long
        step = index.step
        if step is None:
            step = 1
        else:
            step = _ssize(step)
            if step == 0:
                raise ValueError("slice step cannot be zero")
        start = index.start
        if start is None:
            if step < 0:
                raise ValueError("slice start is required for step < 0")
            start = 0
        else:
            start = _ssize(start)
        if index.stop is None:
            raise ValueError("slice stop is required")
        stop = _ssize(index.stop)
        if (step > 0 and start > stop) or (step < 0 and start < stop):
            length = 0
        elif step > 0:
            length = _cdiv(stop - start - 1, step) + 1
        else:
            length = _cdiv(stop - start + 1, step) + 1
        if length > 0 and self._buffer[0] == 0:  # pyJVM: CPython would read address 0 here and end the process
            raise ValueError("NULL pointer access")
        items = [self[start + i * step] for i in range(length)]
        letter = getattr(self._type_, '_type_', None)
        if letter == 'c':
            return b"".join(items)
        if letter == 'u':
            return u"".join(items)
        return items

    def _subarray(self, index=0):
        """Return a _rawffi array of length 1 whose address is the same as
        the index'th item to which self is pointing."""
        address = self._buffer[0]
        address += index * sizeof(self._type_)
        return self._type_.from_address(address)._buffer

    def __getitem__(self, index):
        if isinstance(index, slice):
            return self._slice_getitem(index)
        index = _index_of(index, "Pointer indices must be integer")  # pyJVM: CPython's text (also accepts the runtime's bool)
        if self._buffer[0] == 0:  # pyJVM: CPython's NULL check (PyPy read address 0)
            raise ValueError("NULL pointer access")
        return self._type_._CData_output(self._subarray(index), self, index)

    def __setitem__(self, index, value):
        # pyJVM: CPython's sq_ass_item wrapper text; a slice or a non-index type gets it too
        index = _index_of(index, "sequence index must be integer, not '%s'" % type(index).__name__)
        if self._buffer[0] == 0:  # pyJVM: CPython's NULL check
            raise ValueError("NULL pointer access")
        cobj = _item_cobj(self._type_, value)  # pyJVM: the item type's setfunc rule, was self._type_.from_param(value)
        if ensure_objects(cobj) is not None:
            store_reference(self, index, cobj._objects)
        address = self._buffer[0]
        address += index * sizeof(self._type_)
        cobj._copy_to(address)

    def __delitem__(self, index):  # pyJVM: CPython's text
        raise TypeError("Pointer does not support item deletion")

    def __bool__(self):
        return self._buffer[0] != 0

    contents = property(getcontents, setcontents, delcontents)  # pyJVM: with CPython's deleter
    _obj = property(getcontents) # byref interface

    def _as_ffi_pointer_(self, ffitype):
        return as_ffi_pointer(self, ffitype)

def _cast_addr(ptr, obj, tp):
    # pyJVM: CPython's checks and texts for argument 2
    if not isinstance(tp, _CDataMeta):
        raise TypeError("cast() argument 2 must be a pointer type")
    if not tp._is_pointer_like():
        raise TypeError("cast() argument 2 must be a pointer type, not %s" % (tp.__name__,))
    result = tp._newowninstance_()
    if isinstance(obj, int):
        result._buffer[0] = obj
        return result
    elif obj is None:
        return result
    elif isinstance(obj, Array):
        result._buffer[0] = obj._buffer
    elif type(obj) is CArgObject:  # pyJVM: T1, the address the c_void_p conversion produced (byref's offset included)
        result._buffer[0] = ptr  # pyJVM: T1
        result.__dict__['_keep_param'] = obj  # pyJVM: T1, _objects stays None as in CPython; this keeps the block alive
        return result  # pyJVM: T1
    elif isinstance(obj, (bytes, str)):
        # pyJVM: B1, bytes and str have no address on pyJVM: C sees an owned NUL-terminated copy that the result keeps alive
        # (`ptr` is the address of the temporary copy that the c_void_p conversion made, which dies with the call)
        if isinstance(obj, bytes):
            copy = _rawffi.Array('c')(len(obj) + 1, obj)
        else:
            copy = _rawffi.Array('u')(len(obj) + 1, obj)
        result._buffer[0] = copy.buffer
        result._objects = {keepalive_key(1): copy}
        return result
    elif not (isinstance(obj, _CData) and type(obj)._is_pointer_like()):
        raise TypeError("cast() argument 1 must be a pointer, not %s"
                        % (type(obj),))
    else:
        result._buffer[0] = obj._buffer[0]

    # The casted objects '_objects' member:
    # From now on, both objects will use the same dictionary
    # It must certainly contain the source objects
    # It must contain the source object itself.
    if obj._ensure_objects() is not None:
        result._objects = obj._objects
        if isinstance(obj._objects, dict):
            result._objects[id(obj)] =  obj

    return result

if V313:
    # pyJVM: 3.13's _ctypes.POINTER (CPython's create_pointer_type): the cache is the dict ctypes.__init__ mutates
    import _thread  # pyJVM: ticket 18, threads racing POINTER
    _POINTER_LOCK = _thread.allocate_lock()  # pyJVM: same
    @builtinify
    def POINTER(cls):
        try:
            return _pointer_type_cache[cls]
        except KeyError:
            pass
        if type(cls) is str:
            klass = type(_Pointer)("LP_%s" % cls,
                                   (_Pointer,),
                                   {})
            _pointer_type_cache[id(klass)] = klass
            return klass
        elif isinstance(cls, type):
            klass = type(_Pointer)("LP_%s" % cls.__name__,
                                   (_Pointer,),
                                   {'_type_': cls})
            with _POINTER_LOCK:  # pyJVM: ticket 18, the first type stored wins and every racing thread gets it, as
                return _pointer_type_cache.setdefault(cls, klass)  # pyJVM: CPython's C POINTER under the GIL
        raise TypeError("must be a ctypes type")
    _POINTER = POINTER
else:
    # pyJVM: 3.14+: ctypes.POINTER is Lib/ctypes code on __pointer_type__; this is the package's own lookup (byref, pointer)
    def _POINTER(cls):
        try:
            return cls.__pointer_type__
        except AttributeError:
            pass
        return type(_Pointer)("LP_%s" % cls.__name__,
                              (_Pointer,),
                              {'_type_': cls, '__module__': 'ctypes'})

@builtinify
def pointer(inst):
    return _POINTER(type(inst))(inst)
