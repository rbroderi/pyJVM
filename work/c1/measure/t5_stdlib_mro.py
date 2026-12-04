# C1 ticket 5 (U8): __mro__ of the stdlib's exception classes, to compare pyJVM before and after the C3 change.
import asyncio
import enum
import io
import json
import multiprocessing
import socket
import subprocess
import unittest


def show(cls):
    print(cls.__module__ + '.' + cls.__qualname__, [c.__name__ for c in cls.__mro__])


for cls in (io.UnsupportedOperation, json.JSONDecodeError, subprocess.TimeoutExpired, subprocess.CalledProcessError,
            socket.gaierror, socket.herror, asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.InvalidStateError,
            asyncio.CancelledError, asyncio.TimeoutError, multiprocessing.TimeoutError, multiprocessing.ProcessError,
            multiprocessing.AuthenticationError, unittest.SkipTest):
    show(cls)
for mod in (enum, unittest, unittest.case, asyncio.exceptions):
    for name in sorted(vars(mod)):
        obj = getattr(mod, name)
        if isinstance(obj, type) and issubclass(obj, BaseException) and obj.__module__.startswith(mod.__name__.split('.')[0]):
            show(obj)
