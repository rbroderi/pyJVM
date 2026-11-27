# A user exception class that reuses a builtin exception's name (multiprocessing's `class TimeoutError(ProcessError)`,
# concurrent.futures' old one) must not change the builtin: builtin TimeoutError stays an OSError subclass for every
# module, socket.timeout is still caught by `except OSError`, and the user class keeps its own hierarchy. Found by
# CPython's test_socket testExceptionTree after `import multiprocessing`. Runs on POSIX and Windows.
import builtins
import socket


class ProcessError(Exception):
    pass


class TimeoutError(ProcessError):
    pass


class KeyError(ValueError):
    pass


B = builtins
print("builtin TimeoutError", B.TimeoutError.__mro__)
print("issubclass", issubclass(B.TimeoutError, OSError), issubclass(socket.timeout, OSError), socket.timeout is B.TimeoutError)
print("user TimeoutError", [c.__name__ for c in TimeoutError.__mro__], issubclass(TimeoutError, OSError))
print("builtin KeyError", B.KeyError.__mro__, issubclass(B.KeyError, LookupError), issubclass(B.KeyError, ValueError))
print("user KeyError", [c.__name__ for c in KeyError.__mro__], issubclass(KeyError, LookupError))


def catch(exc, *handlers):
    for h in handlers:
        try:
            raise exc
        except h:
            return h.__name__
        except BaseException:
            pass
    return "not caught"


print("builtin raised", catch(B.TimeoutError("t"), OSError), catch(B.TimeoutError("t"), ProcessError, TimeoutError))
print("user raised", catch(TimeoutError("u"), OSError), catch(TimeoutError("u"), ProcessError), catch(TimeoutError("u"), B.TimeoutError))
print("builtin KeyError raised", catch(B.KeyError("k"), LookupError), catch(B.KeyError("k"), ValueError))
try:
    {}["missing"]
except LookupError as e:
    print("dict miss caught as LookupError", type(e) is B.KeyError)
try:
    raise socket.timeout("timed out")
except OSError as e:
    print("socket.timeout caught as OSError", type(e).__name__, type(e) is B.TimeoutError, e)
try:
    raise B.TimeoutError("x")
except TimeoutError:
    print("wrong: user class caught the builtin")
except OSError:
    print("builtin caught by OSError, not by the user class")


# A second builtin base must not become an extra parent of the builtin of the same name either.
class ConnectionError(ValueError, B.KeyError):
    pass


class BlockingIOError(OSError, ValueError):   # the shape of io.UnsupportedOperation
    pass


print("builtin ConnectionError", B.ConnectionError.__mro__, issubclass(B.ConnectionError, ValueError), issubclass(B.ConnectionError, LookupError))
# (the user class's own __mro__ and issubclass(.., LookupError) are not printed: a class with two builtin exception
# bases has a misordered MRO in pyJVM whatever its name, a separate defect, reported)
print("builtin ConnectionError raised", catch(B.ConnectionError("c"), ValueError, B.KeyError, LookupError, OSError))
print("builtin BlockingIOError raised", catch(B.BlockingIOError("b"), ValueError, OSError))
print("user ConnectionError raised", catch(ConnectionError("u"), B.KeyError), catch(ConnectionError("u"), LookupError), catch(ConnectionError("u"), ValueError), catch(ConnectionError("u"), OSError))
print("user BlockingIOError raised", catch(BlockingIOError("u"), ValueError), catch(BlockingIOError("u"), OSError))
