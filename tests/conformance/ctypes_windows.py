"""N6 ticket 14: the Windows names of ctypes (windll, oledll, WinError, FormatError, HRESULT, CopyComPointer,
use_last_error), compared with the host CPython of the lane. On other systems it prints the system name only.
No address, handle or library path is printed."""
import os

print("os.name", os.name)
if os.name == "nt":
    import ctypes
    from _ctypes import COMError, CopyComPointer  # ctypes exports them on 3.14+ only
    from ctypes import (HRESULT, WINFUNCTYPE, WinDLL, WinError, FormatError, OleDLL, byref, c_ulong, c_void_p,
                        get_last_error, set_last_error, sizeof, windll, oledll, wintypes)

    def show(label, fn):
        try:
            r = fn()
        except BaseException as exc:
            r = "!%s: %s" % (type(exc).__name__, exc)
        print(label, "\t", r, flush=True)

    print("== kernel32")
    k32 = windll.kernel32
    show("GetCurrentProcessId", lambda: k32.GetCurrentProcessId() == os.getpid())
    show("windll caches", lambda: windll.kernel32 is k32)
    show("function caches", lambda: k32.GetCurrentProcessId is k32.GetCurrentProcessId)
    show("windll item", lambda: windll["kernel32"] is not k32 and windll["kernel32"].GetCurrentProcessId() == os.getpid())
    show("WinDLL class", lambda: (type(k32).__name__, type(k32._FuncPtr).__name__))
    show("missing function", lambda: k32.NoSuchFunctionXyz)
    show("missing library", lambda: windll.LoadLibrary("no_such_library_xyz"))
    show("int name", lambda: k32[1] is not None)
    show("GetModuleHandleW None", lambda: bool(k32.GetModuleHandleW(None)))

    print("== last error")
    kl = WinDLL("kernel32", use_last_error=True)
    kl.SetLastError.argtypes = [wintypes.DWORD]
    kl.SetLastError.restype = None
    kl.GetLastError.restype = wintypes.DWORD
    show("set_last_error returns old", lambda: (set_last_error(7), set_last_error(0))[1])
    show("private copy after call", lambda: (kl.SetLastError(1234), get_last_error())[1])
    show("private copy into call", lambda: (set_last_error(4321), kl.GetLastError())[1])
    show("set_last_error('a')", lambda: set_last_error("a"))
    show("set_last_error(2**31)", lambda: set_last_error(2**31))
    set_last_error(0)
    kl.CloseHandle.argtypes = [wintypes.HANDLE]
    kl.CloseHandle.restype = wintypes.BOOL
    show("CloseHandle bad", lambda: (kl.CloseHandle(None), get_last_error())[1])
    show("WinError(get_last_error())", lambda: (lambda e: (type(e).__name__, e.winerror, str(e)))(WinError(get_last_error())))

    print("== WinError and FormatError")
    show("FormatError(5)", lambda: FormatError(5))
    show("FormatError(2)", lambda: FormatError(2))
    show("FormatError('x')", lambda: FormatError("x"))
    show("WinError(5)", lambda: (lambda e: (type(e).__name__, e.errno, e.winerror, e.strerror, e.filename))(WinError(5)))
    show("WinError(2, 'text')", lambda: (lambda e: (type(e).__name__, str(e)))(WinError(2, "text")))
    show("WinError(87)", lambda: (lambda e: (type(e).__name__, e.errno))(WinError(87)))

    print("== HRESULT")
    show("HRESULT size", lambda: sizeof(HRESULT))
    show("S_OK", lambda: WINFUNCTYPE(HRESULT)(lambda: 0)())
    show("S_FALSE", lambda: WINFUNCTYPE(HRESULT)(lambda: 1)())
    show("E_ACCESSDENIED", lambda: WINFUNCTYPE(HRESULT)(lambda: -2147024891)())
    show("E_FAIL raised", lambda: WINFUNCTYPE(HRESULT)(lambda: -2147467259)())
    show("ERROR_FILE_NOT_FOUND hr", lambda: WINFUNCTYPE(HRESULT)(lambda: -2147024894)())
    show("HRESULT._check_retval_(0)", lambda: HRESULT._check_retval_(0))
    show("oledll caches", lambda: oledll.ole32 is oledll.ole32)
    show("OleDLL class", lambda: type(oledll.ole32).__name__)
    ole = OleDLL("ole32")
    clsid = (ctypes.c_byte * 16)()
    show("CLSIDFromString bad", lambda: ole.CLSIDFromString("not a clsid", byref(clsid)))
    show("CLSIDFromString ok", lambda: (ole.CLSIDFromString("{00000000-0000-0000-C000-000000000046}", byref(clsid)),
                                        bytes(clsid).hex())[1])

    print("== wintypes")
    show("sizes", lambda: [sizeof(t) for t in (wintypes.BYTE, wintypes.WORD, wintypes.DWORD, wintypes.BOOL,
                                               wintypes.LONG, wintypes.HANDLE, wintypes.LPVOID, wintypes.WPARAM,
                                               wintypes.LPARAM, wintypes.POINT, wintypes.RECT, wintypes.MSG)])
    show("VARIANT_BOOL", lambda: wintypes.VARIANT_BOOL(True).value)
    show("HANDLE None", lambda: wintypes.HANDLE().value)

    print("== CopyComPointer")
    addrefs = []
    ADDREF = WINFUNCTYPE(c_ulong, c_void_p)
    addref = ADDREF(lambda this: addrefs.append(1) or len(addrefs))
    vtbl = (c_void_p * 3)(None, ctypes.cast(addref, c_void_p).value, None)
    obj = (c_void_p * 1)(ctypes.addressof(vtbl))
    dst = c_void_p()
    show("None src", lambda: (CopyComPointer(None, byref(dst)), dst.value))
    show("NULL dst", lambda: CopyComPointer(None, None))
    show("copy", lambda: (CopyComPointer(obj, byref(dst)), dst.value == ctypes.addressof(obj), len(addrefs)))
    show("copy c_void_p src", lambda: (CopyComPointer(c_void_p(ctypes.addressof(obj)), byref(dst)), len(addrefs)))
    show("bad dst", lambda: CopyComPointer(None, 1.5))
    show("too few", lambda: CopyComPointer(None))
    print("== COM")
    show("COMError", lambda: (lambda e: (e.hresult, e.text, e.details, e.args))(
        COMError(-2147467259, "text", ("d", None, None, 0, None))))
    show("COMError module", lambda: (COMError.__module__, COMError.__name__))
    show("COM method repr", lambda: repr(WINFUNCTYPE(HRESULT)(3, "Method")).startswith("<COM method offset 3: WinFunctionType at 0x"))
    show("COM method no this", lambda: WINFUNCTYPE(HRESULT)(3, "Method")())
    # an object whose vtable holds one method, a Python callback; every pointer read is into a real buffer
    seen = []
    method = WINFUNCTYPE(HRESULT, c_void_p, ctypes.c_int)(lambda this, x: seen.append(x) or x)
    com_vtbl = (c_void_p * 1)(ctypes.cast(method, c_void_p).value)
    com_obj = (c_void_p * 1)(ctypes.addressof(com_vtbl))
    this = c_void_p(ctypes.addressof(com_obj))
    m0 = WINFUNCTYPE(HRESULT, ctypes.c_int)(0, "M0")
    show("COM call", lambda: (m0(this, 0), seen[-1]))
    show("COM call S_FALSE", lambda: m0(this, 1))
    show("COM call failing", lambda: m0(this, -2147467259))
    show("COM this not ctypes", lambda: m0(5, 0))
    show("COM this byref", lambda: m0(byref(this), 0))
    show("COM NULL this", lambda: m0(c_void_p(), 0))
    zeroed = (c_void_p * 1)()
    show("COM NULL vtable", lambda: m0(c_void_p(ctypes.addressof(zeroed)), 0))
    m0p = WINFUNCTYPE(HRESULT, ctypes.c_int)(0, "M0", ((1, "x"),))
    show("COM paramflags", lambda: m0p(this, x=0))
    show("COM paramflags too many", lambda: m0p(this, 0, 1))
    show("COM paramflags none", lambda: m0p(this))

    def hr_args(code):
        try:
            WINFUNCTYPE(HRESULT)(lambda: code)()
        except OSError as e:
            return type(e).__name__, e.errno, e.winerror, e.args[0], e.args[2:], len(e.args), str(e)

    show("E_ACCESSDENIED args", lambda: hr_args(-2147024891))
    show("E_FAIL args", lambda: hr_args(-2147467259))
