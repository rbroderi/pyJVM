# SPDX-License-Identifier: MIT
# From PyPy release-pypy3.12-v8.1.1, lib_pypy/_ctypes/structure.py; modified for pyJVM, see PATCHES.md
# pyJVM: ticket 13, region begins: every line from here to "region ends" is rewritten after CPython's _ctypes.c and
# stgdict.c (plan 1.6 "Layout"): PyPy's StructOrUnion / StructOrUnionMeta middle classes, its Field and its layout
# code are gone.  PyCStructType (and union.py's UnionType) derive from CType_Type, Structure (and Union) from _CData,
# so the MROs are CPython's.  The storage info (CPython's StgInfo) of a type is an _StgInfo in the type's own __dict__;
# sizes, offsets and the format come only from _layout_pyjvm.layout (ctypes._layout on 3.14+, _layout313 on 3.13).
import sys
import operator
import _pyjvm_rawffi as _rawffi
from _ctypes._lane import V313
from _ctypes.basics import _CData, CType_Type, text_sizeof_type, text_alignment_type, text_abstract_class
from _ctypes._compat import newmemoryview, bufferable
from _ctypes._cfield import CField, _STG, _copy_field, _has_stginfo, _extent


class _StgInfo(object):
    "The part of CPython's StgInfo a structure or union type needs."
    __slots__ = ('size', 'align', 'length', 'format', 'final', 'entries', 'ends', 'has_pointer', 'extent')

    def __init__(self):
        self.size = 0
        self.align = 0
        self.length = 0
        self.format = 'B'
        self.final = False
        self.entries = []        # the raw layout entries of every field, the base class' first
        self.ends = []           # the end offset of each raw entry
        self.has_pointer = False
        self.extent = 0          # _cfield._extent: the bytes the fields reach, at least size (not CPython's)

    def clone(self):
        "PyCStgInfo_clone, without the final flag."
        c = _StgInfo()
        c.size, c.align, c.length, c.format = self.size, self.align, self.length, self.format
        c.entries, c.ends, c.has_pointer, c.extent = list(self.entries), list(self.ends), self.has_pointer, self.extent
        return c


def _stg(tp):
    "The type's own StgInfo, or None (stginfo is not inherited: a subclass gets its own in __new__)."
    if isinstance(tp, type):
        return tp.__dict__.get(_STG)
    return None


def _set_raw(cls, stg, is_struct):
    "Hand the layout to the raw structure (Java computes no layout) and set the class attributes PyPy's code reads."
    extent = {'extent': stg.extent} if stg.extent > stg.size else {}
    raw = _rawffi.Structure(layout=stg.entries, size=stg.size, alignment=stg.align or 1, is_union=not is_struct, **extent)
    ts = type.__setattr__
    ts(cls, '_ffistruct_', raw)
    ts(cls, '_ffishape_', (raw, 1))
    ts(cls, '_ffiargshape_', (raw, 1))
    ts(cls, '_fficompositesize_', stg.size)
    ts(cls, '_ffiargtype', None)


def _is_struct(cls):
    return isinstance(cls, PyCStructType)


class _Hooks(object):
    "The class-side steps of update_stginfo that 3.13 runs from inside its layout loop (_layout313)."
    def __init__(self, cls, stg):
        self.cls = cls
        self.stg = stg

    def check_final(self):
        if self.stg is None:  # 3.13: the StgInfo lookup comes after the _pack_, _align_ and length checks
            raise TypeError("ctypes state is not initialized")
        if self.stg.final:
            raise AttributeError("_fields_ is final")

    def mark_final(self, tp):
        s = _stg(tp)
        if s is not None:
            s.final = True

    def set_field(self, name, prop):
        setattr(self.cls, name, prop)


def _update_stginfo(cls, fields, is_struct):
    "PyCStructUnionType_update_stginfo."
    if fields is None:
        return
    stg = _stg(cls)
    if stg is None and not V313:  # 3.13 raises the same text from hooks.check_final, after its first checks
        raise TypeError("ctypes state is not initialized")
    base = cls.__base__
    basestg = _stg(base)
    hooks = _Hooks(cls, stg)
    if not V313:
        hooks.check_final()
    from _ctypes._layout_pyjvm import layout
    result = layout(cls, fields, is_struct, base if basestg is not None else None, hooks)
    total_align = operator.index(result.align)
    if total_align < 0:
        raise ValueError("align must be a non-negative integer")
    total_size = operator.index(result.size)
    if total_size < 0:
        raise ValueError("size must be a non-negative integer")
    fmt = result.format_spec
    props = tuple(result.fields)
    has_pointer = False
    for i, prop in enumerate(props):
        if not V313:
            if not isinstance(prop, CField):
                t = type(prop)
                tname = t.__qualname__ if t.__module__ in ('builtins', '__main__') else t.__module__ + '.' + t.__qualname__
                raise TypeError("fields must be of type CField, got %s" % tname)
            if prop._index != i:
                raise ValueError("field %r index mismatch (expected %d, got %d)" % (prop._name, i, prop._index))
        ft = prop._type
        if ft._is_pointer_like() or ft._has_pointer():
            has_pointer = True
        if not V313:
            hooks.mark_final(ft)
            setattr(cls, prop._name, prop)
    pairs = list(zip(basestg.entries, basestg.ends)) if basestg is not None else []
    extent = max(total_size, basestg.extent if basestg is not None else 0)
    for prop in props:
        # The raw entry only places the field's storage for libffi and the descriptor; field access uses the CField's
        # own offset.  3.13 gives a union's continued bit field a negative offset: its storage is placed at 0; a 3.13
        # bit field whose type is wider than the whole (packed) structure has no raw entry.
        if not prop._bit_size:
            extent = max(extent, prop._byte_offset + _extent(prop._type))
        fsize = prop._type._sizeofinstances()
        if fsize > total_size:
            continue
        off = min(max(prop._byte_offset, 0), total_size - fsize)
        pairs.append((('_%d' % len(pairs), prop._type._ffishape_, off, 0, 0), off + fsize))
    # A union subclass can be smaller than its base: the base's wider fields keep no raw entry, only the extent.
    pairs = [p for p in pairs if p[1] <= total_size]
    stg.format = fmt
    stg.size = total_size
    stg.align = total_align
    stg.length = (basestg.length if basestg is not None else 0) + len(props)
    stg.entries = [p[0] for p in pairs]
    stg.ends = [p[1] for p in pairs]
    stg.extent = extent
    stg.has_pointer = has_pointer
    _set_raw(cls, stg, is_struct)
    if stg.final:
        raise AttributeError("Structure or union cannot contain itself")
    stg.final = True
    _make_anon_fields(cls)


def _make_anon_fields(cls):
    "stgdict.c MakeAnonFields."
    try:
        anon = getattr(cls, '_anonymous_')
    except AttributeError:
        return
    names = _sequence_fast(anon, "_anonymous_ must be a sequence")
    for fname in names:
        if not isinstance(fname, str):  # PyObject_GetAttr's text
            raise TypeError("attribute name must be string, not '%s'" % type(fname).__name__)
        descr = getattr(cls, fname)
        if type(descr) is not CField:
            raise AttributeError("'%s' is specified in _anonymous_ but not in _fields_" % (fname,))
        object.__setattr__(descr, '_anonymous', True)
        _make_fields(cls, descr, descr._index, descr._byte_offset)


def _sequence_fast(obj, text):
    "PySequence_Fast: a list or tuple as it is, any other iterable as a list, else TypeError(text)."
    if isinstance(obj, (list, tuple)):
        return obj
    try:
        it = iter(obj)
    except TypeError:
        raise TypeError(text) from None
    return list(it)


def _make_fields(cls, descr, index, offset):
    "stgdict.c MakeFields: the fields of an anonymous member, as fields of cls."
    proto = descr._type
    fields = _sequence_fast(getattr(proto, '_fields_'), "_fields_ must be a sequence")
    for pair in fields:
        if not isinstance(pair, tuple):
            raise SystemError("new style getargs format but argument is not a tuple")
        if not 2 <= len(pair) <= 3:  # PyArg_ParseTuple(pair, "OO|O", ...)
            raise TypeError("function takes at %s %d arguments (%d given)"
                            % ((('least', 2) if len(pair) < 2 else ('most', 3)) + (len(pair),)))
        fname = pair[0]
        fdescr = getattr(proto, fname)
        if type(fdescr) is not CField:
            raise TypeError("unexpected type")
        if fdescr._anonymous:
            _make_fields(cls, fdescr, index + fdescr._index, offset + fdescr._byte_offset)
            continue
        setattr(cls, fname, _copy_field(fdescr, offset, index))


# ---- the metaclass methods (PyCStructType and UnionType) ------------------------------------------------------------

def _meta_new(meta, name, bases, namespace, **kwds):
    "type.__new__, then StructUnionType_init (run here: CPython's type() calls the metaclass' init as well)."
    if '__module__' not in namespace:  # C4: CPython names the module of the frame that made the type (type() included)
        from _ctypes.array import _caller_module
        module = _caller_module()
        if module is not None:
            namespace = dict(namespace)
            namespace['__module__'] = module
    cls = type.__new__(meta, name, bases, namespace, **kwds)
    if bases == (_CData,) and cls.__dict__.get('__module__') == '_ctypes':
        return cls  # Structure and Union themselves have no StgInfo
    d = cls.__dict__
    if '_abstract_' in d:
        return cls
    stg = _StgInfo()
    type.__setattr__(cls, _STG, stg)
    if '_fields_' in d:
        setattr(cls, '_fields_', d['_fields_'])
        return cls
    basestg = _stg(cls.__base__)
    if basestg is None:
        _set_raw(cls, stg, _is_struct(cls))
        return cls
    stg = basestg.clone()
    type.__setattr__(cls, _STG, stg)
    basestg.final = True
    return cls


def _meta_setattr(cls, name, value, is_struct):
    if type(name) is str and name == '_fields_':
        if V313:  # 3.13 sets the attribute first: a failed update leaves the new _fields_ in place (B9)
            type.__setattr__(cls, name, value)
            _update_stginfo(cls, value, is_struct)
        else:
            _update_stginfo(cls, value, is_struct)
            type.__setattr__(cls, name, value)
        return
    type.__setattr__(cls, name, value)


def _from_address(cls, address):
    "PyCData_AtAddress."
    stg = _stg(cls)
    if stg is None:
        raise TypeError(text_abstract_class())
    if isinstance(address, _rawffi.StructureInstance):
        address = address.buffer
    if not isinstance(address, int):
        try:
            address = operator.index(address)
        except TypeError:
            raise TypeError("integer expected") from None
    stg.final = True
    instance = bufferable.__new__(cls)
    instance.__dict__['_buffer'] = cls._ffistruct_.fromaddress(address & (sys.maxsize * 2 + 1))
    return instance


def _sizeofinstances(cls):
    stg = _stg(cls)
    if stg is None:
        raise TypeError(text_sizeof_type())
    return stg.size


def _alignmentofinstances(cls):
    stg = _stg(cls)
    if stg is None:
        raise TypeError(text_alignment_type())
    return stg.align


def _is_abstract(cls):
    return _stg(cls) is None


def _CData_output(cls, resarray, base=None, index=-1):
    "PyCData_FromBaseObj."
    stg = _stg(cls)
    if stg is not None:
        stg.final = True
    res = bufferable.__new__(cls)
    res.__dict__['_buffer'] = cls._ffistruct_.fromaddress(resarray.buffer)
    if base is not None:
        res.__dict__['_base'] = base
        res.__dict__['_index'] = index
    return res


def _CData_retval(cls, resbuffer):
    res = bufferable.__new__(cls)
    res.__dict__['_buffer'] = resbuffer
    return res


def _getformat(cls):
    stg = _stg(cls)
    if stg is None or stg.format is None:
        return 'B'
    return stg.format


def _has_pointer(cls):
    stg = _stg(cls)
    return stg is not None and stg.has_pointer


# ---- the instance methods (Structure and Union) ---------------------------------------------------------------------

def _su_new(cls, *args, **kwds):
    "GenericPyCData_new."
    stg = _stg(cls)
    if stg is None:
        raise TypeError(text_abstract_class())
    stg.final = True
    self = bufferable.__new__(cls)
    self.__dict__['_buffer'] = cls._ffistruct_(autofree=True)
    return self


_NO_FIELDS = object()


def _init_pos_args(self, tp, args, kwds, index):
    "_ctypes.c _init_pos_args: the base classes' fields first."
    base = tp.__base__
    if _stg(base) is not None:
        index = _init_pos_args(self, base, args, kwds, index)
    fields = tp.__dict__.get('_fields_', _NO_FIELDS)
    if fields is _NO_FIELDS:
        return index
    length = _stg(tp).length
    i = index
    while i < length and i < len(args):
        if i - index >= len(fields):  # 3.13 (B9): _fields_ replaced after a failed setattr; the runtime's text differs
            raise IndexError("%s index out of range" % ('tuple' if isinstance(fields, tuple) else 'list'))
        name = fields[i - index][0]
        if kwds and name in kwds:
            raise TypeError("duplicate values for field %r" % (name,))
        setattr(self, name, args[i])
        i += 1
    return length


def _su_init(self, *args, **kwds):
    "_ctypes.c Struct_init."
    if args:
        res = _init_pos_args(self, type(self), args, kwds, 0)
        if res < len(args):
            raise TypeError("too many initializers")
    for name, value in kwds.items():
        setattr(self, name, value)


def _get_buffer_for_param(self):
    return self


def _get_buffer_value(self):
    return self._buffer.buffer


def _copy_to(self, addr):
    n = type(self)._sizeofinstances()
    if n:
        _rawffi.rawstring2charp(addr, _rawffi.charp2rawstring(self._buffer.buffer, n))


def _to_ffi_param(self):
    return self._buffer  # not copied, as CPython


def _buffer(self, flags):
    fmt = type(self)._getformat()
    itemsize = type(self)._sizeofinstances()
    return newmemoryview(memoryview(self._buffer), itemsize, fmt, ())


class PyCStructType(CType_Type):
    "metatype for the CData Objects"
    __module__ = '_ctypes'

    def __new__(meta, name, bases, namespace, **kwds):
        return _meta_new(meta, name, bases, namespace, **kwds)

    def __setattr__(cls, name, value):
        _meta_setattr(cls, name, value, True)

    from_address = _from_address
    _sizeofinstances = _sizeofinstances
    _alignmentofinstances = _alignmentofinstances
    _is_abstract = _is_abstract
    _CData_output = _CData_output
    _CData_retval = _CData_retval
    _getformat = _getformat
    _has_pointer = _has_pointer


class Structure(_CData, metaclass=PyCStructType):
    "Structure base class"
    __module__ = '_ctypes'

    def __new__(cls, *args, **kwds):
        return _su_new(cls)

    __init__ = _su_init
    _init_no_arg_ = _su_init
    _get_buffer_for_param = _get_buffer_for_param
    _get_buffer_value = _get_buffer_value
    _copy_to = _copy_to
    _to_ffi_param = _to_ffi_param
    __buffer__ = _buffer


class _StructOrUnionCheck(type):
    def __instancecheck__(cls, obj):
        from _ctypes.union import Union
        return isinstance(obj, (Structure, Union))


class StructOrUnion(object, metaclass=_StructOrUnionCheck):
    "function.py's name for 'a structure or union instance' (in no MRO): isinstance and a fresh instance."
    def __new__(cls):
        return _su_new(cls)
# pyJVM: ticket 13, region ends
