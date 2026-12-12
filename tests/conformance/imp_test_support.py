import _imp


def show(label, fn):
    try:
        print(label, "->", repr(fn()))
    except BaseException as error:
        print(label, "->", type(error).__name__, error)


show("override 1", lambda: _imp._override_frozen_modules_for_tests(1))
show("override -1", lambda: _imp._override_frozen_modules_for_tests(-1))
show("override 0", lambda: _imp._override_frozen_modules_for_tests(0))
show("override True", lambda: _imp._override_frozen_modules_for_tests(True))
show("override str", lambda: _imp._override_frozen_modules_for_tests("x"))
show("override float", lambda: _imp._override_frozen_modules_for_tests(1.5))
show("override None", lambda: _imp._override_frozen_modules_for_tests(None))
show("override too big", lambda: _imp._override_frozen_modules_for_tests(2**70))
show("override no args", lambda: _imp._override_frozen_modules_for_tests())
show("override two args", lambda: _imp._override_frozen_modules_for_tests(1, 2))
show("override keyword", lambda: _imp._override_frozen_modules_for_tests(override=1))
show("frozen names is a list", lambda: type(_imp._frozen_module_names()).__name__)
show("frozen names elements are str", lambda: all(isinstance(n, str) for n in _imp._frozen_module_names()))
show("frozen names with argument", lambda: _imp._frozen_module_names(1))
show("multi interp 1", lambda: _imp._override_multi_interp_extensions_check(1))
show("multi interp 0", lambda: _imp._override_multi_interp_extensions_check(0))
show("multi interp str", lambda: _imp._override_multi_interp_extensions_check("x"))
show("multi interp no args", lambda: _imp._override_multi_interp_extensions_check())
show("multi interp keyword", lambda: _imp._override_multi_interp_extensions_check(override=1))


def helper_section():
    # test.support is part of the CPython test tree, which the lane interpreters may not ship; the section runs
    # only where the package imports (the same on the reference and on pyJVM).
    try:
        from test.support import import_helper
    except ImportError:
        return

    def use_frozen_modules():
        with import_helper.frozen_modules():
            inside = "inside"
        with import_helper.frozen_modules(False):
            inside += " off"
        return inside

    def use_multi_interp():
        with import_helper.multi_interp_extensions_check():
            return "entered"

    show("frozen_modules context", use_frozen_modules)
    show("multi_interp_extensions_check context", use_multi_interp)
    show("import_fresh_module blocked", lambda: import_helper.import_fresh_module("bisect", blocked=["_bisect"]).bisect_left([1, 3], 2))
    show("import_fresh_module usefrozen", lambda: import_helper.import_fresh_module("bisect", usefrozen=True).bisect_left([1, 3], 2))


helper_section()
