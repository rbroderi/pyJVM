# SPDX-License-Identifier: GPL-3.0-or-later
# Q2 G2-8: mmap over anonymous memory (fileno -1): the module names, reading, writing, slices, iteration, find, buffers.
import mmap
import sys


def show(label, f):
    try:
        r = f()
    except BaseException as e:
        if isinstance(e, OSError):
            print(label, type(e).__name__, e.errno, str(e))
        else:
            print(label, type(e).__name__, e)
    else:
        print(label, "ok", repr(r))


print(sorted(n for n in dir(mmap) if not n.startswith("__")))
print({n: getattr(mmap, n) for n in sorted(dir(mmap)) if n.isupper()})
print(mmap.error is OSError, mmap.__doc__)
print(sorted(n for n in dir(mmap.mmap) if n not in ("__iter__", "__reversed__") and (not n.startswith("__") or n in (
    "__buffer__", "__release_buffer__", "__enter__", "__exit__", "__getitem__", "__setitem__", "__delitem__", "__len__"))))
print(mmap.mmap.__doc__.splitlines()[0])
print(mmap.mmap.__module__, mmap.mmap.__name__, mmap.mmap.__qualname__)

m = mmap.mmap(-1, 16)
print(len(m), m.tell(), m.closed, repr(m))
print(m[:], m[0], m[-1])
print(m.write(b"hello world\n"), m.tell())
m.write_byte(65)
print(m.tell(), m[:])
show("write past end", lambda: m.write(b"12345"))
show("seek 0", lambda: m.seek(0))
print(m.readline(), m.read(2), m.read_byte(), m.tell())
show("seek end", lambda: m.seek(0, 2))
show("read_byte at end", lambda: m.read_byte())
show("write_byte at end", lambda: m.write_byte(1))
print(m.read(), m.readline())
show("seek -1 from end", lambda: m.seek(-1, 2))
show("seek bad whence", lambda: m.seek(0, 3))
show("seek out of range", lambda: m.seek(17))
show("seek negative", lambda: m.seek(-1))
m.seek(0)
print(m.read(-1))
m.seek(3)
print(m.read(None), m.tell())

# ---- indexing and slices ----
m[0] = 72
m[-1] = 0x21
print(m[:], m[0], m[15], m[-16])
show("index 16", lambda: m[16])
show("index -17", lambda: m[-17])
show("big index", lambda: m[2 ** 70])
show("str index", lambda: m["a"])
show("float index", lambda: m[1.5])
show("set 256", lambda: m.__setitem__(0, 256))
show("set -1", lambda: m.__setitem__(0, -1))
show("set bytes item", lambda: m.__setitem__(0, b"a"))
show("set index 16", lambda: m.__setitem__(16, 1))
show("del item", lambda: m.__delitem__(0))
show("del slice", lambda: m.__delitem__(slice(0, 2)))
show("del str", lambda: m.__delitem__("a"))
print(m[2:5], m[::2], m[::-1], m[5:2:-1], m[100:], m[-3:], m[3:3])
m[0:5] = b"HELLO"
m[1:10:4] = b"xyz"
print(m[:])
show("slice wrong size", lambda: m.__setitem__(slice(0, 3), b"ab"))
show("slice str", lambda: m.__setitem__(slice(0, 3), "abc"))
show("slice step 0", lambda: m[::0])
show("slice bad index", lambda: m[1.5:])
m[0:3] = bytearray(b"abc")
m[3:6] = memoryview(b"def")
print(m[:6])
print(list(m)[:4], list(reversed(m))[:3])
print(b"d" in m[:], m.find(b"d"))

# ---- find / rfind ----
m[:] = b"one two ones two"
for args in [(b"one",), (b"two",), (b"one", 1), (b"one", 0, -1), (b"one", 1, -2), (b"",), (b"", 5), (b"x",),
             (b"two", -5), (b"o", -100, 100), (b"one", 20), (b"o", 10, 2), (bytearray(b"ones"),), (memoryview(b"s t"),)]:
    print("find", [bytes(x) if isinstance(x, (bytearray, memoryview)) else x for x in args], m.find(*args), m.rfind(*args))
m.seek(5)
print(m.find(b"o"), m.rfind(b"o"))
show("find None start", lambda: m.find(b"o", None))
show("find None start end", lambda: m.find(b"one", None, None))
import re
mo = re.search(b"t[a-z]+", m)
print("re", mo.group(), mo.span(), mo.string is m, [x.group() for x in re.finditer(rb"o\w+", m)], re.sub(b"o", b"0", m))
show("re str pattern", lambda: re.search("one", m))
rm = mmap.mmap(-1, 10)
rm[:] = b"hello text"
mo = re.search(b"el+", rm)
rm[1:3] = b"EL"
print("re live", mo.group(), mo.group(0, 0), mo.string is rm, mo.expand(rb"<\g<0>>"))
mo = re.search(rb"(L+)", rm)
rm[1:2] = b"x"
print("re expand", mo.expand(rb"\1-\1"), re.sub(rb"(x)", rb"[\1]", rm))
rm.close()
show("re group closed", lambda: mo.group())
show("re search closed", lambda: re.search(b"a", rm))
show("attr get", lambda: m.foo)
show("attr set", lambda: setattr(m, "foo", 1))
show("attr del", lambda: delattr(m, "nope"))


class NC:
    def __buffer__(self, flags):
        return memoryview(b"abcdef")[::2]


show("re strided", lambda: re.search(b"a", NC()))
show("type attr", lambda: mmap.mmap.foo)
show("find str", lambda: m.find("one"))
show("find no args", lambda: m.find())
show("find 4 args", lambda: m.find(b"o", 0, 1, 2))
show("find kw", lambda: m.find(b"o", start=1))
show("find big start", lambda: m.find(b"o", 2 ** 64))

# ---- move ----
m.move(0, 4, 3)
print(m[:])
m.move(2, 0, 10)
print(m[:])
show("move out", lambda: m.move(10, 0, 7))
show("move neg", lambda: m.move(-1, 0, 1))
show("move args", lambda: m.move(1, 2))

# ---- buffers ----
mv = memoryview(m)
print(mv.readonly, mv.nbytes, mv.format, mv.obj is m, bytes(mv[:3]))
mv[0] = 90
print(m[0], bytes(mv[-2:]))
show("close exported", lambda: m.close())
show("resize exported", lambda: m.resize(32))
print(m.closed)
mv.release()
ba = bytearray(m)
print(len(ba), bytes(ba[:3]), bytes(m[:2]))
print(b"=".join([m[:2], m[2:4]]))

# ---- repr, flush, size, context manager ----
m.seek(4)
print(repr(m))
print(m.flush(), m.flush(0, 16), m.size() if sys.version_info >= (3, 15) or sys.platform == "win32" else "n/a")
show("flush out of range", lambda: m.flush(0, 17))
show("flush negative", lambda: m.flush(-1))
print(m.seekable())


class Sub(mmap.mmap):
    pass


with Sub(-1, 8) as s:
    print(type(s).__name__, repr(s), isinstance(s, mmap.mmap))
print(repr(s), s.closed)

m.close()
m.close()
print(m.closed, repr(m))
for name, call in [("read", lambda: m.read()), ("write", lambda: m.write(b"a")), ("len", lambda: len(m)),
                   ("getitem", lambda: m[0]), ("setitem", lambda: m.__setitem__(0, 1)), ("find", lambda: m.find(b"a")),
                   ("tell", lambda: m.tell()), ("seek", lambda: m.seek(0)), ("size", lambda: m.size()),
                   ("flush", lambda: m.flush()), ("memoryview", lambda: memoryview(m)), ("enter", lambda: m.__enter__()),
                   ("readline", lambda: m.readline()), ("read_byte", lambda: m.read_byte()), ("iter", lambda: list(m)),
                   ("move", lambda: m.move(0, 0, 1)), ("resize", lambda: m.resize(4))]:
    show("closed " + name, call)

# ---- access modes on anonymous memory ----
for access in (mmap.ACCESS_DEFAULT, mmap.ACCESS_WRITE, mmap.ACCESS_COPY, mmap.ACCESS_READ):
    a = mmap.mmap(-1, 8, access=access)
    show("access %d write" % access, lambda: a.write(b"ab"))
    show("access %d setitem" % access, lambda: a.__setitem__(0, 1))
    show("access %d memoryview" % access, lambda: memoryview(a).readonly)
    show("access %d flush" % access, lambda: a.flush())
    print(repr(a), a[:])
    a.close()

# ---- resize ----
if sys.platform == "win32":
    r = mmap.mmap(-1, 8)
else:
    r = mmap.mmap(-1, 8, flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS)
r[:] = b"abcdefgh"
show("resize 16", lambda: r.resize(16))
print(len(r), r[:8])
r.seek(10)
show("resize 4", lambda: r.resize(4))
print(len(r), r[:], r.tell(), r.read(), r.read(3), r.readline(), r.find(b"a"), r.rfind(b"a"))
show("write past pos", lambda: r.write(b""))
show("read_byte past pos", lambda: r.read_byte())
show("resize negative", lambda: r.resize(-1))
r.close()
if sys.platform != "win32":
    sh = mmap.mmap(-1, 8)
    show("grow shared anonymous", lambda: sh.resize(16))
    show("shrink shared anonymous", lambda: sh.resize(4))
    print(len(sh))
    sh.close()
