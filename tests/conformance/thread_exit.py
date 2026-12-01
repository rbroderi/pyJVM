# _thread.exit(): raises SystemExit, which ends a thread silently (both _thread.start_new_thread and threading.Thread);
# in the main thread it is an ordinary SystemExit. test_socket's ThreadableTest.clientTearDown calls it. Runs on POSIX
# and Windows.
import _thread
import threading

print("has exit", hasattr(_thread, "exit"))
try:
    _thread.exit()
except SystemExit as e:
    print("main thread:", type(e).__name__, e.args)
for name in ("exit", "exit_thread"):
    fn = getattr(_thread, name)
    print(name, fn.__name__, fn is _thread.exit)
    for args, kwargs in (((1,), {}), ((1, 2), {}), ((), {"x": 1})):
        try:
            fn(*args, **kwargs)
        except TypeError as e:
            print(" ", args, kwargs, "TypeError:", e)
try:
    _thread.exit_thread()
except SystemExit as e:
    print("exit_thread:", type(e).__name__, e.args)

steps = []
done = threading.Event()


def raw():
    steps.append("raw before")
    try:
        _thread.exit()
    finally:
        steps.append("raw finally")
        done.set()
    steps.append("raw after")


_thread.start_new_thread(raw, ())
print("raw finished", done.wait(30))

hooked = []
old_hook = threading.excepthook
threading.excepthook = lambda args: hooked.append(args.exc_type.__name__)


def target():
    steps.append("thread before")
    _thread.exit()
    steps.append("thread after")


th = threading.Thread(target=target)
th.start()
th.join(30)
threading.excepthook = old_hook
print("thread alive", th.is_alive())
print("excepthook saw", hooked)
print(steps)
