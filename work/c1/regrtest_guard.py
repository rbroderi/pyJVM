# SPDX-License-Identifier: GPL-3.0-or-later
"""C1 resource guard for running CPython's own tests (plan 2.3 item 4; model: work/n3/perf/reg14.py).

tools/pyjvm_regrtest.py leaves test.support.use_resources at None, which test.support reads as "every resource
enabled", including `network`, `urlfetch` and `cpu`. Owner rule: the `network` resource stays OFF. This wrapper
sets use_resources BEFORE any test module is imported, hands over to pyjvm_regrtest.main, and is the only way
ticket 18 starts a CPython test run.

usage:  regrtest_guard.py [-v] [-k PATTERN]... test_name [test_name ...]   (same arguments as pyjvm_regrtest.py)
        regrtest_guard.py --self-check                                    (CPython or pyJVM; see below)

Environment (all optional):
  C1_TOOLS            directory that holds pyjvm_regrtest.py (default: <repo>/tools, found from this file)
  C1_RESOURCES        comma list of enabled resources (default: regrtest's ALL_RESOURCES minus network, urlfetch, cpu);
                      the guard refuses to start (exit 2) when the list names `network`, `urlfetch` or `all`
  C1_DESELECT         extra deselections, comma list (forms below)
  C1_ALLOW            comma list of DEFAULT deselections to lift (the isolated test_above_fd_setsize run uses this,
                      together with C1_RESOURCES including cpu, in its own JVM under timeout 600)
  C1_DESELECT_FILE    file with one deselection per line (# comments); for the pyJVM lane's recorded hangs

Deselection forms: `method`, `Class.method`, `module:method`, `module:Class.method` (module = last component of the
test module's name). A deselected test is printed as `RESULT <id> deselected` and not run, on both lanes.

Default deselections (N3: SAFETY, not defects): test_socket:test_sethostname; the 8 test_events names that bind a
wildcard address (test_create_server, test_create_server_trsock, test_create_server_reuse_port, test_create_server_sock,
test_create_server_addr_in_use, test_create_server_dual_stack, test_server_close, TestServer.test_get_loop);
test_selectors:test_above_fd_setsize (runs alone, last, in a fresh JVM under timeout 600, with C1_ALLOW and cpu).

`requires('network')` is denied twice over: use_resources lacks it, and test.support.is_resource_enabled is replaced
by a function that answers False for `network` and `urlfetch` (and for `cpu`, unless C1_RESOURCES names `cpu`
explicitly) whatever use_resources later holds, even None.

A test name containing `regrtest` (test_regrtest, which starts `python -m test` child processes that would not go
through this guard) is refused at start, exit 2, with no override.

Self-check scope: run under the WSL CPython 3.15 interpreter with PYJVM_CPYTHON_LIB=~/cpython/Lib only (the uv-managed
Pythons have no `test` package and the checkout is 3.15); it was not run on 3.13, 3.14 or Windows.

--self-check (no network, no files, stdlib only) prints one line per check and exits 0 only when all hold:
  requires('network'), ('urlfetch'), ('cpu') raise ResourceDenied; is_resource_enabled('network') is False;
  the guard refuses to start (exit 2, "refusing") with C1_RESOURCES=network, =all, =urlfetch,network and with `-u network`
  on the command line; a deselection list removes a test from a TestCase in memory.
"""
import os
import sys
import unittest

ALL = ("audio", "console", "curses", "largefile", "network", "decimal", "cpu", "subprocess", "urlfetch", "gui",
       "walltime")   # regrtest's ALL_RESOURCES
DENIED = ("network", "urlfetch")
DEFAULT_DESELECT = (
    "test_socket:test_sethostname",
    "test_events:test_create_server", "test_events:test_create_server_trsock",
    "test_events:test_create_server_reuse_port", "test_events:test_create_server_sock",
    "test_events:test_create_server_addr_in_use", "test_events:test_create_server_dual_stack",
    "test_events:test_server_close", "test_events:TestServer.test_get_loop",
    "test_selectors:test_above_fd_setsize",
)


def refuse(why):
    sys.stderr.write("regrtest_guard: refusing to start: %s\n" % why)
    raise SystemExit(2)


def resources_from_env():
    raw = os.environ.get("C1_RESOURCES")
    if raw is None:
        return [r for r in ALL if r not in ("network", "urlfetch", "cpu")]
    names = [r.strip() for r in raw.split(",") if r.strip()]
    if "all" in names:
        refuse("C1_RESOURCES names 'all', which includes network")
    for r in DENIED:
        if r in names:
            refuse("C1_RESOURCES enables the %r resource" % r)
    return names


def denied_resources(resources):
    """network and urlfetch are never enabled; cpu only when C1_RESOURCES names it explicitly (the isolated fd run)."""
    explicit = [r.strip() for r in os.environ.get("C1_RESOURCES", "").split(",")]
    return DENIED if "cpu" in explicit and "cpu" in resources else DENIED + ("cpu",)


def check_argv(argv):
    skip = False
    for a in argv:
        if skip:   # the pattern after -k
            skip = False
            continue
        if a == "-k":
            skip = True
            continue
        if a == "--use" or a.startswith("-u") or a.startswith("--use="):
            refuse("resource switch %r on the command line (the guard owns the resources)" % a)
        if not a.startswith("-") and "regrtest" in a:
            refuse("%r is not run: test_regrtest starts `python -m test` child processes, which would not go through "
                   "this guard (they would use CPython's default resources); run nothing that spawns regrtest" % a)


def install(resources):
    """Set the resources and harden test.support; must run before any test module is imported."""
    try:
        import test.support
    except ModuleNotFoundError:
        # a uv-managed or venv interpreter without Lib/test: use the CPython checkout's Lib (same version only!),
        # appended LAST so that the interpreter's own stdlib wins
        lib = os.environ.get("PYJVM_CPYTHON_LIB", "")
        if not lib or not os.path.isdir(os.path.join(lib, "test")):
            refuse("no `test` package: set PYJVM_CPYTHON_LIB to the Lib directory of a CPython checkout of this version")
        sys.path.append(lib)
    from test import support
    support.use_resources = list(resources)
    denied = denied_resources(support.use_resources)
    for r in DENIED:
        if r in support.use_resources:
            refuse("the %r resource is enabled after setup" % r)
    orig = support.is_resource_enabled

    def is_resource_enabled(resource):
        if resource in denied:
            return False
        return orig(resource)

    support.is_resource_enabled = is_resource_enabled
    return support


def deselections():
    allow = set(n.strip() for n in os.environ.get("C1_ALLOW", "").split(",") if n.strip())
    out = set(n for n in DEFAULT_DESELECT if n not in allow)
    out.update(n.strip() for n in os.environ.get("C1_DESELECT", "").split(",") if n.strip())
    path = os.environ.get("C1_DESELECT_FILE", "")
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            out.update(l.strip() for l in f if l.strip() and not l.startswith("#"))
    return out


def install_deselect(names):
    orig = unittest.TestLoader.getTestCaseNames

    def match(cls, n):
        mod = cls.__module__.rsplit(".", 1)[-1]
        c = cls.__name__
        q = getattr(cls, "__qualname__", c)      # nested classes: Outer.Inner (tools/phase4_audit.py writes these)
        return (n in names or (c + "." + n) in names or (mod + ":" + n) in names
                or (mod + ":" + c + "." + n) in names
                or (q + "." + n) in names or (mod + ":" + q + "." + n) in names)

    def getTestCaseNames(self, cls):
        out = []
        for n in orig(self, cls):
            if match(cls, n):
                print("RESULT %s.%s.%s deselected" % (cls.__module__, getattr(cls, "__qualname__", cls.__name__), n))
                continue
            out.append(n)
        return out

    unittest.TestLoader.getTestCaseNames = getTestCaseNames
    return orig


def self_check():
    import subprocess
    ok = True

    def report(label, good, extra=""):
        nonlocal ok
        ok = ok and good
        print("self-check %-58s %s%s" % (label, "ok" if good else "FAILED", (" " + extra) if extra else ""))

    print("self-check interpreter:", sys.implementation.name, "%d.%d.%d" % sys.version_info[:3])
    support = install(resources_from_env())
    print("self-check use_resources:", ",".join(support.use_resources))
    for res in ("network", "urlfetch", "cpu"):
        try:
            support.requires(res)
            report("requires(%r) denied" % res, False, "(it returned)")
        except support.ResourceDenied as e:
            report("requires(%r) denied" % res, True, "(%s)" % e)
        except BaseException as e:
            report("requires(%r) denied" % res, False, type(e).__name__)
    report("is_resource_enabled('network') is False", support.is_resource_enabled("network") is False)
    report("is_resource_enabled('urlfetch') is False", support.is_resource_enabled("urlfetch") is False)
    report("is_resource_enabled('cpu') is False by default", support.is_resource_enabled("cpu") is False)
    report("'network' not in use_resources", "network" not in support.use_resources)
    # the hardening survives use_resources being reset to None (which test.support reads as "everything enabled")
    saved = support.use_resources
    support.use_resources = None
    try:
        report("network denied even if use_resources is None", support.is_resource_enabled("network") is False)
        report("urlfetch denied even if use_resources is None", support.is_resource_enabled("urlfetch") is False)
        report("cpu denied even if use_resources is None", support.is_resource_enabled("cpu") is False)
        report("other resources still follow test.support (None = enabled)", support.is_resource_enabled("audio") is True)
    finally:
        support.use_resources = saved
    # refusals: a child guard with the network enabled must exit 2
    me = os.path.abspath(__file__)
    env = dict(os.environ)
    for value in ("network", "all", "urlfetch,network", "audio,network"):
        env["C1_RESOURCES"] = value
        p = subprocess.run([sys.executable, me, "--version-only"], env=env, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=300)
        report("refuses with C1_RESOURCES=%s" % value, p.returncode == 2 and "refusing" in p.stderr, "(exit %d)" % p.returncode)
    # cpu is enabled only when named explicitly (the isolated test_above_fd_setsize run), and then it is really on
    env["C1_RESOURCES"] = "audio,cpu"
    p = subprocess.run([sys.executable, me, "--probe"], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
    report("C1_RESOURCES=audio,cpu enables cpu only", p.returncode == 0 and "network=False urlfetch=False cpu=True" in p.stdout,
           "(%s)" % p.stdout.strip())
    env["C1_RESOURCES"] = "audio"
    p = subprocess.run([sys.executable, me, "--probe"], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
    report("C1_RESOURCES=audio leaves cpu off", p.returncode == 0 and "network=False urlfetch=False cpu=False" in p.stdout,
           "(%s)" % p.stdout.strip())
    env.pop("C1_RESOURCES", None)
    for argv in (["test_regrtest"], ["test.test_regrtest"], ["-v", "test_socket", "test_regrtest"]):
        p = subprocess.run([sys.executable, me] + argv, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
        report("refuses %s" % " ".join(argv), p.returncode == 2 and "refusing" in p.stderr and "regrtest" in p.stderr,
               "(exit %d)" % p.returncode)
    for argv in (["-u", "network"], ["-unetwork"], ["-uall"], ["--use=network"]):
        p = subprocess.run([sys.executable, me] + argv + ["test_x"], env=env, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=300)
        report("refuses with %s" % " ".join(argv), p.returncode == 2 and "refusing" in p.stderr, "(exit %d)" % p.returncode)
    # deselection in memory
    class T(unittest.TestCase):
        def test_a(self):
            pass

        def test_b(self):
            pass

    names = unittest.TestLoader().getTestCaseNames(T)
    install_deselect({"T.test_a"})
    names2 = unittest.TestLoader().getTestCaseNames(T)
    report("deselect 'T.test_a' leaves test_b only", names == ["test_a", "test_b"] and names2 == ["test_b"])
    print("self-check", "PASSED" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__" or __name__ == "__mp_main__":
    # a multiprocessing spawn child re-imports this file as __mp_main__: set the resources again, run nothing
    argv = sys.argv[1:]
    check_argv(argv)
    resources = resources_from_env()
    if argv == ["--version-only"]:   # used by --self-check: reaching this line means the guard accepted its start
        print("guard started with resources:", ",".join(resources))
        raise SystemExit(0)
    if argv == ["--probe"]:   # used by --self-check: the effective resources after setup
        s = install(resources)
        print("network=%s urlfetch=%s cpu=%s" % tuple(s.is_resource_enabled(r) for r in ("network", "urlfetch", "cpu")))
        raise SystemExit(0)
    if argv == ["--self-check"]:
        raise SystemExit(self_check())
    install(resources)
    if __name__ == "__main__":
        sys.stderr.write("regrtest_guard: use_resources=%s\n" % ",".join(resources))
        install_deselect(deselections())
        sys.path.insert(0, os.environ.get("C1_TOOLS") or os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools"))
        import pyjvm_regrtest
        sys.exit(pyjvm_regrtest.main(argv))
