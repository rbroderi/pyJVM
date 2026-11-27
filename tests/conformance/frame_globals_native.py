# SPDX-License-Identifier: GPL-3.0-or-later
# f_globals on every frame of traceback.walk_stack, including the frames of native methods (contextvars.Context.run,
# the thread bootstrap), and an asyncio loop in debug mode, which calls traceback.extract_stack for every Handle.
# N3 ticket 13 (lead-approved core fix in PyFrameSupport.globalsOf): before the fix, f_globals on a native frame raised
# "RuntimeError: globals(): code has no globals mapping" and a debug-mode loop never finished.
# SAFETY: no network; the debug loop runs in a daemon thread joined with a timeout, its awaits are under wait_for,
# and the only socket is a local socketpair (POSIX branch).
import asyncio
import contextvars
import os
import sys
import threading
import traceback


def check(label):
    bad = 0
    total = 0
    unnamed = 0
    for f, _ in traceback.walk_stack(sys._getframe()):
        total += 1
        try:
            g = f.f_globals
            if not isinstance(g, dict):
                bad += 1
            elif f.f_code.co_filename != "<native>" and "__name__" not in g:
                unnamed += 1
        except Exception as e:
            bad += 1
            print("  ", label, type(e).__name__, e)
    print(label, "frames with a dict f_globals:", "all" if bad == 0 and total > 0 else "%d bad" % bad)
    print(label, "non-native frames with f_globals['__name__']:", "all" if unnamed == 0 and total > 0 else "%d without" % unnamed)


check("main")
contextvars.copy_context().run(check, "context.run")
t = threading.Thread(target=check, args=("thread",))
t.start()
t.join(30)

result = []


async def main():
    loop = asyncio.get_running_loop()
    loop.slow_callback_duration = 60   # no "Executing ... took" warnings on a cold JVM
    fut = loop.create_future()
    loop.call_soon(fut.set_result, "call_soon ran")
    result.append(await asyncio.wait_for(fut, 20))
    await asyncio.wait_for(asyncio.sleep(0.01), 20)
    if os.name == "posix":
        import socket
        a, b = socket.socketpair()
        with a, b:
            a.setblocking(False)
            b.setblocking(False)
            await asyncio.wait_for(loop.sock_sendall(a, b"ping"), 20)
            result.append(await asyncio.wait_for(loop.sock_recv(b, 4), 20))
    else:
        result.append(b"ping")
    return "done"


def run_debug():
    try:
        result.append(asyncio.run(asyncio.wait_for(main(), 30), debug=True))
    except BaseException as e:
        result.append("EXC %s %s" % (type(e).__name__, e))


d = threading.Thread(target=run_debug, daemon=True)
d.start()
d.join(60)
print("debug loop finished:", not d.is_alive())
print("debug loop results:", result)
