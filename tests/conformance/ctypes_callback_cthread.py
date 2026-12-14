# SPDX-License-Identifier: GPL-3.0-or-later
"""Q1c C1 (queue item 8): a thread made by C (CreateThread on Windows, pthread_create on Linux) whose start routine is a
ctypes callback mutates one container while the main thread mutates the same container. No Python thread is started
anywhere in this file. Each row prints how many rounds ended with a wrong container and the sorted error type names.
A last section calls one callback synchronously from C (qsort) on the main thread. Every callback stays referenced until
the thread that runs it has been joined."""
import ctypes
import os
import threading

N = 100000
ROUNDS = 2

if os.name == 'nt':
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    PROTO = ctypes.WINFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p)
    k32.CreateThread.restype = ctypes.c_void_p
    k32.CreateThread.argtypes = [ctypes.c_void_p, ctypes.c_size_t, PROTO, ctypes.c_void_p, ctypes.c_uint32,
                                 ctypes.c_void_p]
    k32.WaitForSingleObject.restype = ctypes.c_uint32
    k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    crt = ctypes.CDLL('msvcrt')

    def start(cb):
        h = k32.CreateThread(None, 0, cb, None, 0, None)
        if not h:
            raise OSError('CreateThread failed')
        return h

    def join(h):
        r = k32.WaitForSingleObject(h, 30000)
        k32.CloseHandle(h)
        return r == 0
else:
    libc = ctypes.CDLL(None, use_errno=True)
    PROTO = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)
    libc.pthread_create.restype = ctypes.c_int
    libc.pthread_create.argtypes = [ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p, PROTO, ctypes.c_void_p]
    libc.pthread_join.restype = ctypes.c_int
    libc.pthread_join.argtypes = [ctypes.c_ulong, ctypes.c_void_p]
    crt = libc

    def start(cb):
        tid = ctypes.c_ulong()
        rc = libc.pthread_create(ctypes.byref(tid), None, cb, None)
        if rc:
            raise OSError('pthread_create failed %d' % rc)
        return tid

    def join(tid):
        return libc.pthread_join(tid, None) == 0

IDENTS = []


def run(label, make, main_op, cb_op, check):
    bad = 0
    errs = set()
    for rnd in range(ROUNDS):
        obj = make()
        state = {'go': False, 'err': None, 'ident': None, 'done': False}

        def body(arg):
            try:
                state['ident'] = threading.get_ident()
                while not state['go']:
                    pass
                for i in range(N):
                    cb_op(obj, i)
            except BaseException as e:
                state['err'] = type(e).__name__
            state['done'] = True
            return 0

        cb = PROTO(body)
        h = start(cb)
        merr = None
        state['go'] = True
        try:
            for i in range(N):
                main_op(obj, i)
        except BaseException as e:
            merr = type(e).__name__
        ok = join(h)
        del cb   # only after the join: C may call it until then
        if not ok or not state['done']:
            errs.add('join failed')
        if state['err']:
            errs.add('cb ' + state['err'])
        if merr:
            errs.add('main ' + merr)
        IDENTS.append(state['ident'])
        if not check(obj):
            bad += 1
    print(label, '-> bad rounds', bad, 'of', ROUNDS, 'errors', repr(sorted(errs)), flush=True)


run('list append', lambda: [], lambda o, i: o.append(i), lambda o, i: o.append(-i - 1), lambda o: len(o) == 2 * N)
run('dict setitem', lambda: {}, lambda o, i: o.__setitem__(i, 1), lambda o, i: o.__setitem__(-i - 1, 1),
    lambda o: len(o) == 2 * N)
run('set add', lambda: set(), lambda o, i: o.add(i), lambda o, i: o.add(-i - 1), lambda o: len(o) == 2 * N)
run('bytearray append', lambda: bytearray(), lambda o, i: o.append(1), lambda o, i: o.append(2),
    lambda o: len(o) == 2 * N and o.count(1) == N)
run('list append/pop', lambda: [0] * 16, lambda o, i: (o.append(i), o.pop()), lambda o, i: (o.append(i), o.pop()),
    lambda o: len(o) == 16)
run('dict set/pop', lambda: {}, lambda o, i: (o.__setitem__(('m', i & 7), 1), o.pop(('m', i & 7))),
    lambda o, i: (o.__setitem__(('c', i & 7), 1), o.pop(('c', i & 7))), lambda o: len(o) == 0)


class Obj:
    pass


def attr_main(o, i):
    setattr(o, 'm%d' % (i & 1023), i)


def attr_cb(o, i):
    setattr(o, 'c%d' % (i & 1023), i)


run('instance attrs', Obj, attr_main, attr_cb, lambda o: len(vars(o)) == 2048)
main_ident = threading.get_ident()
print('callback idents all set ->', repr(all(i is not None for i in IDENTS)))
print('callback idents differ from main ->', repr(all(i != main_ident for i in IDENTS)))
print('threading.active_count ->', repr(threading.active_count()))

# threading.current_thread() inside a callback on a C thread
seen = {}


def who(arg):
    try:
        t = threading.current_thread()
        seen['type'] = type(t).__name__
        seen['is main'] = t is threading.main_thread()
        seen['daemon'] = t.daemon
    except BaseException as e:
        seen['err'] = type(e).__name__
    return 0


cb = PROTO(who)
h = start(cb)
print('join current_thread ->', repr(join(h)))
del cb
print('current_thread in callback ->', repr(sorted(seen.items())))

# a callback called synchronously by C on the main thread
CMP = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int))
calls = []


def cmp(a, b):
    calls.append(threading.get_ident() == main_ident)
    return (a[0] > b[0]) - (a[0] < b[0])


cmp_cb = CMP(cmp)
arr = (ctypes.c_int * 8)(5, 3, 8, 1, 9, 2, 7, 4)
crt.qsort.restype = None
crt.qsort(arr, len(arr), ctypes.sizeof(ctypes.c_int), cmp_cb)
print('qsort ->', repr(list(arr)))
print('qsort callback on main thread ->', repr(bool(calls) and all(calls)))
print('done')
