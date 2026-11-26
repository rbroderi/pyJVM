# N3 measurement 1: _socket / socket / select / selectors surfaces. CPython only. SAFE: read-only, creates no socket
# except one AF_UNIX socketpair (closed at once) to list instance attributes.
import sys, os, signal
signal.alarm(60)
import _socket, socket, select, selectors
print("VERSION", sys.version_info[:3])
ints = {}; other = []
for n in sorted(dir(_socket)):
    if n.startswith("__"): continue
    v = getattr(_socket, n)
    if isinstance(v, bool): other.append((n, "bool", repr(v)))
    elif isinstance(v, int): ints[n] = v
    else:
        other.append((n, type(v).__name__, getattr(v, "__text_signature__", None) if callable(v) else repr(v)[:60]))
print("MODULE _socket ints", len(ints), "other", len(other), "sum", sum(ints.values()) & 0xffffffffffffffff)
for n, t, s in other: print("  NAME", n, t, s)
for n, v in ints.items(): print("  INT", n, v)
print("DOCNONE", _socket.__doc__ is None, getattr(_socket, "__file__", None) is None)
S = _socket.socket
print("CLASS", S.__module__, S.__qualname__, S.__name__, S.__mro__, S.__basicsize__ > 0, S.__flags__ & (1 << 10) != 0, S.__flags__ & (1 << 8) != 0)
for n in sorted(dir(S)):
    if n.startswith("__") and n not in ("__init__", "__new__", "__del__", "__repr__", "__enter__", "__exit__"): continue
    v = getattr(S, n)
    doc = (getattr(v, "__doc__", "") or "").split("\n")[0][:90]
    print("  METH", n, type(v).__name__, getattr(v, "__text_signature__", None), "|", doc)
for n in ("error", "timeout", "gaierror", "herror"):
    c = getattr(_socket, n)
    print("EXC", n, c.__module__, c.__qualname__, [b.__name__ for b in c.__mro__])
print("SocketType is socket", _socket.SocketType is _socket.socket, "CAPI", type(_socket.CAPI).__name__, "has_ipv6", _socket.has_ipv6)
print("socket.py names not in _socket:", sorted(n for n in socket.__all__ if not hasattr(_socket, n)))
print("socket.py enums:", [c.__name__ for c in (socket.AddressFamily, socket.SocketKind, socket.MsgFlag, socket.AddressInfo)],
      len(socket.AddressFamily), len(socket.SocketKind), len(socket.MsgFlag), len(socket.AddressInfo))
print("select names:", sorted(n for n in dir(select) if not n.startswith("__")))
print("selectors:", selectors.DefaultSelector.__name__, sorted(n for n in dir(selectors) if n.endswith("Selector")))
print("os socket-related:", [(n, hasattr(os, n)) for n in ("sendfile", "set_blocking", "get_blocking", "set_inheritable", "pidfd_open", "eventfd", "splice", "writev", "readv")])
a, b = _socket.socketpair()
print("INSTANCE", [n for n in dir(a) if not n.startswith("__")] == [n for n in dir(S) if not n.startswith("__")], repr(a)[:40].replace(str(a.fileno()), "N"))
a.close(); b.close()
import asyncio, asyncio.unix_events
print("asyncio loop:", type(asyncio.new_event_loop()).__name__, asyncio.DefaultEventLoopPolicy.__name__ if hasattr(asyncio, "DefaultEventLoopPolicy") else None)
import importlib
for name in ("socketserver", "http.client", "http.server", "selectors", "asyncio.selector_events", "asyncio.unix_events", "ssl", "_ssl", "array", "_posixshmem", "multiprocessing.connection", "_multiprocessing"):
    try:
        importlib.import_module(name); print("IMPORT", name, "ok")
    except Exception as e:
        print("IMPORT", name, type(e).__name__, e)
