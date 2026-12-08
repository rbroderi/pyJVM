"""N6 ticket 14: the POSIX names of ctypes (CDLL(None), dlopen, dlsym, errno), compared with the host CPython of the
lane. On other systems it prints the system name only. No address, handle or library path is printed."""
import os

print("os.name", os.name)
if os.name == "posix":
    import _ctypes
    import ctypes
    from ctypes import CDLL, RTLD_GLOBAL, RTLD_LOCAL, c_char_p, c_int, c_long, c_void_p, get_errno, set_errno

    def show(label, fn):
        try:
            r = fn()
        except BaseException as exc:
            r = "!%s: %s" % (type(exc).__name__, exc)
        print(label, "\t", r, flush=True)

    print("== process")
    me = CDLL(None)
    show("getpid", lambda: me.getpid() == os.getpid())
    show("getppid", lambda: me.getppid() == os.getppid())
    show("function caches", lambda: me.getpid is me.getpid)
    show("item does not cache", lambda: me["getpid"] is not me["getpid"])
    show("CDLL name", lambda: me._name)
    show("RTLD", lambda: (RTLD_LOCAL, RTLD_GLOBAL))
    show("missing function", lambda: hasattr(me, "no_such_function_xyz"))

    print("== dlopen and dlsym")
    show("dlopen None", lambda: _ctypes.dlopen(None) != 0)
    show("dlopen missing", lambda: CDLL("libno_such_library_xyz.so"))
    show("dlopen bad mode", lambda: _ctypes.dlopen(None, "x"))
    show("dlsym", lambda: _ctypes.dlsym(_ctypes.dlopen(None), "getpid") == ctypes.cast(me.getpid, c_void_p).value)

    print("== errno")
    ce = CDLL(None, use_errno=True)
    ce.close.argtypes = [c_int]
    show("close(-1)", lambda: (set_errno(0), ce.close(-1), get_errno() == 9)[1:])  # EBADF
    show("errno after set", lambda: (set_errno(11), get_errno())[1])
    ce.strtol.argtypes = [c_char_p, c_void_p, c_int]
    ce.strtol.restype = c_long
    show("strtol ERANGE", lambda: (set_errno(0), ce.strtol(b"9" * 30, None, 10), get_errno() == 34)[1:])
    set_errno(0)
    show("set_errno(2**31)", lambda: set_errno(2**31))
    show("no last error names", lambda: (hasattr(ctypes, "get_last_error"), hasattr(ctypes, "WinDLL"),
                                         hasattr(_ctypes, "FormatError")))
