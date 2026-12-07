# SPDX-License-Identifier: MIT
# From PyPy release-pypy3.12-v8.1.1, lib_pypy/_ctypes/function.py; modified for pyJVM, see PATCHES.md
from _ctypes.dll import _lib  # pyJVM: B6, dll._handle is an int
from _ctypes.basics import (
    _CData, _CDataMeta, cdata_from_address, ArgumentError, keepalive_key,
    is_struct_shape, sizeof)
from _ctypes.primitive import SimpleType, _SimpleCData
from _ctypes.builtin import get_errno, set_errno, get_last_error, set_last_error
import _pyjvm_rawffi as _rawffi  # pyJVM: _rawffi is _pyjvm_rawffi (plan 1.5)
from _pyjvm_rawffi import alt as _ffi  # pyJVM: same
from _ctypes._compat import newmemoryview  # pyJVM: no __pypy__
import sys
# pyJVM: B5, 'import traceback' removed: only handle_system_exit used it


from _ctypes._compat import builtinify  # pyJVM: no __pypy__

# XXX this file needs huge refactoring I fear

PARAMFLAG_FIN = 0x1
PARAMFLAG_FOUT = 0x2
PARAMFLAG_FLCID = 0x4
PARAMFLAG_COMBINED = PARAMFLAG_FIN | PARAMFLAG_FOUT | PARAMFLAG_FLCID

VALID_PARAMFLAGS = (
    0,
    PARAMFLAG_FIN,
    PARAMFLAG_FIN | PARAMFLAG_FOUT,
    PARAMFLAG_FIN | PARAMFLAG_FLCID
)

WIN64 = sys.platform == 'win32' and sys.maxsize == 2**63 - 1

CTYPES_MAX_ARGCOUNT = 1024

# pyJVM: ticket 14, region begins: every line from here to the next "region ends" marker is added (CPython's call rules)
_LONG_BITS = 8 * _rawffi.sizeof('l')  # C long: 32 bits on Windows, 64 on Linux (ConvParam's int range)


def _arg_error(index, exc):
    "callproc.c _ctypes_extend_error: ArgumentError('argument N: <exception type name>: <message>')"
    return ArgumentError("argument %d: %s: %s" % (index, type(exc).__name__, exc))


def _plural(n):
    return "" if n == 1 else "s"


def _check_argtypes(argtypes):
    "_ctypes.c converters_from_argtypes: the checks and texts"
    try:
        seq = tuple(argtypes)
    except Exception:
        seq = None
    if seq is None:
        raise TypeError("_argtypes_ must be a sequence of types")
    if len(seq) > CTYPES_MAX_ARGCOUNT:
        raise ArgumentError("_argtypes_ has too many arguments (%d), maximum is %d" % (len(seq), CTYPES_MAX_ARGCOUNT))
    for i, tp in enumerate(seq):
        if not hasattr(tp, 'from_param'):
            raise TypeError("item %d in _argtypes_ has no from_param method" % (i + 1,))
    return seq


def _pyapi_helpers():
    "the Python functions that pyJVM's _ctypes gives in place of CPython's C helpers (B7): their exceptions propagate"
    # the submodules from sys.modules: on 3.13 the attribute _ctypes.pointer is the function pointer()
    builtin, pointer_module = sys.modules['_ctypes.builtin'], sys.modules['_ctypes.pointer']
    found = [pointer_module._cast_addr, builtin._string_at_addr, builtin._wstring_at_addr]
    if hasattr(builtin, '_memoryview_at_addr'):
        found.append(builtin._memoryview_at_addr)
    return found
# pyJVM: ticket 14, region ends

def get_com_error(errcode, riid, pIunk):
    "Win32 specific: build a COM Error exception"
    # XXX need C support code
    from _ctypes import COMError
    return COMError(errcode, None, None)


@builtinify
def call_function(func, args):
    "Only for debugging so far: So that we can call CFunction instances"
    funcptr = CFuncPtr(func)
    funcptr.restype = int
    return funcptr(*args)


class PyCFuncPtrType(_CDataMeta):  # pyJVM: CPython's metaclass name (alias CFuncPtrType below)
    __module__ = '_ctypes'  # pyJVM: __module__ as CPython's _ctypes types report it
    # XXX write down here defaults and such things

    def __init__(cls, name, bases, clsdict):
        super().__init__(name, bases, clsdict)
        # pyJVM: ticket 14, region begins: make_funcptrtype_dict's checks and texts (CFuncPtr itself is _ctypes' base)
        if not any(isinstance(b, PyCFuncPtrType) for b in bases):
            return
        if not isinstance(clsdict.get('_flags_'), int):
            raise TypeError("class must define _flags_ which must be an integer")
        if '_argtypes_' in clsdict:
            _check_argtypes(clsdict['_argtypes_'])
        if '_restype_' in clsdict:
            restype = clsdict['_restype_']
            if restype is not None and not callable(restype):
                raise TypeError("_restype_ must be a type, a callable, or None")
        # pyJVM: ticket 14, region ends

    def _sizeofinstances(self):
        return _rawffi.sizeof('P')

    def _alignmentofinstances(self):
        return _rawffi.alignment('P')

    def _is_pointer_like(self):
        return True

    from_address = cdata_from_address

    def _getformat(self):
        return 'X{}'


CFuncPtrType = PyCFuncPtrType  # pyJVM: the in-package name


class CFuncPtr(_CData, metaclass=CFuncPtrType):
    __module__ = '_ctypes'  # pyJVM: __module__ as CPython's _ctypes types report it

    _argtypes_ = None
    _restype_ = None
    _errcheck_ = None
    _flags_ = 0
    _ffiargshape_ = 'P'
    _ffishape_ = 'P'
    _fficompositesize_ = None
    _ffiarray = _rawffi.Array('P')
    _needs_free = False
    callable = None
    _ptr = None
    _buffer = None
    _address = None
    # win32 COM properties
    _paramflags = None
    _com_index = None
    _com_iid = None
    _is_fastpath = False
    _raises_ = False  # pyJVM: ticket 14, set for the B7 helpers: their exceptions propagate

    def _getargtypes(self):
        return self._argtypes_

    def _setargtypes(self, argtypes):
        self._ptr = None
        if argtypes is None:
            # pyJVM: ticket 14, None (or del) drops the instance's own argtypes: the class's apply again (CPython)
            self.__dict__.pop('_argtypes_', None)  # pyJVM: ticket 14
        else:
            seq = _check_argtypes(argtypes)  # pyJVM: ticket 14, CPython's checks and texts
            self._validate_paramflags(self._paramflags, seq)  # pyJVM: ticket 14, paramflags are checked again (CPython)
            self._argtypes_ = list(seq)  # pyJVM: ticket 14

    def _delargtypes(self):  # pyJVM: ticket 14, CPython's argtypes has a deleter
        self._setargtypes(None)  # pyJVM: ticket 14

    argtypes = property(_getargtypes, _setargtypes, _delargtypes)  # pyJVM: ticket 14, deleter

    def _getparamflags(self):
        return self._paramflags

    def _setparamflags(self, paramflags):
        # pyJVM: ticket 14, the checks are _validate_paramflags (CPython's)
        if paramflags is None:  # pyJVM: ticket 14
            self._paramflags = None
            return
        self._validate_paramflags(paramflags, self._argtypes_)  # pyJVM: ticket 14
        self._paramflags = paramflags  # pyJVM: ticket 14

    # pyJVM: ticket 14, region begins: _ctypes.c _validate_paramflags and _check_outarg_type
    @staticmethod
    def _validate_paramflags(paramflags, argtypes):
        if paramflags is None or argtypes is None:
            return
        if not isinstance(paramflags, tuple):
            raise TypeError("paramflags must be a tuple or None")
        if len(paramflags) != len(argtypes):
            raise ValueError("paramflags must have the same length as argtypes")
        for idx, paramflag in enumerate(paramflags):
            if (not isinstance(paramflag, tuple) or not 1 <= len(paramflag) <= 3
                    or not isinstance(paramflag[0], int)
                    or (len(paramflag) > 1 and not (paramflag[1] is None or isinstance(paramflag[1], str)))):
                raise TypeError(
                    "paramflags must be a sequence of (int [,string [,value]]) "
                    "tuples"
                )
            flag = paramflag[0]
            _flag = flag & PARAMFLAG_COMBINED
            if _flag == PARAMFLAG_FOUT:
                typ = argtypes[idx]
                from _ctypes.pointer import _Pointer
                from _ctypes.array import Array
                if not (isinstance(typ, type) and issubclass(typ, (_Pointer, Array))
                        or getattr(typ, '_type_', None) in ('P', 'z', 'Z')):
                    raise TypeError(
                        "'out' parameter %d must be a pointer type, not %s"
                        % (idx + 1, typ.__name__ if isinstance(typ, type) else type(typ).__name__)
                    )
            elif _flag not in VALID_PARAMFLAGS:
                raise TypeError("paramflag value %d not supported" % flag)
    # pyJVM: ticket 14, region ends

    paramflags = property(_getparamflags, _setparamflags)

    def _getrestype(self):
        return self._restype_

    def _setrestype(self, restype):
        self._ptr = None
        # pyJVM: ticket 14, int is kept as given (CPython): the result is int(<C int>); was converted to c_int
        if not (isinstance(restype, _CDataMeta) or restype is None or
                    callable(restype)):
            raise TypeError("restype must be a type, a callable, or None")
        self._restype_ = restype

    def _delrestype(self):
        self._ptr = None
        del self._restype_

    restype = property(_getrestype, _setrestype, _delrestype)

    def _geterrcheck(self):
        return getattr(self, '_errcheck_', None)

    def _seterrcheck(self, errcheck):
        if not callable(errcheck):
            raise TypeError("the errcheck attribute must be callable")  # pyJVM: ticket 14, CPython's text
        self._errcheck_ = errcheck

    def _delerrcheck(self):
        try:
            del self._errcheck_
        except AttributeError:
            pass

    errcheck = property(_geterrcheck, _seterrcheck, _delerrcheck)

    def _ffishapes(self, args, restype):
        if args is None:
            args = []
        argtypes = [arg._ffiargshape_ for arg in args]
        if restype is not None:
            if not isinstance(restype, SimpleType):
                raise TypeError("invalid result type for callback function")
            restype = restype._ffiargshape_
        else:
            restype = 'O'  # void
        return argtypes, restype

    def _set_address(self, address):
        if not self._buffer:
            self._buffer = _rawffi.Array('P')(1)
        self._buffer[0] = address

    def _get_address(self):
        return self._buffer[0]

    def __init__(self, *args):
        self.name = None
        self._objects = {keepalive_key(0): self}
        self._needs_free = True

        # Empty function object -- this is needed for casts
        if not args:
            self._set_address(0)
            return

        argsl = list(args)
        argument = argsl.pop(0)

        # pyJVM: ticket 14, region begins: PyCFuncPtr_FromDll (a tuple first argument is always (name, dll)), its order and texts
        if isinstance(argument, tuple):
            import ctypes
            if len(args) > 2:
                raise TypeError("function takes at most 2 arguments (%d given)" % len(args))
            if len(argument) != 2:
                raise TypeError("illegal func_spec argument")
            name, dll = argument
            if not (isinstance(name, (str, bytes)) or sys.platform == 'win32' and isinstance(name, int)):
                raise TypeError("function name must be string, bytes object or integer")
            handle = dll._handle
            if not isinstance(handle, int):
                raise TypeError("the _handle attribute of the second argument must be an integer")
            self.name = name.decode('utf-8', 'surrogateescape') if isinstance(name, bytes) else name
            self.dll = dll
            ptr = self._getfuncptr([], ctypes.c_int)  # the lookup: AttributeError with the platform's text
            self._ptr = None  # that function object has a placeholder signature: never reuse it for a call
            self._set_address(ptr.getaddr())
            if argsl:
                self.paramflags = argsl.pop(0)
            return
        # pyJVM: ticket 14, region ends

        # Direct construction from raw address
        if isinstance(argument, int) and not argsl:
            self._set_address(argument)
            restype = self._restype_
            if restype is None:
                import ctypes
                restype = ctypes.c_int
            if self._argtypes_ is None:
                self._argtypes_ = []
            self._ptr = self._getfuncptr_fromaddress(self._argtypes_, restype)
            return

        # A callback into python
        if callable(argument) and not argsl:
            if self._argtypes_ is None:  # pyJVM: ticket 14, CPython's check and text
                raise TypeError("cannot construct instance of this class: no argtypes")  # pyJVM: ticket 14
            self.callable = argument
            # pyJVM: B7, a Python-API function type made from a Python callable makes no closure (py_object cannot cross C)
            if self._flags_ & _rawffi.FUNCFLAG_PYTHONAPI:
                # pyJVM: ticket 14, the helpers that stand for CPython's C functions raise as those do
                self._raises_ = any(argument is h for h in _pyapi_helpers())  # pyJVM: ticket 14
                return
            ffiargs, ffires = self._ffishapes(self._argtypes_, self._restype_)
            if self._restype_ is None:
                ffires = None
            self._ptr = _rawffi.CallbackPtr(self._wrap_callable(argument,
                                                                self.argtypes),
                                            ffiargs, ffires, self._flags_)
            self._buffer = self._ptr.byptr()
            return

        # pyJVM: ticket 14, the (name, dll) branch moved up (CPython's order)

        # A COM function call, by index
        if (sys.platform == 'win32' and isinstance(argument, int)
            and argsl):
            ffiargs, ffires = self._ffishapes(self._argtypes_, self._restype_)
            self._com_index = argument + 0x1000
            self.name = argsl.pop(0)
            if argsl:
                self.paramflags = argsl.pop(0)
                if argsl:
                    self._com_iid = argsl.pop(0)
                    if argsl:
                        raise TypeError("Unknown constructor %s" % (args,))
            return

        # pyJVM: ticket 14, PyCFuncPtr_new's texts (was "Unknown constructor ...")
        if argsl:  # pyJVM: ticket 14
            raise TypeError("function takes exactly 1 argument (%d given)" % len(args))  # pyJVM: ticket 14
        raise TypeError("argument must be callable or integer function address")  # pyJVM: ticket 14
    _init_no_arg_ = __init__

    def _wrap_callable(self, to_call, argtypes):
        def f(*args):
            if argtypes:
                args = [argtype._CData_retval(argtype.from_address(arg)._buffer)
                        for argtype, arg in zip(argtypes, args)]
            # pyJVM: B5, the PyPy-only 'exit the interpreter on SystemExit' path is removed
            return to_call(*args)

        return f

    def __call__(self, *args, **kwargs):
        argtypes = self._argtypes_
        if self.callable is not None:
            # pyJVM: ticket 14, region begins: PyCFuncPtr_call's argument-count texts, then the argument limit of callproc
            if len(args) == len(argtypes):
                pass
            elif self._flags_ & _rawffi.FUNCFLAG_CDECL:
                if len(args) < len(argtypes):
                    raise TypeError(
                        "this function takes at least %d argument%s (%d given)"
                        % (len(argtypes), _plural(len(argtypes)), len(args)))
            else:
                raise TypeError(
                    "this function takes %d argument%s (%d given)"
                    % (len(argtypes), _plural(len(argtypes)), len(args)))
            if len(args) > CTYPES_MAX_ARGCOUNT:
                raise ArgumentError("too many arguments (%d), maximum is %d" % (len(args), CTYPES_MAX_ARGCOUNT))
            # For cdecl functions, we allow more actual arguments
            # than the length of the argtypes tuple.
            callargs = args
            args = args[:len(argtypes)]

            # the converted parameters stay referenced until the callable has returned: a from_param result may be
            # the only owner of memory whose address is passed (the C5 owned copy of bytes or str)
            newargs, keepalives = self._convert_args_for_callback(argtypes, args)
            # pyJVM: B5, the PyPy-only 'exit the interpreter on SystemExit' path is removed
            try:
                res = self.callable(*newargs)
            except Exception as e:
                if self._raises_:  # the B7 helpers raise, as CPython's C functions do
                    raise
                from _ctypes._compat import write_unraisable  # pyJVM: B3, no __pypy__
                write_unraisable('in calling ctypes callback function', e, self.callable)
                return 0
            finally:
                keepalives.clear()  # a use after the call (a list mutation is never optimized away)
            restype = self._restype_
            if restype is not None and not isinstance(restype, _CDataMeta):
                # a callable restype that is no ctypes type: the C result is a C int, given to the callable (GetResult)
                import ctypes
                try:
                    res = ctypes.c_int(res).value
                except Exception as e:
                    from _ctypes._compat import write_unraisable
                    write_unraisable("on converting result of ctypes callback function", e, self.callable)
                    return
                return self._do_errcheck(restype(res), callargs)[0]
            if restype is not None and restype._ffishape_ != 'O':  # a py_object result is the object itself
                try:
                    res = restype(res).value
                except Exception as e:
                    from _ctypes._compat import write_unraisable  # pyJVM: B3, no __pypy__
                    write_unraisable(
                        "on converting result of ctypes callback function",
                        e, self.callable)
                    return
                checker = getattr(restype, '_check_retval_', None)  # GetResult: the result type's checker (HRESULT)
                if checker is not None:
                    res = checker(res)
            elif restype is None:
                res = None
            return self._do_errcheck(res, callargs)[0]
            # pyJVM: ticket 14, region ends

        declared = argtypes is not None  # pyJVM: ticket 14, CPython checks the argument count only against declared argtypes
        if argtypes is None:
            # XXX this warning was originally meaning "it's going to be
            # really slow".  Now we don't worry that much about slowness
            # of ctypes, and it's strange to get warnings for perfectly-
            # legal code.
            # warnings.warn('C function without declared arguments called',
            #              RuntimeWarning, stacklevel=2)
            argtypes = []

        if self._com_index:
            from ctypes import c_void_p  # pyJVM: ticket 14, cast and POINTER are no longer used here
            if not args:
                raise ValueError(
                    "native com method call without 'this' parameter"  # pyJVM: ticket 14, CPython's text
                )
            # pyJVM: ticket 14, region begins: PyCFuncPtr_call's checks before any read through 'this' (CPython's texts);
            # thisarg is (the interface pointer, the method's address from its vtable)
            from _ctypes.basics import addressof
            thisvalue = args[0]
            if not isinstance(thisvalue, _CData) or '_is_byref' in getattr(thisvalue, '__dict__', ()):
                raise TypeError("Expected a COM this pointer as first argument")
            piunk = c_void_p.from_address(addressof(thisvalue)).value
            if not piunk:
                raise ValueError("NULL COM pointer access")
            vtbl = c_void_p.from_address(piunk).value
            if not vtbl:
                raise ValueError("COM method call without VTable")
            proc = c_void_p.from_address(vtbl + (self._com_index - 0x1000) * sizeof(c_void_p)).value
            thisarg = (piunk, proc)
            keepalives, newargs, argtypes, outargs, errcheckargs, variadic_args = (
                self._convert_args(argtypes, args[1:], kwargs, declared, this_count=1))
            newargs.insert(0, piunk)
            # pyJVM: ticket 14, region ends
            argtypes.insert(0, c_void_p)
        else:
            thisarg = None
            keepalives, newargs, argtypes, outargs, errcheckargs, variadic_args = (
                self._convert_args(argtypes, args, kwargs, declared))  # pyJVM: ticket 14, declared

        # pyJVM: ticket 14, region begins: the converted parameters own memory whose address the call passes (a c_char_p
        # copy, the C5 owned copy): they stay referenced until the result is built
        try:
            funcptr = self._getfuncptr(argtypes, self._restype_, thisarg, variadic_args=variadic_args)
            result = self._call_funcptr(funcptr, *newargs)
        finally:
            keepalives.clear()  # a use after the call (a list mutation is never optimized away)
        # pyJVM: ticket 14, region ends
        result, forced = self._do_errcheck(result, errcheckargs)

        if not outargs or forced:
            return result

        # pyJVM: ticket 14, _build_result: an 'out' value through __ctypes_from_outparam__, an 'in, out' one as given
        outargs = [x.__ctypes_from_outparam__() if out else x for x, out in outargs]  # pyJVM: ticket 14

        if len(outargs) == 1:
            return outargs[0]
        return tuple(outargs)

    def _call_funcptr(self, funcptr, *newargs):
        if self._flags_ & _rawffi.FUNCFLAG_USE_ERRNO:
            tmp = _rawffi.get_errno()
            _rawffi.set_errno(get_errno())
            set_errno(tmp)
        if self._flags_ & _rawffi.FUNCFLAG_USE_LASTERROR:
            tmp = _rawffi.get_last_error()
            _rawffi.set_last_error(get_last_error())
            set_last_error(tmp)
        try:
            result = funcptr(*newargs)
        finally:
            if self._flags_ & _rawffi.FUNCFLAG_USE_ERRNO:
                tmp = _rawffi.get_errno()
                _rawffi.set_errno(get_errno())
                set_errno(tmp)
            if self._flags_ & _rawffi.FUNCFLAG_USE_LASTERROR:
                tmp = _rawffi.get_last_error()
                _rawffi.set_last_error(get_last_error())
                set_last_error(tmp)
        #
        try:
            return self._build_result(self._restype_, result)
        finally:
            funcptr.free_temp_buffers()

    def _do_errcheck(self, result, args):
        # The 'errcheck' protocol
        if self._errcheck_:
            args = tuple(args)
            v = self._errcheck_(result, self, args)
            # If the errcheck funtion failed, let it throw
            # If the errcheck function returned newargs unchanged,
            # continue normal processing.
            # If the errcheck function returned something else,
            # use that as result.
            if v is not args:
                return v, True
        return result, False

    def _getfuncptr_fromaddress(self, argtypes, restype, variadic_args=0):
        address = self._get_address()
        ffiargs = [argtype.get_ffi_argtype() for argtype in argtypes]
        ffires = restype.get_ffi_argtype()
        name = getattr(self, 'name', None)  # pyJVM: ticket 14, a function found by name keeps it (refusal texts)
        return _ffi.FuncPtr.fromaddr(address, name if isinstance(name, str) else '', ffiargs, ffires,  # pyJVM: same
                                     self._flags_, variadic_args=variadic_args)

    def _getfuncptr(self, argtypes, restype, thisarg=None, variadic_args=0):
        if self._ptr is not None and (argtypes is self._argtypes_ or argtypes == self._argtypes_):
            return self._ptr
        if restype is None or not isinstance(restype, _CDataMeta):
            import ctypes
            restype = ctypes.c_int
        if self._buffer is not None:
            ptr = self._getfuncptr_fromaddress(argtypes, restype, variadic_args=variadic_args)
            if argtypes == self._argtypes_:
                self._ptr = ptr
            return ptr

        if self._com_index:
            # extract the address from the object's virtual table
            ptr = thisarg[1]  # pyJVM: ticket 14, the address __call__ read after its checks (was thisarg[0][index])
            ffiargs = [argtype.get_ffi_argtype() for argtype in argtypes]
            ffires = restype.get_ffi_argtype()
            return _ffi.FuncPtr.fromaddr(ptr, '', ffiargs, ffires, self._flags_)

        cdll = _lib(self.dll._handle)  # pyJVM: B6, _handle is an int
        try:
            ffi_argtypes = [argtype.get_ffi_argtype() for argtype in argtypes]
            ffi_restype = restype.get_ffi_argtype()
            self._ptr = cdll.getfunc(self.name, ffi_argtypes, ffi_restype, variadic_args=variadic_args)
            return self._ptr
        except AttributeError:
            if self._flags_ & _rawffi.FUNCFLAG_CDECL:
                raise  # pyJVM: ticket 14, getfunc's text is CPython's (dlerror() on Linux); was "function %r not found"

            # Win64 has no stdcall calling conv, so it should also not have the
            # name mangling of it.
            if WIN64:
                raise
            # For stdcall, try mangled names:
            # funcname -> _funcname@<n>
            # where n is 0, 4, 8, 12, ..., 128
            for i in range(33):
                mangled_name = "_%s@%d" % (self.name, i * 4)
                try:
                    return cdll.getfunc(mangled_name,
                                        ffi_argtypes, ffi_restype,
                                        # XXX self._flags_
                                        )
                except AttributeError:
                    pass
            raise

    @classmethod
    def _conv_param(cls, argtype, arg, index=0):  # pyJVM: ticket 14, index (the argument number of CPython's text)
        if argtype is not None:
            arg = argtype.from_param(arg)
        while hasattr(arg, '_as_parameter_'):
            arg = arg._as_parameter_
        if isinstance(arg, _CData):
            # pyJVM: ticket 14, region begins: a from_param result of a bytes value (primitive.py _src_bytes): the call
            # passes the bytes object as a char_p, whose copy _pyjvm_rawffi ties to the object (a pointer the callee
            # returns into it stays valid while the caller holds it, as in CPython)
            src = getattr(arg, '__dict__', {}).get('_src_bytes_')
            if src is not None:
                from ctypes import c_char_p
                return arg, src, c_char_p
            # pyJVM: ticket 14, region ends
            return arg, arg._to_ffi_param(), type(arg)
        #
        # non-usual case: we do the import here to save a lot of code in the
        # jit trace of the normal case
        from ctypes import c_char_p, c_wchar_p, c_void_p, c_int
        #
        if type(arg) is bytes:  # pyJVM: ticket 14, the bytes object itself, as a char_p (see above)
            return arg, arg, c_char_p  # pyJVM: ticket 14
        if isinstance(arg, bytes):
            cobj = c_char_p(arg)
        elif isinstance(arg, str):
            cobj = c_wchar_p(arg)
        elif arg is None:
            cobj = c_void_p()
        elif isinstance(arg, int):
            # pyJVM: ticket 14, ConvParam: an int must fit a C long (signed or unsigned), then is passed as a C int
            if not -(1 << (_LONG_BITS - 1)) <= arg < (1 << _LONG_BITS):  # pyJVM: ticket 14
                raise OverflowError("int too long to convert")  # pyJVM: ticket 14
            cobj = c_int(arg)
        else:
            raise TypeError("Don't know how to convert parameter %d" % index)  # pyJVM: ticket 14, CPython's text

        return cobj, cobj._to_ffi_param(), type(cobj)

    def _convert_args_for_callback(self, argtypes, args):
        from _ctypes.structure import StructOrUnion
        #
        assert len(argtypes) == len(args)
        newargs = []
        keepalives = []  # pyJVM: ticket 14, every from_param result: the caller keeps the list until the call returned
        for i, (argtype, arg) in enumerate(zip(argtypes, args)):  # pyJVM: ticket 14, i
            # pyJVM: ticket 14, region begins: CPython's prefixed ArgumentError; from_param may return None (NULL)
            err = None
            try:
                param = argtype.from_param(arg)
            except Exception as e:
                err = _arg_error(i + 1, e)
            if err is not None:
                raise err
            keepalives.append(param)
            _type_ = getattr(argtype, '_type_', None)
            if param is None:
                if _type_ not in ('P', 'z', 'Z'):
                    newargs.append(None)
                    continue
                param = argtype(None)
            # pyJVM: ticket 14, region ends
            if _type_ == 'P':  # special-case for c_void_p
                param = param._get_buffer_value()
            elif self._is_primitive(argtype):
                param = param.value
            elif isinstance(param, StructOrUnion):   # not a *pointer* to struct
                newparam = StructOrUnion.__new__(type(param))
                param._copy_to(newparam._buffer.buffer)
                param = newparam
            newargs.append(param)
        return newargs, keepalives  # pyJVM: ticket 14, keepalives

    # pyJVM: ticket 14, region begins: _convert_args follows _ctypes.c _build_callargs (paramflags), the argument-count
    # check of PyCFuncPtr_call and the conversion loop of callproc.c _ctypes_callproc (texts and order)
    @staticmethod
    def _out_instance(argtype):
        "_build_callargs: the object an 'out' parameter without a default passes"
        from _ctypes.array import Array
        proto = getattr(argtype, '_type_', None)
        if isinstance(proto, str):
            raise TypeError("%s 'out' parameter must be passed as default value" % argtype.__name__)
        if isinstance(argtype, type) and issubclass(argtype, Array):
            return argtype()
        return proto()

    def _convert_args(self, argtypes, args, kwargs, declared=True, marker=object(), this_count=0):
        # this_count: 1 for a COM method, whose 'this' argument _build_callargs counts (inargs_index starts at 1)
        newargs = []
        outargs = []  # (value, is_out): an 'out' value goes through __ctypes_from_outparam__, an 'in, out' one does not
        keepalives = []
        newargtypes = []
        total = len(args)
        paramflags = self._paramflags

        if paramflags and argtypes:
            callargs = []
            inargs_idx = 0
            for i, argtype in enumerate(argtypes):
                paramflag = paramflags[i]
                flag = paramflag[0] & PARAMFLAG_COMBINED
                has_name = len(paramflag) > 1
                name = paramflag[1] if has_name else None
                defval = paramflag[2] if len(paramflag) > 2 else marker
                if flag == PARAMFLAG_FIN | PARAMFLAG_FLCID:
                    val = 0 if defval is marker else defval
                elif flag in (0, PARAMFLAG_FIN, PARAMFLAG_FIN | PARAMFLAG_FOUT):
                    if inargs_idx < total:
                        val = args[inargs_idx]
                        inargs_idx += 1
                    elif kwargs and has_name and name in kwargs:
                        val = kwargs[name]
                        inargs_idx += 1
                    elif defval is not marker:
                        val = defval
                    elif has_name:
                        raise TypeError("required argument '%s' missing" % (name,))
                    else:
                        raise TypeError("not enough arguments")
                    if flag == PARAMFLAG_FIN | PARAMFLAG_FOUT:
                        outargs.append((val, False))
                elif flag == PARAMFLAG_FOUT:
                    val = defval if defval is not marker else self._out_instance(argtype)
                    outargs.append((val, True))
                else:
                    raise ValueError("paramflag %d not yet implemented" % flag)
                callargs.append(val)
            actual = total + (len(kwargs) if kwargs else 0)
            if actual != inargs_idx:
                raise TypeError("call takes exactly %d arguments (%d given)"
                                % (inargs_idx + this_count, actual + this_count))
            callargs = tuple(callargs)
        else:
            callargs = args
        errcheckargs = callargs

        required = len(argtypes)
        if declared:
            if self._flags_ & _rawffi.FUNCFLAG_CDECL:
                if required > len(callargs):
                    raise TypeError("this function takes at least %d argument%s (%d given)"
                                    % (required, _plural(required), len(callargs)))
            elif required != len(callargs):
                raise TypeError("this function takes %d argument%s (%d given)"
                                % (required, _plural(required), len(callargs)))
        if len(callargs) > CTYPES_MAX_ARGCOUNT:
            raise ArgumentError("too many arguments (%d), maximum is %d" % (len(callargs), CTYPES_MAX_ARGCOUNT))

        for i, arg in enumerate(callargs):
            err = None
            try:
                keepalive, newarg, newargtype = self._conv_param(argtypes[i] if i < required else None, arg, i + 1)
            except Exception as e:
                err = _arg_error(i + 1, e)
            if err is not None:
                raise err
            keepalives.append(keepalive)
            newargs.append(newarg)
            newargtypes.append(newargtype)

        variadic_args = 0
        if len(newargs) > required:  # the arguments past argtypes are variadic (callproc.c: nfixed is len(argtypes))
            variadic_args = len(newargs) - required
        return keepalives, newargs, newargtypes, outargs, errcheckargs, variadic_args
    # pyJVM: ticket 14, region ends

    @staticmethod
    def _is_primitive(argtype):
        return argtype.__bases__[0] is _SimpleCData

    def _wrap_result(self, restype, result):
        """
        Convert from low-level repr of the result to the high-level python
        one.
        """
        # hack for performance: if restype is a "simple" primitive type, don't
        # allocate the buffer because it's going to be thrown away immediately
        if (self._is_primitive(restype) and restype._type_ != '?'
            and not restype._is_pointer_like()):
            return result
        #
        shape = restype._ffishape_
        if is_struct_shape(shape):
            buf = result
        else:
            buf = _rawffi.Array(shape)(1, autofree=True)
            buf[0] = result
        retval = restype._CData_retval(buf)
        return retval

    def _build_result(self, restype, result):
        """Build the function result:
           If there is no OUT parameter, return the actual function result
           If there is one OUT parameter, return it
           If there are many OUT parameters, return a tuple"""

        # XXX: note for the future: the function used to take a "resbuffer",
        # i.e. an array of ints. Now it takes a result, which is already a
        # python object. All places that do "resbuffer[0]" should check that
        # result is actually an int and just use it.

        retval = None

        if restype is not None:
            checker = getattr(self.restype, '_check_retval_', None)
            if checker:
                val = restype(result)
                # the original ctypes seems to make the distinction between
                # classes defining a new type, and their subclasses
                if '_type_' in restype.__dict__:
                    val = val.value
                # pyJVM: ticket 14, _ctypes_callproc: a COM method with an iid gives a COMError or the int result;
                # without one (or with no COM index) the result goes through the restype's _check_retval_
                if self._com_index and self._com_iid is not None:  # pyJVM: ticket 14
                    if result & 0x80000000:
                        raise get_com_error(result, self._com_iid, None)  # pyJVM: ticket 14, the iid
                    retval = int(result)  # pyJVM: ticket 14, PyLong_FromLong
                else:
                    retval = checker(val)
            elif not isinstance(restype, _CDataMeta):
                retval = restype(result)
            else:
                retval = self._wrap_result(restype, result)

        return retval

    def __bool__(self):
        if self._buffer is None:  # pyJVM: ticket 14, a B7 Python-API object has no slot (it calls its Python callable)
            return True  # pyJVM: ticket 14
        return self._com_index is not None or bool(self._buffer[0])

    def __repr__(self):  # pyJVM: ticket 14, PyCFuncPtr_repr (the address is the id, printed as C's %p)
        from _ctypes.primitive import _pointer_text  # pyJVM: ticket 14
        if self._com_index:  # pyJVM: ticket 14
            return "<COM method offset %d: %s at %s>" % (  # pyJVM: ticket 14
                self._com_index - 0x1000, type(self).__name__, _pointer_text(id(self), True))  # pyJVM: ticket 14
        return "<%s object at %s>" % (type(self).__name__, _pointer_text(id(self), True))  # pyJVM: ticket 14

    def __del__(self):
        if self._needs_free:
            # XXX we need to find a bad guy here
            if self._buffer is None:
                return
            self._buffer.free()
            self._buffer = None
            if isinstance(self._ptr, _rawffi.CallbackPtr):
                self._ptr.free()
                self._ptr = None
            self._needs_free = False


# pyJVM: B5, handle_system_exit (which called _rawffi.exit) is removed
