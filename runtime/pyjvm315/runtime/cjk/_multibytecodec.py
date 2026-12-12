# SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
"""_multibytecodec: the codec, incremental and stream types the CJK ``encodings`` modules build on.

The conversions run in Java (``_cjkcore``, CjkCodec.java); this file holds the object protocol, written after
CPython's Modules/cjkcodecs/multibytecodec.c (line numbers below are those of work/n5/measure/src/multibytecodec.c).
The classes stay Python source so that the ``encodings.*`` modules can subclass them; as in C, all set-up happens in
``__new__`` (from the class attribute ``codec``) and ``__init__`` accepts anything and does nothing.
"""
import _cjkcore as _c

_MAXENCPENDING = 2      # multibytecodec.h:86
_MAXDECPENDING = 8      # multibytecodec.h:94
_FLUSH, _RESET = 1, 2   # MBENC_FLUSH, MBENC_RESET
# _cjkcore.encode / decode take a cell [state, tail]: the codec state in and out (written back also when they raise),
# and tail = True when the exception is the final "incomplete" error.
_MISSING = object()


def _typename(o):
    return type(o).__name__


def _errors_arg(who, errors):
    if errors is None:
        return "strict"
    if not isinstance(errors, str):
        raise TypeError(who + "() argument 'errors' must be str or None, not " + _typename(errors))
    return errors


def _is_buffer(o):
    try:
        memoryview(o)
    except TypeError:
        return False
    return True


def _buffer_arg(o):
    """A Py_buffer argument: bytes-like objects only."""
    if isinstance(o, str) or not _is_buffer(o):
        raise TypeError("a bytes-like object is required, not '" + _typename(o) + "'")
    if isinstance(o, memoryview) and not o.contiguous:   # Q1b T9: "y*" asks for a simple buffer
        raise BufferError("memoryview: underlying buffer is not C-contiguous")
    return bytes(o)


def _str_arg(o):
    """PyObject_Str for a non-str argument (multibytecodec.c:609-621, :797-809)."""
    return o if isinstance(o, str) else str(o)


class MultibyteCodec:
    __module__ = "_multibytecodec"
    _cjk_name = None

    def __new__(cls, *args, **kwargs):
        raise TypeError("cannot create '_multibytecodec.MultibyteCodec' instances")

    def encode(self, input, errors=None):
        """Return an encoded string version of 'input'.

'errors' may be given to set a different error handling scheme.
Default is 'strict' meaning that encoding errors raise
a UnicodeEncodeError.  Other possible values are 'ignore', 'replace'
and 'xmlcharrefreplace' as well as any other name registered with
codecs.register_error that can handle UnicodeEncodeErrors."""
        # multibytecodec.c:599-648
        errors = _errors_arg("encode", errors)
        input = _str_arg(input)
        cell = [_c.init(self._cjk_name, "e"), False]
        out, consumed = _c.encode(self._cjk_name, input, errors, _FLUSH | _RESET, cell)
        return (out, len(input))

    def decode(self, input, errors=None):
        """Decodes 'input'.

'errors' may be given to set a different error handling scheme.
Default is 'strict' meaning that encoding errors raise
a UnicodeDecodeError.  Other possible values are 'ignore' and
'replace' as well as any other name registered with
codecs.register_error that is able to handle UnicodeDecodeErrors."""
        # multibytecodec.c:665-728
        errors = _errors_arg("decode", errors)
        data = _buffer_arg(input)
        if not data:
            return ("", 0)
        cell = [_c.init(self._cjk_name, "d"), False]
        text, consumed = _c.decode(self._cjk_name, data, errors, 2, cell)   # 2: always final, a rewinding handler loops (:700-712)
        return (text, len(data))


_MultibyteCodec = MultibyteCodec   # CPython's module does not export the class itself
del MultibyteCodec


def _make_codec(name):
    if not _c.has(name):
        raise LookupError("no such codec is supported.")
    c = object.__new__(_MultibyteCodec)
    c._cjk_name = name
    return c


_c.make_codec = _make_codec
_c.has_codec = _c.has


def __create_codec(arg):
    if isinstance(arg, _MultibyteCodec):
        return arg
    raise ValueError("argument type invalid")


# ---------------------------------------------------------------- shared object set-up


def _parse_new(who, names, nreq, args, kwargs):
    """PyArg_ParseTupleAndKeywords for "|s" (incremental) and "O|s" (streams): returns the values, errors last."""
    n = len(names)
    if len(args) + len(kwargs) > n:   # vgetargskeywords counts positional + keyword first
        raise TypeError("%s() takes at most %d argument%s (%d given)" % (who, n, "" if n == 1 else "s", len(args) + len(kwargs)))
    vals = list(args) + [_MISSING] * (n - len(args))
    for k in kwargs:
        if k not in names:
            raise TypeError("%s() got an unexpected keyword argument '%s'" % (who, k))
        i = names.index(k)
        if i < len(args):
            raise TypeError("argument for %s() given by name ('%s') and position (%d)" % (who, k, i + 1))
        vals[i] = kwargs[k]
    for i in range(nreq):
        if vals[i] is _MISSING:
            raise TypeError("%s() missing required argument '%s' (pos %d)" % (who, names[i], i + 1))
    errors = vals[-1]
    if errors is _MISSING:
        errors = "strict"   # internal_error_callback(NULL) (multibytecodec.c:122)
    elif not isinstance(errors, str):
        where = str(n)   # CPython numbers the argument even when it is passed by keyword
        raise TypeError("%s() argument %s must be str, not %s" % (who, where, "None" if errors is None else _typename(errors)))
    vals[-1] = errors
    return vals


def _new_object(cls, who, names, nreq, args, kwargs):
    """The common part of mbiencoder_new / mbidecoder_new / mbstreamreader_new / mbstreamwriter_new."""
    vals = _parse_new(who, names, nreq, args, kwargs)
    self = object.__new__(cls)
    codec = getattr(cls, "codec")                   # PyObject_GetAttrString(type, "codec")
    if not isinstance(codec, _MultibyteCodec):
        raise TypeError("codec is unexpected type")
    self._mb_name = codec._cjk_name
    self._mb_errors = vals[-1]
    return self, vals


def _errors_get(self):
    return self._mb_errors


def _errors_set(self, value):
    # codecctx_errors_set (multibytecodec.c:170-197)
    if not isinstance(value, str):
        raise TypeError("errors must be a string")
    self._mb_errors = value


def _errors_del(self):
    raise AttributeError("cannot delete attribute")


_errors_property = property(_errors_get, _errors_set, _errors_del, "how to treat errors")


def _stream_get(self):
    return self._mb_stream


def _stream_readonly(self, value=None):
    raise AttributeError("readonly attribute")


_stream_property = property(_stream_get, _stream_readonly, _stream_readonly, None)   # Py_READONLY member


def _no_kwargs(who, kwargs):
    if kwargs:
        raise TypeError("%s() takes no keyword arguments" % who)


def _size_arg(fn, args):
    """The optional positional size argument of read/readline/readlines (multibytecodec.c:1564-1574)."""
    if len(args) > 1:
        raise TypeError("%s expected at most 1 argument, got %d" % (fn, len(args)))
    o = args[0] if args else None
    if o is None:
        return -1
    if not isinstance(o, int):
        raise TypeError("arg 1 must be an integer")
    return int(o)


# ---------------------------------------------------------------- stateful encoding (encoder_encode_stateful)


def _encode_stateful(self, unistr, final):
    """encoder_encode_stateful (multibytecodec.c:788-873): the old pending text is restored when encoding raises; the
    codec state keeps whatever the encoder changed up to the error (it is the object's own state in C)."""
    unistr = _str_arg(unistr)
    name = self._mb_name
    origpending = self._mb_pending
    inbuf = origpending + unistr
    self._mb_pending = ""
    cell = [self._mb_state, False]
    try:
        r, inpos = _c.encode(name, inbuf, self._mb_errors, _FLUSH | _RESET if final else 0, cell)
    except BaseException:
        self._mb_pending = origpending                          # :834-838
        raise
    finally:
        self._mb_state = cell[0]
    datalen = len(inbuf)
    if inpos < datalen:
        if datalen - inpos > _MAXENCPENDING:                    # :843-855, "normal codecs can't reach here"
            raise UnicodeEncodeError(name, inbuf, inpos, datalen, "pending buffer overflow")
        self._mb_pending = inbuf[inpos:]
    return r


def _append_pending(self, buf, consumed):
    """decoder_append_pending (multibytecodec.c:875-899); the object's pending is empty here."""
    if len(buf) - consumed > _MAXDECPENDING:
        raise UnicodeDecodeError(self._mb_name, buf, 0, len(buf), "pending buffer overflow")
    self._mb_pending = buf[consumed:]


class MultibyteIncrementalEncoder:
    __module__ = "_multibytecodec"
    errors = _errors_property

    def __new__(cls, *args, **kwargs):
        # mbiencoder_new (multibytecodec.c:1076-1117)
        self, vals = _new_object(cls, "IncrementalEncoder", ("errors",), 0, args, kwargs)
        self._mb_pending = ""
        self._mb_state = _c.init(self._mb_name, "e")
        return self

    def __init__(self, *args, **kwargs):   # mbiencoder_init: nothing
        pass

    def encode(self, input, final=False):
        return _encode_stateful(self, input, bool(final))

    def getstate(self):
        # multibytecodec.c:953-1001: [len][pending as UTF-8][c[8]], little-endian
        pend = self._mb_pending
        raw = pend.encode("utf-8") if pend else b""
        if len(raw) > _MAXENCPENDING * 4:
            raise UnicodeEncodeError(self._mb_name, pend, 0, len(pend), "pending buffer too large")
        return int.from_bytes(bytes([len(raw)]) + raw + self._mb_state.to_bytes(8, "little"), "little")

    def setstate(self, state):
        # multibytecodec.c:1009-1044
        if not isinstance(state, int):
            raise TypeError("setstate() argument must be int, not " + ("None" if state is None else _typename(state)))
        if state < 0:
            raise OverflowError("can't convert negative int to unsigned")
        size = 1 + _MAXENCPENDING * 4 + 8
        if state >> (8 * size):
            raise OverflowError("int too big to convert")
        raw = int(state).to_bytes(size, "little")
        n = raw[0]
        if n > _MAXENCPENDING * 4:
            raise UnicodeError("pending buffer too large")
        pending = raw[1:1 + n].decode("utf-8", "strict")
        self._mb_pending = pending
        self._mb_state = int.from_bytes(raw[1 + n:9 + n], "little")

    def reset(self):
        # multibytecodec.c:1050-1066: ENCODER_RESET's output is dropped, then the pending text
        cell = [self._mb_state, False]
        try:
            _c.encreset(self._mb_name, cell)
        finally:
            self._mb_state = cell[0]
        self._mb_pending = ""


class MultibyteIncrementalDecoder:
    __module__ = "_multibytecodec"
    errors = _errors_property

    def __new__(cls, *args, **kwargs):
        # mbidecoder_new (multibytecodec.c:1359-1400)
        self, vals = _new_object(cls, "IncrementalDecoder", ("errors",), 0, args, kwargs)
        self._mb_pending = b""
        self._mb_state = _c.init(self._mb_name, "d")
        return self

    def __init__(self, *args, **kwargs):   # mbidecoder_init: nothing
        pass

    def decode(self, input, final=False):
        # multibytecodec.c:1173-1247
        data = _buffer_arg(input)
        final = bool(final)
        origpending = self._mb_pending
        wdata = origpending + data
        self._mb_pending = b""                                  # :1208, dropped if decoding raises
        cell = [self._mb_state, False]
        try:
            text, consumed = _c.decode(self._mb_name, wdata, self._mb_errors, final, cell)
        except BaseException:
            if cell[1]:
                self._mb_pending = origpending                  # :1217-1224, final "incomplete" only
            raise
        finally:
            self._mb_state = cell[0]
        if consumed < len(wdata):                               # :1227-1230
            _append_pending(self, wdata, consumed)
        return text

    def getstate(self):
        # multibytecodec.c:1253-1276
        return (self._mb_pending, self._mb_state)

    def setstate(self, state):
        # multibytecodec.c:1284-1333
        if not isinstance(state, tuple):
            raise TypeError("setstate() argument must be tuple, not " + _typename(state))
        if len(state) != 2 or not isinstance(state[0], bytes) or not isinstance(state[1], int):
            raise TypeError("setstate(): illegal state argument")
        buffer, st = state
        if st < 0:
            raise OverflowError("can't convert negative int to unsigned")
        if st >> 64:
            raise OverflowError("int too big to convert")
        if len(buffer) > _MAXDECPENDING:
            raise UnicodeDecodeError(self._mb_name, bytes(buffer), 0, len(buffer), "pending buffer too large")
        self._mb_pending = bytes(buffer)
        self._mb_state = int(st)

    def reset(self):
        # multibytecodec.c:1340-1349
        self._mb_state = _c.decreset(self._mb_name, self._mb_state)
        self._mb_pending = b""


class MultibyteStreamReader:
    __module__ = "_multibytecodec"
    errors = _errors_property
    stream = _stream_property

    def __new__(cls, *args, **kwargs):
        # mbstreamreader_new (multibytecodec.c:1675-1717)
        self, vals = _new_object(cls, "StreamReader", ("stream", "errors"), 1, args, kwargs)
        self._mb_stream = vals[0]
        self._mb_pending = b""
        self._mb_state = _c.init(self._mb_name, "d")
        return self

    def __init__(self, *args, **kwargs):   # mbstreamreader_init: nothing
        pass

    def _iread(self, method, sizehint):
        # mbstreamreader_iread (multibytecodec.c:1447-1548)
        if sizehint == 0:
            return ""
        name = self._mb_name
        text = ""
        while True:
            fn = getattr(self._mb_stream, method)
            cres = fn() if sizehint < 0 else fn(sizehint)
            if not isinstance(cres, bytes):
                raise TypeError("stream function returned a non-bytes object (%.100s)" % _typename(cres))
            endoffile = len(cres) == 0
            if self._mb_pending:                                # :1484-1503
                cres = self._mb_pending + cres
                self._mb_pending = b""
            rsize = len(cres)
            # :1510-1519: decode, then the incomplete tail is an error at end of file or for a read without a size;
            # the pending bytes stay dropped when it raises
            cell = [self._mb_state, False]
            try:
                part, consumed = _c.decode(name, cres, self._mb_errors, endoffile or sizehint < 0, cell)
            finally:
                self._mb_state = cell[0]
            if consumed < rsize:                                # :1521-1525
                _append_pending(self, cres, consumed)
            text += part
            if sizehint < 0 or text or rsize == 0:              # :1529-1532
                break
            sizehint = 1   # read 1 more byte and retry
        return text

    def read(self, *args, **kwargs):
        _no_kwargs("StreamReader.read", kwargs)
        return self._iread("read", _size_arg("read", args))

    def readline(self, *args, **kwargs):
        _no_kwargs("StreamReader.readline", kwargs)
        return self._iread("readline", _size_arg("readline", args))

    def readlines(self, *args, **kwargs):
        _no_kwargs("StreamReader.readlines", kwargs)
        return self._iread("read", _size_arg("readlines", args)).splitlines(True)

    def reset(self):
        # multibytecodec.c:1648-1658
        self._mb_state = _c.decreset(self._mb_name, self._mb_state)
        self._mb_pending = b""


class MultibyteStreamWriter:
    __module__ = "_multibytecodec"
    errors = _errors_property
    stream = _stream_property

    def __new__(cls, *args, **kwargs):
        # mbstreamwriter_new (multibytecodec.c:1899-1941)
        self, vals = _new_object(cls, "StreamWriter", ("stream", "errors"), 1, args, kwargs)
        self._mb_stream = vals[0]
        self._mb_pending = ""
        self._mb_state = _c.init(self._mb_name, "e")
        return self

    def __init__(self, *args, **kwargs):   # mbstreamwriter_init: nothing
        pass

    def _iwrite(self, unistr):
        # mbstreamwriter_iwrite (multibytecodec.c:1767-1784): the stream's write is called even with b""
        s = _encode_stateful(self, unistr, False)
        self._mb_stream.write(s)

    def write(self, strobj):
        self._iwrite(strobj)

    def writelines(self, lines):
        # multibytecodec.c:1816-1849
        if isinstance(lines, dict) or not hasattr(type(lines), "__getitem__"):
            raise TypeError("arg must be a sequence object")
        i = 0
        while i < len(lines):   # the length can change within the loop
            self._iwrite(lines[i])
            i += 1

    def reset(self):
        # multibytecodec.c:1859-1897: only pending text is flushed (with the reset); pending is dropped even on error
        if not self._mb_pending:
            return None
        pending = self._mb_pending
        cell = [self._mb_state, False]
        try:
            pwrt, inpos = _c.encode(self._mb_name, pending, self._mb_errors, _FLUSH | _RESET, cell)
        finally:
            self._mb_state = cell[0]
            self._mb_pending = ""
        if len(pwrt) > 0:
            self._mb_stream.write(pwrt)
        return None
